from typing import Dict, List, Optional, Set
from sqlalchemy.orm import Session

from app.models.admin import (
    FieldPermission,
    Module,
    ModuleDependency,
    ModuleFunction,
    Permission,
    RoleModuleAssignment,
    RolePermission,
    User,
    UserModuleAssignment,
    UserPermissionOverride,
    UserRole,
)
from app.models.inventory import UserGodownAssignment


def get_user_active_role_ids(db: Session, user: User) -> List[int]:
    rows = (
        db.query(UserRole.role_id)
        .filter(UserRole.user_id == user.id)
        .all()
    )
    return [r[0] for r in rows]


def is_module_globally_active(db: Session, module: Module, visited: Optional[Set[int]] = None) -> bool:
    if not module or not module.is_enabled:
        return False
    visited = visited or set()
    if module.id in visited:
        return True
    visited.add(module.id)

    if module.parent_module_id:
        parent = db.query(Module).filter(Module.id == module.parent_module_id).first()
        if parent and not is_module_globally_active(db, parent, visited):
            return False

    deps = (
        db.query(ModuleDependency)
        .filter(ModuleDependency.module_id == module.id, ModuleDependency.is_required == True)
        .all()
    )
    for dep in deps:
        dep_mod = db.query(Module).filter(Module.id == dep.depends_on_module_id).first()
        if not dep_mod or not is_module_globally_active(db, dep_mod, visited):
            return False

    return True


def is_module_accessible(db: Session, user: User, module: Module) -> bool:
    if not is_module_globally_active(db, module):
        return False

    if user.is_superuser:
        return True

    # Check parent module user override if parent exists
    if module.parent_module_id:
        parent_user_assign = (
            db.query(UserModuleAssignment)
            .filter(
                UserModuleAssignment.user_id == user.id,
                UserModuleAssignment.module_id == module.parent_module_id,
            )
            .first()
        )
        if parent_user_assign is not None and not parent_user_assign.is_enabled:
            return False

    # User-level module assignment takes highest precedence
    user_assign = (
        db.query(UserModuleAssignment)
        .filter(UserModuleAssignment.user_id == user.id, UserModuleAssignment.module_id == module.id)
        .first()
    )
    if user_assign is not None:
        return bool(user_assign.is_enabled)

    # Otherwise check role-level assignments
    role_ids = get_user_active_role_ids(db, user)
    if not role_ids:
        return False

    role_assign = (
        db.query(RoleModuleAssignment)
        .filter(
            RoleModuleAssignment.role_id.in_(role_ids),
            RoleModuleAssignment.module_id == module.id,
            RoleModuleAssignment.is_enabled == True,
        )
        .first()
    )
    if role_assign is not None:
        return True

    # Also allow parent module if any child module is accessible to this user
    children = db.query(Module).filter(Module.parent_module_id == module.id).all()
    for child in children:
        if is_module_accessible(db, user, child):
            return True

    return False


def check_module_access_by_code(db: Session, user: User, module_code: str) -> bool:
    module = db.query(Module).filter(Module.code == module_code).first()
    if not module:
        return False
    return is_module_accessible(db, user, module)


def has_function_permission(
    db: Session,
    user: User,
    module_code: str,
    function_code: str,
    action_code: str,
) -> bool:
    module = db.query(Module).filter(Module.code == module_code).first()
    if not module:
        return False

    if not is_module_accessible(db, user, module):
        return False

    fn = (
        db.query(ModuleFunction)
        .filter(ModuleFunction.module_id == module.id, ModuleFunction.code == function_code)
        .first()
    )
    if not fn or not fn.is_enabled:
        return False

    if user.is_superuser:
        return True

    perm = db.query(Permission).filter(Permission.code == action_code).first()
    if not perm:
        return False

    # 1. User-specific override
    override = (
        db.query(UserPermissionOverride)
        .filter(
            UserPermissionOverride.user_id == user.id,
            UserPermissionOverride.module_function_id == fn.id,
            UserPermissionOverride.permission_id == perm.id,
        )
        .first()
    )
    if override is not None:
        return override.effect == "allow"

    # 2. Role-level permission
    role_ids = get_user_active_role_ids(db, user)
    if not role_ids:
        return False

    rp = (
        db.query(RolePermission)
        .filter(
            RolePermission.role_id.in_(role_ids),
            RolePermission.module_function_id == fn.id,
            RolePermission.permission_id == perm.id,
            RolePermission.granted == True,
        )
        .first()
    )
    return rp is not None


def get_user_navigation_and_permissions(db: Session, user: User) -> Dict:
    modules = db.query(Module).order_by(Module.nav_order, Module.id).all()
    role_ids = get_user_active_role_ids(db, user)
    all_perms = {p.id: p.code for p in db.query(Permission).all()}

    # Preload overrides & role perms for fast lookup
    user_overrides = {
        (o.module_function_id, o.permission_id): o.effect
        for o in db.query(UserPermissionOverride).filter(UserPermissionOverride.user_id == user.id).all()
    }
    role_perms_set = set()
    if role_ids:
        for rp in db.query(RolePermission).filter(RolePermission.role_id.in_(role_ids), RolePermission.granted == True).all():
            role_perms_set.add((rp.module_function_id, rp.permission_id))

    accessible_modules = []
    permissions_map: Dict[str, Dict[str, List[str]]] = {}

    for mod in modules:
        if not is_module_accessible(db, user, mod):
            continue

        fn_list = (
            db.query(ModuleFunction)
            .filter(ModuleFunction.module_id == mod.id, ModuleFunction.is_enabled == True)
            .order_by(ModuleFunction.nav_order, ModuleFunction.id)
            .all()
        )
        mod_perms: Dict[str, List[str]] = {}
        for fn in fn_list:
            granted_actions: List[str] = []
            if user.is_superuser:
                granted_actions = list(all_perms.values())
            else:
                for pid, pcode in all_perms.items():
                    ov = user_overrides.get((fn.id, pid))
                    if ov == "allow":
                        granted_actions.append(pcode)
                    elif ov == "deny":
                        continue
                    elif (fn.id, pid) in role_perms_set:
                        granted_actions.append(pcode)
            mod_perms[fn.code] = granted_actions

        permissions_map[mod.code] = mod_perms
        accessible_modules.append(
            {
                "id": mod.id,
                "code": mod.code,
                "name": mod.name,
                "description": mod.description,
                "icon": mod.icon,
                "route_path": mod.route_path,
                "parent_module_id": mod.parent_module_id,
                "nav_order": mod.nav_order,
                "is_enabled": mod.is_enabled,
                "is_custom": mod.is_custom,
                "settings_json": mod.settings_json or {},
                "functions": [
                    {
                        "id": fn.id,
                        "code": fn.code,
                        "name": fn.name,
                        "action_code": fn.action_code,
                        "is_enabled": fn.is_enabled,
                        "granted_actions": mod_perms.get(fn.code, []),
                    }
                    for fn in fn_list
                ],
            }
        )

    return {
        "modules": accessible_modules,
        "permissions": permissions_map,
    }


def get_allowed_godown_ids(db: Session, user: User) -> Optional[List[int]]:
    """Returns None if unrestricted, or a list of allowed godown IDs."""
    if user.is_superuser:
        return None
    assignments = (
        db.query(UserGodownAssignment)
        .filter(UserGodownAssignment.user_id == user.id)
        .all()
    )
    scope = user.financial_access_scope or {}
    if assignments:
        return [a.godown_id for a in assignments]
    if scope.get("restrict_to_assigned_godowns"):
        return []
    return None


def check_godown_access(db: Session, user: User, godown_id: Optional[int]) -> bool:
    if godown_id is None:
        return True
    allowed = get_allowed_godown_ids(db, user)
    if allowed is None:
        return True
    return godown_id in allowed


def get_field_permissions(
    db: Session,
    user: User,
    module_code: str,
    entity_name: str,
) -> Dict[str, Dict[str, bool]]:
    if user.is_superuser:
        return {}
    module = db.query(Module).filter(Module.code == module_code).first()
    if not module:
        return {}
    result: Dict[str, Dict[str, bool]] = {}
    role_ids = get_user_active_role_ids(db, user)
    if role_ids:
        role_fps = (
            db.query(FieldPermission)
            .filter(
                FieldPermission.module_id == module.id,
                FieldPermission.entity_name == entity_name,
                FieldPermission.role_id.in_(role_ids),
            )
            .all()
        )
        for fp in role_fps:
            existing = result.get(fp.field_name)
            if existing is None:
                result[fp.field_name] = {"can_view": fp.can_view, "can_edit": fp.can_edit}
            else:
                existing["can_view"] = existing["can_view"] or fp.can_view
                existing["can_edit"] = existing["can_edit"] or fp.can_edit

    user_fps = (
        db.query(FieldPermission)
        .filter(
            FieldPermission.module_id == module.id,
            FieldPermission.entity_name == entity_name,
            FieldPermission.user_id == user.id,
        )
        .all()
    )
    for fp in user_fps:
        result[fp.field_name] = {"can_view": fp.can_view, "can_edit": fp.can_edit}

    return result
