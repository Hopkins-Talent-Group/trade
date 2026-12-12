"""Loopback-only development API and poller with an isolated synthetic workspace."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

import uvicorn


def main():
    with TemporaryDirectory() as directory:
        os.environ.update(
            DATABASE_URL=f"sqlite:///{Path(directory) / 'desk.sqlite'}",
            AUTH_FRONTEND_ORIGIN="http://127.0.0.1:13051",
            ENVIRONMENT="development",
            ALLOWED_HOSTS='["127.0.0.1"]',
            GOOGLE_CLIENT_ID="",
        )
        if not os.environ.get("LOCAL_TEST_ADMIN_PASSWORD"):
            raise RuntimeError("Set a temporary LOCAL_TEST_ADMIN_PASSWORD for the desk demo.")

        from sqlalchemy import insert, select
        from app.api.v1.endpoints.account import TEST_ADMIN_SUBJECT, first_workspace, resolve_identity
        from app.db.accounts import members, metadata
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

        stop = Event()

        def poll():
            while not stop.wait(0.5):
                process_one()

        worker = Thread(target=poll, daemon=True)
        worker.start()
        try:
            uvicorn.run(app, host="127.0.0.1", port=18051)
        finally:
            stop.set()
            worker.join()
            engine.dispose()


if __name__ == "__main__":
    main()
