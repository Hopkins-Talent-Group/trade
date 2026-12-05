"""Workspace-scoped plan, decision, invitation and idempotency tables.

Every private business row carries a required ``workspace_id`` so membership,
evidence and decisions are enforceable with database constraints. This module
is additive: the legacy bearer-based research records and transaction plans are
left intact for existing clients.
"""

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    insert,
)
from sqlalchemy.sql import func

from app.db.accounts import metadata
from app.db.session import engine

workspace_invitations = Table(
    "workspace_invitations",
    metadata,
    Column("invitation_id", String(36), primary_key=True),
    Column("workspace_id", String(36), nullable=False, index=True),
    Column("invited_email", String(320), nullable=False),
    Column("role", String(20), nullable=False),
    Column("token", String(64), unique=True, nullable=False, index=True),
    Column("expires", Integer, nullable=False, index=True),
    Column("created_by", String(36), nullable=False),
    Column("consumed_at", DateTime(timezone=True)),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
)

transaction_plans = Table(
    "transaction_plans",
    metadata,
    Column("workspace_id", String(36), nullable=False, index=True),
    Column("plan_id", String(36), primary_key=True),
    Column("submitted_by", String(36), nullable=False),
    Column("submitted_at", DateTime(timezone=True), nullable=False, index=True),
    Column("status", String(20), nullable=False),
    Column("evidence_edition_ids", Text),
    Column("payload", Text, nullable=False),
)

plan_decisions = Table(
    "plan_decisions",
    metadata,
    Column("workspace_id", String(36), nullable=False, index=True),
    Column("plan_id", String(36), primary_key=True),
    Column("submitted_by", String(36), nullable=False),
    Column("reviewer_id", String(36), nullable=False),
    Column("outcome", String(20), nullable=False),
    Column("reason", Text, nullable=False),
    Column("decided_at", DateTime(timezone=True), nullable=False),
)

idempotency_keys = Table(
    "idempotency_keys",
    metadata,
    Column("workspace_id", String(36), nullable=False, index=True),
    Column("actor_id", String(36), nullable=False),
    Column("operation", String(40), nullable=False),
    Column("client_key", String(128), nullable=False, index=True),
    Column("request_hash", String(64), nullable=False),
    Column("result_ref", Text),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
)

audit_events = Table(
    "audit_events",
    metadata,
    Column("event_id", String(36), primary_key=True),
    Column("workspace_id", String(36), nullable=False, index=True),
    Column("actor_id", String(36), nullable=False),
    Column("action", String(40), nullable=False),
    Column("target", String(128)),
    Column("request_id", String(64), index=True),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
)

if __name__ == "__main__":
    metadata.create_all(engine, checkfirst=True)
