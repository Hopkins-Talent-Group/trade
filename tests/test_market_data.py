import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app import market_data as market


class MarketDataTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)

    def fetch(self, symbols, payload):
        with patch.object(market, "urlopen", side_effect=lambda *args, **kw: io.BytesIO(json.dumps(payload).encode())):
            return market.collect(symbols, self.directory)

    def test_retry_revision_and_failed_retrieval_preserve_evidence(self):
        rate = {"base": "EUR", "quote": "USD", "rate": 1.1234, "date": "2025-01-02"}
        self.assertEqual(self.fetch(["EURUSD"], rate)[0]["status"], "saved")
        self.assertEqual(self.fetch(["EURUSD"], rate)[0]["status"], "unchanged")
        self.fetch(["EURUSD"], dict(rate, rate=1.125))
        self.fetch(["EURUSD"], rate)
        self.assertEqual(self.fetch(["EURUSD"], dict(rate, quote="GBP"))[0]["status"], "error")
        latest = json.loads((self.directory / "latest.json").read_text())
        eur = next(row for row in latest["series"] if row["symbol"] == "EURUSD")
        self.assertEqual(eur["lastAttempt"]["status"], "error")
        self.assertEqual(eur["observation"]["value"], "1.1234")
        self.assertEqual(eur["observation"]["observedAt"], "2025-01-02")
        self.assertEqual(self.fetch(["XAUUSD"], [])[0]["status"], "empty")
        with sqlite3.connect(self.directory / "observations.sqlite") as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM observations").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT COUNT(payload) FROM retrievals").fetchone()[0], 6)

    def test_gold_quote_preserves_provider_timestamp_and_unit(self):
        gold = {"symbol": "XAU", "currency": "USD", "price": 2600.125, "updatedAt": "2025-01-02T14:00:00+02:00"}
        self.fetch(["XAUUSD"], gold)
        gold_row = json.loads((self.directory / "latest.json").read_text())["series"][0]
        self.assertEqual(gold_row["unit"], "USD per troy ounce")
        self.assertEqual(gold_row["observation"]["observedAt"], "2025-01-02T12:00:00.000Z")
        self.assertEqual(gold_row["observation"]["value"], "2600.125")

    def test_closed_bars_are_idempotent_and_partial_bars_are_skipped(self):
        start = market.boundary_millis("2025-01-01")
        rows = [[start + i * 60000, "2", "3", "1", "2.5", "12", start + (i+1) * 60000 - 1] for i in range(2)]
        with patch.object(market, "urlopen", side_effect=lambda *a, **kw: io.BytesIO(json.dumps(rows).encode())):
            args = ("BTCUSD", "1m", "2025-01-01", "2025-01-01T00:01:30Z", self.directory)
            self.assertEqual(market.ingest_bars(*args)["inserted"], 1)
            self.assertEqual(market.ingest_bars(*args)["inserted"], 0)
        with self.assertRaises(ValueError):
            market.ingest_bars("XAUUSD", *args[1:])
