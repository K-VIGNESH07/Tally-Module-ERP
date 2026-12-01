from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permission
from app.core.audit import record_audit_log
from app.core.database import get_db
from app.models.accounting import Voucher
from app.models.admin import User, UserRole
from app.models.operations import PurchaseInvoice, SalesInvoice
from app.models.workflow import ApprovalRequest, ApprovalStep, ApprovalWorkflow
from app.schemas.workflow import (
    ApprovalActionInput,
    ApprovalWorkflowCreate,
    ApprovalWorkflowUpdate,
)
from app.services.accounting_service import d2, post_voucher
from app.services.operations_service import post_purchase_invoice, post_sales_invoice
from app.services.permission_service import has_function_permission
from app.services.workflow_service import process_approval_action

router = APIRouter(prefix="/api/workflows", tags=["Workflows"])


@router.get("")
def list_workflows(
    current_user: User = Depends(require_permission("workflow_management", "view")),
    db: Session = Depends(get_db),
):
    rows = db.query(ApprovalWorkflow).order_by(ApprovalWorkflow.id).all()
    return [
        {
            "id": w.id,
            "name": w.name,
            "module_code": w.module_code,
            "document_type": w.document_type,
            "min_amount": float(w.min_amount),
            "max_amount": float(w.max_amount) if w.max_amount is not None else None,
            "levels_required": w.levels_required,
            "allow_self_approval": w.allow_self_approval,
            "is_active": w.is_active,
            "steps": [
                {
                    "id": s.id,
                    "step_order": s.step_order,
                    "step_name": s.step_name,
                    "required_role_id": s.required_role_id,
                    "required_role_name": s.required_role.name if s.required_role else None,
                    "required_user_id": s.required_user_id,
                    "can_post": s.can_post,
                    "max_approval_limit": float(s.max_approval_limit) if s.max_approval_limit is not None else None,
                }
                for s in w.steps
            ],
        }
        for w in rows
    ]


@router.post("")
def create_workflow(
    payload: ApprovalWorkflowCreate,
    request: Request,
    current_user: User = Depends(require_permission("workflow_management", "create")),
    db: Session = Depends(get_db),
):
    wf = ApprovalWorkflow(
        name=payload.name,
        module_code=payload.module_code,
        document_type=payload.document_type,
        min_amount=d2(payload.min_amount),
        max_amount=d2(payload.max_amount) if payload.max_amount is not None else None,
        levels_required=len(payload.steps) or payload.levels_required,
        allow_self_approval=payload.allow_self_approval,
        is_active=payload.is_active,
    )
    db.add(wf)
    db.flush()
    for s in payload.steps:
        db.add(
            ApprovalStep(
                workflow_id=wf.id,
                step_order=s.step_order,
                step_name=s.step_name,
                required_role_id=s.required_role_id,
                required_user_id=s.required_user_id,
                can_post=s.can_post,
                max_approval_limit=d2(s.max_approval_limit) if s.max_approval_limit is not None else None,
            )
        )
    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="CREATE",
        module="workflow_management",
        record_id=wf.id,
        record_type="approval_workflow",
        updated_values={"name": wf.name, "document_type": wf.document_type},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": wf.id, "name": wf.name}


@router.put("/{workflow_id}")
def update_workflow(
    workflow_id: int,
    payload: ApprovalWorkflowUpdate,
    request: Request,
    current_user: User = Depends(require_permission("workflow_management", "edit")),
    db: Session = Depends(get_db),
):
    wf = db.query(ApprovalWorkflow).filter(ApprovalWorkflow.id == workflow_id).first()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")

    if payload.name is not None:
        wf.name = payload.name
    if payload.min_amount is not None:
        wf.min_amount = d2(payload.min_amount)
    if payload.max_amount is not None:
        wf.max_amount = d2(payload.max_amount)
    if payload.levels_required is not None:
        wf.levels_required = payload.levels_required
    if payload.allow_self_approval is not None:
        wf.allow_self_approval = payload.allow_self_approval
    if payload.is_active is not None:
        wf.is_active = payload.is_active

    if payload.steps is not None:
        db.query(ApprovalStep).filter(ApprovalStep.workflow_id == wf.id).delete()
        for s in payload.steps:
            db.add(
                ApprovalStep(
                    workflow_id=wf.id,
                    step_order=s.step_order,
                    step_name=s.step_name,
                    required_role_id=s.required_role_id,
                    required_user_id=s.required_user_id,
                    can_post=s.can_post,
                    max_approval_limit=d2(s.max_approval_limit) if s.max_approval_limit is not None else None,
                )
            )
        wf.levels_required = len(payload.steps)

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="UPDATE",
        module="workflow_management",
        record_id=wf.id,
        record_type="approval_workflow",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": wf.id, "name": wf.name}


@router.delete("/{workflow_id}")
def delete_workflow(
    workflow_id: int,
    current_user: User = Depends(require_permission("workflow_management", "delete")),
    db: Session = Depends(get_db),
):
    wf = db.query(ApprovalWorkflow).filter(ApprovalWorkflow.id == workflow_id).first()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    if db.query(ApprovalRequest).filter(ApprovalRequest.workflow_id == workflow_id).first():
        wf.is_active = False
    else:
        db.delete(wf)
    db.commit()
    return {"ok": True}


# --- Approval Inbox ---

@router.get("/requests")
def list_approval_requests(
    status: str = "pending",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Accessible if user has workflows.view or any module approve permission
    rows = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.status == status)
        .order_by(ApprovalRequest.created_at.desc())
        .all()
    )
    user_role_ids = {r[0] for r in db.query(UserRole.role_id).filter(UserRole.user_id == current_user.id).all()}
    result = []
    for req in rows:
        wf = db.query(ApprovalWorkflow).filter(ApprovalWorkflow.id == req.workflow_id).first()
        current_step_obj = (
            db.query(ApprovalStep)
            .filter(ApprovalStep.workflow_id == req.workflow_id, ApprovalStep.step_order == req.current_step)
            .first()
        )
        can_act = current_user.is_superuser
        if current_step_obj and not can_act:
            role_ok = not current_step_obj.required_role_id or current_step_obj.required_role_id in user_role_ids
            user_ok = not current_step_obj.required_user_id or current_step_obj.required_user_id == current_user.id
            self_ok = bool(wf and wf.allow_self_approval) or req.requested_by != current_user.id
            can_act = role_ok and user_ok and self_ok

        requester = db.query(User).filter(User.id == req.requested_by).first() if req.requested_by else None
        result.append(
            {
                "id": req.id,
                "workflow_name": wf.name if wf else "",
                "module_code": req.module_code,
                "document_type": req.document_type,
                "document_id": req.document_id,
                "document_number": req.document_number,
                "amount": float(req.amount),
                "current_step": req.current_step,
                "total_steps": req.total_steps,
                "current_step_name": current_step_obj.step_name if current_step_obj else "",
                "status": req.status,
                "requested_by_name": requester.full_name if requester else "System",
                "can_act": can_act,
                "created_at": req.created_at.isoformat() if req.created_at else None,
                "history": [
                    {
                        "step_order": h.step_order,
                        "action": h.action,
                        "action_by": h.action_by,
                        "comments": h.comments,
                        "action_at": h.action_at.isoformat() if h.action_at else None,
                    }
                    for h in req.history
                ],
            }
        )
    return result


@router.post("/requests/{request_id}/action")
def act_on_approval_request(
    request_id: int,
    payload: ApprovalActionInput,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = db.query(ApprovalRequest).filter(ApprovalRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found")

    action_perm = "approve" if payload.action == "approve" else "reject"
    has_doc_perm = has_function_permission(
        db, current_user, req.module_code, f"{action_perm}_{req.module_code}", action_perm
    )
    has_wf_perm = has_function_permission(
        db, current_user, "workflows", f"{action_perm}_workflows", action_perm
    )
    if not (has_doc_perm or has_wf_perm):
        raise HTTPException(status_code=403, detail=f"Permission denied to {action_perm} this request")

    ip = get_client_ip(request)
    res = process_approval_action(
        db, req=req, user=current_user, action=payload.action, comments=payload.comments, ip_address=ip
    )

    # Propagate state to underlying document
    if req.document_type == "voucher":
        v = db.query(Voucher).filter(Voucher.id == req.document_id).first()
        if v:
            if res["status"] == "rejected":
                v.status = "rejected"
            elif res["fully_approved"]:
                v.status = "approved"
                v.approved_by = current_user.id
                if res["should_post"]:
                    post_voucher(db, v, current_user.id, current_user.username, ip)
    elif req.document_type == "purchase_invoice":
        inv = db.query(PurchaseInvoice).filter(PurchaseInvoice.id == req.document_id).first()
        if inv:
            if res["status"] == "rejected":
                inv.status = "rejected"
            elif res["fully_approved"]:
                inv.status = "approved"
                if res["should_post"]:
                    post_purchase_invoice(db, inv, current_user, ip)
    elif req.document_type == "sales_invoice":
        inv = db.query(SalesInvoice).filter(SalesInvoice.id == req.document_id).first()
        if inv:
            if res["status"] == "rejected":
                inv.status = "rejected"
            elif res["fully_approved"]:
                inv.status = "approved"
                if res["should_post"]:
                    post_sales_invoice(db, inv, current_user, ip)

    db.commit()
    return {"request_id": req.id, **res}
