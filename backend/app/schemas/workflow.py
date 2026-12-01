from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel


class ApprovalStepInput(BaseModel):
    step_order: int
    step_name: str
    required_role_id: Optional[int] = None
    required_user_id: Optional[int] = None
    can_post: bool = True
    max_approval_limit: Optional[Decimal] = None


class ApprovalWorkflowCreate(BaseModel):
    name: str
    module_code: str
    document_type: str
    min_amount: Decimal = Decimal("0.00")
    max_amount: Optional[Decimal] = None
    levels_required: int = 1
    allow_self_approval: bool = False
    is_active: bool = True
    steps: List[ApprovalStepInput]


class ApprovalWorkflowUpdate(BaseModel):
    name: Optional[str] = None
    min_amount: Optional[Decimal] = None
    max_amount: Optional[Decimal] = None
    levels_required: Optional[int] = None
    allow_self_approval: Optional[bool] = None
    is_active: Optional[bool] = None
    steps: Optional[List[ApprovalStepInput]] = None


class ApprovalActionInput(BaseModel):
    action: str  # approve | reject
    comments: Optional[str] = None
