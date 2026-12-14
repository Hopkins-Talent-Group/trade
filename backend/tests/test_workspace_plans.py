"""Tests for the workspace-scoped plan workflow (docs/saas/plan.md)."""

import os
from unittest.mock import patch
import time
import json
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from threading import Barrier
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, insert, select, text, update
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
from app.private_runs import MAX_PENDING, _renew, grants, jobs, process_one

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

    def test_review_eligibility_requires_reviewer_role(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Role eligibility", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        owner_view = self.client.get(
            "/api/v1/workspaces/ws-alpha/plans?status=pending",
            headers={"Origin": ORIGIN},
        ).json()["plans"][0]
        self.assertEqual(owner_view["plan_id"], plan_id)
        self.assertEqual(
            owner_view["review_eligibility"], {"eligible": False, "reason": "role"}
        )
        reviewer_view = self._as("user-reviewer").get(
            "/api/v1/workspaces/ws-alpha/plans?status=pending",
            headers={"Origin": ORIGIN},
        ).json()["plans"][0]
        self.assertEqual(
            reviewer_view["review_eligibility"], {"eligible": True, "reason": "eligible"}
        )

    def test_review_eligibility_rejects_self_review(self):
        with self.Session() as db:
            db.execute(
                insert(transaction_plans).values(
                    workspace_id="ws-alpha",
                    plan_id="plan-reviewer-own",
                    submitted_by="user-reviewer",
                    submitted_at=datetime.now(timezone.utc),
                    status="submitted",
                    summary="Reviewer's own plan",
                    payload="{}",
                )
            )
            db.commit()
        reviewer = self._as("user-reviewer")
        queue = reviewer.get(
            "/api/v1/workspaces/ws-alpha/plans?status=pending",
            headers={"Origin": ORIGIN},
        ).json()
        row = next(p for p in queue["plans"] if p["plan_id"] == "plan-reviewer-own")
        self.assertEqual(
            row["review_eligibility"], {"eligible": False, "reason": "self_review"}
        )
        detail = reviewer.get(
            "/api/v1/workspaces/ws-alpha/plans/plan-reviewer-own",
            headers={"Origin": ORIGIN},
        ).json()
        self.assertEqual(
            detail["review_eligibility"], {"eligible": False, "reason": "self_review"}
        )

    def test_review_eligibility_closes_after_decision(self):
        plan_id = self._post(
            self.client,
            "/api/v1/workspaces/ws-alpha/plans",
            json={"summary": "Decided eligibility", "evidence_edition_ids": ["ed-1"]},
        ).json()["plan_id"]
        reviewer = self._as("user-reviewer")
        self._post(
            reviewer,
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}/decisions",
            json={"outcome": "approved", "reason": "Reviewed"},
        )
        detail = reviewer.get(
            f"/api/v1/workspaces/ws-alpha/plans/{plan_id}",
            headers={"Origin": ORIGIN},
        ).json()
        self.assertEqual(
            detail["review_eligibility"],
            {"eligible": False, "reason": "already_decided"},
        )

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
        self.assertEqual(self._utc_instant(r2.json()["submitted_at"]),
                         self._utc_instant(r1.json()["submitted_at"]))

    def _utc_instant(self, value):
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
        self.assertEqual(instant.tzinfo, timezone.utc)
        return instant

    def _dated_review(self):
        plans = "/api/v1/workspaces/ws-alpha/plans"
        evidence = self._post(self.client, "/api/v1/workspaces/ws-alpha/evidence", json={
            "source": "Synthetic ledger",
            "observed_at": "2026-12-12T08:00:00+08:00",
        }).json()
        submit = self._post(self.client, plans, json={
            "summary": "Synthetic review", "evidence_edition_ids": [evidence["edition_id"]],
        }).json()
        return plans, evidence, submit

    def _decide_dated_review(self):
        plans, evidence, submit = self._dated_review()
        reviewer = self._as("user-reviewer")
        url = f"{plans}/{submit['plan_id']}"
        body = {"outcome": "rejected", "reason": "Synthetic inputs"}
        headers = {"Idempotency-Key": "retry-time"}
        first = self._post(reviewer, url + "/decisions", json=body, headers=headers)
        self.assertEqual(first.status_code, 200, first.text)
        return reviewer, url, body, headers, first.json(), evidence

    def test_decision_retry_preserves_utc_instant(self):
        reviewer, url, body, headers, first, _ = self._decide_dated_review()
        retry = self._post(reviewer, url + "/decisions", json=body, headers=headers)
        self.assertEqual(retry.status_code, 200, retry.text)
        replay = retry.json()
        self.assertEqual(self._utc_instant(first.pop("decided_at")),
                         self._utc_instant(replay.pop("decided_at")))
        self.assertEqual(first, replay)

    def test_detail_and_queue_preserve_submission_and_creation_utc(self):
        plans, evidence, submit = self._dated_review()
        reviewer = self._as("user-reviewer")
        url = f"{plans}/{submit['plan_id']}"
        for status in ("pending", "decided"):
            if status == "decided":
                response = self._post(reviewer, url + "/decisions", json={
                    "outcome": "approved", "reason": "Evidence checked",
                })
                self.assertEqual(response.status_code, 200, response.text)
            detail = reviewer.get(url).json()
            queue = reviewer.get(plans, params={"status": status}).json()["plans"]
            for source, record in (("detail", detail), ("queue", queue[0])):
                self.assertEqual(record["plan_id"], submit["plan_id"])
                for field, actual, expected in (
                    ("submitted_at", record, submit),
                    ("created_at", record["evidence_editions"][0], evidence),
                ):
                    with self.subTest(status=status, source=source, field=field):
                        self.assertEqual(self._utc_instant(actual[field]),
                                         self._utc_instant(expected[field]))

    def test_reopened_evidence_and_decision_retain_utc(self):
        reviewer, url, _, _, first, evidence = self._decide_dated_review()
        detail = reviewer.get(url).json()
        plans = url.rsplit("/", 1)[0]
        queue = reviewer.get(plans, params={"status": "decided"}).json()["plans"]
        for source, record in (("detail", detail), ("queue", queue[0])):
            with self.subTest(source=source):
                observed = record["evidence_editions"][0]["observed_at"]
                self.assertEqual(self._utc_instant(observed), self._utc_instant(evidence["observed_at"]))
                self.assertEqual(self._utc_instant(observed), datetime(2026, 12, 12, tzinfo=timezone.utc))
                decision = self._utc_instant(record["decision"]["decided_at"])
                self.assertEqual(decision, self._utc_instant(first["decided_at"]))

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

    def test_accept_wrong_email_is_indistinguishable_from_unknown(self):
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
        missing = self._post(invitee, "/api/v1/workspaces/ws-alpha/invitations/unknown/accept")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), missing.json())
        with self.Session() as db:
            self.assertIsNone(db.scalar(select(workspace_invitations.c.consumed_at)))

    def test_invite_single_use_when_both_requests_read_before_claim(self):
        base = "/api/v1/workspaces/ws-alpha/invitations"
        token = self._post(self.client, base, json={"invited_email": "invitee@example.test"}).json()["token"]
        clients = [self._as("user-invitee") for _ in range(2)]
        readers = Barrier(2, timeout=10)

        def pause_after_read(conn, cursor, statement, parameters, context, many):
            if statement.lstrip().upper().startswith("SELECT") and "FROM workspace_invitations" in statement:
                readers.wait()

        event.listen(self.engine, "after_cursor_execute", pause_after_read)
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(
                    lambda client: self._post(client, f"{base}/{token}/accept").status_code,
                    clients,
                ))
        finally:
            event.remove(self.engine, "after_cursor_execute", pause_after_read)
        self.assertEqual(sorted(results), [200, 404])
        with self.Session() as db:
            self.assertIsNotNone(db.scalar(select(workspace_invitations.c.consumed_at)))
            self.assertEqual(db.scalars(select(members.c.role).where(
                members.c.user_id == "user-invitee"
            )).all(), ["reviewer"])

    def test_existing_membership_retains_actual_role(self):
        base = "/api/v1/workspaces/ws-alpha/invitations"
        token = self._post(self.client, base, json={
            "invited_email": "invitee@example.test", "role": "owner"
        }).json()["token"]
        with self.Session.begin() as db:
            db.execute(insert(members).values(
                workspace_id="ws-alpha", user_id="user-invitee", role="viewer", status="active"
            ))
        result = self._post(self._as("user-invitee"), f"{base}/{token}/accept")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["role"], "viewer")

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

    runs = "/api/v1/workspaces/ws-alpha/pair-runs"

    def grant(self, user="user-owner", workspace="ws-alpha"):
        with self.Session.begin() as db:
            db.execute(insert(grants).values(workspace_id=workspace, user_id=user,
                                             enabled=True, can_export=True))

    def submit_pair(self, key="one", fixture="synthetic-pair-success"):
        return self._post(self.client, self.runs, {"request_key": key, "fixture": fixture})

    def test_pair_job_isolation_and_downgrade(self):
        self.assertEqual(self.submit_pair().status_code, 403)
        self.grant()
        self.grant("user-analyst")
        analyst = self._as("user-analyst")
        with self.Session.begin() as db:
            db.execute(insert(workspaces).values(workspace_id="ws-beta", name="Beta"))
            db.execute(insert(members).values(workspace_id="ws-beta", user_id="user-owner",
                                              role="owner", status="active"))
        self.grant(workspace="ws-beta")
        job = self.submit_pair().json()
        self.assertEqual(job, self.submit_pair().json())
        self.assertEqual(self.submit_pair(fixture="synthetic-replay-failure").status_code, 409)
        url = self.runs + "/" + job["job_id"]
        self.engine.dispose()
        with patch("app.private_runs.run_pair", return_value=({"slope": 2}, {"input": 1})):
            self.assertTrue(process_one(self.Session))
            self.assertFalse(process_one(self.Session))
        self.assertEqual(self.client.get(url).json()["result"], {"slope": 2})
        self.assertEqual(self.client.get(url + "/evidence").json(), {"input": 1})
        for suffix in ("", "/evidence"):
            self.assertEqual(analyst.get(url + suffix).status_code, 404)
            self.assertEqual(self.client.get(url.replace("alpha", "beta") + suffix).status_code, 404)
        with self.Session.begin() as db:
            db.execute(update(grants).values(can_export=False))
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(url + "/evidence").status_code, 403)
        with self.Session.begin() as db:
            db.execute(update(grants).values(enabled=False))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.submit_pair().status_code, 403)

    def test_pair_job_revoked_before_execution(self):
        self.grant()
        url = self.runs + "/" + self.submit_pair().json()["job_id"]
        with self.Session.begin() as db:
            db.execute(update(members).where(members.c.user_id == "user-owner").values(status="revoked"))
        with patch("app.private_runs.run_pair") as run:
            process_one(self.Session)
            run.assert_not_called()
        for suffix in ("", "/evidence"):
            self.assertEqual(self.client.get(url + suffix).status_code, 404)
        with self.Session() as db:
            self.assertEqual(db.scalar(select(jobs.c.error)), "ACCESS_REVOKED")

    def test_pair_job_quota_preserves_idempotency(self):
        self.grant()
        first = self.submit_pair("0").json()
        for i in range(1, MAX_PENDING):
            self.assertEqual(self.submit_pair(str(i)).status_code, 202)
        self.assertEqual(self.submit_pair("overflow").status_code, 429)
        self.assertEqual(self.submit_pair("0").json(), first)
        self.assertEqual(self.submit_pair("0", "synthetic-replay-failure").status_code, 409)
        with patch("app.private_runs.run_pair", side_effect=RuntimeError("private detail")):
            with self.assertLogs("app.private_runs", level="ERROR"):
                self.assertTrue(process_one(self.Session))
        with self.Session() as db:
            failed = db.execute(select(jobs).where(jobs.c.state == "failed")).one()
            self.assertEqual(failed.error, "WORKER_ERROR")
        self.assertEqual(self.submit_pair("overflow").status_code, 202)

    def test_pair_job_renewal_only_extends_live_attempt(self):
        self.grant()
        job_id = self.submit_pair().json()["job_id"]
        with self.Session.begin() as db:
            db.execute(update(jobs).values(state="running", attempt=2, lease_until=110))
        for attempt, now, expected in ((1, 100, 110), (2, 100, 190), (2, 190, 190)):
            with patch("app.private_runs.time") as clock, patch("app.private_runs.Event") as event:
                clock.time.return_value = now
                event.return_value.wait.side_effect = [False, True]
                _renew(self.Session, job_id, attempt, event.return_value)
            with self.Session() as db:
                self.assertEqual(db.scalar(select(jobs.c.lease_until)), expected)

    def test_lease_expires_while_waiting_for_sqlite_writer(self):
        self.grant()
        self.submit_pair()
        with patch("app.private_runs.time") as clock:
            clock.time.return_value = 100

            def before_write(conn, cursor, statement, params, context, many):
                # Simulate a lock wait at the first write after replay.
                if statement.startswith(("BEGIN IMMEDIATE", "UPDATE pair_worker_jobs")):
                    clock.time.return_value = 190

            def replay(fixture):
                event.listen(self.engine, "before_cursor_execute", before_write)
                return {"stale": True}, {"stale": True}

            with patch("app.private_runs.run_pair", side_effect=replay):
                self.assertTrue(process_one(self.Session))
            event.remove(self.engine, "before_cursor_execute", before_write)
            self.assertEqual(clock.time.return_value, 190)
        with self.Session() as db:
            job = db.execute(select(jobs)).one()
            self.assertEqual((job.state, job.result, job.evidence), ("running", None, None))

    def test_reclaimed_attempt_fences_late_completion(self):
        self.grant()
        self.submit_pair()

        def race(fixture):
            with self.Session.begin() as db:
                db.execute(update(jobs).values(lease_until=0))
            with patch("app.private_runs.run_pair", return_value=({"fresh": True}, {"attempt": 2})):
                self.assertTrue(process_one(self.Session))
            return {"stale": True}, {"attempt": 1}

        with patch("app.private_runs.run_pair", side_effect=race):
            self.assertTrue(process_one(self.Session))
        with self.Session() as db:
            job = db.execute(select(jobs)).one()
            self.assertEqual((job.attempt, job.result, job.evidence), (2, {"fresh": True}, {"attempt": 2}))

    def test_expired_attempt_cannot_publish_before_reclaim(self):
        self.grant()
        self.submit_pair()

        def expire(fixture):
            with self.Session.begin() as db:
                db.execute(update(jobs).values(lease_until=0))
            return {"stale": True}, {"stale": True}

        with patch("app.private_runs.run_pair", side_effect=expire):
            self.assertTrue(process_one(self.Session))
        with self.Session() as db:
            job = db.execute(select(jobs)).one()
            self.assertEqual((job.state, job.result, job.evidence), ("running", None, None))
        with patch("app.private_runs.run_pair", return_value=({"fresh": True}, {})):
            self.assertTrue(process_one(self.Session))
        with self.Session() as db:
            self.assertEqual(db.scalar(select(jobs.c.result)), {"fresh": True})

    def test_pair_job_bounded_retries_and_crash_recovery(self):
        self.grant()
        url = self.runs + "/" + self.submit_pair().json()["job_id"]
        with self.Session.begin() as db:
            db.execute(update(jobs).values(state="running", attempt=1, lease_until=0))
        with patch("app.private_runs.run_pair", side_effect=OSError("private path")):
            self.assertTrue(process_one(self.Session))
            self.assertEqual(self.client.get(url).json()["state"], "queued")
            self.assertTrue(process_one(self.Session))
            self.assertFalse(process_one(self.Session))
        row = self.client.get(url).json()
        self.assertEqual((row["state"], row["attempt"], row["error"], row["result"]),
                         ("failed", 3, "WORKER_UNAVAILABLE", None))
        self.assertEqual(self.client.get(url + "/evidence").status_code, 409)

    @unittest.skipUnless(os.getenv("TRADE_WORKER_FIXTURE_DIR") and os.getenv("TRADE_WORKER_REPLAY_ROOT"),
                         "requires pinned #50 replay inputs")
    def test_pair_job_pinned_replay(self):
        self.grant()
        for fixture, expected in [("synthetic-pair-success", "completed"),
                                  ("synthetic-replay-failure", "failed")]:
            url = self.runs + "/" + self.submit_pair(fixture, fixture).json()["job_id"]
            process_one(self.Session)
            row = self.client.get(url).json()
            self.assertEqual(row["state"], expected, row)
            if expected == "completed":
                self.assertEqual(row["result"]["model"], "synthetic-btc-on-eth-ols-v1")
                self.assertAlmostEqual(row["result"]["slope"], 250 / 7)
                self.assertAlmostEqual(row["result"]["intercept"], -220250 / 7)
                self.assertEqual(len(self.client.get(url + "/evidence").json()["BTCUSD"]), 3)
            else:
                self.assertIsNone(row["result"])
                self.assertEqual(row["error"], "REPLAY_VERIFICATION_FAILED")
