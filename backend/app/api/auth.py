import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user
from app.core.audit import record_audit_log
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    verify_password,
)
from app.models.admin import LoginHistory, Notification, Role, User, UserRole, UserSession
from app.models.inventory import Godown, UserGodownAssignment
from app.schemas.admin import LoginRequest, RefreshRequest
from app.services.permission_service import (
    get_allowed_godown_ids,
    get_user_navigation_and_permissions,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _serialize_user_profile(db: Session, user: User) -> dict:
    roles = (
        db.query(Role)
        .join(UserRole, UserRole.role_id == Role.id)
        .filter(UserRole.user_id == user.id)
        .all()
    )
    allowed_godown_ids = get_allowed_godown_ids(db, user)
    godowns = []
    if allowed_godown_ids is not None:
        if allowed_godown_ids:
            godowns = [
                {"id": g.id, "name": g.name, "code": g.code}
                for g in db.query(Godown).filter(Godown.id.in_(allowed_godown_ids)).all()
            ]
    else:
        godowns = [
            {"id": g.id, "name": g.name, "code": g.code}
            for g in db.query(Godown).filter(Godown.is_archived == False).all()
        ]
    nav = get_user_navigation_and_permissions(db, user)
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "is_superuser": user.is_superuser,
        "branch_name": user.branch_name,
        "roles": [{"id": r.id, "code": r.code, "name": r.name} for r in roles],
        "assigned_godowns": godowns,
        "godown_restricted": allowed_godown_ids is not None,
        "modules": nav["modules"],
        "permissions": nav["permissions"],
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = get_client_ip(request)
    ua = request.headers.get("User-Agent", "")[:250]
    user = db.query(User).filter(User.username == payload.username).first()

    if not user or not verify_password(payload.password, user.hashed_password):
        if user:
            user.failed_login_attempts += 1
        db.add(
            LoginHistory(
                user_id=user.id if user else None,
                username=payload.username,
                success=False,
                ip_address=ip,
                user_agent=ua,
                failure_reason="Invalid credentials",
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    if not user.is_active:
        db.add(
            LoginHistory(
                user_id=user.id,
                username=user.username,
                success=False,
                ip_address=ip,
                user_agent=ua,
                failure_reason="Account deactivated",
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact your administrator.",
        )

    user.failed_login_attempts = 0
    user.last_login_at = datetime.now(timezone.utc)

    session_id = uuid.uuid4().hex
    access_token = create_access_token(str(user.id), {"username": user.username, "sid": session_id})
    refresh_token = create_refresh_token(str(user.id), session_id=session_id)

    db.add(
        UserSession(
            user_id=user.id,
            session_token_id=session_id,
            refresh_token_hash=_hash_token(refresh_token),
            ip_address=ip,
            user_agent=ua,
            expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        )
    )
    db.add(
        LoginHistory(
            user_id=user.id,
            username=user.username,
            success=True,
            ip_address=ip,
            user_agent=ua,
        )
    )
    record_audit_log(
        db,
        user_id=user.id,
        username=user.username,
        action="LOGIN",
        module="authentication",
        record_id=user.id,
        record_type="user",
        ip_address=ip,
        details="User logged in",
    )
    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "user": _serialize_user_profile(db, user),
    }


@router.post("/refresh")
def refresh_access_token(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        decoded = decode_refresh_token(payload.refresh_token)
        if decoded.get("type") != "refresh":
            raise ValueError("Invalid token type")
        user_id = int(decoded["sub"])
        sid = decoded.get("sid")
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    session = (
        db.query(UserSession)
        .filter(
            UserSession.user_id == user_id,
            UserSession.session_token_id == sid,
            UserSession.is_revoked == False,
        )
        .first()
    )
    if not session or session.refresh_token_hash != _hash_token(payload.refresh_token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired or revoked")

    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive")

    new_access = create_access_token(str(user.id), {"username": user.username, "sid": sid})
    return {"access_token": new_access, "token_type": "bearer"}


@router.post("/logout")
def logout(
    request: Request,
    payload: RefreshRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ip = get_client_ip(request)
    if payload and payload.refresh_token:
        h = _hash_token(payload.refresh_token)
        session = db.query(UserSession).filter(UserSession.refresh_token_hash == h).first()
        if session:
            session.is_revoked = True
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="LOGOUT",
        module="authentication",
        record_id=current_user.id,
        record_type="user",
        ip_address=ip,
        details="User logged out",
    )
    db.commit()
    return {"message": "Logged out successfully"}


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _serialize_user_profile(db, current_user)


@router.get("/notifications")
def get_my_notifications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "link": n.link,
            "category": n.category,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in rows
    ]


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = (
        db.query(Notification)
        .filter(Notification.id == notif_id, Notification.user_id == current_user.id)
        .first()
    )
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read == False
    ).update({"is_read": True})
    db.commit()
    return {"ok": True}
