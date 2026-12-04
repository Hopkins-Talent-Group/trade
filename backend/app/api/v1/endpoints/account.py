"""Google sign-in and first-time workspace setup, served through the frontend origin."""

import hashlib
import secrets
import time
from typing import Annotated
from uuid import uuid4

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from jwt.exceptions import PyJWKClientConnectionError, PyJWTError
from pydantic import BaseModel, StringConstraints
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.accounts import challenges, members, sessions, users, workspaces
from app.db.session import get_db

router = APIRouter(prefix="/auth")
google_keys = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", timeout=5)
SESSION = "trade_web_session"
LEGACY_SESSION = "trade_session"
CHALLENGE = "trade_google_challenge"
COOKIE_PATH = "/api/v1/auth"
CHALLENGE_SECONDS = 600


class GoogleCredential(BaseModel):
    credential: Annotated[str, StringConstraints(min_length=1, max_length=16384)]


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Onboarding(BaseModel):
    display_name: Name
    workspace_name: Name


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def from_frontend(request: Request):
    if request.headers.get("origin") != settings.AUTH_FRONTEND_ORIGIN:
        raise HTTPException(403, "Open this page from the configured frontend.")


def set_cookie(response: Response, name: str, value: str, seconds: int):
    response.set_cookie(name, value, max_age=seconds, path="/" if name == SESSION else COOKIE_PATH, httponly=True,
                        secure=settings.ENVIRONMENT == "production", samesite="lax")


def account_view(db: Session, user_id: str):
    user = db.execute(select(users.c.email, users.c.display_name)
                      .where(users.c.user_id == user_id)).mappings().one()
    work = db.execute(select(workspaces.c.workspace_id, workspaces.c.name, members.c.role)
                      .join(members).where(members.c.user_id == user_id, members.c.status == "active")
                      .order_by(workspaces.c.workspace_id)).mappings().all()
    return {"email": user.email, "display_name": user.display_name, "workspaces": [dict(w) for w in work]}


def active_session(request: Request, db: Session):
    key = request.cookies.get(SESSION) or request.cookies.get(LEGACY_SESSION)
    if key:
        row = db.execute(select(sessions.c.user_id, sessions.c.expires).where(
            sessions.c.digest == digest(key), sessions.c.expires > int(time.time()))).one_or_none()
        if row:
            return row
    raise HTTPException(401, "Sign in to continue.")


@router.get("/session")
def read_session(request: Request, response: Response, db: Session = Depends(get_db)):
    session = active_session(request, db)
    if LEGACY_SESSION in request.cookies and SESSION not in request.cookies:
        set_cookie(response, SESSION, request.cookies[LEGACY_SESSION], max(0, session.expires - int(time.time())))
        response.delete_cookie(LEGACY_SESSION, path=COOKIE_PATH)
    return {**account_view(db, session.user_id), "access_role": "user", "expires_at": session.expires}


def browser_session_digests(request: Request):
    return [digest(request.cookies[name]) for name in (SESSION, LEGACY_SESSION) if name in request.cookies]


@router.post("/google/challenge", dependencies=[Depends(from_frontend)])
def challenge(request: Request, response: Response, db: Session = Depends(get_db)):
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google sign-in has not been configured.")
    key, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    now = int(time.time())
    with db.begin():
        db.execute(delete(challenges).where((challenges.c.expires <= now) |
                   (challenges.c.digest == digest(request.cookies.get(CHALLENGE, "")))))
        db.execute(insert(challenges).values(digest=digest(key), nonce=nonce, expires=now + CHALLENGE_SECONDS))
    set_cookie(response, CHALLENGE, key, CHALLENGE_SECONDS)
    return {"client_id": settings.GOOGLE_CLIENT_ID, "nonce": nonce}


def verify_google(credential: str):
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google sign-in has not been configured.")
    try:
        key = google_keys.get_signing_key_from_jwt(credential)
        claims = jwt.decode(credential, key.key, algorithms=["RS256"], audience=settings.GOOGLE_CLIENT_ID,
                            issuer=["accounts.google.com", "https://accounts.google.com"],
                            options={"require": ["exp", "iat", "sub", "email", "nonce"], "strict_aud": True})
    except PyJWKClientConnectionError:
        raise HTTPException(503, "Google verification is temporarily unavailable.") from None
    except PyJWTError:
        raise HTTPException(401, "Google could not verify this sign-in.") from None
    if (claims.get("email_verified") is not True or not isinstance(claims["email"], str)
            or not 0 < len(claims["email"]) <= 320 or not 0 < len(claims["sub"]) <= 255
            or not isinstance(claims["nonce"], str)):
        raise HTTPException(401, "A verified Google account is required.")
    return claims


def resolve_identity(db: Session, subject: str, email: str):
    # Serialize repeat logins by subject. A savepoint also covers concurrent first sign-ins.
    lookup = select(users.c.user_id).where(users.c.google_subject == subject)
    user_id = db.scalar(lookup)
    if user_id is None:
        try:
            with db.begin_nested():
                user_id = str(uuid4())
                db.execute(insert(users).values(user_id=user_id, google_subject=subject, email=email))
            return user_id
        except IntegrityError:
            user_id = db.execute(lookup).scalar_one()
    db.execute(update(users).where(users.c.user_id == user_id).values(email=email))
    return user_id


@router.post("/google", dependencies=[Depends(from_frontend)])
def google_login(body: GoogleCredential, request: Request, response: Response, db: Session = Depends(get_db)):
    challenge_key = request.cookies.get(CHALLENGE)
    if not challenge_key:
        raise HTTPException(401, "Restart Google sign-in.")
    claims = verify_google(body.credential)
    key = secrets.token_urlsafe(32)
    now = int(time.time())
    duration = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    with db.begin():
        consumed = db.execute(delete(challenges).where(challenges.c.digest == digest(challenge_key),
                              challenges.c.nonce == claims["nonce"], challenges.c.expires > now))
        if consumed.rowcount != 1:
            raise HTTPException(401, "Google sign-in expired. Try again.")
        user_id = resolve_identity(db, claims["sub"], claims["email"])
        db.execute(delete(sessions).where((sessions.c.expires <= now) |
                   sessions.c.digest.in_(browser_session_digests(request))))
        db.execute(insert(sessions).values(digest=digest(key), user_id=user_id, expires=now + duration))
        account = account_view(db, user_id)
    set_cookie(response, SESSION, key, duration)
    response.delete_cookie(LEGACY_SESSION, path=COOKIE_PATH)
    response.delete_cookie(CHALLENGE, path=COOKIE_PATH)
    return account


@router.post("/onboarding", dependencies=[Depends(from_frontend)])
def onboard(body: Onboarding, request: Request, db: Session = Depends(get_db)):
    with db.begin():
        # A single conditional update claims first-time setup across retries and simultaneous tabs.
        user_id = active_session(request, db).user_id
        first = db.execute(update(users).where(users.c.user_id == user_id, users.c.display_name.is_(None))
                           .values(display_name=body.display_name))
        if first.rowcount == 1:
            workspace_id = str(uuid4())
            db.execute(insert(workspaces).values(workspace_id=workspace_id, name=body.workspace_name))
            db.execute(insert(members).values(workspace_id=workspace_id, user_id=user_id,
                                              role="owner", status="active"))
        return account_view(db, user_id)


@router.post("/logout", dependencies=[Depends(from_frontend)], status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    with db.begin():
        db.execute(delete(sessions).where(sessions.c.digest.in_(browser_session_digests(request))))
        db.execute(delete(challenges).where(challenges.c.digest == digest(request.cookies.get(CHALLENGE, ""))))
    response.delete_cookie(SESSION, path="/")
    for name in (LEGACY_SESSION, CHALLENGE):
        response.delete_cookie(name, path=COOKIE_PATH)
