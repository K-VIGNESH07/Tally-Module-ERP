from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permission
from app.core.audit import record_audit_log
from app.core.database import get_db
from app.core.security import hash_password
from app.models.admin import (
    AuditLog,
    FieldPermission,
    LoginHistory,
    Module,
    ModuleFunction,
    Permission,
    Role,
    RoleModuleAssignment,
    RolePermission,
    SystemSetting,
    User,
    UserModuleAssignment,
    UserPermissionOverride,
    UserRole,
)
from app.models.inventory import Godown, UserGodownAssignment
from app.models.workflow import ApprovalRequest
from app.schemas.admin import (
    FieldPermissionItem,
    ResetPasswordRequest,
    RoleCreate,
    RoleModuleAssignmentUpdate,
    RolePermissionsBulkUpdate,
    RoleUpdate,
    SystemSettingUpdate,
    UserCreate,
    UserModuleAssignmentsUpdate,
    UserPermissionsBulkUpdate,
    UserUpdate,
)

router = APIRouter(prefix="/api/admin", tags=["Administration"])


@router.get("/dashboard")
def get_admin_dashboard(
    current_user: User = Depends(require_permission("admin_dashboard", "view")),
    db: Session = Depends(get_db),
):
    total_users = db.query(User).count()
    active_users = db.query(User).filter(User.is_active == True).count()
    total_modules = db.query(Module).count()
    enabled_modules = db.query(Module).filter(Module.is_enabled == True).count()
    disabled_modules = total_modules - enabled_modules
    pending_approvals = db.query(ApprovalRequest).filter(ApprovalRequest.status == "pending").count()
    recent_logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(15).all()

    return {
        "total_users": total_users,
        "active_users": active_users,
        "total_modules": total_modules,
        "enabled_modules": enabled_modules,
        "disabled_modules": disabled_modules,
        "pending_approvals": pending_approvals,
        "recent_activities": [
            {
                "id": log.id,
                "username": log.username,
                "action": log.action,
                "module": log.module,
                "record_id": log.record_id,
                "details": log.details,
                "timestamp": log.timestamp.isoformat() if log.timestamp else None,
            }
            for log in recent_logs
        ],
    }


# --- Users ---

def _serialize_user(db: Session, u: User) -> dict:
    roles = (
        db.query(Role)
        .join(UserRole, UserRole.role_id == Role.id)
        .filter(UserRole.user_id == u.id)
        .all()
    )
    godowns = (
        db.query(Godown)
        .join(UserGodownAssignment, UserGodownAssignment.godown_id == Godown.id)
        .filter(UserGodownAssignment.user_id == u.id)
        .all()
    )
    mod_overrides = (
        db.query(UserModuleAssignment)
        .filter(UserModuleAssignment.user_id == u.id)
        .all()
    )
    return {
        "id": u.id,
        "username": u.username,
        "email": u.email,
        "full_name": u.full_name,
        "is_active": u.is_active,
        "is_superuser": u.is_superuser,
        "branch_name": u.branch_name,
        "financial_access_scope": u.financial_access_scope or {},
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        "created_at": u.created_at.isoformat() if u.created_at else None,
        "roles": [{"id": r.id, "code": r.code, "name": r.name} for r in roles],
        "role_ids": [r.id for r in roles],
        "godowns": [{"id": g.id, "code": g.code, "name": g.name} for g in godowns],
        "godown_ids": [g.id for g in godowns],
        "module_overrides": [
            {"module_id": m.module_id, "is_enabled": m.is_enabled} for m in mod_overrides
        ],
    }


@router.get("/users")
def list_users(
    current_user: User = Depends(require_permission("user_management", "view")),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.id).all()
    return [_serialize_user(db, u) for u in users]


@router.post("/users")
def create_user(
    payload: UserCreate,
    request: Request,
    current_user: User = Depends(require_permission("user_management", "create")),
    db: Session = Depends(get_db),
):
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=400, detail="Username already exists")
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=400, detail="Email already exists")

    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        is_active=payload.is_active,
        is_superuser=payload.is_superuser,
        branch_name=payload.branch_name,
        financial_access_scope=payload.financial_access_scope or {},
    )
    db.add(user)
    db.flush()

    for rid in payload.role_ids:
        db.add(UserRole(user_id=user.id, role_id=rid))
    for gid in payload.godown_ids:
        db.add(UserGodownAssignment(user_id=user.id, godown_id=gid, can_manage=True))

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="user_management",
        record_id=user.id,
        record_type="user",
        updated_values={"username": user.username, "role_ids": payload.role_ids, "godown_ids": payload.godown_ids},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return _serialize_user(db, user)


@router.put("/users/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    current_user: User = Depends(require_permission("user_management", "edit")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    prev = {"full_name": user.full_name, "is_active": user.is_active, "branch_name": user.branch_name}
    for field in ["email", "full_name", "is_active", "is_superuser", "branch_name", "financial_access_scope"]:
        val = getattr(payload, field)
        if val is not None:
            setattr(user, field, val)

    if payload.role_ids is not None:
        db.query(UserRole).filter(UserRole.user_id == user.id).delete()
        for rid in payload.role_ids:
            db.add(UserRole(user_id=user.id, role_id=rid))

    if payload.godown_ids is not None:
        db.query(UserGodownAssignment).filter(UserGodownAssignment.user_id == user.id).delete()
        for gid in payload.godown_ids:
            db.add(UserGodownAssignment(user_id=user.id, godown_id=gid, can_manage=True))

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE",
        module="user_management",
        record_id=user.id,
        record_type="user",
        previous_values=prev,
        updated_values={"full_name": user.full_name, "is_active": user.is_active, "role_ids": payload.role_ids, "godown_ids": payload.godown_ids},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return _serialize_user(db, user)


@router.post("/users/{user_id}/reset-password")
def reset_user_password(
    user_id: int,
    payload: ResetPasswordRequest,
    request: Request,
    current_user: User = Depends(require_permission("user_management", "edit")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.hashed_password = hash_password(payload.new_password)
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="RESET_PASSWORD",
        module="user_management",
        record_id=user.id,
        record_type="user",
        ip_address=get_client_ip(request),
        details=f"Password reset for user {user.username}",
    )
    db.commit()
    return {"ok": True}


@router.put("/users/{user_id}/modules")
def update_user_module_assignments(
    user_id: int,
    payload: UserModuleAssignmentsUpdate,
    request: Request,
    current_user: User = Depends(require_permission("user_management", "configure")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    for item in payload.assignments:
        existing = (
            db.query(UserModuleAssignment)
            .filter(UserModuleAssignment.user_id == user_id, UserModuleAssignment.module_id == item.module_id)
            .first()
        )
        if existing:
            existing.is_enabled = item.is_enabled
        else:
            db.add(UserModuleAssignment(user_id=user_id, module_id=item.module_id, is_enabled=item.is_enabled))

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="ASSIGN_MODULES",
        module="user_management",
        record_id=user_id,
        record_type="user_module_assignment",
        updated_values={"assignments": [a.model_dump() for a in payload.assignments]},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"ok": True}


@router.delete("/users/{user_id}/modules/{module_id}")
def clear_user_module_override(
    user_id: int,
    module_id: int,
    current_user: User = Depends(require_permission("user_management", "configure")),
    db: Session = Depends(get_db),
):
    db.query(UserModuleAssignment).filter(
        UserModuleAssignment.user_id == user_id, UserModuleAssignment.module_id == module_id
    ).delete()
    db.commit()
    return {"ok": True}


@router.get("/users/{user_id}/permissions")
def get_user_permission_overrides(
    user_id: int,
    current_user: User = Depends(require_permission("permission_management", "view")),
    db: Session = Depends(get_db),
):
    rows = db.query(UserPermissionOverride).filter(UserPermissionOverride.user_id == user_id).all()
    return [
        {
            "id": r.id,
            "module_function_id": r.module_function_id,
            "permission_id": r.permission_id,
            "effect": r.effect,
        }
        for r in rows
    ]


@router.put("/users/{user_id}/permissions")
def update_user_permission_overrides(
    user_id: int,
    payload: UserPermissionsBulkUpdate,
    request: Request,
    current_user: User = Depends(require_permission("permission_management", "edit")),
    db: Session = Depends(get_db),
):
    for item in payload.overrides:
        existing = (
            db.query(UserPermissionOverride)
            .filter(
                UserPermissionOverride.user_id == user_id,
                UserPermissionOverride.module_function_id == item.module_function_id,
                UserPermissionOverride.permission_id == item.permission_id,
            )
            .first()
        )
        if item.effect is None:
            if existing:
                db.delete(existing)
        elif existing:
            existing.effect = item.effect
        else:
            db.add(
                UserPermissionOverride(
                    user_id=user_id,
                    module_function_id=item.module_function_id,
                    permission_id=item.permission_id,
                    effect=item.effect,
                )
            )
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE_USER_PERMISSIONS",
        module="permission_management",
        record_id=user_id,
        record_type="user_permission_override",
        updated_values={"count": len(payload.overrides)},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"ok": True}


@router.get("/users/{user_id}/activity")
def get_user_activity(
    user_id: int,
    current_user: User = Depends(require_permission("user_management", "view")),
    db: Session = Depends(get_db),
):
    logins = (
        db.query(LoginHistory)
        .filter(LoginHistory.user_id == user_id)
        .order_by(LoginHistory.timestamp.desc())
        .limit(20)
        .all()
    )
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.user_id == user_id)
        .order_by(AuditLog.timestamp.desc())
        .limit(30)
        .all()
    )
    return {
        "login_history": [
            {
                "id": l.id,
                "success": l.success,
                "ip_address": l.ip_address,
                "failure_reason": l.failure_reason,
                "timestamp": l.timestamp.isoformat() if l.timestamp else None,
            }
            for l in logins
        ],
        "audit_logs": [
            {
                "id": a.id,
                "action": a.action,
                "module": a.module,
                "record_id": a.record_id,
                "details": a.details,
                "timestamp": a.timestamp.isoformat() if a.timestamp else None,
            }
            for a in logs
        ],
    }


# --- Roles ---

@router.get("/roles")
def list_roles(
    current_user: User = Depends(require_permission("role_management", "view")),
    db: Session = Depends(get_db),
):
    roles = db.query(Role).order_by(Role.id).all()
    result = []
    for r in roles:
        user_count = db.query(UserRole).filter(UserRole.role_id == r.id).count()
        mod_ids = [
            m.module_id
            for m in db.query(RoleModuleAssignment)
            .filter(RoleModuleAssignment.role_id == r.id, RoleModuleAssignment.is_enabled == True)
            .all()
        ]
        result.append(
            {
                "id": r.id,
                "name": r.name,
                "code": r.code,
                "description": r.description,
                "is_system": r.is_system,
                "is_active": r.is_active,
                "user_count": user_count,
                "module_ids": mod_ids,
            }
        )
    return result


@router.post("/roles")
def create_role(
    payload: RoleCreate,
    request: Request,
    current_user: User = Depends(require_permission("role_management", "create")),
    db: Session = Depends(get_db),
):
    if db.query(Role).filter((Role.code == payload.code) | (Role.name == payload.name)).first():
        raise HTTPException(status_code=400, detail="Role code or name already exists")
    role = Role(
        name=payload.name,
        code=payload.code,
        description=payload.description,
        is_system=False,
        is_active=payload.is_active,
    )
    db.add(role)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="role_management",
        record_id=role.id,
        record_type="role",
        updated_values={"name": role.name, "code": role.code},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": role.id, "name": role.name, "code": role.code, "description": role.description, "is_active": role.is_active}


@router.put("/roles/{role_id}")
def update_role(
    role_id: int,
    payload: RoleUpdate,
    request: Request,
    current_user: User = Depends(require_permission("role_management", "edit")),
    db: Session = Depends(get_db),
):
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
    for field in ["name", "description", "is_active"]:
        val = getattr(payload, field)
        if val is not None:
            setattr(role, field, val)
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE",
        module="role_management",
        record_id=role.id,
        record_type="role",
        updated_values={"name": role.name, "is_active": role.is_active},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": role.id, "name": role.name, "code": role.code, "is_active": role.is_active}


@router.delete("/roles/{role_id}")
def delete_role(
    role_id: int,
    request: Request,
    current_user: User = Depends(require_permission("role_management", "delete")),
    db: Session = Depends(get_db),
):
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
    if role.is_system:
        raise HTTPException(status_code=400, detail="System role cannot be deleted")
    assigned_users = db.query(UserRole).filter(UserRole.role_id == role_id).count()
    if assigned_users > 0:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot delete role: {assigned_users} user(s) are currently assigned to this role.",
        )
    name = role.name
    db.delete(role)
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="DELETE",
        module="role_management",
        record_id=role_id,
        record_type="role",
        previous_values={"name": name},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"ok": True}


@router.put("/roles/{role_id}/modules")
def assign_modules_to_role(
    role_id: int,
    payload: RoleModuleAssignmentUpdate,
    request: Request,
    current_user: User = Depends(require_permission("role_management", "edit")),
    db: Session = Depends(get_db),
):
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")

    db.query(RoleModuleAssignment).filter(RoleModuleAssignment.role_id == role_id).delete()
    # Automatically include parent modules for any assigned child module
    selected_ids = set(payload.module_ids)
    mods = db.query(Module).filter(Module.id.in_(selected_ids)).all() if selected_ids else []
    for m in mods:
        if m.parent_module_id:
            selected_ids.add(m.parent_module_id)

    for mid in selected_ids:
        db.add(RoleModuleAssignment(role_id=role_id, module_id=mid, is_enabled=True))

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="ASSIGN_MODULES",
        module="role_management",
        record_id=role_id,
        record_type="role_module_assignment",
        updated_values={"module_ids": list(selected_ids)},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"ok": True, "module_ids": list(selected_ids)}


@router.get("/roles/{role_id}/permissions")
def get_role_permissions(
    role_id: int,
    current_user: User = Depends(require_permission("permission_management", "view")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(RolePermission)
        .filter(RolePermission.role_id == role_id, RolePermission.granted == True)
        .all()
    )
    return [
        {
            "module_function_id": r.module_function_id,
            "permission_id": r.permission_id,
            "granted": r.granted,
        }
        for r in rows
    ]


@router.put("/roles/{role_id}/permissions")
def update_role_permissions(
    role_id: int,
    payload: RolePermissionsBulkUpdate,
    request: Request,
    current_user: User = Depends(require_permission("permission_management", "edit")),
    db: Session = Depends(get_db),
):
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")

    assigned_mods = {
        r[0] for r in db.query(RoleModuleAssignment.module_id).filter(RoleModuleAssignment.role_id == role_id).all()
    }
    for item in payload.permissions:
        existing = (
            db.query(RolePermission)
            .filter(
                RolePermission.role_id == role_id,
                RolePermission.module_function_id == item.module_function_id,
                RolePermission.permission_id == item.permission_id,
            )
            .first()
        )
        if existing:
            existing.granted = item.granted
        elif item.granted:
            db.add(
                RolePermission(
                    role_id=role_id,
                    module_function_id=item.module_function_id,
                    permission_id=item.permission_id,
                    granted=True,
                )
            )
        # Ensure module is assigned to role if permission granted
        if item.granted:
            fn = db.query(ModuleFunction).filter(ModuleFunction.id == item.module_function_id).first()
            if fn:
                if fn.module_id not in assigned_mods:
                    db.add(RoleModuleAssignment(role_id=role_id, module_id=fn.module_id, is_enabled=True))
                    assigned_mods.add(fn.module_id)
                mod = db.query(Module).filter(Module.id == fn.module_id).first()
                if mod and mod.parent_module_id and mod.parent_module_id not in assigned_mods:
                    db.add(RoleModuleAssignment(role_id=role_id, module_id=mod.parent_module_id, is_enabled=True))
                    assigned_mods.add(mod.parent_module_id)

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE_ROLE_PERMISSIONS",
        module="permission_management",
        record_id=role_id,
        record_type="role_permission",
        updated_values={"count": len(payload.permissions)},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"ok": True}


@router.get("/permissions")
def list_all_permissions(
    current_user: User = Depends(require_permission("permission_management", "view")),
    db: Session = Depends(get_db),
):
    perms = db.query(Permission).order_by(Permission.id).all()
    return [{"id": p.id, "code": p.code, "name": p.name, "description": p.description} for p in perms]


# --- Field Permissions ---

@router.get("/field-permissions")
def list_field_permissions(
    current_user: User = Depends(require_permission("permission_management", "view")),
    db: Session = Depends(get_db),
):
    rows = db.query(FieldPermission).all()
    return [
        {
            "id": fp.id,
            "module_id": fp.module_id,
            "entity_name": fp.entity_name,
            "field_name": fp.field_name,
            "role_id": fp.role_id,
            "user_id": fp.user_id,
            "can_view": fp.can_view,
            "can_edit": fp.can_edit,
        }
        for fp in rows
    ]


@router.post("/field-permissions")
def upsert_field_permission(
    payload: FieldPermissionItem,
    request: Request,
    current_user: User = Depends(require_permission("permission_management", "edit")),
    db: Session = Depends(get_db),
):
    fp = (
        db.query(FieldPermission)
        .filter(
            FieldPermission.module_id == payload.module_id,
            FieldPermission.entity_name == payload.entity_name,
            FieldPermission.field_name == payload.field_name,
            FieldPermission.role_id == payload.role_id,
            FieldPermission.user_id == payload.user_id,
        )
        .first()
    )
    if fp:
        fp.can_view = payload.can_view
        fp.can_edit = payload.can_edit
    else:
        fp = FieldPermission(**payload.model_dump())
        db.add(fp)
        db.flush()

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CONFIGURE_FIELD_PERMISSION",
        module="permission_management",
        record_id=fp.id,
        record_type="field_permission",
        updated_values=payload.model_dump(),
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": fp.id, **payload.model_dump()}


@router.delete("/field-permissions/{fp_id}")
def delete_field_permission(
    fp_id: int,
    current_user: User = Depends(require_permission("permission_management", "edit")),
    db: Session = Depends(get_db),
):
    fp = db.query(FieldPermission).filter(FieldPermission.id == fp_id).first()
    if not fp:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(fp)
    db.commit()
    return {"ok": True}


# --- Audit Logs & Login History (Immutable Read-Only) ---

@router.get("/audit-logs")
def list_audit_logs(
    module: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    user_id: Optional[int] = Query(None),
    limit: int = Query(100, le=500),
    current_user: User = Depends(require_permission("audit_logs", "view")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if module:
        q = q.filter(AuditLog.module == module)
    if action:
        q = q.filter(AuditLog.action == action)
    if user_id:
        q = q.filter(AuditLog.user_id == user_id)
    rows = q.order_by(AuditLog.timestamp.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "username": r.username,
            "action": r.action,
            "module": r.module,
            "record_id": r.record_id,
            "record_type": r.record_type,
            "timestamp": r.timestamp.isoformat() if r.timestamp else None,
            "previous_values": r.previous_values,
            "updated_values": r.updated_values,
            "ip_address": r.ip_address,
            "details": r.details,
        }
        for r in rows
    ]


@router.get("/login-history")
def list_login_history(
    limit: int = Query(100, le=500),
    current_user: User = Depends(require_permission("audit_logs", "view")),
    db: Session = Depends(get_db),
):
    rows = db.query(LoginHistory).order_by(LoginHistory.timestamp.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "username": r.username,
            "success": r.success,
            "ip_address": r.ip_address,
            "user_agent": r.user_agent,
            "failure_reason": r.failure_reason,
            "timestamp": r.timestamp.isoformat() if r.timestamp else None,
        }
        for r in rows
    ]


# --- System Settings ---

@router.get("/settings")
def list_system_settings(
    current_user: User = Depends(require_permission("system_settings", "view")),
    db: Session = Depends(get_db),
):
    rows = db.query(SystemSetting).order_by(SystemSetting.key).all()
    return [
        {"id": s.id, "key": s.key, "value": s.value, "description": s.description}
        for s in rows
    ]


@router.put("/settings")
def update_system_setting(
    payload: SystemSettingUpdate,
    request: Request,
    current_user: User = Depends(require_permission("system_settings", "edit")),
    db: Session = Depends(get_db),
):
    s = db.query(SystemSetting).filter(SystemSetting.key == payload.key).first()
    prev = s.value if s else None
    if s:
        s.value = payload.value
        if payload.description is not None:
            s.description = payload.description
        s.updated_by = current_user.id
    else:
        s = SystemSetting(
            key=payload.key,
            value=payload.value,
            description=payload.description,
            updated_by=current_user.id,
        )
        db.add(s)
        db.flush()

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE_SETTING",
        module="system_settings",
        record_id=s.id,
        record_type="system_setting",
        previous_values={"key": payload.key, "value": prev},
        updated_values={"key": payload.key, "value": payload.value},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": s.id, "key": s.key, "value": s.value, "description": s.description}
