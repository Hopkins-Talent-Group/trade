"""Workspace-scoped plan workflow endpoints.

Implements the private contracts from docs/saas/plan.md ("Backend for frontend
integration") and the schema from docs/saas/multi-tenant-database.md:

* ``POST /invitations``        owner invites a reviewer
* ``GET /plans``               bounded pending/decided queue with cursor
* ``POST /plans``              analyst submits dated evidence (idempotent)
* ``GET /plans/{plan_id}``     inspect plan and any decision
* ``POST /plans/{plan_id}/decisions``  reviewer decides (reviewer != submitter)

Every endpoint resolves an active workspace membership from the browser
session cookie before reading or writing private data. The legacy bearer-based
endpoints are untouched.
"""

import time
from datetime import datetime, timezone
from hashlib import sha256
from typing import Annotated, Any, List, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from app.db.accounts import members, sessions, users, workspaces
from app.db.plans import (
    audit_events,
    idempotency_keys,
    plan_decisions,
    transaction_plans,
    workspace_invitations,
)
from app.db.session import get_db
from app.api.v1.endpoints.account import SESSION, digest

router = APIRouter()


def get_workspace_member(
    workspace_id: str,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    """Resolve the signed-in caller and their active membership in a workspace.

    Returns the member dict or raises 401/403/404 per the plan contract.
    """
    key = request.cookies.get(SESSION)
    if not key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue.")
    row = db.execute(
        select(sessions.c.user_id, sessions.c.expires).where(
            sessions.c.digest == digest(key),
            sessions.c.expires > int(time.time()),
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue.")
    user_id = row.user_id

    membership = db.execute(
        select(members.c.role, members.c.status).where(
            members.c.workspace_id == workspace_id,
            members.c.user_id == user_id,
        )
    ).one_or_none()
    if membership is None or membership.status != "active":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found.")
    return {
        "user_id": user_id,
        "role": membership.role,
        "workspace_id": workspace_id,
    }


def require_roles(*allowed: str):
    def checker(member: dict) -> dict:
        if member["role"] not in allowed:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Your role cannot perform this action in this workspace.",
            )
        return member

    return checker


# ---------------------------------------------------------------- requests

class InvitationCreate(BaseModel):
    invited_email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    role: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(
        default="reviewer",
        pattern="^(owner|analyst|reviewer|viewer)$",
    )


class PlanCreate(BaseModel):
    evidence_edition_ids: List[str] = Field(default_factory=list)
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class DecisionCreate(BaseModel):
    outcome: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(
        pattern="^(approved|rejected)$"
    )
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


# ---------------------------------------------------------------- responses

class InvitationResponse(BaseModel):
    invitation_id: str
    workspace_id: str
    invited_email: str
    role: str


class PlanResponse(BaseModel):
    plan_id: str
    workspace_id: str
    status: str
    submitted_at: datetime


class PlanDetail(BaseModel):
    plan_id: str
    workspace_id: str
    submitted_by: str
    submitted_at: datetime
    status: str
    evidence_edition_ids: List[str]
    summary: str
    decision: Optional[dict] = None


class DecisionResponse(BaseModel):
    plan_id: str
    outcome: str
    reason: str
    decided_at: datetime
    reviewer_id: str


class QueuePage(BaseModel):
    plans: List[PlanResponse]
    total: int
    next_cursor: Optional[str] = None


# ---------------------------------------------------------------- helpers

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _request_hash(payload: Any) -> str:
    return sha256(repr(payload).encode()).hexdigest()


def _check_idempotency(
    db: Session,
    workspace_id: str,
    actor_id: str,
    operation: str,
    client_key: str,
    payload: Any,
) -> Optional[str]:
    """Return a cached result reference for an identical retry, else None.

    A reused key with different content raises 409.
    """
    row = db.execute(
        select(idempotency_keys).where(
            idempotency_keys.c.workspace_id == workspace_id,
            idempotency_keys.c.actor_id == actor_id,
            idempotency_keys.c.operation == operation,
            idempotency_keys.c.client_key == client_key,
        )
    ).one_or_none()
    if row is None:
        return None
    if row.request_hash != _request_hash(payload):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This idempotency key was used with different content.",
        )
    return row.result_ref


def _record_idempotency(
    db: Session,
    workspace_id: str,
    actor_id: str,
    operation: str,
    client_key: str,
    payload: Any,
    result_ref: str,
) -> None:
    db.execute(
        insert(idempotency_keys).values(
            workspace_id=workspace_id,
            actor_id=actor_id,
            operation=operation,
            client_key=client_key,
            request_hash=_request_hash(payload),
            result_ref=result_ref,
        )
    )


def _audit(
    db: Session,
    workspace_id: str,
    actor_id: str,
    action: str,
    target: Optional[str],
    request_id: Optional[str],
) -> None:
    db.execute(
        insert(audit_events).values(
            event_id=str(uuid4()),
            workspace_id=workspace_id,
            actor_id=actor_id,
            action=action,
            target=target,
            request_id=request_id,
        )
    )


# ---------------------------------------------------------------- endpoints

@router.post(
    "/workspaces/{workspace_id}/invitations",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Invite a reviewer (or member) to a workspace",
)
def invite_member(
    workspace_id: str,
    body: InvitationCreate,
    member: dict = Depends(get_workspace_member),
    db: Session = Depends(get_db),
):
    if member["role"] != "owner":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Only the workspace owner can invite members."
        )
    token = str(uuid4()).replace("-", "")
    now = int(time.time())
    invitation_id = str(uuid4())
    db.execute(
        insert(workspace_invitations).values(
            invitation_id=invitation_id,
            workspace_id=workspace_id,
            invited_email=body.invited_email,
            role=body.role,
            token=token,
            expires=now + 7 * 24 * 60 * 60,
            created_by=member["user_id"],
        )
    )
    db.commit()
    return InvitationResponse(
        invitation_id=invitation_id,
        workspace_id=workspace_id,
        invited_email=body.invited_email,
        role=body.role,
    )


@router.get(
    "/workspaces/{workspace_id}/plans",
    response_model=QueuePage,
    summary="List plans for a workspace, optionally filtered by status",
)
def list_plans(
    workspace_id: str,
    member: dict = Depends(get_workspace_member),
    status: Optional[str] = None,
    cursor: Optional[str] = None,
    limit: int = 20,
    db: Session = Depends(get_db),
):
    limit = max(1, min(limit, 100))
    base = select(transaction_plans).where(
        transaction_plans.c.workspace_id == workspace_id
    )
    if status == "pending":
        base = base.where(
            ~transaction_plans.c.plan_id.in_(select(plan_decisions.c.plan_id))
        )
    elif status == "decided":
        base = base.where(
            transaction_plans.c.plan_id.in_(select(plan_decisions.c.plan_id))
        )

    total = db.execute(
        select(func.count()).select_from(base.subquery())
    ).scalar() or 0

    page = db.execute(
        base.order_by(transaction_plans.c.submitted_at.desc()).limit(limit)
    ).all()
    plans = [
        PlanResponse(
            plan_id=r.plan_id,
            workspace_id=r.workspace_id,
            status=r.status,
            submitted_at=r.submitted_at,
        )
        for r in page
    ]
    next_cursor = plans[-1].plan_id if len(plans) == limit else None
    return QueuePage(plans=plans, total=total, next_cursor=next_cursor)


@router.post(
    "/workspaces/{workspace_id}/plans",
    response_model=PlanResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a plan with dated evidence (idempotent)",
)
def submit_plan(
    workspace_id: str,
    body: PlanCreate,
    request: Request,
    response: Response,
    member: dict = Depends(get_workspace_member),
    db: Session = Depends(get_db),
):
    if member["role"] not in ("owner", "analyst"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only an owner or analyst can submit a plan.",
        )

    idempotency_key = request.headers.get("Idempotency-Key")
    if idempotency_key:
        cached = _check_idempotency(
            db, workspace_id, member["user_id"], "submit_plan",
            idempotency_key, body.model_dump(),
        )
        if cached is not None:
            existing = db.execute(
                select(transaction_plans).where(
                    transaction_plans.c.plan_id == cached,
                    transaction_plans.c.workspace_id == workspace_id,
                )
            ).one_or_none()
            if existing:
                response.status_code = status.HTTP_200_OK
                return PlanResponse(
                    plan_id=existing.plan_id,
                    workspace_id=existing.workspace_id,
                    status=existing.status,
                    submitted_at=existing.submitted_at,
                )

    plan_id = str(uuid4())
    now = _now()
    db.execute(
        insert(transaction_plans).values(
            plan_id=plan_id,
            workspace_id=workspace_id,
            submitted_by=member["user_id"],
            submitted_at=now,
            status="submitted",
            evidence_edition_ids=",".join(body.evidence_edition_ids),
            payload=body.model_dump_json(),
        )
    )
    if idempotency_key:
        _record_idempotency(
            db, workspace_id, member["user_id"], "submit_plan",
            idempotency_key, body.model_dump(), plan_id,
        )
    _audit(
        db, workspace_id, member["user_id"], "plan.submitted", plan_id,
        request.headers.get("X-Request-Id"),
    )
    db.commit()
    return PlanResponse(
        plan_id=plan_id,
        workspace_id=workspace_id,
        status="submitted",
        submitted_at=now,
    )


@router.get(
    "/workspaces/{workspace_id}/plans/{plan_id}",
    response_model=PlanDetail,
    summary="Inspect a plan and its decision, if any",
)
def get_plan(
    workspace_id: str,
    plan_id: str,
    member: dict = Depends(get_workspace_member),
    db: Session = Depends(get_db),
):
    plan = db.execute(
        select(transaction_plans).where(
            transaction_plans.c.workspace_id == workspace_id,
            transaction_plans.c.plan_id == plan_id,
        )
    ).one_or_none()
    if plan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan not found.")

    decision = db.execute(
        select(plan_decisions).where(
            plan_decisions.c.workspace_id == workspace_id,
            plan_decisions.c.plan_id == plan_id,
        )
    ).one_or_none()
    return PlanDetail(
        plan_id=plan.plan_id,
        workspace_id=plan.workspace_id,
        submitted_by=plan.submitted_by,
        submitted_at=plan.submitted_at,
        status=plan.status,
        evidence_edition_ids=(
            plan.evidence_edition_ids.split(",") if plan.evidence_edition_ids else []
        ),
        summary="",
        decision=(
            {
                "outcome": decision.outcome,
                "reason": decision.reason,
                "reviewer_id": decision.reviewer_id,
                "decided_at": decision.decided_at,
            }
            if decision
            else None
        ),
    )


@router.post(
    "/workspaces/{workspace_id}/plans/{plan_id}/decisions",
    response_model=DecisionResponse,
    summary="Record a reviewer decision (reviewer must differ from submitter)",
)
def decide_plan(
    workspace_id: str,
    plan_id: str,
    body: DecisionCreate,
    request: Request,
    member: dict = Depends(get_workspace_member),
    db: Session = Depends(get_db),
):
    if member["role"] != "reviewer":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only a reviewer can decide a plan.",
        )

    idempotency_key = request.headers.get("Idempotency-Key")
    now = _now()
    plan = db.execute(
        select(transaction_plans).where(
            transaction_plans.c.workspace_id == workspace_id,
            transaction_plans.c.plan_id == plan_id,
        )
    ).one_or_none()
    if plan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan not found.")
    if plan.submitted_by == member["user_id"]:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "A reviewer cannot decide their own submission.",
        )
    if idempotency_key:
        cached = _check_idempotency(
            db, workspace_id, member["user_id"], "decide_plan",
            idempotency_key, body.model_dump(),
        )
        if cached is not None:
            existing = db.execute(
                select(plan_decisions).where(
                    plan_decisions.c.plan_id == cached,
                    plan_decisions.c.workspace_id == workspace_id,
                )
            ).one_or_none()
            if existing:
                return DecisionResponse(
                    plan_id=existing.plan_id,
                    outcome=existing.outcome,
                    reason=existing.reason,
                    decided_at=existing.decided_at,
                    reviewer_id=existing.reviewer_id,
                )
    existing = db.execute(
        select(plan_decisions).where(
            plan_decisions.c.workspace_id == workspace_id,
            plan_decisions.c.plan_id == plan_id,
        )
    ).one_or_none()
    if existing is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A decision has already been recorded for this plan.",
        )
    db.execute(
        insert(plan_decisions).values(
            workspace_id=workspace_id,
            plan_id=plan_id,
            submitted_by=plan.submitted_by,
            reviewer_id=member["user_id"],
            outcome=body.outcome,
            reason=body.reason,
            decided_at=now,
        )
    )
    if idempotency_key:
        _record_idempotency(
            db, workspace_id, member["user_id"], "decide_plan",
            idempotency_key, body.model_dump(), plan_id,
        )
    _audit(
        db, workspace_id, member["user_id"], f"plan.{body.outcome}", plan_id,
        request.headers.get("X-Request-Id"),
    )
    db.commit()
    return DecisionResponse(
        plan_id=plan_id,
        outcome=body.outcome,
        reason=body.reason,
        decided_at=now,
        reviewer_id=member["user_id"],
    )
