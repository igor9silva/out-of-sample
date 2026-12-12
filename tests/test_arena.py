import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from arena import agents, engine, lighter, report, runner
from arena.engine import Ledger, MODEL, CONTROLS, decimal, manifest, quote, settle, utc

H = runner.EPOCH
BOOK = quote("99.9", "100.1", 99, 99)


def packet(hour=H):
    return dict(symbol="BTC", as_of=utc(hour+300), closes=[str(90+i) for i in range(24)],
                last_funding="0.0001", mark="PRIVATE-CAPTURE", depth=BOOK)


def answer(side="long", model=MODEL):
    content = [{"type": "output_text", "text": json.dumps({"side": side})}]
    return dict(status="completed", model=model, usage=dict(input_tokens=42, output_tokens=7),
                output=[dict(type="message", content=content)])


class Accounting(unittest.TestCase):
    def test_round_trip(self):
        long = settle("long", BOOK, BOOK, "0.001")
        self.assertEqual(long, dict(gross="0.000000", spread="2.000000", slippage="0.200000",
                                    fees="0.200000", funding="1.000000", net="-3.400000"))
        self.assertEqual(settle("short", BOOK, BOOK, "0.001")["net"], "-1.400000")
        self.assertEqual(settle("long", BOOK, BOOK, "-0.001")["net"], "-1.400000")
        self.assertTrue(all(not decimal(x) for x in settle("flat", BOOK, BOOK, "0.001").values()))

    def test_prices_and_depth(self):
        for args in [("NaN", 5, 5, 5), (10, 9, 5, 5), (10, 11, 0, 5), (0, 2, 5, 5)]:
            with self.assertRaises(ValueError):
                quote(*args)
        with self.assertRaises(ValueError):
            settle("long", quote(100, 101, 100, 1), BOOK, 0)
        with self.assertRaises(ValueError):
            settle("short", BOOK, BOOK, "0.11")

    def test_changed_decision_cannot_settle(self):
        game = Ledger(manifest("synthetic", "FIXTURE", H, 1, CONTROLS, {}))
        locked = game.lock(H, packet(), runner.controls(packet()))
        locked["decisions"]["trend"]["side"] = "short"
        with self.assertRaises(ValueError):
            game.close(locked, BOOK, BOOK, 0)

    def test_controls(self):
        p = packet()
        self.assertEqual([x["side"] for x in runner.controls(p).values()],
                         ["flat", "long", "long", "short"])
        p["closes"][-1] = p["closes"][-7]
        self.assertEqual(engine.control("reversal", p["closes"]), "flat")
        self.assertEqual(engine.control("trend", p["closes"]), "flat")


class Feed(unittest.TestCase):
    def test_funding_direction_and_time(self):
        row = dict(rate="0.0012", timestamp=H, direction="long")
        self.assertEqual(lighter.rate([row], H), "0.000012")
        self.assertEqual(lighter.rate([dict(row, direction="short", timestamp=1000*H)], H), "-0.000012")
        for rows in [[], [row, row], [dict(row, timestamp=H+1)]]:
            with self.assertRaises(ValueError):
                lighter.rate(rows, H)

    def test_book(self):
        def order(p, s):
            return dict(price=p, remaining_base_amount=s)
        book = lighter.best({"bids": [order(99, 13), order(100, 5), order(100, 4)],
                             "asks": [order(102, 5), order(101, 15), order(100, 0)]})
        self.assertEqual(book, quote(100, 101, 9, 15))
        with self.assertRaises(ValueError):
            lighter.get("account")

    def test_no_incomplete_candles(self):
        bars = [dict(t=(H-i*3600)*1000, c=i) for i in range(25)]
        self.assertEqual(lighter.closes(bars, H), [str(i) for i in range(24, 0, -1)])
        with self.assertRaises(KeyError):
            lighter.closes(bars[:-1], H)
        with self.assertRaises(ValueError):
            lighter.closes(bars+[bars[1]], H)

    def test_packet_from_fixtures(self):
        market = dict(symbol="BTC", market_id=5, market_type="perp", status="active",
                      mark_price=100, index_price=99, open_interest=200)
        data = {"orderBookDetails": dict(order_book_details=[market]),
                "candles": dict(c=[dict(t=H-i*3600, c=2*i) for i in range(1,25)]),
                "fundings": dict(fundings=[dict(rate=".01", timestamp=H, direction="long")]),
                "orderBookOrders": dict(asks=[dict(price="100.1", remaining_base_amount=99)],
                                        bids=[dict(price="99.9", remaining_base_amount=99)])}
        feed = lighter.PublicMarket("BTC", 5, lambda route, **kw: data[route])
        self.assertEqual(feed.packet(H)["depth"], BOOK)
        market["is_frozen"] = True
        with self.assertRaises(ValueError):
            feed.packet(H)


class Decisions(unittest.TestCase):
    def test_opt_in_and_budget(self):
        with patch.object(runner, "PublicMarket") as market:
            with self.assertRaises(ValueError):
                runner.forward("BTC", 1, 1, 6, False)
            with patch.dict(runner.os.environ, {"OPENAI_API_KEY": "offline-test-only"}, clear=True):
                with self.assertRaises(ValueError):
                    runner.forward("BTC", 1, 2, 11, True)
            market.assert_not_called()

    def test_invalid_reply(self):
        for response in [answer(model="fallback"), answer("buy"), dict(answer(), status="incomplete")]:
            with self.assertRaises(ValueError):
                agents.parse(response)
        self.assertEqual(agents.parse(answer("short")), "short")

    def test_isolation_and_majority(self):
        jobs = []
        def ask(body):
            jobs.append(body)
            return answer("short" if "reversal." in body["instructions"] else "long")
        history = [dict(entrant="memory", decision_utc=str(i), net="1", side="long", status="ok")
                   for i in range(15)]
        history.append(dict(history[-1], entrant="open", side="short"))
        result = agents.compete(runner.profiles(True), dict(packet(), news=["private"]), history, ask)
        self.assertEqual(len(jobs), 7)
        self.assertEqual(result["committee"], engine.pick("long", "ok", 3, 126, 21))
        self.assertEqual(sum("private" in r["input"] for r in jobs), 1)
        packets = [json.loads(r["input"]) for r in jobs]
        self.assertEqual(sum(set(p)=={"symbol","as_of","closes"} for p in packets), 1)
        [past] = [p["history"] for p in packets if "history" in p]
        self.assertEqual(len(past), 12)
        self.assertEqual(past[0]["decision_utc"], "3")
        self.assertTrue(all(r["side"] == "long" for r in past))
        self.assertTrue(all(not r["store"] and r["model"] == MODEL for r in jobs))

    def test_tie_and_failed_vote(self):
        def voter(body):
            text = body["instructions"]
            return answer("long" if "continuation." in text else "short" if "reversal." in text else "flat")
        tie = agents.compete(["committee"], packet(), [], voter)["committee"]
        self.assertEqual((tie["side"], tie["status"]), ("flat", "ok"))
        def broken(body):
            if "reversal." in body["instructions"]:
                raise TimeoutError("PRIVATE-DIAGNOSTIC")
            return answer()
        failure = agents.compete(["committee"], packet(), [], broken)["committee"]
        self.assertEqual(failure, engine.pick("flat", "error", 3, 84, 14))

    def test_headline_cutoff(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"feed"
            quotes = [(H-70,H,"seen"), (H-60,H+1,"late"), (H+1,H+2,"future"), (H-86400,H,"old")]
            path.write_text("".join(json.dumps(dict(published=p, received=r, title=t))+"\n"
                                    for p,r,t in quotes))
            self.assertEqual(runner.headlines(path, H), ["seen"])


class Archives(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.private, self.output = self.root/"private", self.root/"bundle"
        self.private.mkdir()
        self.spec = manifest("forward", "BTC", H, 1, [*CONTROLS, *runner.profiles(None)],
                             dict(market_id=1, max_calls=6, news=False))
        runner.save(self.private/"protocol.json", self.spec)
        self.game = Ledger(self.spec)

    def simulate(self, timestamp=H+350):
        archive = self.private

        class Market:
            def packet(self, hour):
                return packet(hour)

            def depth(self):
                if not (archive/str(H)/"decision.json").is_file():
                    raise AssertionError("Entry observed before lock")
                return BOOK

            def funding(self, boundary):
                return "0.001"

        def fake(body):
            if agents.PROFILES["prices"] in body["instructions"]:
                raise TimeoutError("PRIVATE-ERROR")
            return answer("short")

        times = [timestamp, H+600, H+3900]
        with patch.object(runner, "wait_for"), patch.object(runner, "check_time"), \
             patch.object(runner.time, "time", side_effect=times):
            runner.live_round(self.game, H, Market(), self.private, fake)

        report.local_board(self.private, self.game)
        runner.save(self.private/"completed.json", dict(sha256=self.game.head))

    def test_end_to_end_and_privacy(self):
        self.simulate()
        report.prepare(self.private, self.output)
        report.verify(self.output)
        rows = runner.read(self.output/"result.json")["standings"]
        self.assertEqual(len(rows), 8)
        self.assertEqual(sum(r["calls"] for r in rows), 6)
        self.assertEqual(rows[-1]["entrant"], "prices")
        self.assertEqual(rows[-1]["flat"], 0)
        self.assertEqual(rows[-1]["errors"], 1)
        self.assertFalse(rows[-1]["eligible"])
        self.assertTrue((self.private/"live.html").exists())
        self.assertTrue(all(b"PRIVATE-" not in file.read_bytes() for file in self.output.iterdir()))
        self.assertFalse((self.output/"live.html").exists())

    def test_late_decision_aborts(self):
        with self.assertRaises(TimeoutError):
            self.simulate(H+580)
        self.assertFalse((self.private/str(H)/"decision.json").exists())

    def test_changed_input_refused(self):
        self.simulate()
        (self.private/str(H)/"entry.json").write_text(json.dumps(quote(101, 102, 99, 99)))
        with self.assertRaises(ValueError):
            report.prepare(self.private, self.output)
        self.assertFalse(self.output.exists())

    def test_abort_blocks_export(self):
        self.simulate()
        runner.save(self.private/"aborted.json", {"round": 1})
        with self.assertRaises(ValueError):
            report.prepare(self.private, self.output)

    def test_public_journal_tamper(self):
        self.simulate()
        report.prepare(self.private, self.output)
        journal = self.output/"journal.jsonl"
        journal.write_text(journal.read_text().replace('"side":"short"', '"side":"flat"', 1))
        self.recheck_hashes()
        with self.assertRaisesRegex(ValueError, "Damaged journal"):
            report.verify(self.output)

    def recheck_hashes(self):
        hashes = [hashlib.sha256((self.output/name).read_bytes()).hexdigest()+"  "+name
                  for name in sorted(report.FILES)]
        (self.output/"SHA256SUMS").write_text("\n".join(hashes)+"\n")

    def test_demo_byte_replay(self):
        game = runner.demo(self.output)
        self.assertEqual(len(game.rows), 288)
        report.verify(self.output)
        with self.assertRaises(FileExistsError):
            runner.demo(self.output)
        target = self.output/"standings.csv"
        target.write_text(target.read_text()+"\n")
        with self.assertRaisesRegex(ValueError, "checksum"):
            report.verify(self.output)
        self.recheck_hashes()
        with self.assertRaisesRegex(ValueError, "Replay"):
            report.verify(self.output)

    def test_unknown_file(self):
        runner.demo(self.output)
        (self.output/"extra.txt").touch()
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            report.verify(self.output)


if __name__ == "__main__":
    unittest.main()
