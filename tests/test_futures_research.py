"""Exercise the futures simulator through the same CLI used for research runs."""

import copy
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from backend.app import futures_regime

ROOT = Path(__file__).resolve().parents[1]
BOT = os.environ.get("FUTURES_BOT", ROOT / "build" / "mnq-robot")
FIXTURE = ROOT / "examples" / "futures-research.sample.jsonl"


def run(mode, frames, *args, ok=True):
    proc = subprocess.run([str(BOT), mode, *args], input="".join(json.dumps(f) + "\n" for f in frames),
                          text=True, capture_output=True, check=False)
    if (proc.returncode == 0) != ok:
        raise AssertionError(f"{proc.returncode}: {proc.stderr}")
    return [json.loads(line) for line in proc.stdout.splitlines()] if ok else proc.stderr


class FuturesRunTest(unittest.TestCase):
    def setUp(self):
        self.frames = [json.loads(line) for line in FIXTURE.read_text().splitlines()]

    def test_after_cost_report_and_review_template(self):
        output = run("replay", self.frames)
        proposal = output[0]["events"][0]
        self.assertEqual(proposal["contracts"], 1)
        self.assertFalse(proposal["review_plan"]["human_approval"])
        self.assertIn("VWAP", proposal["trigger"])
        self.assertTrue(proposal["stop"] < proposal["entry_reference"] < proposal["target"])
        self.assertEqual(output[1]["events"][0]["event"], "paper_fill")
        report = output[-1]["report"]
        self.assertEqual((report["closed_trades"], report["winning_trades"]), (2, 1))
        self.assertEqual(report["net_realized_usd"], -47.5)
        self.assertEqual(report["commissions_usd"], 5)
        self.assertEqual(report["max_closed_trade_drawdown_usd"], 105.5)
        self.assertEqual(report["longest_losing_streak"], 1)
        self.assertFalse(report["autonomous_execution"])

    def test_paper_stream_and_resume_match_replay(self):
        expected = run("replay", self.frames)
        with tempfile.TemporaryDirectory() as directory:
            history = Path(directory) / "history.jsonl"
            history.write_text("".join(json.dumps(f) + "\n" for f in self.frames[:4]))
            resumed = run("paper", self.frames[4:], "--resume", str(history))
        self.assertEqual(resumed[0]["events"], expected[4]["events"])
        self.assertEqual(resumed[-1]["report"], expected[-1]["report"])
        partial = run("paper", self.frames[:4])[-1]["report"]
        self.assertIsNotNone(partial["open_position"])
        self.assertEqual(partial["closed_trades"], 1)

    def test_expired_missing_future_and_high_risk_inputs_veto(self):
        for change in [None, {"risk_level": "high"}, {"bias": "short"},
                       {"available_at":"2025-12-02T15:02:00Z","valid_until":"2025-12-02T15:05:00Z"},
                       {"available_at":"2025-12-02T14:59:00Z","valid_until":"2025-12-02T15:00:00Z"}]:
            with self.subTest(change=change):
                frame = copy.deepcopy(self.frames[0])
                bar = frame["bars"][0]
                bar["assessment"] = {**bar["assessment"], **change} if change else None
                self.assertEqual(run("replay", [frame])[0]["events"][0]["event"], "veto")

    def test_gap_loss_pauses_both_symbols_until_next_session(self):
        opening = copy.deepcopy(self.frames[1])
        opening["bars"][0].update(open=2001, high=2002, low=1998, close=2000)
        gap = copy.deepcopy(opening)
        gap["closed_at"] = self.frames[2]["closed_at"]
        gap["bars"][0].update(open=1970, low=1969, high=1975, close=1972)
        gap["bars"].append(self.frames[2]["bars"][0])
        tomorrow = copy.deepcopy(self.frames[2])
        tomorrow["closed_at"] = tomorrow["closed_at"].replace("12-02", "12-03")
        tomorrow["bars"][0]["assessment"].update(available_at=tomorrow["closed_at"], valid_until=tomorrow["closed_at"])
        output = run("paper", [self.frames[0], opening, gap, tomorrow])
        self.assertEqual([e["event"] for e in output[2]["events"]], ["paper_exit"])
        self.assertEqual(output[2]["events"][0]["reason"], "gap through stop")
        self.assertTrue(output[2]["report"]["daily_loss_paused"])
        self.assertEqual(output[3]["events"][0]["event"], "alert")

    def test_ambiguous_exit_cost_budget_and_pending_expiration(self):
        self.frames[1]["bars"][0]["high"] = 2050
        self.assertEqual(run("replay", self.frames[:2])[1]["events"][1]["reason"], "stop")
        for flag, value in [("--fee-per-side", "80"), ("--risk-per-trade", "1"), ("--equity", "20")]:
            with self.subTest(flag=flag):
                self.assertIn("budget", run("replay", self.frames[:1], flag, value)[0]["events"][0]["reason"])
        expired = run("replay", [self.frames[0], self.frames[2]])
        self.assertEqual(expired[1]["events"][0]["event"], "expired")

    def test_short_trade_and_open_target_precedes_intrabar_stop(self):
        frame = self.frames[0]
        frame["bars"][0]["close"] = 1999
        active = self.frames[1]
        active["bars"][0].update(open=1999, high=2000, low=1998, close=1999)
        gap = copy.deepcopy(active)
        gap["closed_at"] = self.frames[2]["closed_at"]
        gap["bars"][0].update(open=1970, low=1969, high=2035, close=1980)
        output = run("replay", [frame, active, gap])
        self.assertEqual(output[0]["events"][0]["side"], "SELL")
        self.assertEqual(output[2]["events"][0]["reason"], "target at open")
        self.assertEqual(output[2]["events"][0]["exit"], output[0]["events"][0]["target"])

    def test_new_york_session_boundaries_and_early_close(self):
        for end, tradable in [("2025-07-07T13:30:00Z", False), ("2025-07-07T13:31:00Z", True),
                              ("2025-12-02T14:30:00Z", False), ("2025-12-02T14:31:00Z", True),
                              ("2025-12-06T15:30:00Z", False)]:
            with self.subTest(end=end):
                frame = copy.deepcopy(self.frames[2])
                frame["closed_at"] = end
                frame["bars"][0]["assessment"].update(available_at=end, valid_until=end)
                self.assertEqual(bool(run("replay", [frame])[0]["events"]), tradable)
        self.frames[3]["bars"][0]["session_end"] = True
        result = run("replay", self.frames[2:4])
        self.assertEqual(result[1]["events"][1]["reason"], "session close")
        self.assertIsNone(result[-1]["report"]["open_position"])

    def test_reject_invalid_or_discontinuous_data_and_live_mode(self):
        self.assertIn("chronological", run("replay", [self.frames[0]] * 2, ok=False))
        wrong_contract = copy.deepcopy(self.frames[0])
        wrong_contract["bars"][0]["contract"] = "XAUUSD"
        self.assertIn("dated contract", run("replay", [wrong_contract], ok=False))
        self.assertIn("contiguous", run("replay", self.frames[2:4] + [
            {**self.frames[4], "closed_at":"2025-12-02T15:06:00Z"}], ok=False))
        self.frames[0]["bars"][0]["low"] = 2001.05
        self.assertIn("off-tick", run("replay", self.frames[:1], ok=False))
        self.assertIn("Usage", run("live", [], ok=False))

    def test_session_trade_cap_and_date_selection(self):
        start = datetime(2025, 12, 2, 15, tzinfo=timezone.utc)
        frames = []
        for i in range(12):
            frame = copy.deepcopy(self.frames[2])
            frame["closed_at"] = futures_regime.stamp(start + timedelta(minutes=i))
            bar = frame["bars"][0]
            # Each even minute proposes a long. The next bar touches its profit target.
            if i % 2:
                bar.update(high=5040, low=5000)
            bar["assessment"].update(available_at=frame["closed_at"], valid_until=frame["closed_at"],
                                     risk_level="high" if i % 2 else "low")
            if i % 2 == 0:
                bar.update(high=5004, low=4980, close=5004, volume=10000)
            frames.append(frame)
        output = run("replay", frames, "--from-date", "2025-12-02", "--through-date", "2025-12-02",
                     "--summary-only")
        self.assertEqual(len(output), 1)
        self.assertEqual(output[0]["report"]["session_trades_closed"], 5)
        self.assertIn("no bars", run("replay", frames, "--from-date", "2026-01-01", ok=False))

    def test_provider_json_response_and_validation(self):
        def response(content):
            return io.BytesIO(json.dumps({"choices":[{"finish_reason":"stop",
                                                      "message":{"content":json.dumps(content)}}]}).encode())

        good = {"risk_level":"high","bias":"neutral","regime":"volatile"}
        with patch.object(futures_regime, "urlopen", return_value=response(good)) as http:
            self.assertEqual(futures_regime.classify("test", "test-model", "MGC", []), good)
            request = http.call_args.args[0]
            self.assertEqual(json.loads(request.data)["model"], "test-model")
        with patch.object(futures_regime, "urlopen", return_value=response({**good, "bias":"invalid"})):
            with self.assertRaises(ValueError):
                futures_regime.classify("test", "test-model", "MNQ", [])

    def test_regime_stream_uses_prior_response_and_fails_closed(self):
        now = datetime(2025, 12, 2, 15, 1, 1, tzinfo=timezone.utc)
        frames = []
        for i in range(3):
            frame = copy.deepcopy(self.frames[0])
            frame["closed_at"] = futures_regime.stamp(now + timedelta(minutes=i, seconds=-1))
            frames.append(frame)
        times = iter([now, now, now + timedelta(minutes=1), now + timedelta(minutes=2)])
        writes = []
        results = iter([{"model":"test","bias":"neutral","risk_level":"high","regime":"volatile"}, {}, {}])

        def classify(symbol, history):
            result = next(results)
            if not result:
                raise OSError("offline")
            return result

        with patch("sys.stderr", new_callable=io.StringIO):
            futures_regime.enrich(frames, writes.append, classify, lambda: next(times))
        self.assertIsNone(writes[0]["bars"][0]["assessment"])
        self.assertEqual(writes[1]["bars"][0]["assessment"]["available_at"], futures_regime.stamp(now))
        self.assertIsNone(writes[2]["bars"][0]["assessment"])
        self.assertEqual(run("replay", writes)[1]["events"][0]["event"], "veto")


if __name__ == "__main__":
    unittest.main()
