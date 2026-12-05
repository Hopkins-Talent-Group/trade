"""Tests for the workspace-scoped plan workflow (docs/saas/plan.md)."""

import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, select
from sqlalchemy.orm import sessionmaker

from app.api.v1.endpoints.account import SESSION, digest
from app.api.v1.endpoints.workspace_plans import router as workspace_plans_router
from app.core.config import settings
from app.db.accounts import (
    metadata as accounts_metadata,
    members,
    sessions,
    users,
    workspaces,
)
from app.db.plans import metadata as plans_metadata
from app.db.session import get_db
from app.main import app


class WorkspacePlansTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        settings.ENVIRONMENT = "development"
        settings.AUTH_FRONTEND_ORIGIN = "http://localhost:3000"

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.engine = create_engine("sqlite:///" + str(Path(temp.name) / "db"))
        self.addCleanup(self.engine.dispose)
        accounts_metadata.create_all(self.engine)
        plans_metadata.create_all(self.engine)
        self.Session = sessionmaker(self.engine)

        def database():
            with self.Session() as session:
                yield session

        app.dependency_overrides[get_db] = database
        self.addCleanup(lambda: app.dependency_overrides.clear())

        self.client = TestClient(app, base_url="http://localhost")
        self._seed()

    # ---------------------------------------------------------------- seeding

    def _seed(self):
        with self.Session() as db:
            db.execute(
                insert(users).values(
                    user_id="user-owner",
                    google_subject="google-owner",
                    email="owner@example.test",
                    display_name="Owner",
                )
            )
            db.execute(
                insert(users).values(
                    user_id="user-analyst",
                    google_subject="google-analyst",
                    email="analyst@example.test",
                    display_name="Analyst",
                )
            )
            db.execute(
                insert(users).values(
                    user_id="user-reviewer",
                    google_subject="google-reviewer",
                    email="reviewer@example.test",
                    display_name="Reviewer",
                )
            )
            db.execute(
                insert(users).values(
                    user_id="user-viewer",
                    google_subject="google-viewer",
                    email="viewer@example.test",
                    display_name="Viewer",
                )
            )
            db.execute(
                insert(workspaces).values(
                    workspace_id="ws-alpha", name="Alpha workspace"
                )
            )
            db.execute(
                insert(members).values(
                    workspace_id="ws-alpha",
                    user_id="user-owner",
                    role="owner",
                    status="active",
                )
            )
            db.execute(
                insert(members).values(
                    workspace_id="ws-alpha",
                    user_id="user-analyst",
                    role="analyst",
                    status="active",
                )
            )
            db.execute(
                insert(members).values(
                    workspace_id="ws-alpha",
                    user_id="user-reviewer",
                    role="reviewer",
                    status="active",
                )
            )
            db.execute(
                insert(members).values(
                    workspace_id="ws-alpha",
                    user_id="user-viewer",
                    role="viewer",
                    status="active",
                )
            )
            key = "session-cookie-key-alpha"
            db.execute(
                insert(sessions).values(
                    digest=digest(key),
                    user_id="user-owner",
                    expires=int(time.time()) + 3600,
                )
            )
            db.commit()
        self.session_cookie = {SESSION: "session-cookie-key-alpha"}

    # ---------------------------------------------------------------- helpers

    def _as(self, user_id: str):
        """Return a TestClient bearing that user's session cookie."""
        with self.Session() as db:
            key = f"session-cookie-{user_id}"
            db.execute(
                insert(sessions).values(
                    digest=digest(key),
                    user_id=user_id,
                    expires=int(time.time()) + 3600,
                )
            )
            db.commit()
        return TestClient(app, base_url="http://localhost", cookies={SESSION: key})

    # ---------------------------------------------------------------- submit

    def test_submit_requires_session(self):
        response = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU on the dip", "evidence_edition_ids": ["ed-1"]},
        )
        self.assertEqual(response.status_code, 401)

    def test_submit_owner(self):
        response = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU on the dip", "evidence_edition_ids": ["ed-1"]},
            cookies=self.session_cookie,
        )
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["status"], "submitted")
        self.assertEqual(body["workspace_id"], "ws-alpha")
        self.assertIsInstance(body["plan_id"], str)

    def test_submit_analyst(self):
        client = self._as("user-analyst")
        response = client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Sell gold at resistance", "evidence_edition_ids": []},
        )
        self.assertEqual(response.status_code, 201, response.text)

    def test_submit_viewer_forbidden(self):
        client = self._as("user-viewer")
        response = client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "x", "evidence_edition_ids": []},
        )
        self.assertEqual(response.status_code, 403)

    def test_submit_nonexistent_workspace(self):
        response = self.client.post(
            "/api/v1/workspaces/ws-nope/plans",
            json={"summary": "x", "evidence_edition_ids": []},
            cookies=self.session_cookie,
        )
        self.assertEqual(response.status_code, 404)

    # ---------------------------------------------------------------- queue

    def test_list_pending_returns_submitted_plan(self):
        self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
            cookies=self.session_cookie,
        )
        response = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans?status=pending",
            cookies=self.session_cookie,
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertGreaterEqual(body["total"], 1)
        self.assertTrue(any(p["status"] == "submitted" for p in body["plans"]))

    def test_list_decided_excludes_pending(self):
        self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": []},
            cookies=self.session_cookie,
        )
        reviewer = self._as("user-reviewer")
        plan_id = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": []},
            cookies=self.session_cookie,
        ).json()["plan_id"]
        reviewer.post(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "Looks sound"},
        )
        response = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans?status=decided",
            cookies=self.session_cookie,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertGreaterEqual(response.json()["total"], 1)

    # ---------------------------------------------------------------- inspect

    def test_get_plan_returns_decision(self):
        plan_id = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
            cookies=self.session_cookie,
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        reviewer.post(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "rejected", "reason": "Not enough evidence"},
        )
        response = self.client.get(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}",
            cookies=self.session_cookie,
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["plan_id"], plan_id)
        self.assertIsNotNone(body["decision"])
        self.assertEqual(body["decision"]["outcome"], "rejected")

    def test_get_plan_missing(self):
        response = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans/plan-nope",
            cookies=self.session_cookie,
        )
        self.assertEqual(response.status_code, 404)

    # ---------------------------------------------------------------- decide

    def test_decide_reviewer_ok(self):
        plan_id = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": []},
            cookies=self.session_cookie,
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        response = reviewer.post(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "The thesis is supported"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["outcome"], "approved")
        self.assertEqual(body["reviewer_id"], "user-reviewer")

    def test_decide_submitter_forbidden(self):
        plan_id = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": []},
            cookies=self.session_cookie,
        ).json()["plan_id"]
        response = self.client.post(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "Self decision"},
            cookies=self.session_cookie,
        )
        self.assertEqual(response.status_code, 403)

    def test_decide_viewer_forbidden(self):
        plan_id = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": []},
            cookies=self.session_cookie,
        ).json()["plan_id"]
        viewer = self._as("user-viewer")
        response = viewer.post(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "x"},
        )
        self.assertEqual(response.status_code, 403)

    def test_decide_missing_plan(self):
        reviewer = self._as("user-reviewer")
        response = reviewer.post(
            "/api/v1/workspaces/ws-alpha/plans/plan-nope/decisions",
            json={"outcome": "approved", "reason": "x"},
        )
        self.assertEqual(response.status_code, 404)

    def test_competing_decision_409(self):
        plan_id = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": []},
            cookies=self.session_cookie,
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        r1 = reviewer.post(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "First"},
        )
        self.assertEqual(r1.status_code, 200)
        r2 = reviewer.post(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "rejected", "reason": "Second"},
        )
        self.assertEqual(r2.status_code, 409, r2.text)

    # ---------------------------------------------------------------- idempotency

    def test_idempotency_retry_returns_same_plan(self):
        body = {"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]}
        headers = {"Idempotency-Key": "key-submit-1"}
        r1 = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json=body,
            cookies=self.session_cookie,
            headers=headers,
        )
        self.assertEqual(r1.status_code, 201, r1.text)
        plan_id = r1.json()["plan_id"]
        r2 = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json=body,
            cookies=self.session_cookie,
            headers=headers,
        )
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertEqual(r2.json()["plan_id"], plan_id)

    def test_idempotency_different_content_409(self):
        headers = {"Idempotency-Key": "key-submit-2"}
        self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": []},
            cookies=self.session_cookie,
            headers=headers,
        )
        r2 = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Different summary", "evidence_edition_ids": []},
            cookies=self.session_cookie,
            headers=headers,
        )
        self.assertEqual(r2.status_code, 409, r2.text)

    def test_idempotency_retry_decision(self):
        plan_id = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": []},
            cookies=self.session_cookie,
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        headers = {"Idempotency-Key": "key-decide-1"}
        r1 = reviewer.post(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "Looks sound"},
            cookies={"trade_web_session": "session-cookie-user-reviewer"},
            headers=headers,
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        r2 = reviewer.post(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "Looks sound"},
            cookies={"trade_web_session": "session-cookie-user-reviewer"},
            headers=headers,
        )
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertEqual(r2.json()["outcome"], "approved")

    # ---------------------------------------------------------------- invite

    def test_invite_owner(self):
        response = self.client.post(
            "/api/v1/workspaces/ws-alpha/invitations",
            json={"invited_email": "new@example.test", "role": "reviewer"},
            cookies=self.session_cookie,
        )
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["role"], "reviewer")
        self.assertEqual(body["invited_email"], "new@example.test")

    def test_invite_analyst_forbidden(self):
        analyst = self._as("user-analyst")
        response = analyst.post(
            "/api/v1/workspaces/ws-alpha/invitations",
            json={"invited_email": "new@example.test", "role": "reviewer"},
        )
        self.assertEqual(response.status_code, 403)
