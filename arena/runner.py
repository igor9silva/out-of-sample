"""One-way paper runs. The runner never uploads or publishes results."""
import json
import os
import time
from pathlib import Path
from .agents import compete, respond
from .engine import CONTROLS, Ledger, canonical, control, decimal, digest, manifest, money, pick, quote, utc
from .lighter import PublicMarket

EPOCH = 1735689600  # 2025-01-01. The dates on the artificial path are illustrative.


def save(path, data):
    with path.open("x", encoding="utf-8") as file:
        file.write(canonical(data) + "\n")
        file.flush()
        os.fsync(file.fileno())


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def controls(context):
    return {name: pick(control(name, context["closes"])) for name in CONTROLS}


def synthetic():
    """Fixed integer noise and alternating drift. No historical observations."""
    state = 541
    mid = 1000000
    history = []
    drift = (54, -85, 23, 0, 68, -47, -58, 91)
    for i in range(-24, 72):
        state = (state * 48271) % 2147483647
        move = (state % 325 - 162) + drift[(i // 9) % 8]
        end = mid + mid * move // 10000
        if i >= 0:
            hour = EPOCH + 3600*i
            def snapshot(price):
                return quote(money(decimal(price-85)/100), money(decimal(price+85)/100), 4, 4)
            entry, exit_ = snapshot(mid + (state % 181 - 90)), snapshot(end)
            funding = str(decimal((state // 97) % 11 - 4) / 100000)
            packet = dict(symbol="FIXTURE", as_of=utc(hour+300), closes=history[-24:])
            yield hour, packet, entry, exit_, funding
        history.append(money(decimal(end)/100))
        mid = end


def demo(directory):
    spec = manifest("synthetic", "FIXTURE", EPOCH, 72, CONTROLS, {"generator": "integer-path-v1"})
    ledger = Ledger(spec)
    directory.mkdir(parents=True, exist_ok=False)
    save(directory/"protocol.json", spec)
    with (directory/"journal.jsonl").open("x", encoding="utf-8") as log:
        for hour, packet, entry, exit_, funding in synthetic():
            lock = ledger.lock(hour, packet, controls(packet))
            log.write(canonical(lock)+"\n")
            log.write(canonical(ledger.close(lock, entry, exit_, funding))+"\n")
    from .report import export
    export(directory, ledger)
    return ledger


def profiles(news):
    return ["open", "prices", *(["news"] if news else []), "memory", "committee"]


def headlines(path, cutoff):
    """Only headlines already published AND received by this local collector."""
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        obj = json.loads(line)
        if not (type(obj["published"]) is int and type(obj["received"]) is int):
            raise ValueError("Invalid headline time")
        if cutoff-86400 < obj["published"] <= obj["received"] <= cutoff:
            rows.append((obj["received"], str(obj["title"])[:240]))
    return [t for _, t in sorted(rows)[-8:]]


def wait_for(slot):
    while time.time() < slot:
        time.sleep(min(20, max(0, slot-time.time())))
    check_time(slot + 28)


def check_time(deadline):
    if time.time() >= deadline:
        raise TimeoutError("Missed market window")


def live_round(ledger, hour, market, archive, ask, news=None):
    """Dispatch one research interval. Quote collection happens AFTER the lock hits disk."""
    directory = archive/str(hour)
    directory.mkdir()
    wait_for(hour+300)
    # The latest book used for the previous exit is obtained before the next packet.
    context = market.packet(hour)
    if news:
        context["news"] = headlines(news, hour+300)
    check_time(hour+370)
    save(directory/"context.json", context)
    choices = controls(context)
    choices.update(compete(profiles(news), context, ledger.rows, ask))
    sealed = int(time.time())
    if not hour+300 <= sealed < hour+580:
        raise TimeoutError("Missed decision window")
    locked = ledger.lock(hour, context, choices, utc(sealed))
    save(directory/"decision.json", locked)
    check_time(hour+600)
    wait_for(hour+600)
    entry = market.depth()
    entered = utc(int(time.time()))
    check_time(hour+630)
    save(directory/"entry.json", entry)
    wait_for(hour+3900)
    exit_ = market.depth()
    exited = utc(int(time.time()))
    check_time(hour+3930)
    funding = market.funding(hour+3600)
    save(directory/"outcome.json", [exit_, funding])
    result = ledger.close(locked, entry, exit_, funding, (entered, exited))
    save(directory/"settlement.json", result)


def forward(symbol, market_id, hours, max_calls, paid, news=None):
    from .report import local_board
    if not paid or not os.environ.get("OPENAI_API_KEY"):
        raise ValueError("Forward mode requires explicit paid API opt-in and a local key")
    if hours*(len(profiles(news))+2) > max_calls:
        raise ValueError("Call limit too small for the registered window")
    if symbol not in ("ETH", "BTC") or market_id < 0 or not 1 <= hours <= 744:
        raise ValueError("Use ETH or BTC and 1 to 744 rounds")
    if news and not Path(news).is_file():
        raise ValueError("Missing opt-in news file")
    start = (int(time.time())//3600 + 1)*3600
    options = dict(market_id=market_id, max_calls=max_calls, news=bool(news))
    spec = manifest("forward", symbol, start, hours, [*CONTROLS, *profiles(news)], options)
    ledger = Ledger(spec)
    directory = Path("private") / f"{symbol}-{start}"
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    save(directory/"protocol.json", spec)
    print(f"Start {utc(start+300)} · {directory} · protocol {ledger.head}", flush=True)
    market = PublicMarket(symbol, market_id)
    try:
        for i in range(hours):
            live_round(ledger, start+i*3600, market, directory,
                       lambda body: respond(body, os.environ["OPENAI_API_KEY"]), news)
            local_board(directory, ledger)
            print(f"Round {i+1}/{hours} · {ledger.head}", flush=True)
    except BaseException as exc:
        save(directory/"aborted.json", {"round": i+1, "type": type(exc).__name__})
        raise
    save(directory/"completed.json", {"sha256": ledger.head})
    print("Private run complete. Nothing uploaded.")


def check_protocol(spec):
    from datetime import datetime
    start = int(datetime.fromisoformat(spec["start_utc"]).timestamp())
    o = spec["options"]
    if (spec["market"] not in ("ETH", "BTC") or set(o) != {"news","max_calls","market_id"}
            or type(o["news"]) is not bool or type(o["market_id"]) is not int or type(o["max_calls"]) is not int
            or start % 3600 or o["market_id"] < 0 or type(spec["rounds"]) is not int
            or o["max_calls"] < (6 + int(o["news"])) * spec["rounds"]):
        raise ValueError("Unsupported public metadata")
    expected = manifest("forward", spec["market"], start, spec["rounds"],
                        [*CONTROLS, *profiles(spec["options"]["news"])], spec["options"])
    if canonical(expected) != canonical(spec):
        raise ValueError("Use the registered protocol and exact original sources")
    return start


def check_clock(hour, d, settlement):
    from datetime import datetime
    times = (settlement["entered_utc"], settlement["exited_utc"])
    for stamp, first, last in ((d["sealed_utc"], 300, 580), (times[0], 600, 630), (times[1], 3900, 3930)):
        second = int(datetime.fromisoformat(stamp).timestamp())
        if stamp != utc(second) or not hour+first <= second < hour+last:
            raise ValueError("Invalid clock")
    return times


def replay(private):
    """Recalculate all settlements from private captures and compare both stages."""
    spec = read(private/"protocol.json")
    if (private/"aborted.json").exists() or spec["mode"] != "forward":
        raise ValueError("Requires a complete forward archive")
    start = check_protocol(spec)
    ledger = Ledger(spec)
    events = []
    for i in range(spec["rounds"]):
        hour = start+3600*i
        path = private/str(hour)
        d = read(path/"decision.json")
        settlement = read(path/"settlement.json")
        times = check_clock(hour, d, settlement)
        lock = ledger.lock(hour, read(path/"context.json"), d["decisions"], d["sealed_utc"])
        end, funding = read(path/"outcome.json")
        outcome = ledger.close(lock, read(path/"entry.json"), end, funding, times)
        if canonical(lock) != canonical(d) or canonical(outcome) != canonical(settlement):
            raise ValueError(f"Audit failed in round {i+1}")
        events.extend([lock, outcome])
    if read(private/"completed.json") != {"sha256": ledger.head}:
        raise ValueError("Run digest mismatch")
    return ledger, events
