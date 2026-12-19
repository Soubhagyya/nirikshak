"""Role-based access control dependencies for FastAPI."""

from typing import Callable, Iterable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import User

bearer_scheme = HTTPBearer(auto_error=False)

ROLE_FIELD_OFFICER = "FIELD_OFFICER"
ROLE_SUPERVISOR = "SUPERVISOR"
ROLE_FORENSIC_REVIEWER = "FORENSIC_REVIEWER"
ROLE_ADMIN = "SYSTEM_ADMINISTRATOR"

ALL_ROLES = {ROLE_FIELD_OFFICER, ROLE_SUPERVISOR, ROLE_FORENSIC_REVIEWER, ROLE_ADMIN}


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please refresh your session or sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token payload.")

    user = db.query(User).filter(User.id == user_id, User.is_deleted.is_(False)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Operator account not found.")
    if user.status != "ACTIVE":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Account is {user.status.lower()}.")
    return user


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    if not credentials or not credentials.credentials:
        return None
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = payload.get("sub")
        if not user_id:
            return None
        return db.query(User).filter(User.id == user_id, User.is_deleted.is_(False), User.status == "ACTIVE").first()
    except Exception:
        return None


def require_roles(allowed_roles: Iterable[str]) -> Callable[[User], User]:
    allowed = set(allowed_roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role.code not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )
        return current_user

    return _checker


def require_permission(permission_code: str) -> Callable[[User], User]:
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role.code == ROLE_ADMIN:
            return current_user
        codes = {p.code for p in current_user.role.permissions}
        if permission_code not in codes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission_code}",
            )
        return current_user

    return _checker


def can_access_test_record(user: User, test_record) -> bool:
    role = user.role.code
    if role in {ROLE_ADMIN, ROLE_FORENSIC_REVIEWER}:
        return True
    if role == ROLE_SUPERVISOR:
        if user.unit_id and test_record.unit_id == user.unit_id:
            return True
        # Supervisors at HQ/unassigned units can oversee all assigned records in demo
        return user.unit_id is None or test_record.officer_id == user.id
    return test_record.officer_id == user.id
