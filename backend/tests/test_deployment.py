"""Run from backend with python -m unittest discover -s tests."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, settings
from app.core.security import require_researcher
from app.db.research import research_records
from app.db.session import get_db
from app.main import app


class DeploymentTests(unittest.TestCase):
    def test_production_template_loads_with_private_key(self):
        template = Path(__file__).resolve().parents[1] / ".env.example"
        with self.assertRaises(ValidationError):
            Settings(_env_file=template, SECRET_KEY="replace-with-a-long-random-string")
        config = Settings(_env_file=template, SECRET_KEY="x" * 48)
        self.assertEqual(config.MARKET_DATA_DIR, Path("/opt/trade/data/market"))
        self.assertFalse(config.DEBUG)

    def test_api_serves_only_published_market_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(settings, "MARKET_DATA_DIR", Path(tmp)):
            with TestClient(app) as client:
                url = "/api/v1/market/collection"
                self.assertEqual(client.get(url).status_code, 503)
                snapshot = {"currency": "USD", "series": [{"symbol": "XAUUSD"}]}
                (Path(tmp) / "latest.json").write_text(json.dumps(snapshot))
                result = client.get(url)
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json(), snapshot)
                self.assertEqual(result.headers["cache-control"], "no-store")
                (Path(tmp) / "latest.json").write_text("{")
                self.assertEqual(client.get(url).status_code, 503)

    def test_committed_plans_and_concurrent_chat_turns_survive_reconnect(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = "sqlite:///" + str(Path(tmp) / "research.sqlite")
            engine = create_engine(url)
            research_records.create(engine)
            session = sessionmaker(engine)

            def database():
                with session() as db:
                    yield db

            with patch.dict(app.dependency_overrides, {
                get_db: database, require_researcher: lambda: {"sub": "reviewer"},
            }), TestClient(app) as client:
                plan = dict(instrument_id="TEST", side="BUY", quantity=1, price="1.00",
                            timestamp="2026-12-01T00:00:00Z", thesis="test", evidence="fixture",
                            human_approval=True)
                pending = client.post("/api/v1/transaction-plans", json={**plan, "human_approval": False})
                self.assertEqual(pending.status_code, 400)
                result = client.post("/api/v1/transaction-plans", json=plan)
                self.assertEqual(result.status_code, 201)
                plan_id = result.json()["plan_id"]

                def send(message):
                    return client.post("/api/v1/ai/chat", json={
                        "conversation_id": "chat-test", "message": message,
                    }).status_code

                with ThreadPoolExecutor(max_workers=2) as pool:
                    self.assertEqual(list(pool.map(send, ["first", "second"])), [200, 200])
            engine.dispose()

            reopened = create_engine(url)
            try:
                with reopened.connect() as db:
                    saved = db.execute(select(research_records).where(
                        research_records.c.record_id == plan_id)).mappings().one()
                    self.assertEqual(saved["submitted_by"], "reviewer")
                    self.assertEqual(saved["payload"]["plan"]["quantity"], 1)
                    turns = db.execute(select(research_records.c.payload).where(
                        research_records.c.conversation_id == "chat-test")).scalars()
                    self.assertCountEqual([turn["message"] for turn in turns], ["first", "second"])
            finally:
                reopened.dispose()
