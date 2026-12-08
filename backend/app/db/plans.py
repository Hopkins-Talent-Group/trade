"""Workspace-scoped plan, decision, invitation and idempotency tables.

Every private business row carries a required ``workspace_id`` so membership,
evidence and decisions are enforceable with database constraints. The schema
mirrors docs/saas/multi-tenant-database.md. This module is additive: the
legacy bearer-based research records and transaction plans are left intact
for existing clients.

The tables share the accounts ``metadata`` object so the existing deployment
initializer (``account_metadata.create_all``) creates them automatically once
this module is imported.
"""

import json

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)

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

evidence_editions = Table(
    "evidence_editions",
    metadata,
    Column("edition_id", String(36), primary_key=True),
    Column("workspace_id", String(36), nullable=False, index=True),
    Column("created_by", String(36), nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
    Column("source", Text, nullable=False),
    # Nullable for records migrated from schemas that never stored the time.
    Column("observed_at", DateTime(timezone=True)),
    Column("measures", Text, nullable=False),  # JSON-serialized list of [name, value] pairs
    Column("href", Text),
    # Original citation ID when this row is a placeholder for an unresolved
    # legacy citation (edition_id is a global key, citations are per workspace).
    Column("legacy_edition_id", String(36)),
    UniqueConstraint(
        "workspace_id", "edition_id",
        name="uq_evidence_edition_workspace_edition",
    ),
)

transaction_plans = Table(
    "transaction_plans",
    metadata,
    Column("workspace_id", String(36), nullable=False, index=True),
    Column("plan_id", String(36), primary_key=True),
    Column("submitted_by", String(36), nullable=False),
    Column("submitted_at", DateTime(timezone=True), nullable=False, index=True),
    Column("status", String(20), nullable=False),
    Column("summary", Text, nullable=False),
    Column("payload", Text, nullable=False),
    UniqueConstraint(
        "workspace_id", "plan_id",
        name="uq_transaction_plan_workspace_plan",
    ),
    UniqueConstraint(
        "workspace_id", "plan_id", "submitted_by",
        name="uq_transaction_plan_workspace_plan_submitter",
    ),
    ForeignKeyConstraint(
        ["workspace_id", "submitted_by"],
        ["workspace_members.workspace_id", "workspace_members.user_id"],
        name="fk_transaction_plan_member",
    ),
)

plan_evidence = Table(
    "plan_evidence",
    metadata,
    Column("workspace_id", String(36), nullable=False, index=True),
    Column("plan_id", String(36), nullable=False, index=True),
    Column("edition_id", String(36), nullable=False, index=True),
    ForeignKeyConstraint(
        ["workspace_id", "plan_id"],
        ["transaction_plans.workspace_id", "transaction_plans.plan_id"],
        name="fk_plan_evidence_plan",
    ),
    ForeignKeyConstraint(
        ["workspace_id", "edition_id"],
        ["evidence_editions.workspace_id", "evidence_editions.edition_id"],
        name="fk_plan_evidence_edition",
    ),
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
    ForeignKeyConstraint(
        ["workspace_id", "plan_id", "submitted_by"],
        ["transaction_plans.workspace_id", "transaction_plans.plan_id", "transaction_plans.submitted_by"],
        name="fk_plan_decision_plan",
    ),
    ForeignKeyConstraint(
        ["workspace_id", "reviewer_id"],
        ["workspace_members.workspace_id", "workspace_members.user_id"],
        name="fk_plan_decision_reviewer",
    ),
    CheckConstraint("reviewer_id <> submitted_by", name="ck_decision_reviewer_not_submitter"),
    CheckConstraint("outcome IN ('approved', 'rejected')", name="ck_decision_outcome"),
    CheckConstraint("length(trim(reason)) > 0", name="ck_decision_reason_nonempty"),
)

idempotency_keys = Table(
    "idempotency_keys",
    metadata,
    Column("workspace_id", String(36), nullable=False, index=True),
    Column("actor_id", String(36), nullable=False),
    Column("operation", String(40), nullable=False),
    Column("client_key", String(128), nullable=False, index=True),
    Column("request_hash", String(64), nullable=False),
    Column("target_plan_id", String(36), index=True),
    Column("result_ref", Text),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
    UniqueConstraint(
        "workspace_id", "actor_id", "operation", "client_key",
        name="uq_idempotency_workspace_actor_operation_key",
    ),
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
