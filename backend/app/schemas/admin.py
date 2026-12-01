from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]


class RoleBase(BaseModel):
    name: str
    code: str
    description: Optional[str] = None
    is_active: bool = True


class RoleCreate(RoleBase):
    pass


class RoleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None


class UserCreate(BaseModel):
    username: str
    email: str
    full_name: str
    password: str
    is_active: bool = True
    is_superuser: bool = False
    branch_name: Optional[str] = None
    financial_access_scope: Optional[Dict[str, Any]] = None
    role_ids: List[int] = Field(default_factory=list)
    godown_ids: List[int] = Field(default_factory=list)


class UserUpdate(BaseModel):
    email: Optional[str] = None
    full_name: Optional[str] = None
    is_active: Optional[bool] = None
    is_superuser: Optional[bool] = None
    branch_name: Optional[str] = None
    financial_access_scope: Optional[Dict[str, Any]] = None
    role_ids: Optional[List[int]] = None
    godown_ids: Optional[List[int]] = None


class ResetPasswordRequest(BaseModel):
    new_password: str


class ModuleCreate(BaseModel):
    code: str
    name: str
    description: Optional[str] = None
    icon: str = "Box"
    route_path: Optional[str] = None
    parent_module_id: Optional[int] = None
    nav_order: int = 100
    is_enabled: bool = True
    settings_json: Optional[Dict[str, Any]] = None
    functions: Optional[List[Dict[str, str]]] = None


class ModuleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    icon: Optional[str] = None
    route_path: Optional[str] = None
    parent_module_id: Optional[int] = None
    nav_order: Optional[int] = None
    is_enabled: Optional[bool] = None
    settings_json: Optional[Dict[str, Any]] = None


class ModuleFunctionCreate(BaseModel):
    code: str
    name: str
    action_code: str
    description: Optional[str] = None
    is_enabled: bool = True
    nav_order: int = 10


class ModuleFunctionUpdate(BaseModel):
    name: Optional[str] = None
    action_code: Optional[str] = None
    description: Optional[str] = None
    is_enabled: Optional[bool] = None
    nav_order: Optional[int] = None


class ModuleDependencyUpdate(BaseModel):
    depends_on_module_ids: List[int]


class RoleModuleAssignmentUpdate(BaseModel):
    module_ids: List[int]


class UserModuleAssignmentItem(BaseModel):
    module_id: int
    is_enabled: bool


class UserModuleAssignmentsUpdate(BaseModel):
    assignments: List[UserModuleAssignmentItem]


class RolePermissionItem(BaseModel):
    module_function_id: int
    permission_id: int
    granted: bool


class RolePermissionsBulkUpdate(BaseModel):
    permissions: List[RolePermissionItem]


class UserPermissionOverrideItem(BaseModel):
    module_function_id: int
    permission_id: int
    effect: Optional[str] = None  # allow | deny | None (remove override)


class UserPermissionsBulkUpdate(BaseModel):
    overrides: List[UserPermissionOverrideItem]


class FieldPermissionItem(BaseModel):
    module_id: int
    entity_name: str
    field_name: str
    role_id: Optional[int] = None
    user_id: Optional[int] = None
    can_view: bool = True
    can_edit: bool = True


class CustomRecordCreate(BaseModel):
    title: str
    data_json: Dict[str, Any] = Field(default_factory=dict)
    status: str = "draft"


class CustomRecordUpdate(BaseModel):
    title: Optional[str] = None
    data_json: Optional[Dict[str, Any]] = None
    status: Optional[str] = None


class SystemSettingUpdate(BaseModel):
    key: str
    value: str
    description: Optional[str] = None
