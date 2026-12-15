"""Durable research records shared by the API workers."""

from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, String, Table, insert
from sqlalchemy.orm import Session

from app.db.session import Base, engine

research_records = Table(
    "research_records",
    Base.metadata,
    Column("record_id", String, primary_key=True),
    Column("kind", String, nullable=False),
    Column("submitted_by", String, nullable=False),
    Column("conversation_id", String, index=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("payload", JSON, nullable=False),
)


def save_record(
    db: Session,
    record_id: str,
    kind: str,
    user: dict,
    payload: dict,
    conversation_id: str | None = None,
) -> None:
    # Each chat turn is a separate insert so simultaneous replies cannot overwrite history.
    with db.begin():
        db.execute(
            insert(research_records).values(
                record_id=record_id,
                kind=kind,
                submitted_by=user.get("sub", "unknown"),
                conversation_id=conversation_id,
                created_at=datetime.now(timezone.utc),
                payload=payload,
            )
        )


if __name__ == "__main__":
    research_records.create(engine, checkfirst=True)
