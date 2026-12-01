from decimal import Decimal
from typing import Optional
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.models.admin import Notification, SystemSetting, User, UserRole
from app.models.workflow import (
    ApprovalHistory,
    ApprovalRequest,
    ApprovalStep,
    ApprovalWorkflow,
)
from app.services.accounting_service import d2


def is_maker_checker_enabled(db: Session) -> bool:
    s = db.query(SystemSetting).filter(SystemSetting.key == "enable_maker_checker").first()
    if not s:
        return True
    return str(s.value).lower() in ("true", "1", "yes")


def find_matching_workflow(
    db: Session,
    module_code: str,
    document_type: str,
    amount: Decimal,
) -> Optional[ApprovalWorkflow]:
    if not is_maker_checker_enabled(db):
        return None
    amt = d2(amount)
    workflows = (
        db.query(ApprovalWorkflow)
        .filter(
            ApprovalWorkflow.module_code == module_code,
            ApprovalWorkflow.document_type == document_type,
            ApprovalWorkflow.is_active == True,
        )
        .order_by(ApprovalWorkflow.levels_required.desc(), ApprovalWorkflow.min_amount.desc())
        .all()
    )
    for wf in workflows:
        min_a = d2(wf.min_amount)
        if amt >= min_a and (wf.max_amount is None or amt <= d2(wf.max_amount)):
            return wf
    return None


def _notify_step_approvers(db: Session, step: ApprovalStep, req: ApprovalRequest) -> None:
    user_ids = set()
    if step.required_user_id:
        user_ids.add(step.required_user_id)
    if step.required_role_id:
        rows = db.query(UserRole.user_id).filter(UserRole.role_id == step.required_role_id).all()
        for r in rows:
            user_ids.add(r[0])

    for uid in user_ids:
        db.add(
            Notification(
                user_id=uid,
                title=f"Approval Needed: {req.document_number}",
                message=f"{req.document_type.replace('_', ' ').title()} ({req.document_number}) for ₹{req.amount} requires your approval at Step {step.step_order} ({step.step_name}).",
                link="/approvals",
                category="approval",
            )
        )


def submit_for_approval(
    db: Session,
    *,
    workflow: ApprovalWorkflow,
    module_code: str,
    document_type: str,
    document_id: int,
    document_number: str,
    amount: Decimal,
    requested_by: int,
) -> ApprovalRequest:
    existing = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.document_type == document_type,
            ApprovalRequest.document_id == document_id,
            ApprovalRequest.status == "pending",
        )
        .first()
    )
    if existing:
        return existing

    steps = (
        db.query(ApprovalStep)
        .filter(ApprovalStep.workflow_id == workflow.id)
        .order_by(ApprovalStep.step_order)
        .all()
    )
    total_steps = len(steps) if steps else workflow.levels_required
    req = ApprovalRequest(
        workflow_id=workflow.id,
        module_code=module_code,
        document_type=document_type,
        document_id=document_id,
        document_number=document_number,
        amount=d2(amount),
        current_step=1,
        total_steps=total_steps,
        status="pending",
        requested_by=requested_by,
    )
    db.add(req)
    db.flush()

    db.add(
        ApprovalHistory(
            request_id=req.id,
            step_order=0,
            action="submitted",
            action_by=requested_by,
            comments="Submitted for approval",
        )
    )
    if steps:
        _notify_step_approvers(db, steps[0], req)
    db.flush()
    return req


def process_approval_action(
    db: Session,
    *,
    req: ApprovalRequest,
    user: User,
    action: str,
    comments: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> dict:
    if req.status != "pending":
        raise HTTPException(status_code=400, detail=f"Approval request is already '{req.status}'")

    wf = db.query(ApprovalWorkflow).filter(ApprovalWorkflow.id == req.workflow_id).first()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow configuration not found")

    if not wf.allow_self_approval and req.requested_by == user.id:
        raise HTTPException(
            status_code=403,
            detail="Self-approval is disabled for this workflow. Another authorized user must approve.",
        )

    steps = (
        db.query(ApprovalStep)
        .filter(ApprovalStep.workflow_id == wf.id)
        .order_by(ApprovalStep.step_order)
        .all()
    )
    current_step_obj = next((s for s in steps if s.step_order == req.current_step), None)

    user_role_ids = [r[0] for r in db.query(UserRole.role_id).filter(UserRole.user_id == user.id).all()]
    if current_step_obj and not user.is_superuser:
        if current_step_obj.required_user_id and current_step_obj.required_user_id != user.id:
            raise HTTPException(status_code=403, detail="You are not the designated approver for this step")
        if current_step_obj.required_role_id and current_step_obj.required_role_id not in user_role_ids:
            raise HTTPException(status_code=403, detail="Your role is not authorized for this approval step")
        if current_step_obj.max_approval_limit is not None and d2(req.amount) > d2(current_step_obj.max_approval_limit):
            raise HTTPException(
                status_code=403,
                detail=f"Amount ₹{req.amount} exceeds your step approval limit of ₹{current_step_obj.max_approval_limit}",
            )

    if action == "reject":
        req.status = "rejected"
        db.add(
            ApprovalHistory(
                request_id=req.id,
                step_order=req.current_step,
                action="rejected",
                action_by=user.id,
                comments=comments,
            )
        )
        if req.requested_by:
            db.add(
                Notification(
                    user_id=req.requested_by,
                    title=f"Rejected: {req.document_number}",
                    message=f"Your {req.document_type.replace('_', ' ')} ({req.document_number}) was rejected by {user.full_name}. Reason: {comments or 'None'}",
                    category="warning",
                )
            )
        record_audit_log(
            db,
            user_id=user.id,
            username=user.username,
            action="REJECT",
            module=req.module_code,
            record_id=req.document_id,
            record_type=req.document_type,
            updated_values={"approval_request_id": req.id, "comments": comments},
            ip_address=ip_address,
        )
        db.flush()
        return {"status": "rejected", "fully_approved": False, "should_post": False}

    if action != "approve":
        raise HTTPException(status_code=400, detail="Action must be 'approve' or 'reject'")

    db.add(
        ApprovalHistory(
            request_id=req.id,
            step_order=req.current_step,
            action="approved",
            action_by=user.id,
            comments=comments,
        )
    )
    record_audit_log(
        db,
        user_id=user.id,
        username=user.username,
        action="APPROVE_STEP",
        module=req.module_code,
        record_id=req.document_id,
        record_type=req.document_type,
        updated_values={"step": req.current_step, "total_steps": req.total_steps},
        ip_address=ip_address,
    )

    if req.current_step < req.total_steps:
        req.current_step += 1
        next_step = next((s for s in steps if s.step_order == req.current_step), None)
        if next_step:
            _notify_step_approvers(db, next_step, req)
        db.flush()
        return {"status": "pending", "fully_approved": False, "should_post": False}

    req.status = "approved"
    should_post = current_step_obj.can_post if current_step_obj else True
    if req.requested_by:
        db.add(
            Notification(
                user_id=req.requested_by,
                title=f"Approved: {req.document_number}",
                message=f"Your {req.document_type.replace('_', ' ')} ({req.document_number}) has been fully approved.",
                category="success",
            )
        )
    db.flush()
    return {"status": "approved", "fully_approved": True, "should_post": should_post}
