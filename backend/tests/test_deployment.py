"""Run from backend with python -m unittest discover -s tests."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, insert, select, text
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, settings
from app.core.security import require_researcher
from app.db.accounts import metadata as accounts_metadata, members, users, workspaces
from app.db.plans import evidence_editions
from app.db.research import research_records
from app.db.session import get_db
from app.main import app
from pa_site import initialize, initialize_storage, migrate_plans


class DeploymentTests(unittest.TestCase):
    def test_pythonanywhere_init_publishes_and_repairs_the_api_snapshot(self):
        domain = "test.pythonanywhere.com"
        observed = "2026-01-02T12:00:00.000Z"

        def retrieve(symbol):
            if symbol == "XAUUSD":
                return symbol, observed, b"{}", (observed, observed, "2600.25"), None
            return symbol, observed, None, None, "provider unavailable"

        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            market = directory / "configured-market"
            engine = create_engine("sqlite://")
            self.addCleanup(engine.dispose)
            with (patch.object(settings, "MARKET_DATA_DIR", market),
                  patch.object(settings, "ALLOWED_HOSTS", [domain]),
                  patch("app.db.research.engine", engine),
                  patch("app.market_data.retrieve", side_effect=retrieve) as fetch,
                  TestClient(app, base_url=f"https://{domain}") as client):
                path = "/api/v1/market/collection"
                self.assertEqual(client.get(path).status_code, 503)
                initialize(directory, domain)
                result = client.get(path)
                self.assertEqual(result.status_code, 200)
                rows = {row["symbol"]: row for row in result.json()["series"]}
                self.assertEqual(rows["XAUUSD"]["observation"]["value"], "2600.25")
                self.assertIsNone(rows["BTCUSD"]["observation"])
                self.assertEqual(rows["BTCUSD"]["lastAttempt"]["status"], "error")

                fetch.reset_mock()
                initialize(directory, domain)
                fetch.assert_not_called()
                self.assertEqual(client.get(path).json(), result.json())

                (market / "latest.json").write_text('{"currency":"USD","series":null}')
                fetch.side_effect = lambda s: (s, "2026-01-03T12:00:00.000Z", None, None, "offline")
                initialize(directory, domain)
                recovered = client.get(path)
                self.assertEqual(recovered.status_code, 200)
                gold = next(row for row in recovered.json()["series"] if row["symbol"] == "XAUUSD")
                self.assertEqual(gold["observation"], rows["XAUUSD"]["observation"])
                self.assertEqual(gold["lastAttempt"]["status"], "error")

    def test_production_template_loads_with_private_key(self):
        template = Path(__file__).resolve().parents[1] / ".env.example"
        with self.assertRaises(ValidationError):
            Settings(_env_file=template, SECRET_KEY="replace-with-a-long-random-string")
        config = Settings(_env_file=template, SECRET_KEY="x" * 48)
        self.assertEqual(config.MARKET_DATA_DIR, Path("/opt/trade/data/market"))
        self.assertFalse(config.DEBUG)

    def _legacy_database(self, tmp):
        """A PR #13-style database: old plan columns and no plan constraints."""
        engine = create_engine("sqlite:///" + str(Path(tmp) / "legacy.sqlite"))
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE evidence_editions ("
                " edition_id VARCHAR(36) PRIMARY KEY, workspace_id VARCHAR(36) NOT NULL,"
                " created_by VARCHAR(36) NOT NULL, created_at DATETIME)"
            ))
            conn.execute(text(
                "CREATE TABLE transaction_plans ("
                " workspace_id VARCHAR(36) NOT NULL, plan_id VARCHAR(36) PRIMARY KEY,"
                " submitted_by VARCHAR(36) NOT NULL, submitted_at DATETIME NOT NULL,"
                " status VARCHAR(20) NOT NULL, evidence_edition_ids TEXT, payload TEXT NOT NULL)"
            ))
            conn.execute(text(
                "CREATE TABLE plan_evidence ("
                " workspace_id VARCHAR(36) NOT NULL, plan_id VARCHAR(36) NOT NULL,"
                " edition_id VARCHAR(36) NOT NULL)"
            ))
            conn.execute(text(
                "CREATE TABLE plan_decisions ("
                " workspace_id VARCHAR(36) NOT NULL, plan_id VARCHAR(36) PRIMARY KEY,"
                " submitted_by VARCHAR(36) NOT NULL, reviewer_id VARCHAR(36) NOT NULL,"
                " outcome VARCHAR(20) NOT NULL, reason TEXT NOT NULL, decided_at DATETIME NOT NULL)"
            ))
            conn.execute(text(
                "CREATE TABLE idempotency_keys ("
                " workspace_id VARCHAR(36) NOT NULL, actor_id VARCHAR(36) NOT NULL,"
                " operation VARCHAR(40) NOT NULL, client_key VARCHAR(128) NOT NULL,"
                " request_hash VARCHAR(64) NOT NULL, result_ref TEXT, created_at DATETIME)"
            ))
            conn.execute(text(
                "CREATE TABLE workspace_invitations ("
                " invitation_id VARCHAR(36) PRIMARY KEY, workspace_id VARCHAR(36) NOT NULL,"
                " invited_email VARCHAR(320) NOT NULL, role VARCHAR(20) NOT NULL,"
                " token VARCHAR(64) UNIQUE NOT NULL, expires INTEGER NOT NULL,"
                " created_by VARCHAR(36) NOT NULL, consumed_at DATETIME)"
            ))
        # Existing tables are left alone; only the missing ones are created.
        accounts_metadata.create_all(engine)
        with engine.begin() as conn:
            conn.execute(insert(users).values(
                user_id="u-owner", google_subject="g-owner",
                email="owner@example.test", display_name="Owner"))
            conn.execute(insert(users).values(
                user_id="u-reviewer", google_subject="g-reviewer",
                email="reviewer@example.test", display_name="Reviewer"))
            conn.execute(insert(users).values(
                user_id="u-gone", google_subject="g-gone",
                email="gone@example.test", display_name="Former reviewer"))
            conn.execute(insert(workspaces).values(workspace_id="ws1", name="W1"))
            conn.execute(insert(workspaces).values(workspace_id="ws2", name="W2"))
            conn.execute(insert(members).values(
                workspace_id="ws1", user_id="u-owner", role="owner", status="active"))
            conn.execute(insert(members).values(
                workspace_id="ws1", user_id="u-reviewer", role="reviewer", status="active"))
            conn.execute(insert(members).values(
                workspace_id="ws2", user_id="u-owner", role="owner", status="active"))
        return engine

    def _schema_signature(self, engine, table):
        """Columns, FK count, CHECK count and unique index columns for a table."""
        with engine.connect() as conn:
            ddl = conn.execute(
                text("SELECT sql FROM sqlite_master WHERE type='table' AND name=:t"),
                {"t": table},
            ).scalar() or ""
            columns = tuple(
                row[1] for row in conn.execute(text(f"PRAGMA table_info({table})"))
            )
            foreign_keys = len({
                row[0] for row in conn.execute(text(f"PRAGMA foreign_key_list({table})"))
            })
            unique = set()
            for row in conn.execute(text(f"PRAGMA index_list({table})")):
                if row[2]:
                    unique.add(tuple(
                        r[2] for r in conn.execute(text(f"PRAGMA index_info('{row[1]}')"))
                    ))
        return columns, foreign_keys, ddl.count("CHECK"), unique

    def test_migration_upgrades_a_populated_legacy_database(self):
        """A PR #13-style database matches a fresh install and keeps its history."""
        with tempfile.TemporaryDirectory() as tmp:
            engine = self._legacy_database(tmp)
            with engine.begin() as conn:
                conn.execute(text(
                    "INSERT INTO evidence_editions VALUES"
                    " ('ed-1', 'ws1', 'u-owner', '2026-12-04 12:00:00')"
                ))
                conn.execute(text(
                    "INSERT INTO transaction_plans VALUES ("
                    " 'ws1', 'plan-1', 'u-owner', '2026-12-04 12:00:00', 'submitted',"
                    " 'ed-1,report, appendix A,report B',"
                    " '{\"summary\": \"Recovered thesis\","
                    " \"evidence_edition_ids\": [\"ed-1\", \"report, appendix A\", \"report B\"]}')"
                ))
                conn.execute(text(
                    "INSERT INTO transaction_plans VALUES ("
                    " 'ws1', 'plan-2', 'u-owner', '2026-12-04 12:00:00', 'submitted',"
                    " 'shared-id',"
                    " '{\"summary\": \"Second\", \"evidence_edition_ids\": [\"shared-id\"]}')"
                ))
                conn.execute(text(
                    "INSERT INTO transaction_plans VALUES ("
                    " 'ws2', 'plan-3', 'u-owner', '2026-12-04 12:00:00', 'submitted',"
                    " 'shared-id',"
                    " '{\"summary\": \"Third\", \"evidence_edition_ids\": [\"shared-id\"]}')"
                ))
                conn.execute(text(
                    "INSERT INTO plan_evidence VALUES ('ws1', 'plan-1', 'ed-1')"
                ))
                conn.execute(text(
                    "INSERT INTO plan_decisions VALUES ("
                    " 'ws1', 'plan-1', 'u-owner', 'u-reviewer', 'approved', 'Looks sound',"
                    " '2026-12-04 12:00:00')"
                ))
                # The reviewer later left the workspace: the decision must survive.
                conn.execute(text(
                    "INSERT INTO plan_decisions VALUES ("
                    " 'ws1', 'plan-2', 'u-owner', 'u-gone', 'approved', 'Historical reason',"
                    " '2026-12-04 12:00:00')"
                ))
                for request_hash in ("a" * 64, "b" * 64):
                    conn.execute(text(
                        "INSERT INTO idempotency_keys VALUES ("
                        " 'ws1', 'u-reviewer', 'decide_plan', 'key-1', '" + request_hash + "',"
                        " 'plan-1', '2026-12-04 12:00:00')"
                    ))
                conn.execute(text(
                    "INSERT INTO idempotency_keys VALUES ("
                    " 'ws1', 'u-gone', 'decide_plan', 'key-2', :hash,"
                    " 'plan-2', '2026-12-04 12:00:00')"
                ), {"hash": "c" * 64})

            migrate_plans(engine)
            migrate_plans(engine)  # Repeated initialization stays safe.

            fresh = create_engine("sqlite://")
            self.addCleanup(fresh.dispose)
            accounts_metadata.create_all(fresh)
            for table in (
                "transaction_plans", "plan_decisions", "plan_evidence",
                "evidence_editions", "idempotency_keys",
            ):
                self.assertEqual(
                    self._schema_signature(engine, table),
                    self._schema_signature(fresh, table),
                    table,
                )

            with engine.connect() as conn:
                self.assertEqual(conn.execute(text("PRAGMA foreign_key_check")).all(), [])
                summary = conn.execute(text(
                    "SELECT summary FROM transaction_plans WHERE plan_id = 'plan-1'"
                )).scalar()
                self.assertEqual(summary, "Recovered thesis")
                # Status follows the surviving decision.
                self.assertEqual(conn.execute(text(
                    "SELECT status FROM transaction_plans WHERE plan_id = 'plan-1'"
                )).scalar(), "decided")
                # An unrecorded observation time stays unknown, not invented.
                self.assertIsNone(conn.execute(text(
                    "SELECT observed_at FROM evidence_editions WHERE edition_id = 'ed-1'"
                )).scalar())
                # The exact citation IDs survive; the payload array wins over
                # comma splitting, and the same ID in two workspaces gets two
                # distinct internal keys.
                cited = conn.execute(text(
                    "SELECT COALESCE(e.legacy_edition_id, e.edition_id)"
                    " FROM plan_evidence pe JOIN evidence_editions e"
                    "  ON e.workspace_id = pe.workspace_id AND e.edition_id = pe.edition_id"
                    " WHERE pe.plan_id = 'plan-1'"
                )).scalars().all()
                self.assertCountEqual(cited, ["ed-1", "report, appendix A", "report B"])
                placeholder = conn.execute(text(
                    "SELECT source, observed_at FROM evidence_editions"
                    " WHERE legacy_edition_id = 'report, appendix A'"
                )).one()
                self.assertIn("unavailable", placeholder[0].lower())
                self.assertIsNone(placeholder[1])
                shared = conn.execute(text(
                    "SELECT edition_id, workspace_id FROM evidence_editions"
                    " WHERE legacy_edition_id = 'shared-id'"
                )).all()
                self.assertEqual({row[1] for row in shared}, {"ws1", "ws2"})
                self.assertEqual(len({row[0] for row in shared}), 2)
                # The departed reviewer's decision is quarantined, not erased.
                quarantined = conn.execute(text(
                    "SELECT reason FROM plan_decisions_quarantine"
                    " WHERE plan_id = 'plan-2'"
                )).scalar()
                self.assertEqual(quarantined, "Historical reason")
                self.assertEqual(conn.execute(text(
                    "SELECT client_key, result_ref, target_plan_id"
                    " FROM idempotency_keys ORDER BY client_key"
                )).all(), [("key-1", "plan-1", None), ("key-2", None, "plan-2")])

            session = sessionmaker(engine)
            with session() as db:
                db.execute(insert(evidence_editions).values(
                    edition_id="ed-new", workspace_id="ws1", created_by="u-owner",
                    source="Market bar data", observed_at=datetime(2026, 12, 4, 4, 0, 0),
                    measures='[["price", "2600.25"]]', href=None,
                ))
                db.commit()

    def test_failed_integrity_check_rolls_back_the_migration(self):
        """A migration that cannot pass the FK check keeps no partial repairs."""
        with tempfile.TemporaryDirectory() as tmp:
            engine = self._legacy_database(tmp)
            with engine.begin() as conn:
                # This plan's submitter is no longer a member: the restored FK
                # cannot be satisfied, so the migration must fail as a whole.
                conn.execute(text(
                    "INSERT INTO transaction_plans VALUES ("
                    " 'ws1', 'plan-orphan', 'u-ghost', '2026-12-04 12:00:00', 'submitted',"
                    " NULL, '{\"summary\": \"Orphan\"}')"
                ))
                conn.execute(text(
                    "INSERT INTO plan_decisions VALUES ("
                    " 'ws1', 'plan-orphan', 'u-ghost', 'u-reviewer', 'approved',"
                    " 'Kept decision', '2026-12-04 12:00:00')"
                ))
                # This decision would be quarantined and deleted during repair.
                conn.execute(text(
                    "INSERT INTO transaction_plans VALUES ("
                    " 'ws1', 'plan-2', 'u-owner', '2026-12-04 12:00:00', 'submitted',"
                    " NULL, '{\"summary\": \"Second\"}')"
                ))
                conn.execute(text(
                    "INSERT INTO plan_decisions VALUES ("
                    " 'ws1', 'plan-2', 'u-owner', 'u-gone', 'approved', 'Preserve me',"
                    " '2026-12-04 12:00:00')"
                ))

            with self.assertRaises(SystemExit):
                migrate_plans(engine)

            with engine.connect() as conn:
                # The whole transaction rolled back, including the quarantine.
                self.assertEqual(conn.execute(text(
                    "SELECT reason FROM plan_decisions WHERE plan_id = 'plan-2'"
                )).scalars().all(), ["Preserve me"])
                self.assertEqual(conn.execute(text(
                    "SELECT name FROM sqlite_master"
                    " WHERE type='table' AND name='plan_decisions_quarantine'"
                )).all(), [])
                self.assertEqual(conn.execute(text(
                    "SELECT COUNT(*) FROM plan_decisions WHERE plan_id = 'plan-orphan'"
                )).scalar(), 1)

    def test_initializer_rolls_back_new_tables_on_failure(self):
        """The initializer's table creation shares the migration transaction."""
        with tempfile.TemporaryDirectory() as tmp:
            engine = self._legacy_database(tmp)
            with engine.begin() as conn:
                # A table the initializer would create and an unrepairable plan.
                conn.execute(text("DROP TABLE plan_evidence"))
                conn.execute(text(
                    "INSERT INTO transaction_plans VALUES ("
                    " 'ws1', 'plan-orphan', 'u-ghost', '2026-12-04 12:00:00', 'submitted',"
                    " NULL, '{\"summary\": \"Orphan\"}')"
                ))

            with self.assertRaises(SystemExit):
                initialize_storage(engine)

            with engine.connect() as conn:
                self.assertIsNone(conn.execute(text(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='plan_evidence'"
                )).one_or_none())
                # The pre-existing table was not altered either.
                columns = {
                    row[1] for row in conn.execute(text("PRAGMA table_info(transaction_plans)"))
                }
                self.assertNotIn("summary", columns)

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
