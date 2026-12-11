"""Tests for the workspace-scoped plan workflow (docs/saas/plan.md)."""

import time
import json
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.api.v1.endpoints.account import SESSION, digest
from app.core.config import settings
from app.db.accounts import (
    metadata as accounts_metadata,
    members,
    sessions,
    users,
    workspaces,
)
from app.db.plans import (
    evidence_editions,
    idempotency_keys,
    metadata as plans_metadata,
    plan_decisions,
    plan_evidence,
    transaction_plans,
    workspace_invitations,
)
from app.api.v1.endpoints.workspace_plans import _request_hash
from app.db.session import get_db
from app.main import app

ORIGIN = "http://localhost:3000"


class WorkspacePlansTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        settings.ENVIRONMENT = "development"
        settings.AUTH_FRONTEND_ORIGIN = ORIGIN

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
                insert(users).values(
                    user_id="user-invitee",
                    google_subject="google-invitee",
                    email="invitee@example.test",
                    display_name="Invitee",
                )
            )
            db.execute(
                insert(workspaces).values(
                    workspace_id="ws-alpha", name="Alpha workspace"
                )
            )
            for user_id, role in [
                ("user-owner", "owner"),
                ("user-analyst", "analyst"),
                ("user-reviewer", "reviewer"),
                ("user-viewer", "viewer"),
            ]:
                db.execute(
                    insert(members).values(
                        workspace_id="ws-alpha",
                        user_id=user_id,
                        role=role,
                        status="active",
                    )
                )
            for edition_id in ("ed-1", "ed-2"):
                db.execute(
                    insert(evidence_editions).values(
                        edition_id=edition_id,
                        workspace_id="ws-alpha",
                        created_by="user-owner",
                        source="Market bar data",
                        observed_at=datetime(2026, 12, 5, 10, 0, 0, tzinfo=timezone.utc),
                        measures=json.dumps([["price", "2600.25"]]),
                        href=None,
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
        self.client = self._client_with_origin("session-cookie-key-alpha")
        self.session_cookie = {SESSION: "session-cookie-key-alpha"}

    # ---------------------------------------------------------------- helpers

    def _client_with_origin(self, cookie_key: str) -> TestClient:
        client = TestClient(app, base_url="http://localhost")
        client.cookies.set(SESSION, cookie_key)
        return client

    def _as(self, user_id: str) -> TestClient:
        """Return a TestClient bearing that user's session cookie."""
        with self.Session() as db:
            key = f"session-cookie-{user_id}-{uuid4().hex[:8]}"
            db.execute(
                insert(sessions).values(
                    digest=digest(key),
                    user_id=user_id,
                    expires=int(time.time()) + 3600,
                )
            )
            db.commit()
        return self._client_with_origin(key)

    def _post(self, client: TestClient, path: str, json=None, headers=None):
        h = {"Origin": ORIGIN}
        if headers:
            h.update(headers)
        return client.post(
            path,
            json=json,
            headers=h,
        )

    # ---------------------------------------------------------------- submit

    def test_submit_requires_session(self):
        client = TestClient(app, base_url="http://localhost")
        response = client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU on the dip", "evidence_edition_ids": ["ed-1"]},
            headers={"Origin": ORIGIN},
        )
        self.assertEqual(response.status_code, 401)

    def test_submit_requires_origin(self):
        client = self._client_with_origin("session-cookie-key-alpha")
        response = client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
        )
        self.assertEqual(response.status_code, 403)

    def test_submit_owner(self):
        response = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU on the dip", "evidence_edition_ids": ["ed-1"]},
        )
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["status"], "submitted")
        self.assertEqual(body["workspace_id"], "ws-alpha")
        self.assertIsInstance(body["plan_id"], str)

    def test_submit_analyst(self):
        client = self._as("user-analyst")
        response = self._post(
            client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Sell gold at resistance", "evidence_edition_ids": []},
        )
        self.assertEqual(response.status_code, 422, response.text)

    def test_submit_valid_editions(self):
        client = self._as("user-analyst")
        response = self._post(
            client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Sell gold at resistance", "evidence_edition_ids": ["ed-1"]},
        )
        self.assertEqual(response.status_code, 201, response.text)

    def test_submit_empty_editions_rejected(self):
        client = self._as("user-analyst")
        response = self._post(
            client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "No evidence", "evidence_edition_ids": []},
        )
        self.assertEqual(response.status_code, 422, response.text)

    def test_submit_foreign_edition_rejected(self):
        client = self._as("user-analyst")
        response = self._post(
            client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={
                "summary": "Foreign evidence",
                "evidence_edition_ids": ["ed-foreign"],
            },
        )
        self.assertEqual(response.status_code, 422, response.text)

    def test_submit_viewer_forbidden(self):
        client = self._as("user-viewer")
        response = self._post(
            client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "x", "evidence_edition_ids": ["ed-1"]},
        )
        self.assertEqual(response.status_code, 403)

    def test_submit_nonexistent_workspace(self):
        response = self._post(
            self.client,
            "/api/v1/workspaces/ws-nope/plans",
            json={"summary": "x", "evidence_edition_ids": ["ed-1"]},
        )
        self.assertEqual(response.status_code, 404)

    # ---------------------------------------------------------------- queue

    def test_list_pending_returns_submitted_plan(self):
        self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
        )
        response = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans?status=pending",
            headers={"Origin": ORIGIN},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertGreaterEqual(body["total"], 1)
        self.assertTrue(any(p["status"] == "submitted" for p in body["plans"]))

    def test_list_cursor_advances(self):
        p1 = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Plan one", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        time.sleep(0.01)
        p2 = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Plan two", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        page1 = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans?status=pending&limit=1",
            headers={"Origin": ORIGIN},
        ).json()
        self.assertEqual(len(page1["plans"]), 1)
        self.assertEqual(page1["next_cursor"], p2)
        page2 = self.client.get(
            f"/api/v1/workspaces/ws-alpha/plans?status=pending&limit=1&cursor={p2}",
            headers={"Origin": ORIGIN},
        ).json()
        self.assertEqual(len(page2["plans"]), 1)
        self.assertEqual(page2["plans"][0]["plan_id"], p1)
        self.assertIsNone(page2["next_cursor"])

    def test_list_decided_excludes_pending(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        self._post(
            reviewer,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "Looks sound"},
        )
        response = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans?status=decided",
            headers={"Origin": ORIGIN},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertGreaterEqual(response.json()["total"], 1)

    # ---------------------------------------------------------------- inspect

    def test_get_plan_returns_summary_and_decided_status(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU thesis", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        self._post(
            reviewer,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "rejected", "reason": "Not enough evidence"},
        )
        response = self.client.get(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}",
            headers={"Origin": ORIGIN},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["plan_id"], plan_id)
        self.assertEqual(body["summary"], "Buy XAU thesis")
        self.assertEqual(body["status"], "decided")
        self.assertIsNotNone(body["decision"])
        self.assertEqual(body["decision"]["outcome"], "rejected")
        self.assertEqual(body["evidence_edition_ids"], ["ed-1"])

    def test_get_plan_missing(self):
        response = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans/plan-nope",
            headers={"Origin": ORIGIN},
        )
        self.assertEqual(response.status_code, 404)

    # ---------------------------------------------------------------- decide

    def test_decide_reviewer_ok(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        response = self._post(
            reviewer,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "The thesis is supported"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["outcome"], "approved")
        self.assertEqual(body["reviewer_id"], "user-reviewer")

    def test_decide_submitter_forbidden(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        response = self._post(
            self.client,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "Self decision"},
        )
        self.assertEqual(response.status_code, 403)

    def test_decide_viewer_forbidden(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        viewer = self._as("user-viewer")
        response = self._post(
            viewer,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "x"},
        )
        self.assertEqual(response.status_code, 403)

    def test_decide_missing_plan(self):
        reviewer = self._as("user-reviewer")
        response = self._post(
            reviewer,
            "/api/v1/workspaces/ws-alpha/plans/plan-nope/decisions",
            json={"outcome": "approved", "reason": "x"},
        )
        self.assertEqual(response.status_code, 404)

    def test_competing_decision_409(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        r1 = self._post(
            reviewer,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "First"},
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        r2 = self._post(
            reviewer,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "rejected", "reason": "Second"},
        )
        self.assertEqual(r2.status_code, 409, r2.text)

    def test_concurrent_decisions_one_409(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        results = []

        def decide(outcome):
            client = self._as("user-reviewer")
            return self._post(
                client,
                f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
                json={"outcome": outcome, "reason": "Concurrent " + outcome},
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(decide, "approved"),
                pool.submit(decide, "rejected"),
            ]
            for f in as_completed(futures):
                results.append(f.result())
        self.assertEqual(sorted(results), [200, 409])

    # ---------------------------------------------------------------- idempotency

    def test_idempotency_retry_returns_same_plan(self):
        body = {"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]}
        headers = {"Idempotency-Key": "key-submit-1", "Origin": ORIGIN}
        r1 = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json=body,
            headers=headers,
        )
        self.assertEqual(r1.status_code, 201, r1.text)
        plan_id = r1.json()["plan_id"]
        r2 = self.client.post(
            "/api/v1/workspaces/ws-alpha/plans",
            json=body,
            headers=headers,
        )
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertEqual(r2.json()["plan_id"], plan_id)

    def test_idempotency_different_content_409(self):
        headers = {"Idempotency-Key": "key-submit-2", "Origin": ORIGIN}
        self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Original", "evidence_edition_ids": ["ed-1"]},
            headers=headers,
        )
        r2 = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Different summary", "evidence_edition_ids": ["ed-1"]},
            headers=headers,
        )
        self.assertEqual(r2.status_code, 409, r2.text)

    def test_idempotency_same_key_different_plan_409(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        headers = {"Idempotency-Key": "key-decide-1", "Origin": ORIGIN}
        self._post(
            reviewer,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "First plan"},
            headers=headers,
        )
        plan_id_2 = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Second plan", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        r2 = self._post(
            reviewer,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id_2}/decisions",
            json={"outcome": "approved", "reason": "First plan"},
            headers=headers,
        )
        self.assertEqual(r2.status_code, 409, r2.text)

    def test_submit_retry_skips_citation_validation_for_saved_request(self):
        """A retry after upgrade may cite an ID the migration re-keyed."""
        body = {"evidence_edition_ids": ["legacy-citation"], "summary": "Saved plan"}
        with self.Session() as db:
            db.execute(
                insert(transaction_plans).values(
                    plan_id="plan-retry",
                    workspace_id="ws-alpha",
                    submitted_by="user-owner",
                    submitted_at=datetime.now(timezone.utc),
                    status="submitted",
                    summary="Saved plan",
                    payload=json.dumps(body),
                )
            )
            db.execute(
                insert(idempotency_keys).values(
                    workspace_id="ws-alpha",
                    actor_id="user-owner",
                    operation="submit_plan",
                    client_key="retry-key",
                    request_hash=_request_hash(body),
                    result_ref="plan-retry",
                )
            )
            db.commit()
        retry = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json=body,
            headers={"Idempotency-Key": "retry-key"},
        )
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()["plan_id"], "plan-retry")
        # The same unknown citation with a new key is still rejected.
        fresh = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json=body,
            headers={"Idempotency-Key": "new-key"},
        )
        self.assertEqual(fresh.status_code, 422, fresh.text)

    def test_decision_retry_accepts_legacy_hash_for_same_plan(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        body = {"outcome": "approved", "reason": "Legacy decision"}
        with self.Session() as db:
            db.execute(
                insert(plan_decisions).values(
                    workspace_id="ws-alpha",
                    plan_id=plan_id,
                    submitted_by="user-owner",
                    reviewer_id="user-reviewer",
                    outcome="approved",
                    reason="Legacy decision",
                    decided_at=datetime.now(timezone.utc),
                )
            )
            # A pre-upgrade record: hash covers the body only, target is in result_ref.
            db.execute(
                insert(idempotency_keys).values(
                    workspace_id="ws-alpha",
                    actor_id="user-reviewer",
                    operation="decide_plan",
                    client_key="legacy-key",
                    request_hash=_request_hash(body),
                    result_ref=plan_id,
                )
            )
            db.commit()
        retry = self._post(
            reviewer,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json=body,
            headers={"Idempotency-Key": "legacy-key"},
        )
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()["reason"], "Legacy decision")

    def test_decision_retry_rejects_legacy_hash_for_other_plan(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        other_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Sell XAU", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        body = {"outcome": "approved", "reason": "Legacy decision"}
        with self.Session() as db:
            db.execute(
                insert(idempotency_keys).values(
                    workspace_id="ws-alpha",
                    actor_id="user-reviewer",
                    operation="decide_plan",
                    client_key="legacy-key",
                    request_hash=_request_hash(body),
                    result_ref=other_id,
                )
            )
            db.commit()
        retry = self._post(
            reviewer,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json=body,
            headers={"Idempotency-Key": "legacy-key"},
        )
        self.assertEqual(retry.status_code, 409, retry.text)

    def test_archived_decision_key_cannot_replay_a_replacement(self):
        original = {"outcome": "approved", "reason": "Evidence verified"}
        returning_reviewer = self._as("user-reviewer")
        with self.Session.begin() as db:
            db.execute(insert(members).values(
                workspace_id="ws-alpha", user_id="user-invitee",
                role="reviewer", status="active",
            ))
        other_reviewer = self._as("user-invitee")
        cases = (
            ("reviewer", other_reviewer, original),
            ("outcome", returning_reviewer, {**original, "outcome": "rejected"}),
            ("reason", returning_reviewer, {**original, "reason": "New review"}),
            ("retired key", returning_reviewer, original),
        )
        for field, client, replacement in cases:
            with self.subTest(changed=field):
                plan = self._post(
                    self.client, "/api/v1/workspaces/ws-alpha/plans",
                    json={"summary": "Review", "evidence_edition_ids": ["ed-1"]},
                )
                self.assertEqual(plan.status_code, 201, plan.text)
                plan_id = plan.json()["plan_id"]
                path = f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions"
                key = f"archived-{field}"
                # Older migrations kept the plan reference. A newly archived
                # decision has a reserved key with no active result.
                with self.Session.begin() as db:
                    db.execute(insert(idempotency_keys).values(
                        workspace_id="ws-alpha", actor_id="user-reviewer",
                        operation="decide_plan", client_key=key,
                        request_hash=_request_hash(original), target_plan_id=plan_id,
                        result_ref=None if field == "retired key" else plan_id,
                    ))
                headers = {"Idempotency-Key": key}
                absent = self._post(returning_reviewer, path, json=original, headers=headers)
                self.assertEqual(absent.status_code, 409, absent.text)

                recorded = self._post(client, path, json=replacement)
                self.assertEqual(recorded.status_code, 200, recorded.text)
                retry = self._post(returning_reviewer, path, json=original, headers=headers)
                self.assertEqual(retry.status_code, 409, retry.text)

    # ---------------------------------------------------------------- invite

    def test_invite_owner(self):
        response = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/invitations",
            json={"invited_email": "new@example.test", "role": "reviewer"},
        )
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["role"], "reviewer")
        self.assertEqual(body["invited_email"], "new@example.test")
        return body["invitation_id"]

    def test_invite_analyst_forbidden(self):
        analyst = self._as("user-analyst")
        response = self._post(
            analyst,
            "/api/v1/workspaces/ws-alpha/invitations",
            json={"invited_email": "new@example.test", "role": "reviewer"},
        )
        self.assertEqual(response.status_code, 403)

    # ---------------------------------------------------------------- accept invitation

    def test_accept_invitation_grants_membership(self):
        with self.Session() as db:
            token = "accept-me-token"
            db.execute(
                insert(workspace_invitations).values(
                    invitation_id="inv-accept",
                    workspace_id="ws-alpha",
                    invited_email="invitee@example.test",
                    role="reviewer",
                    token=token,
                    expires=int(time.time()) + 3600,
                    created_by="user-owner",
                )
            )
            db.commit()
        invitee = self._as("user-invitee")
        response = self._post(
            invitee,
            f"/api/v1/workspaces/ws-alpha/invitations/{token}/accept",
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["role"], "reviewer")
        self.assertEqual(body["status"], "active")

    def test_accept_wrong_email_forbidden(self):
        with self.Session() as db:
            token = "accept-wrong-token"
            db.execute(
                insert(workspace_invitations).values(
                    invitation_id="inv-accept-wrong",
                    workspace_id="ws-alpha",
                    invited_email="other@example.test",
                    role="reviewer",
                    token=token,
                    expires=int(time.time()) + 3600,
                    created_by="user-owner",
                )
            )
            db.commit()
        invitee = self._as("user-invitee")
        response = self._post(
            invitee,
            f"/api/v1/workspaces/ws-alpha/invitations/{token}/accept",
        )
        self.assertEqual(response.status_code, 403)

    def test_accept_unknown_token_404(self):
        invitee = self._as("user-invitee")
        response = self._post(
            invitee,
            "/api/v1/workspaces/ws-alpha/invitations/no-such-token/accept",
        )
        self.assertEqual(response.status_code, 404)

    # ---------------------------------------------------------------- evidence

    def test_create_evidence_analyst(self):
        client = self._as("user-analyst")
        response = self._post(
            client,
            "/api/v1/workspaces/ws-alpha/evidence",
            json={
                "source": "Market bar data",
                "observed_at": "2026-12-05T10:00:00Z",
                "measures": [["price", "2600.25"]],
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["workspace_id"], "ws-alpha")
        self.assertEqual(body["created_by"], "user-analyst")
        self.assertIsInstance(body["edition_id"], str)

    def test_create_evidence_viewer_forbidden(self):
        client = self._as("user-viewer")
        response = self._post(
            client,
            "/api/v1/workspaces/ws-alpha/evidence",
            json={"source": "x", "observed_at": "2026-12-05T10:00:00Z"},
        )
        self.assertEqual(response.status_code, 403)

    def test_evidence_normalizes_offset_and_is_readable_by_reviewer(self):
        analyst = self._as("user-analyst")
        created = self._post(
            analyst,
            "/api/v1/workspaces/ws-alpha/evidence",
            json={
                "source": "Market bar data",
                "observed_at": "2026-12-04T12:00:00+08:00",
                "measures": [["price", "2600.25"]],
                "href": "https://example.test/bar",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        edition = created.json()
        # +08:00 normalizes to 04:00 UTC and is returned as an explicit UTC instant.
        self.assertTrue(edition["observed_at"].startswith("2026-12-04T04:00:00"), edition)
        self.assertEqual(edition["source"], "Market bar data")
        self.assertEqual(edition["measures"], [["price", "2600.25"]])
        self.assertEqual(edition["href"], "https://example.test/bar")

        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": [edition["edition_id"]]},
        ).json()["plan_id"]

        reviewer = self._as("user-reviewer")
        detail = reviewer.get(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}",
            headers={"Origin": ORIGIN},
        )
        self.assertEqual(detail.status_code, 200, detail.text)
        stored = detail.json()["evidence_editions"]
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["edition_id"], edition["edition_id"])
        self.assertEqual(stored[0]["source"], "Market bar data")
        self.assertTrue(stored[0]["observed_at"].startswith("2026-12-04T04:00:00"), stored[0])
        self.assertEqual(stored[0]["measures"], [["price", "2600.25"]])
        self.assertEqual(stored[0]["href"], "https://example.test/bar")

    def test_detail_reports_unknown_observation_time_as_null(self):
        with self.Session() as db:
            db.execute(
                insert(evidence_editions).values(
                    edition_id="ed-legacy",
                    workspace_id="ws-alpha",
                    created_by="user-owner",
                    source="Cited observation unavailable (legacy record)",
                    observed_at=None,
                    measures="[]",
                    href=None,
                )
            )
            db.commit()
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Legacy plan", "evidence_edition_ids": ["ed-legacy"]},
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        detail = reviewer.get(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}",
            headers={"Origin": ORIGIN},
        ).json()
        self.assertEqual(detail["evidence_editions"][0]["edition_id"], "ed-legacy")
        self.assertIsNone(detail["evidence_editions"][0]["observed_at"])

    # ---------------------------------------------------------------- foreign keys

    def test_foreign_keys_reject_bad_plan_evidence(self):
        """plan_evidence FKs must enforce workspace-scoped relationships."""
        # foreign_keys=ON is per-connection, so enable it on the session's own
        # connection before testing that an invalid row is rejected.
        with self.Session() as db:
            db.execute(text("PRAGMA foreign_keys=ON"))
            try:
                db.execute(
                    insert(plan_evidence).values(
                        workspace_id="ws-alpha",
                        plan_id="plan-nope",
                        edition_id="ed-nope",
                    )
                )
                db.commit()
            except IntegrityError:
                db.rollback()
                return  # expected: FK enforced
        self.fail("Expected IntegrityError for invalid plan_evidence FK")

    # ---------------------------------------------------------------- status consistency

    def test_queue_and_detail_agree_after_decision(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Buy XAU", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        self._post(
            reviewer,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "Looks sound"},
        )
        # Detail reports decided.
        detail = self.client.get(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}",
            headers={"Origin": ORIGIN},
        ).json()
        self.assertEqual(detail["status"], "decided")
        # Pending queue excludes it; decided queue includes it.
        pending = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans?status=pending",
            headers={"Origin": ORIGIN},
        ).json()
        decided = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans?status=decided",
            headers={"Origin": ORIGIN},
        ).json()
        self.assertFalse(any(p["plan_id"] == plan_id for p in pending["plans"]))
        self.assertTrue(any(p["plan_id"] == plan_id for p in decided["plans"]))
        recorded = next(p for p in decided["plans"] if p["plan_id"] == plan_id)
        self.assertEqual(recorded["decision"]["reason"], "Looks sound")
        # The decided view can still show the cited observation.
        self.assertEqual(len(recorded["evidence_editions"]), 1)
        self.assertEqual(recorded["evidence_editions"][0]["edition_id"], "ed-1")
        self.assertEqual(recorded["evidence_editions"][0]["source"], "Market bar data")

        # A stale status column must not relabel a decided plan as submitted.
        with self.Session() as db:
            db.execute(
                update(transaction_plans)
                .where(transaction_plans.c.plan_id == plan_id)
                .values(status="submitted")
            )
            db.commit()
        decided = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans?status=decided",
            headers={"Origin": ORIGIN},
        ).json()
        recorded = next(p for p in decided["plans"] if p["plan_id"] == plan_id)
        self.assertEqual(recorded["status"], "decided")

    def test_stored_decided_status_without_decision_reads_submitted(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "No decision yet", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        with self.Session() as db:
            db.execute(
                update(transaction_plans)
                .where(transaction_plans.c.plan_id == plan_id)
                .values(status="decided")
            )
            db.commit()
        pending = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans?status=pending",
            headers={"Origin": ORIGIN},
        ).json()
        row = next(p for p in pending["plans"] if p["plan_id"] == plan_id)
        self.assertEqual(row["status"], "submitted")
        detail = self.client.get(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}",
            headers={"Origin": ORIGIN},
        ).json()
        self.assertEqual(detail["status"], "submitted")

    # ---------------------------------------------------------------- cursor stability

    def test_cursor_total_stable_across_pages(self):
        p1 = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Plan one", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        time.sleep(0.01)
        p2 = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Plan two", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        page1 = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans?status=pending&limit=1",
            headers={"Origin": ORIGIN},
        ).json()
        page2 = self.client.get(
            f"/api/v1/workspaces/ws-alpha/plans?status=pending&limit=1&cursor={page1['next_cursor']}",
            headers={"Origin": ORIGIN},
        ).json()
        self.assertEqual(page1["total"], page2["total"])
        self.assertEqual(page1["total"], 2)
        self.assertEqual(page2["plans"][0]["plan_id"], p1)
