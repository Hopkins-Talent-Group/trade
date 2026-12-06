import copy
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from jsonschema import ValidationError
from app.gold_paper import evaluate, read_json, replay

ROOT = Path(__file__).resolve().parents[2]
SIGNAL = ROOT / "examples/usgold-entry.sample.json"
SCENARIO = ROOT / "examples/usgold-paper.sample.json"


class GoldPaperTest(unittest.TestCase):
    def setUp(self):
        self.signal = read_json(SIGNAL)
        self.scenario = read_json(SCENARIO)

    def test_public_cli_and_reproducible_fills(self):
        cmd = [sys.executable, "-m", "backend.app.gold_paper", str(SIGNAL), str(SCENARIO)]
        run = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=True)
        result = json.loads(run.stdout)
        self.assertEqual(result["plan"]["quantity_oz"], 28)
        self.assertEqual(result["plan"]["estimated_loss_usd"], "147.60")
        self.assertEqual([(f["leg"], f["oz"]) for f in result["fills"]], [("entry", 10), ("target", 10)])
        self.assertEqual(result["pending_entry_oz"], 0)
        self.assertEqual(result["open_oz"], 0)
        self.assertEqual(Decimal(result["net_pnl_usd"]), 191)
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text('{"asset":"MGC"}')
            cmd[-2] = str(bad)
            result = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stderr)["decision"], "rejected")

    def test_risk_and_account_limits(self):
        account = self.scenario["account"]
        policy = self.scenario["policy"]
        account["buying_power_usd"] = 3_000_000
        self.assertEqual(evaluate(self.signal, self.scenario)["quantity_oz"], 384)
        policy.update(round_trip_fixed_usd=0, round_trip_usd_per_oz=0)
        self.assertEqual(evaluate(self.signal, self.scenario)["quantity_oz"], 408)
        self.signal["max_risk_pct"] = 1
        self.assertEqual(evaluate(self.signal, self.scenario)["quantity_oz"], 204)
        account["max_order_oz"] = 2
        self.assertEqual(evaluate(self.signal, self.scenario)["quantity_oz"], 2)
        for field, invalid in [("remaining_risk_usd", 4), ("currency", "PHP"),
                               ("max_order_oz", Decimal("0.5")), ("buying_power_usd", 3500)]:
            with self.subTest(field=field):
                context = copy.deepcopy(self.scenario)
                context["account"][field] = invalid
                with self.assertRaises(ValueError):
                    evaluate(self.signal, context)

    def test_signal_schema_geometry_and_time(self):
        for changes in [{"unexpected": 1}, {"action": "SELL_STOP"}, {"asset": "GC"},
                        {"risk_reward": Decimal("4.01")}, {"take_profit": 3501},
                        {"stop_loss": self.signal["entry_price"]}, {"entry_price": 0},
                        {"entry_price": Decimal("3500.9601")}, {"confidence_score": 79},
                        {"max_risk_pct": 100}, {"confidence_score": True}, {"signal_id": "invalid"},
                        {"timestamp": "2026-11-31T01:01:00Z"}, {"expires_at": self.scenario["decision_at"]},
                        {"expires_at": "2026-12-04T05:01:01Z"}, {"timestamp": "2026-12-04T01:03:00Z"},
                        {"action": "BUY_STOP"}]:
            with self.subTest(changes=changes), self.assertRaises((ValueError, ValidationError)):
                evaluate({**self.signal, **changes}, self.scenario)

    def test_reject_unusable_quote(self):
        for changes in [{"observed_at": "2026-12-04T01:01:54Z"}, {"bid": 3600}, {"contract": "MGC"},
                        {"received_at": "2026-12-04T01:02:01Z"}, {"source": ""},
                        {"bid": 3500, "ask": self.signal["entry_price"]}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                evaluate(self.signal, {**self.scenario, "quote": {**self.scenario["quote"], **changes}})

    def test_expiry_preserves_partial_holding_flatten_uses_available_bid(self):
        events = self.scenario["events"]
        self.signal["expires_at"] = "2026-12-04T01:03:01Z"
        events[1] = {"type": "flatten", "at": self.signal["expires_at"]}
        events[2]["bid_size_oz"] = 4
        result = replay(self.signal, self.scenario)
        self.assertEqual(result["fills"][-1]["leg"], "flatten")
        self.assertEqual((result["pending_entry_oz"], result["open_oz"], result["protected_oz"]), (0, 6, 6))
        self.assertIsNone(result["net_pnl_usd"])
        events.pop(1)
        events[1].update(bid=3500, ask=Decimal("3500.01"))
        result = replay(self.signal, self.scenario)
        self.assertEqual(result["pending_entry_oz"], 0)
        self.assertEqual(result["protected_oz"], 10)

    def test_stop_trigger_partial_fill_and_gap(self):
        self.signal["action"] = "BUY_STOP"
        self.scenario["quote"].update(bid=3500, ask=Decimal("3500.01"))
        self.scenario["policy"]["stop_slippage_usd_per_oz"] = Decimal(".02")
        first, _, second = self.scenario["events"]
        first["ask_size_oz"] = 3
        second.update(bid=3400, ask=Decimal("3400.01"), ask_size_oz=2, bid_size_oz=5)
        self.scenario["events"] = [first, second]
        result = replay(self.signal, self.scenario)
        self.assertEqual([f["leg"] for f in result["fills"]], ["entry", "entry", "stop"])
        self.assertEqual(result["fills"][0]["price_usd"], Decimal("3500.98"))
        self.assertEqual(result["fills"][-1]["price_usd"], Decimal("3399.98"))
        self.assertEqual(result["open_oz"], 0)
        self.assertLess(result["net_pnl_usd"], -result["plan"]["estimated_loss_usd"])
        self.scenario["events"].append(second)
        with self.assertRaises(ValueError):
            replay(self.signal, self.scenario)

    def test_buy_stop_gap_cannot_spend_more_than_paper_buying_power(self):
        self.signal["action"] = "BUY_STOP"
        self.scenario["quote"].update(bid=3499, ask=3500)
        self.scenario["account"]["buying_power_usd"] = 7100
        first = self.scenario["events"][0]
        first.update(bid=3999, ask=4000, bid_size_oz=0)
        self.scenario["events"] = [first]
        result = replay(self.signal, self.scenario)
        self.assertEqual(result["plan"]["quantity_oz"], 2)
        self.assertEqual(result["open_oz"], 1)
        self.assertEqual(result["pending_entry_oz"], 0)


if __name__ == "__main__":
    unittest.main()
