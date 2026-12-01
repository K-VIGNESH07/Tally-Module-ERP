from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permission
from app.core.audit import record_audit_log
from app.core.database import get_db
from app.models.admin import (
    CustomModuleRecord,
    Module,
    ModuleDependency,
    ModuleFunction,
    Permission,
    Role,
    RoleModuleAssignment,
    RolePermission,
    User,
    UserModuleAssignment,
)
from app.schemas.admin import (
    CustomRecordCreate,
    CustomRecordUpdate,
    ModuleCreate,
    ModuleDependencyUpdate,
    ModuleFunctionCreate,
    ModuleFunctionUpdate,
    ModuleUpdate,
)
from app.services.permission_service import (
    get_field_permissions,
    get_user_navigation_and_permissions,
    has_function_permission,
)

router = APIRouter(prefix="/api/modules", tags=["Modules"])


@router.get("/navigation")
def get_navigation(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_user_navigation_and_permissions(db, current_user)


@router.get("/field-permissions")
def get_my_field_permissions(
    module_code: str,
    entity_name: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_field_permissions(db, current_user, module_code, entity_name)


@router.get("")
def list_all_modules(
    current_user: User = Depends(require_permission("module_management", "view")),
    db: Session = Depends(get_db),
):
    modules = db.query(Module).order_by(Module.nav_order, Module.id).all()
    result = []
    for m in modules:
        fns = (
            db.query(ModuleFunction)
            .filter(ModuleFunction.module_id == m.id)
            .order_by(ModuleFunction.nav_order, ModuleFunction.id)
            .all()
        )
        deps = db.query(ModuleDependency).filter(ModuleDependency.module_id == m.id).all()
        role_ids = [
            r.role_id
            for r in db.query(RoleModuleAssignment)
            .filter(RoleModuleAssignment.module_id == m.id, RoleModuleAssignment.is_enabled == True)
            .all()
        ]
        user_assigns = [
            {"user_id": u.user_id, "is_enabled": u.is_enabled}
            for u in db.query(UserModuleAssignment).filter(UserModuleAssignment.module_id == m.id).all()
        ]
        result.append(
            {
                "id": m.id,
                "code": m.code,
                "name": m.name,
                "description": m.description,
                "icon": m.icon,
                "route_path": m.route_path,
                "parent_module_id": m.parent_module_id,
                "nav_order": m.nav_order,
                "is_enabled": m.is_enabled,
                "is_custom": m.is_custom,
                "settings_json": m.settings_json or {},
                "functions": [
                    {
                        "id": fn.id,
                        "code": fn.code,
                        "name": fn.name,
                        "action_code": fn.action_code,
                        "description": fn.description,
                        "is_enabled": fn.is_enabled,
                        "nav_order": fn.nav_order,
                    }
                    for fn in fns
                ],
                "depends_on_module_ids": [d.depends_on_module_id for d in deps],
                "assigned_role_ids": role_ids,
                "user_assignments": user_assigns,
            }
        )
    return result


@router.post("")
def create_module(
    payload: ModuleCreate,
    request: Request,
    current_user: User = Depends(require_permission("module_management", "create")),
    db: Session = Depends(get_db),
):
    if db.query(Module).filter(Module.code == payload.code).first():
        raise HTTPException(status_code=400, detail="Module code already exists")

    route = payload.route_path or f"/custom/{payload.code}"
    mod = Module(
        code=payload.code,
        name=payload.name,
        description=payload.description,
        icon=payload.icon,
        route_path=route,
        parent_module_id=payload.parent_module_id,
        nav_order=payload.nav_order,
        is_enabled=payload.is_enabled,
        is_custom=True,
        settings_json=payload.settings_json or {},
    )
    db.add(mod)
    db.flush()

    default_actions = ["view", "create", "edit", "delete", "export"]
    fns_to_create = payload.functions or [
        {"code": f"{act}_{mod.code}", "name": f"{act.capitalize()} {mod.name}", "action_code": act}
        for act in default_actions
    ]
    perm_map = {p.code: p.id for p in db.query(Permission).all()}
    admin_role = db.query(Role).filter(Role.code == "administrator").first()

    created_fns = []
    for idx, fdef in enumerate(fns_to_create):
        fn = ModuleFunction(
            module_id=mod.id,
            code=fdef["code"],
            name=fdef["name"],
            action_code=fdef["action_code"],
            description=fdef.get("description"),
            is_enabled=True,
            nav_order=(idx + 1) * 10,
        )
        db.add(fn)
        db.flush()
        created_fns.append(fn)
        if admin_role and fn.action_code in perm_map:
            db.add(
                RolePermission(
                    role_id=admin_role.id,
                    module_function_id=fn.id,
                    permission_id=perm_map[fn.action_code],
                    granted=True,
                )
            )

    if admin_role:
        db.add(RoleModuleAssignment(role_id=admin_role.id, module_id=mod.id, is_enabled=True))

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="module_management",
        record_id=mod.id,
        record_type="module",
        updated_values={"code": mod.code, "name": mod.name},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": mod.id, "code": mod.code, "name": mod.name, "route_path": mod.route_path}


@router.put("/{module_id}")
def update_module(
    module_id: int,
    payload: ModuleUpdate,
    request: Request,
    current_user: User = Depends(require_permission("module_management", "edit")),
    db: Session = Depends(get_db),
):
    mod = db.query(Module).filter(Module.id == module_id).first()
    if not mod:
        raise HTTPException(status_code=404, detail="Module not found")

    prev = {"name": mod.name, "is_enabled": mod.is_enabled, "nav_order": mod.nav_order}
    for field in ["name", "description", "icon", "route_path", "parent_module_id", "nav_order", "is_enabled", "settings_json"]:
        val = getattr(payload, field)
        if val is not None:
            setattr(mod, field, val)

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE",
        module="module_management",
        record_id=mod.id,
        record_type="module",
        previous_values=prev,
        updated_values={"name": mod.name, "is_enabled": mod.is_enabled, "nav_order": mod.nav_order},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": mod.id, "code": mod.code, "name": mod.name, "is_enabled": mod.is_enabled}


@router.put("/{module_id}/dependencies")
def update_module_dependencies(
    module_id: int,
    payload: ModuleDependencyUpdate,
    request: Request,
    current_user: User = Depends(require_permission("module_management", "configure")),
    db: Session = Depends(get_db),
):
    mod = db.query(Module).filter(Module.id == module_id).first()
    if not mod:
        raise HTTPException(status_code=404, detail="Module not found")

    db.query(ModuleDependency).filter(ModuleDependency.module_id == module_id).delete()
    for dep_id in payload.depends_on_module_ids:
        if dep_id == module_id:
            continue
        db.add(ModuleDependency(module_id=module_id, depends_on_module_id=dep_id, is_required=True))

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CONFIGURE",
        module="module_management",
        record_id=module_id,
        record_type="module_dependencies",
        updated_values={"depends_on_module_ids": payload.depends_on_module_ids},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"ok": True}


@router.post("/{module_id}/functions")
def add_module_function(
    module_id: int,
    payload: ModuleFunctionCreate,
    request: Request,
    current_user: User = Depends(require_permission("module_management", "edit")),
    db: Session = Depends(get_db),
):
    mod = db.query(Module).filter(Module.id == module_id).first()
    if not mod:
        raise HTTPException(status_code=404, detail="Module not found")
    if (
        db.query(ModuleFunction)
        .filter(ModuleFunction.module_id == module_id, ModuleFunction.code == payload.code)
        .first()
    ):
        raise HTTPException(status_code=400, detail="Function code already exists in module")

    fn = ModuleFunction(
        module_id=module_id,
        code=payload.code,
        name=payload.name,
        action_code=payload.action_code,
        description=payload.description,
        is_enabled=payload.is_enabled,
        nav_order=payload.nav_order,
    )
    db.add(fn)
    db.flush()

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="module_management",
        record_id=fn.id,
        record_type="module_function",
        updated_values={"module_id": module_id, "code": fn.code, "action_code": fn.action_code},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": fn.id, "code": fn.code, "name": fn.name, "action_code": fn.action_code, "is_enabled": fn.is_enabled}


@router.put("/{module_id}/functions/{function_id}")
def update_module_function(
    module_id: int,
    function_id: int,
    payload: ModuleFunctionUpdate,
    request: Request,
    current_user: User = Depends(require_permission("module_management", "edit")),
    db: Session = Depends(get_db),
):
    fn = (
        db.query(ModuleFunction)
        .filter(ModuleFunction.id == function_id, ModuleFunction.module_id == module_id)
        .first()
    )
    if not fn:
        raise HTTPException(status_code=404, detail="Module function not found")

    prev = {"name": fn.name, "is_enabled": fn.is_enabled}
    for field in ["name", "action_code", "description", "is_enabled", "nav_order"]:
        val = getattr(payload, field)
        if val is not None:
            setattr(fn, field, val)

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE",
        module="module_management",
        record_id=fn.id,
        record_type="module_function",
        previous_values=prev,
        updated_values={"name": fn.name, "is_enabled": fn.is_enabled},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": fn.id, "code": fn.code, "name": fn.name, "is_enabled": fn.is_enabled}


@router.delete("/{module_id}/functions/{function_id}")
def delete_module_function(
    module_id: int,
    function_id: int,
    request: Request,
    current_user: User = Depends(require_permission("module_management", "delete")),
    db: Session = Depends(get_db),
):
    fn = (
        db.query(ModuleFunction)
        .filter(ModuleFunction.id == function_id, ModuleFunction.module_id == module_id)
        .first()
    )
    if not fn:
        raise HTTPException(status_code=404, detail="Module function not found")
    code = fn.code
    db.delete(fn)
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="DELETE",
        module="module_management",
        record_id=function_id,
        record_type="module_function",
        previous_values={"code": code},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"ok": True}


# --- Dynamic Custom Module Records (Allows newly created modules to have real CRUD immediately) ---

def _require_custom_perm(db: Session, user: User, module_code: str, action: str) -> Module:
    mod = db.query(Module).filter(Module.code == module_code).first()
    if not mod:
        raise HTTPException(status_code=404, detail="Module not found")
    fn = (
        db.query(ModuleFunction)
        .filter(ModuleFunction.module_id == mod.id, ModuleFunction.action_code == action)
        .first()
    )
    if not fn or not has_function_permission(db, user, module_code, fn.code, action):
        raise HTTPException(status_code=403, detail=f"Permission denied: {module_code}.{action}")
    return mod


@router.get("/custom/{module_code}/records")
def list_custom_records(
    module_code: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mod = _require_custom_perm(db, current_user, module_code, "view")
    rows = (
        db.query(CustomModuleRecord)
        .filter(CustomModuleRecord.module_id == mod.id, CustomModuleRecord.is_archived == False)
        .order_by(CustomModuleRecord.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "title": r.title,
            "data_json": r.data_json or {},
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/custom/{module_code}/records")
def create_custom_record(
    module_code: str,
    payload: CustomRecordCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mod = _require_custom_perm(db, current_user, module_code, "create")
    rec = CustomModuleRecord(
        module_id=mod.id,
        title=payload.title,
        data_json=payload.data_json,
        status=payload.status,
        created_by=current_user.id,
    )
    db.add(rec)
    db.flush()
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module=module_code,
        record_id=rec.id,
        record_type="custom_module_record",
        updated_values={"title": rec.title, "status": rec.status},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": rec.id, "title": rec.title, "status": rec.status, "data_json": rec.data_json}


@router.put("/custom/{module_code}/records/{record_id}")
def update_custom_record(
    module_code: str,
    record_id: int,
    payload: CustomRecordUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mod = _require_custom_perm(db, current_user, module_code, "edit")
    rec = (
        db.query(CustomModuleRecord)
        .filter(CustomModuleRecord.id == record_id, CustomModuleRecord.module_id == mod.id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Record not found")
    if payload.title is not None:
        rec.title = payload.title
    if payload.data_json is not None:
        rec.data_json = payload.data_json
    if payload.status is not None:
        rec.status = payload.status
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE",
        module=module_code,
        record_id=rec.id,
        record_type="custom_module_record",
        updated_values={"title": rec.title, "status": rec.status},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": rec.id, "title": rec.title, "status": rec.status, "data_json": rec.data_json}


@router.delete("/custom/{module_code}/records/{record_id}")
def archive_custom_record(
    module_code: str,
    record_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mod = _require_custom_perm(db, current_user, module_code, "delete")
    rec = (
        db.query(CustomModuleRecord)
        .filter(CustomModuleRecord.id == record_id, CustomModuleRecord.module_id == mod.id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Record not found")
    rec.is_archived = True
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="ARCHIVE",
        module=module_code,
        record_id=rec.id,
        record_type="custom_module_record",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"ok": True}
