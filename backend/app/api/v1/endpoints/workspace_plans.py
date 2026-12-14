"""Workspace-scoped plan workflow endpoints.

Implements the private contracts from docs/saas/plan.md ("Backend for frontend
integration") and the schema from docs/saas/multi-tenant-database.md:

* ``POST /invitations``               owner invites a reviewer
* ``POST /invitations/{token}/accept`` invitee consumes an invitation and gains membership
* ``GET /plans``                      bounded pending/decided queue with cursor
* ``POST /plans``                     analyst submits dated evidence (idempotent)
* ``GET /plans/{plan_id}``            inspect plan and any decision
* ``POST /plans/{plan_id}/decisions`` reviewer decides (reviewer != submitter)

Every endpoint reuses the existing session and frontend-origin checks from
``app.api.v1.endpoints.account`` before applying workspace roles. The legacy
bearer-based endpoints are untouched.
"""

import time
import json
from datetime import datetime, timezone
from hashlib import sha256
from typing import Annotated, Any, List, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import and_, func, insert, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.accounts import members, sessions, users, workspaces
from app.db.plans import (
    audit_events,
    evidence_editions,
    idempotency_keys,
    plan_decisions,
    plan_evidence,
    transaction_plans,
    workspace_invitations,
)
from app.db.session import get_db
from app.api.v1.endpoints.account import SESSION, active_session, from_frontend

router = APIRouter()


def get_workspace_member(
    workspace_id: str,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    """Resolve the signed-in caller and their active membership in a workspace.

    Reuses ``active_session`` (session expiry plus test-admin gating) before
    applying workspace roles. Write endpoints additionally enforce
    ``from_frontend`` (the configured origin check for cookie writes). Returns
    the member dict or raises 401/403/404.
    """
    # Validate the session (excluding test-admin sessions outside their
    # permitted environment).
    user_id, _expires = active_session(request, db)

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


class InvitationAccept(BaseModel):
    pass


class PlanCreate(BaseModel):
    evidence_edition_ids: List[str] = Field(default_factory=list)
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class DecisionCreate(BaseModel):
    outcome: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(
        pattern="^(approved|rejected)$"
    )
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class EvidenceCreate(BaseModel):
    source: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    observed_at: datetime
    measures: List[List[str]] = Field(default_factory=list)
    href: Optional[str] = None


class EvidenceResponse(BaseModel):
    edition_id: str
    workspace_id: str
    created_by: str
    created_at: datetime
    source: str
    observed_at: Optional[datetime] = None
    measures: List[List[str]]
    href: Optional[str] = None


class PlanEvidence(EvidenceResponse):
    """An evidence edition a plan cites, readable within its workspace."""

    legacy_edition_id: Optional[str] = None


# ---------------------------------------------------------------- responses

class InvitationResponse(BaseModel):
    invitation_id: str
    workspace_id: str
    token: str
    invited_email: str
    role: str


class MembershipResponse(BaseModel):
    workspace_id: str
    user_id: str
    role: str
    status: str


class ReviewEligibility(BaseModel):
    eligible: bool
    reason: str


class PlanResponse(BaseModel):
    plan_id: str
    workspace_id: str
    status: str
    submitted_at: datetime
    summary: str
    submitted_by: str
    evidence_edition_ids: List[str]
    evidence_editions: List[PlanEvidence] = []
    decision: Optional[dict] = None
    review_eligibility: ReviewEligibility


class PlanDetail(BaseModel):
    plan_id: str
    workspace_id: str
    submitted_by: str
    submitted_at: datetime
    status: str
    evidence_edition_ids: List[str]
    evidence_editions: List[PlanEvidence] = []
    summary: str
    decision: Optional[dict] = None
    review_eligibility: ReviewEligibility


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


def _utc(value: Optional[datetime]) -> Optional[datetime]:
    """SQLite drops the offset; reattach UTC so responses keep the instant."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _review_eligibility(member: dict, submitted_by: str, decided: bool) -> ReviewEligibility:
    if decided:
        return ReviewEligibility(eligible=False, reason="already_decided")
    if member["role"] != "reviewer":
        return ReviewEligibility(eligible=False, reason="role")
    if submitted_by == member["user_id"]:
        return ReviewEligibility(eligible=False, reason="self_review")
    return ReviewEligibility(eligible=True, reason="eligible")


def _request_hash(payload: Any) -> str:
    return sha256(repr(payload).encode()).hexdigest()


def _check_idempotency(
    db: Session,
    workspace_id: str,
    actor_id: str,
    operation: str,
    client_key: str,
    payload: Any,
    legacy_payload: Any = None,
    target_id: Optional[str] = None,
) -> Optional[str]:
    """Return a cached result reference for an identical retry, else None.

    A reused key with different content (or a different target) raises 409.
    ``legacy_payload`` is the hash format written by an older release; it is
    accepted only when the recorded target matches ``target_id``.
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
    if row.result_ref is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "The result saved for this request is no longer active.",
        )
    if row.request_hash != _request_hash(payload):
        legacy_match = (
            legacy_payload is not None
            and target_id is not None
            and row.request_hash == _request_hash(legacy_payload)
            and (row.target_plan_id or row.result_ref) == target_id
        )
        if not legacy_match:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "This idempotency key was used with different content or target.",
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
    target_plan_id: Optional[str] = None,
) -> None:
    db.execute(
        insert(idempotency_keys).values(
            workspace_id=workspace_id,
            actor_id=actor_id,
            operation=operation,
            client_key=client_key,
            request_hash=_request_hash(payload),
            target_plan_id=target_plan_id,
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


def _validate_editions(db: Session, workspace_id: str, edition_ids: List[str]) -> None:
    """Reject empty or foreign/unknown evidence editions."""
    if not edition_ids:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "A plan must cite at least one immutable evidence edition.",
        )
    unique_ids = list(dict.fromkeys(edition_ids))
    rows = db.execute(
        select(evidence_editions.c.edition_id).where(
            evidence_editions.c.workspace_id == workspace_id,
            evidence_editions.c.edition_id.in_(unique_ids),
        )
    ).all()
    found = {row.edition_id for row in rows}
    missing = [eid for eid in unique_ids if eid not in found]
    if missing:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Unknown or foreign evidence editions: " + ", ".join(missing),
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
    request: Request,
    member: dict = Depends(get_workspace_member),
    db: Session = Depends(get_db),
):
    from_frontend(request)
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
        token=token,
        invited_email=body.invited_email,
        role=body.role,
    )


@router.post(
    "/workspaces/{workspace_id}/invitations/{token}/accept",
    response_model=MembershipResponse,
    summary="Consume an invitation and gain workspace membership",
)
def accept_invitation(
    workspace_id: str,
    token: str,
    request: Request,
    db: Session = Depends(get_db),
):
    from_frontend(request)
    # Invitation acceptance grants membership, so we validate the session
    # without requiring prior workspace membership.
    user_id, _expires = active_session(request, db)
    now = int(time.time())
    invitation = db.execute(
        select(workspace_invitations).where(
            workspace_invitations.c.token == token,
            workspace_invitations.c.workspace_id == workspace_id,
            workspace_invitations.c.consumed_at.is_(None),
            workspace_invitations.c.expires > now,
        )
    ).one_or_none()
    unavailable = HTTPException(status.HTTP_404_NOT_FOUND, "Invitation unavailable.")
    if invitation is None:
        raise unavailable

    # Only the bound recipient may claim an unused invitation. The conditional
    # write serializes concurrent readers before either can grant membership.
    claim = db.execute(
        update(workspace_invitations)
        .where(
            workspace_invitations.c.invitation_id == invitation.invitation_id,
            workspace_invitations.c.workspace_id == workspace_id,
            workspace_invitations.c.token == token,
            workspace_invitations.c.invited_email
            == select(users.c.email).where(users.c.user_id == user_id).scalar_subquery(),
            workspace_invitations.c.consumed_at.is_(None),
            workspace_invitations.c.expires > int(time.time()),
        )
        .values(consumed_at=_now())
    )
    if claim.rowcount != 1:
        raise unavailable

    role = invitation.role
    try:
        # Keep the claim transaction usable after a concurrent membership
        # insert on PostgreSQL. An invitation never upgrades an existing role.
        with db.begin_nested():
            db.execute(
                insert(members).values(
                    workspace_id=workspace_id, user_id=user_id, role=role, status="active"
                )
            )
    except IntegrityError:
        existing = db.execute(
            select(members.c.status, members.c.role).where(
                members.c.workspace_id == workspace_id,
                members.c.user_id == user_id,
            )
        ).one_or_none()
        if existing is None:
            raise
        if existing.status != "active":
            raise unavailable
        role = existing.role

    db.commit()
    return MembershipResponse(
        workspace_id=workspace_id, user_id=user_id, role=role, status="active"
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

    # Total counts all plans matching workspace + status (before cursor).
    total = db.execute(
        select(func.count()).select_from(base.subquery())
    ).scalar() or 0

    if cursor:
        cursor_row = db.execute(
            select(
                transaction_plans.c.submitted_at,
                transaction_plans.c.plan_id,
            ).where(
                transaction_plans.c.workspace_id == workspace_id,
                transaction_plans.c.plan_id == cursor,
            )
        ).one_or_none()
        if cursor_row is not None:
            base = base.where(
                or_(
                    transaction_plans.c.submitted_at < cursor_row.submitted_at,
                    and_(
                        transaction_plans.c.submitted_at == cursor_row.submitted_at,
                        transaction_plans.c.plan_id < cursor_row.plan_id,
                    ),
                )
            )

    page = db.execute(
        base.order_by(transaction_plans.c.submitted_at.desc(), transaction_plans.c.plan_id.desc())
        .limit(limit + 1)
    ).all()
    has_next = len(page) > limit
    page = page[:limit]
    plan_ids = [r.plan_id for r in page]
    decision_by_plan: dict[str, dict] = {}
    if plan_ids:
        for row in db.execute(
            select(plan_decisions).where(
                plan_decisions.c.workspace_id == workspace_id,
                plan_decisions.c.plan_id.in_(plan_ids),
            )
        ).all():
            decision_by_plan[row.plan_id] = {
                "outcome": row.outcome,
                "reason": row.reason,
                "reviewer_id": row.reviewer_id,
                "decided_at": _utc(row.decided_at).isoformat() if row.decided_at else None,
            }

    edition_links: list[tuple[str, str]] = []
    for r in page:
        edition_links.extend(
            (r.plan_id, row.edition_id)
            for row in db.execute(
                select(plan_evidence.c.edition_id).where(
                    plan_evidence.c.workspace_id == workspace_id,
                    plan_evidence.c.plan_id == r.plan_id,
                )
            ).all()
        )
    edition_by_plan: dict[str, list[PlanEvidence]] = {plan_id: [] for plan_id in plan_ids}
    if edition_links:
        edition_ids = [edition_id for _, edition_id in edition_links]
        edition_rows = db.execute(
            select(evidence_editions).where(
                evidence_editions.c.workspace_id == workspace_id,
                evidence_editions.c.edition_id.in_(edition_ids),
            )
        ).all()
        editions_by_id = {
            row.edition_id: PlanEvidence(
                edition_id=row.edition_id,
                workspace_id=row.workspace_id,
                created_by=row.created_by,
                created_at=_utc(row.created_at),
                source=row.source,
                observed_at=_utc(row.observed_at),
                measures=json.loads(row.measures) if row.measures else [],
                href=row.href,
                legacy_edition_id=row.legacy_edition_id,
            )
            for row in edition_rows
        }
        for plan_id, edition_id in edition_links:
            edition = editions_by_id.get(edition_id)
            if edition is not None:
                edition_by_plan.setdefault(plan_id, []).append(edition)

    plans = []
    for r in page:
        editions = edition_by_plan.get(r.plan_id, [])
        decision = decision_by_plan.get(r.plan_id)
        plans.append(
            PlanResponse(
                plan_id=r.plan_id,
                workspace_id=r.workspace_id,
                # Status is derived from the decision; the stored column can be
                # stale in databases written by older schemas.
                status="decided" if decision else "submitted",
                submitted_at=_utc(r.submitted_at),
                summary=r.summary,
                submitted_by=r.submitted_by,
                evidence_edition_ids=[edition.edition_id for edition in editions],
                evidence_editions=editions,
                decision=decision,
                review_eligibility=_review_eligibility(
                    member, r.submitted_by, decision is not None
                ),
            )
        )
    next_cursor = plans[-1].plan_id if has_next else None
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
    from_frontend(request)
    if member["role"] not in ("owner", "analyst"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only an owner or analyst can submit a plan.",
        )

    idempotency_key = request.headers.get("Idempotency-Key")
    payload = body.model_dump()
    if idempotency_key:
        cached = _check_idempotency(
            db, workspace_id, member["user_id"], "submit_plan",
            idempotency_key, payload,
        )
        if cached is not None:
            existing = db.execute(
                select(transaction_plans).where(
                    transaction_plans.c.plan_id == cached,
                    transaction_plans.c.workspace_id == workspace_id,
                )
            ).one_or_none()
            if existing:
                edition_rows = db.execute(
                    select(plan_evidence.c.edition_id).where(
                        plan_evidence.c.workspace_id == workspace_id,
                        plan_evidence.c.plan_id == existing.plan_id,
                    )
                ).all()
                response.status_code = status.HTTP_200_OK
                return PlanResponse(
                    plan_id=existing.plan_id,
                    workspace_id=existing.workspace_id,
                    status=existing.status,
                    submitted_at=_utc(existing.submitted_at),
                    summary=existing.summary,
                    submitted_by=existing.submitted_by,
                    evidence_edition_ids=[row.edition_id for row in edition_rows],
                    review_eligibility=_review_eligibility(
                        member, existing.submitted_by, existing.status == "decided"
                    ),
                )

    # A fresh submission must cite editions this workspace owns. A retry of a
    # saved submission is answered above, before this check: its citation IDs
    # may predate the current evidence IDs.
    _validate_editions(db, workspace_id, body.evidence_edition_ids)

    plan_id = str(uuid4())
    now = _now()
    try:
        db.execute(
            insert(transaction_plans).values(
                plan_id=plan_id,
                workspace_id=workspace_id,
                submitted_by=member["user_id"],
                submitted_at=now,
                status="submitted",
                summary=body.summary,
                payload=body.model_dump_json(),
            )
        )
        for edition_id in list(dict.fromkeys(body.evidence_edition_ids)):
            db.execute(
                insert(plan_evidence).values(
                    workspace_id=workspace_id,
                    plan_id=plan_id,
                    edition_id=edition_id,
                )
            )
        if idempotency_key:
            _record_idempotency(
                db, workspace_id, member["user_id"], "submit_plan",
                idempotency_key, payload, plan_id,
            )
        _audit(
            db, workspace_id, member["user_id"], "plan.submitted", plan_id,
            request.headers.get("X-Request-Id"),
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise
    return PlanResponse(
        plan_id=plan_id,
        workspace_id=workspace_id,
        status="submitted",
        submitted_at=now,
        summary=body.summary,
        submitted_by=member["user_id"],
        evidence_edition_ids=list(dict.fromkeys(body.evidence_edition_ids)),
        review_eligibility=_review_eligibility(member, member["user_id"], False),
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

    edition_rows = db.execute(
        select(plan_evidence.c.edition_id).where(
            plan_evidence.c.workspace_id == workspace_id,
            plan_evidence.c.plan_id == plan_id,
        )
    ).all()
    edition_ids = [row.edition_id for row in edition_rows]
    editions: list[PlanEvidence] = []
    if edition_ids:
        for row in db.execute(
            select(evidence_editions).where(
                evidence_editions.c.workspace_id == workspace_id,
                evidence_editions.c.edition_id.in_(edition_ids),
            )
        ).all():
            editions.append(
                PlanEvidence(
                    edition_id=row.edition_id,
                    workspace_id=row.workspace_id,
                    created_by=row.created_by,
                    created_at=_utc(row.created_at),
                    source=row.source,
                    observed_at=_utc(row.observed_at),
                    measures=json.loads(row.measures) if row.measures else [],
                    href=row.href,
                    legacy_edition_id=row.legacy_edition_id,
                )
            )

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
        submitted_at=_utc(plan.submitted_at),
        status="decided" if decision is not None else "submitted",
        evidence_edition_ids=edition_ids,
        evidence_editions=editions,
        summary=plan.summary,
        decision=(
            {
                "outcome": decision.outcome,
                "reason": decision.reason,
                "reviewer_id": decision.reviewer_id,
                "decided_at": _utc(decision.decided_at),
            }
            if decision
            else None
        ),
        review_eligibility=_review_eligibility(
            member, plan.submitted_by, decision is not None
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
    from_frontend(request)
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

    payload = {**body.model_dump(), "plan_id": plan_id}
    cached = None
    if idempotency_key:
        cached = _check_idempotency(
            db, workspace_id, member["user_id"], "decide_plan",
            idempotency_key, payload,
            # Releases before the plan ID was hashed stored body.model_dump().
            legacy_payload=body.model_dump(),
            target_id=plan_id,
        )
    existing = db.execute(
        select(plan_decisions).where(
            plan_decisions.c.workspace_id == workspace_id,
            plan_decisions.c.plan_id == plan_id,
        )
    ).one_or_none()
    if cached is not None:
        if (
            cached != plan_id
            or existing is None
            or existing.reviewer_id != member["user_id"]
            or existing.outcome != body.outcome
            or existing.reason != body.reason
        ):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "The original decision is no longer active for this plan.",
            )
        return DecisionResponse(
            plan_id=existing.plan_id,
            outcome=existing.outcome,
            reason=existing.reason,
            decided_at=_utc(existing.decided_at),
            reviewer_id=existing.reviewer_id,
        )
    if existing is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A decision has already been recorded for this plan.",
        )
    try:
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
                idempotency_key, payload, plan_id, target_plan_id=plan_id,
            )
        _audit(
            db, workspace_id, member["user_id"], f"plan.{body.outcome}", plan_id,
            request.headers.get("X-Request-Id"),
        )
        # Mark the plan decided so queue and detail agree.
        db.execute(
            update(transaction_plans)
            .where(
                transaction_plans.c.workspace_id == workspace_id,
                transaction_plans.c.plan_id == plan_id,
            )
            .values(status="decided")
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        # A concurrent reviewer won the decision; report 409 so the loser can
        # load the recorded decision instead of seeing a 500.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A decision has already been recorded for this plan.",
        )
    return DecisionResponse(
        plan_id=plan_id,
        outcome=body.outcome,
        reason=body.reason,
        decided_at=now,
        reviewer_id=member["user_id"],
    )


@router.post(
    "/workspaces/{workspace_id}/evidence",
    response_model=EvidenceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an immutable evidence edition in a workspace",
)
def create_evidence(
    workspace_id: str,
    body: EvidenceCreate,
    request: Request,
    member: dict = Depends(get_workspace_member),
    db: Session = Depends(get_db),
):
    from_frontend(request)
    if member["role"] not in ("owner", "analyst"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only an owner or analyst can create evidence editions.",
        )
    edition_id = str(uuid4())
    now = _now()
    observed_at = body.observed_at
    if observed_at.tzinfo is not None:
        # SQLite cannot store a UTC offset; normalize to UTC so the instant is kept.
        observed_at = observed_at.astimezone(timezone.utc).replace(tzinfo=None)
    db.execute(
        insert(evidence_editions).values(
            edition_id=edition_id,
            workspace_id=workspace_id,
            created_by=member["user_id"],
            created_at=now,
            source=body.source,
            observed_at=observed_at,
            measures=json.dumps(body.measures),
            href=body.href,
        )
    )
    db.commit()
    return EvidenceResponse(
        edition_id=edition_id,
        workspace_id=workspace_id,
        created_by=member["user_id"],
        created_at=now,
        observed_at=_utc(observed_at),
        source=body.source,
        href=body.href,
        measures=body.measures,
    )
