"""Portable, self-contained result bundle. No model text or raw market data."""
import csv
import hashlib
import json
from pathlib import Path
from .engine import canonical, digest

FILES = {"protocol.json", "journal.jsonl", "decisions.csv", "standings.csv",
         "result.json", "index.html"}


def snapshot(ledger):
    summary = ledger.summary()
    for r in summary:
        r["eligible"] = not bool(r["errors"])
    summary.sort(key=lambda r: not r["eligible"])
    return dict(mode=ledger.spec["mode"], protocol_sha256=digest(ledger.spec),
                journal_sha256=ledger.head, standings=summary)


def render(ledger, bundle, live=False):
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    data = canonical(dict(**bundle, protocol=ledger.spec, decisions=ledger.rows,
                          live=live)).replace("<", "\\u003c")
    return template.replace("%%PAYLOAD%%", data)


def local_board(directory, ledger):
    temp = directory/"live.tmp"
    temp.write_text(render(ledger, snapshot(ledger), live=True), encoding="utf-8")
    temp.replace(directory/"live.html")


def export(directory, ledger):
    if len(ledger.rows) != len(ledger.names)*ledger.spec["rounds"]:
        raise ValueError("Incomplete run")
    bundle = snapshot(ledger)
    summary = bundle["standings"]
    (directory/"result.json").write_text(json.dumps(bundle, indent=2)+"\n", encoding="utf-8")
    for filename, rows in (("standings.csv", summary), ("decisions.csv", ledger.rows)):
        with (directory/filename).open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    (directory/"index.html").write_text(render(ledger, bundle), encoding="utf-8")
    hashes = [hashlib.sha256((directory/name).read_bytes()).hexdigest()+"  "+name for name in sorted(FILES)]
    (directory/"SHA256SUMS").write_text("\n".join(hashes)+"\n", encoding="utf-8")


def prepare(archive, target):
    from .runner import replay, save
    ledger, events = replay(archive)
    target.mkdir(parents=True, exist_ok=False)
    save(target/"protocol.json", ledger.spec)
    (target/"journal.jsonl").write_text("".join(canonical(e)+"\n" for e in events), encoding="utf-8")
    export(target, ledger)


def verify(directory):
    from .engine import Ledger
    from .runner import read, demo, check_clock, check_protocol
    from tempfile import TemporaryDirectory
    if {p.name for p in directory.iterdir()} != FILES | {"SHA256SUMS"}:
        raise ValueError("Unexpected or missing bundle files")
    hashes = [hashlib.sha256((directory/name).read_bytes()).hexdigest()+"  "+name for name in sorted(FILES)]
    if (directory/"SHA256SUMS").read_text().splitlines() != hashes:
        raise ValueError("File checksum mismatch")
    spec = read(directory/"protocol.json")
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"recheck"
        if spec["mode"] == "synthetic":
            demo(path)
        else:
            if spec["mode"] != "forward":
                raise ValueError("Unknown mode")
            # Verify public accounting and ordering without redistributing the underlying feed.
            from .engine import decimal, utc
            start = check_protocol(spec)
            ledger = Ledger(spec)
            log = [json.loads(line) for line in (directory/"journal.jsonl").read_text().splitlines()]
            if len(log) != 2*spec["rounds"]:
                raise ValueError("Incorrect number of journal entries")
            for i in range(spec["rounds"]):
                dec, end = log[2*i:2*i+2]
                slot = start+i*3600
                for event, kind in ((dec, "decision"), (end, "settlement")):
                    body = {k:v for k,v in event.items() if k != "sha256"}
                    if (body["previous"] != ledger.head or body["kind"] != kind
                            or body["slot"] != slot or digest(body) != event["sha256"]):
                        raise ValueError("Damaged journal")
                    ledger.head = event["sha256"]
                if dec["at"] != utc(slot+300) or set(dec["decisions"]) != set(ledger.names) or set(end["payouts"]) != set(ledger.names):
                    raise ValueError("Unexpected time or entrant")
                check_clock(slot, dec, end)
                ledger.validate(dec["decisions"])
                settled = {}
                for name in ledger.names:
                    p, d = end["payouts"][name], dec["decisions"][name]
                    costs = sum(decimal(p[k]) for k in ("fees", "spread", "slippage", "funding"))
                    if (decimal(p["net"]) != decimal(p["gross"])-costs or
                        any(decimal(p[k]) < 0 for k in ("fees", "spread", "slippage")) or
                        settled.setdefault(d["side"], p) != p or
                        (d["side"] == "flat" and any(decimal(x) for x in p.values()))):
                        raise ValueError("Inconsistent payoff")
                if "short" in settled and any(decimal(settled["long"][k]) != -decimal(settled["short"][k])
                                             for k in ("gross", "funding")):
                    raise ValueError("Inconsistent direction")
                ledger.record(dec, end)
            path.mkdir()
            for filename in ("journal.jsonl", "protocol.json"):
                (path/filename).write_bytes((directory/filename).read_bytes())
            export(path, ledger)
        for file in sorted(FILES | {"SHA256SUMS"}):
            if (directory/file).read_bytes() != (path/file).read_bytes():
                raise ValueError("Replay mismatch in "+file)
