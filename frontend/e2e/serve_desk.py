"""Loopback-only development API and poller with an isolated synthetic workspace."""

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from uuid import uuid4

import uvicorn

REVIEWER_SESSION = "reviewer-preview-session-000000000000000000"


def main():
    # The isolated Playwright process can change fixture membership directly.
    with TemporaryDirectory() as temp:
        directory = Path(os.environ.get("DESK_TEST_DIR", temp))
        if directory != Path(temp):
            directory.mkdir(mode=0o700)
        os.environ.update(
            DATABASE_URL=f"sqlite:///{Path(directory) / 'desk.sqlite'}",
            AUTH_FRONTEND_ORIGIN=f"http://127.0.0.1:{int(os.getenv('DESK_FRONTEND_PORT', '13051'))}",
            ENVIRONMENT="development",
            ALLOWED_HOSTS='["127.0.0.1"]',
            GOOGLE_CLIENT_ID="",
        )
        if not os.environ.get("LOCAL_TEST_ADMIN_PASSWORD"):
            raise RuntimeError("Set a temporary LOCAL_TEST_ADMIN_PASSWORD for the desk demo.")

        from sqlalchemy import insert, select
        from app.api.v1.endpoints.account import TEST_ADMIN_SUBJECT, digest, first_workspace, resolve_identity
        from app.db.accounts import members, metadata, sessions, users
        from app.db.plans import (
            evidence_editions,
            plan_decisions,
            plan_evidence,
            transaction_plans,
        )
        from app.db.session import SessionLocal, engine
        from app.main import app
        from app.private_runs import grants, process_one

        metadata.create_all(engine)
        with SessionLocal.begin() as db:
            user = resolve_identity(db, TEST_ADMIN_SUBJECT, "admin@example.test")
            first_workspace(db, user, "Test Admin", "Research sandbox")
            workspace = db.scalar(select(members.c.workspace_id).where(members.c.user_id == user))
            db.execute(insert(grants).values(workspace_id=workspace, user_id=user,
                                             enabled=True, can_export=True))
            reviewer = str(uuid4())
            db.execute(insert(users).values(user_id=reviewer, google_subject="reviewer-preview",
                                            email="reviewer@example.test", display_name="Review Reviewer"))
            db.execute(insert(members).values(workspace_id=workspace, user_id=reviewer,
                                              role="reviewer", status="active"))
            db.execute(insert(sessions).values(digest=digest(REVIEWER_SESSION), user_id=reviewer,
                                               expires=int(time.time()) + 3600))
            for name in ("second", "revocable", "setup", "invited", "expired"):
                account = str(uuid4())
                db.execute(insert(users).values(user_id=account, google_subject=name,
                           email=f"{name}@example.test", display_name=None if name == "setup" else name.title()))
                if name not in ("invited", "expired"):
                    db.execute(insert(members).values(workspace_id=workspace, user_id=account,
                               role="reviewer", status="active"))
                db.execute(insert(sessions).values(digest=digest((f"{name}-" + REVIEWER_SESSION)[:43]),
                           user_id=account, expires=int(time.time()) + 3600))
            now = datetime.now(timezone.utc)
            measures = json.dumps([["close", "2650.00"], ["source", "synthetic"]])
            for edition_id in ("desk-evidence", "desk-decided-evidence"):
                db.execute(insert(evidence_editions).values(
                    edition_id=edition_id, workspace_id=workspace, created_by=user,
                    source="Synthetic gold bar", observed_at=now, measures=measures, href=None,
                ))
            plans = (
                ("desk-plan", "Synthetic gold quote review", "submitted", "desk-evidence"),
                ("desk-reviewer-plan", "Synthetic copper quote review", "submitted", "desk-evidence"),
                ("desk-decided", "Synthetic silver quote review", "decided", "desk-decided-evidence"),
            )
            for plan_id, summary, status, edition_id in plans:
                db.execute(insert(transaction_plans).values(
                    workspace_id=workspace, plan_id=plan_id, submitted_by=user,
                    submitted_at=now, status=status, summary=summary,
                    payload=json.dumps({"fixture": "synthetic"}),
                ))
                db.execute(insert(plan_evidence).values(
                    workspace_id=workspace, plan_id=plan_id, edition_id=edition_id,
                ))
            db.execute(insert(plan_decisions).values(
                workspace_id=workspace, plan_id="desk-decided", submitted_by=user,
                reviewer_id=reviewer, outcome="approved",
                reason="Synthetic evidence is consistent.", decided_at=now,
            ))

        stop = Event()

        def poll():
            while not stop.wait(0.5):
                process_one()

        worker = Thread(target=poll, daemon=True)
        worker.start()
        try:
            uvicorn.run(app, access_log=False, host="127.0.0.1", port=int(os.getenv("DESK_API_PORT", "18051")))
        finally:
            stop.set()
            worker.join()
            engine.dispose()


if __name__ == "__main__":
    main()
