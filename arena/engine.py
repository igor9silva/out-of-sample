"""Deterministic, one-hour paper competition. Decimal strings on disk."""
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path

START = D("10000")
SIZE = D("1000")
FEE = D("0.0001")
SLIP = D("0.0001")
MICRO = D("0.000001")
SIDE = {"long": 1, "flat": 0, "short": -1}
CONTROLS = ("cash", "long", "trend", "reversal")
MODEL = "gpt-6.3-astra"


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=True)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def decimal(value):
    v = D(str(value))
    if not v.is_finite():
        raise ValueError("Non-finite number")
    return v


def money(value):
    rounded = value.quantize(MICRO)
    return format(rounded if rounded else abs(rounded), "f")


def quote(bid, ask, bid_size, ask_size):
    b, a, bs, ask_qty = map(decimal, (bid, ask, bid_size, ask_size))
    if not (0 < b <= a < b * D("1.02") and bs > 0 and ask_qty > 0):
        raise ValueError("Invalid spread or depth")
    return dict(bid=str(b), ask=str(a), bid_size=str(bs), ask_size=str(ask_qty))


def midpoint(q):
    checked = quote(**q)
    return (D(checked["bid"]) + D(checked["ask"])) / 2


def settle(side, entry, exit_, funding):
    """Fixed notional divided by entry midpoint. All positions expire each round."""
    sign = SIDE[side]
    start, end = midpoint(entry), midpoint(exit_)
    rate = decimal(funding)
    if abs(rate) > D("0.1"):
        raise ValueError("Unexpected hourly funding fraction")
    size = abs(sign) * SIZE / start
    buy, sell = (entry, exit_) if sign > 0 else (exit_, entry)
    if size > min(D(buy["ask_size"]), D(sell["bid_size"])):
        raise ValueError("Insufficient displayed depth for the comparison")
    paid, received = D(buy["ask"]), D(sell["bid"])
    gross = size * sign * (end - start)
    spread = size * ((paid - midpoint(buy)) + (midpoint(sell) - received))
    slip = size * (paid + received) * SLIP
    fee = size * (paid * (1 + SLIP) + received * (1 - SLIP)) * FEE
    carry = size * sign * rate * end
    amounts = dict(gross=gross, spread=spread, slippage=slip, fees=fee, funding=carry)
    row = {k: money(x) for k, x in amounts.items()}
    row["net"] = money(D(row["gross"]) - sum(D(row[k]) for k in ("spread", "slippage", "fees", "funding")))
    return row


def control(name, past):
    if name in ("cash", "long"):
        return "flat" if name == "cash" else "long"
    if name not in ("trend", "reversal"):
        raise ValueError("Unknown control")
    change = decimal(past[-1]) - decimal(past[-7])
    if not change:
        return "flat"
    return "long" if (change > 0) == (name == "trend") else "short"


def manifest(mode, market, start, hours, names, options):
    from .agents import RULE, PROFILES, VOTERS, FORMAT
    if mode not in ("synthetic", "forward") or not 1 <= hours <= 744:
        raise ValueError("Invalid protocol")
    if len(set(names)) != len(names) or not names:
        raise ValueError("Invalid line-up")
    if mode == "synthetic" and any(n not in CONTROLS for n in names):
        raise ValueError("Synthetic run cannot contain model entries")
    sources = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
               for p in sorted(Path(__file__).parent.iterdir()) if p.suffix in (".py", ".html")}
    return dict(version="0.1.0", mode=mode, market=market, start_utc=utc(start),
                rounds=hours, decision_minute=5, execution_minute=10, exit_minute=65,
                initial_usd=str(START), notional_usd=str(SIZE), fee=str(FEE), slippage=str(SLIP),
                entrants=list(names), options=options, source_hashes=sources,
                model=MODEL if mode == "forward" else None,
                instructions=dict(rule=RULE, profiles=PROFILES, voters=VOTERS, format=FORMAT)
                if mode == "forward" else None)


class Ledger:
    def __init__(self, spec):
        self.spec = spec
        self.names = spec["entrants"]
        self.head = digest(spec)
        self.rows = []
        self.equity = dict.fromkeys(self.names, START)
        self.peak = self.equity.copy()

    def event(self, kind, payload):
        item = dict(kind=kind, previous=self.head, **payload)
        self.head = digest(item)
        return dict(**item, sha256=self.head)

    def validate(self, decisions):
        if set(decisions) != set(self.names):
            raise ValueError("An entrant is missing")
        for name, decision in decisions.items():
            expected_calls = 0 if name in CONTROLS else 3 if name == "committee" else 1
            counts = [decision[k] for k in ("calls", "input_tokens", "output_tokens")]
            if (not all(type(c) is int and c >= 0 for c in counts)
                    or counts[0] != expected_calls or (not expected_calls and any(counts))
                    or decision != pick(decision["side"], decision["status"], *counts)):
                raise ValueError("Invalid call metadata")
            if (decision["side"] not in SIDE or decision["status"] not in ("ok", "error")
                    or (decision["status"] == "error" and (not expected_calls or decision["side"] != "flat"))
                    or (name == "cash" and decision["side"] != "flat")
                    or (name == "long" and decision["side"] != "long")):
                raise ValueError("Invalid action")

    def lock(self, hour, context, decisions, sealed=None):
        self.validate(decisions)
        for name, decision in decisions.items():
            if name in CONTROLS and decision != pick(control(name, context["closes"])):
                raise ValueError("Control does not match the announced rule")
        return self.event("decision", dict(slot=hour, at=utc(hour + 300),
                                          sealed_utc=sealed or utc(hour+300), input_hash=digest(context), decisions=decisions))

    def close(self, locked, entry, exit_, funding, times=None):
        body = {k:v for k,v in locked.items() if k != "sha256"}
        if self.head != locked["sha256"] or digest(body) != self.head or locked["kind"] != "decision":
            raise ValueError("Uncommitted round")
        payouts = {n: settle(d["side"], entry, exit_, funding) for n, d in locked["decisions"].items()}
        start, end = times or (utc(locked["slot"]+600), utc(locked["slot"]+3900))
        result = self.event("settlement", dict(slot=locked["slot"], entered_utc=start, exited_utc=end,
                                               quote_hash=digest([entry, exit_, funding]), payouts=payouts))
        self.record(locked, result)
        return result

    def record(self, locked, result):
        payouts = result["payouts"]
        period = len(self.rows) // len(self.names) + 1
        for n in self.names:
            d, pnl = locked["decisions"][n], payouts[n]
            self.equity[n] += D(pnl["net"])
            self.peak[n] = max(self.peak[n], self.equity[n])
            dd = (1 - self.equity[n] / self.peak[n]) * 100
            self.rows.append(dict(round=period, decision_utc=locked["at"], entrant=n,
                                  **{k:d[k] for k in ("side", "status", "calls", "input_tokens", "output_tokens")},
                                  **{k:pnl[k] for k in ("gross", "spread", "slippage", "fees", "funding", "net")},
                                  equity=money(self.equity[n]), drawdown_pct=money(dd)))


    def summary(self):
        result = []
        for n in self.names:
            rows = [r for r in self.rows if r["entrant"] == n]
            if not rows:
                continue
            def total(key):
                return sum(D(r[key]) for r in rows)
            result.append(dict(entrant=n, equity=money(self.equity[n]), net=money(total("net")),
                               return_pct=money((self.equity[n] / START - 1) * 100),
                               max_drawdown_pct=money(max(D(r["drawdown_pct"]) for r in rows)),
                               trades=sum(r["side"] != "flat" for r in rows),
                               flat=sum(r["side"] == "flat" and r["status"] == "ok" for r in rows),
                               errors=sum(r["status"] != "ok" for r in rows),
                               calls=int(total("calls")), input_tokens=int(total("input_tokens")),
                               output_tokens=int(total("output_tokens")),
                               gross=money(total("gross")), fees=money(total("fees")),
                               slippage=money(total("slippage")), spread=money(total("spread")),
                               funding=money(total("funding"))))
        return sorted(result, key=lambda x: (-D(x["net"]), x["entrant"]))


def pick(side, status="ok", calls=0, input_tokens=0, output_tokens=0):
    return dict(side=side, status=status, calls=calls, input_tokens=input_tokens, output_tokens=output_tokens)
