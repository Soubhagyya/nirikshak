"""Authentication routes with Argon2, JWT access tokens, refresh-token rotation, lockout, and password reset."""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.helpers import create_notification, serialize_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    utcnow,
    verify_password,
)
from app.models import PasswordResetToken, User, UserSession
from app.permissions.deps import get_current_user
from app.services.audit.service import append_audit_event

router = APIRouter(prefix="/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=3, description="Email address or Operator ID")
    password: str = Field(..., min_length=4)
    remember_me: bool = False


class RefreshRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    identifier: str


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8)


def _issue_session(db: Session, user: User, remember_me: bool, request: Request, family: Optional[str] = None):
    import uuid

    access_token, access_exp = create_access_token(
        subject=user.id,
        role=user.role.code,
        operator_id=user.operator_id,
        unit_id=user.unit_id,
    )
    raw_refresh = generate_opaque_token(48)
    refresh_days = 30 if remember_me else settings.REFRESH_TOKEN_EXPIRE_DAYS
    refresh_exp = utcnow() + timedelta(days=refresh_days)
    sess = UserSession(
        user_id=user.id,
        refresh_token_hash=hash_token(raw_refresh),
        token_family=family or str(uuid.uuid4()),
        user_agent=(request.headers.get("user-agent") or "")[:250],
        ip_address=request.client.host if request.client else None,
        remember_me=remember_me,
        expires_at=refresh_exp,
    )
    db.add(sess)
    db.flush()
    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_at": access_exp.isoformat(),
        "refresh_expires_at": refresh_exp.isoformat(),
        "user": serialize_user(user),
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ident = payload.identifier.strip()
    user = (
        db.query(User)
        .filter(
            User.is_deleted.is_(False),
            or_(User.email.ilike(ident), User.operator_id.ilike(ident)),
        )
        .first()
    )
    ip = request.client.host if request.client else None

    if not user:
        append_audit_event(
            db, action="LOGIN_FAILED", resource_type="AUTH", resource_id=ident, ip_address=ip,
            details={"reason": "unknown_identifier"}, commit=True,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials.")

    # Check account lockout
    now = utcnow()
    locked_until = user.locked_until
    if locked_until and locked_until.tzinfo is None:
        locked_until = locked_until.replace(tzinfo=timezone.utc)
    if locked_until and locked_until > now:
        remaining = int((locked_until - now).total_seconds() // 60) + 1
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail=f"Account temporarily locked after repeated failed attempts. Try again in {remaining} minute(s).",
        )

    if user.status != "ACTIVE":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Account status is {user.status}.")

    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        locked = False
        if user.failed_login_attempts >= settings.ACCOUNT_LOCKOUT_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=settings.ACCOUNT_LOCKOUT_MINUTES)
            locked = True
            create_notification(
                db,
                user.id,
                event_type="ACCOUNT_SECURITY_ALERT",
                severity="CRITICAL",
                title="Account temporarily locked",
                message=f"Your account was locked for {settings.ACCOUNT_LOCKOUT_MINUTES} minutes after repeated failed sign-ins.",
            )
        append_audit_event(
            db, action="LOGIN_FAILED", resource_type="AUTH", resource_id=user.operator_id, actor=user, ip_address=ip,
            details={"failed_attempts": user.failed_login_attempts, "locked": locked}, commit=True,
        )
        if locked:
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail=f"Account locked for {settings.ACCOUNT_LOCKOUT_MINUTES} minutes due to repeated failed attempts.",
            )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials.")

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    resp = _issue_session(db, user, payload.remember_me, request)
    append_audit_event(
        db, action="LOGIN_SUCCESS", resource_type="AUTH", resource_id=user.operator_id, actor=user, ip_address=ip,
        details={"role": user.role.code}, commit=True,
    )
    return resp


@router.post("/refresh")
def refresh_session(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)):
    token_h = hash_token(payload.refresh_token)
    sess = db.query(UserSession).filter(UserSession.refresh_token_hash == token_h).first()
    if not sess:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    now = utcnow()
    exp = sess.expires_at if sess.expires_at.tzinfo else sess.expires_at.replace(tzinfo=timezone.utc)

    # Reuse detection: if an already-revoked token is replayed, revoke the entire token family!
    if sess.is_revoked:
        db.query(UserSession).filter(UserSession.token_family == sess.token_family).update({"is_revoked": True})
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. Please sign in again.",
        )

    if exp < now:
        sess.is_revoked = True
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")

    user = db.query(User).filter(User.id == sess.user_id, User.is_deleted.is_(False), User.status == "ACTIVE").first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Operator account unavailable.")

    # Rotate old session token
    sess.is_revoked = True
    sess.rotated_at = now
    resp = _issue_session(db, user, sess.remember_me, request, family=sess.token_family)
    db.commit()
    return resp


@router.post("/logout")
def logout(
    payload: Optional[RefreshRequest] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload and payload.refresh_token:
        th = hash_token(payload.refresh_token)
        db.query(UserSession).filter(UserSession.refresh_token_hash == th).update({"is_revoked": True})
    else:
        db.query(UserSession).filter(UserSession.user_id == current_user.id, UserSession.is_revoked.is_(False)).update(
            {"is_revoked": True}
        )
    append_audit_event(
        db, action="LOGOUT", resource_type="AUTH", resource_id=current_user.operator_id, actor=current_user, commit=True
    )
    return {"message": "Signed out successfully."}


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {
        "user": serialize_user(current_user),
        "demo_mode": settings.DEMO_MODE,
        "app_version": settings.APP_VERSION,
    }


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    ident = payload.identifier.strip()
    user = (
        db.query(User)
        .filter(User.is_deleted.is_(False), or_(User.email.ilike(ident), User.operator_id.ilike(ident)))
        .first()
    )
    # Never leak user existence in production! In DEMO_MODE we return the preview token for local walkthrough.
    resp = {
        "message": "If an active operator account matches your identifier, password reset instructions have been issued."
    }
    if user:
        raw_token = generate_opaque_token(24)
        prt = PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=utcnow() + timedelta(minutes=30),
        )
        db.add(prt)
        append_audit_event(
            db, action="PASSWORD_RESET_REQUESTED", resource_type="AUTH", resource_id=user.operator_id,
            actor=user, commit=True,
        )
        if settings.DEMO_MODE:
            resp["demo_reset_token"] = raw_token
            resp["demo_notice"] = "DEMO_MODE only: no email server configured; use this token on the Reset Password screen."
    return resp


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    th = hash_token(payload.token.strip())
    rec = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == th).first()
    now = utcnow()
    if not rec or rec.used_at is not None:
        raise HTTPException(status_code=400, detail="Invalid or already used password reset token.")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=400, detail="Password reset token has expired.")

    user = db.query(User).filter(User.id == rec.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Account not found.")

    user.password_hash = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    rec.used_at = now
    db.query(UserSession).filter(UserSession.user_id == user.id).update({"is_revoked": True})
    append_audit_event(
        db, action="PASSWORD_RESET_COMPLETED", resource_type="AUTH", resource_id=user.operator_id,
        actor=user, commit=True,
    )
    return {"message": "Password updated successfully. You may now sign in with your new password."}
