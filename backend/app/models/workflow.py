from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class ApprovalWorkflow(Base):
    __tablename__ = "approval_workflows"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(128), nullable=False)
    module_code = Column(String(64), nullable=False, index=True)
    document_type = Column(String(64), nullable=False, index=True)  # voucher, purchase_invoice, sales_invoice, stock_adjustment
    min_amount = Column(Numeric(18, 2), default=0, nullable=False)
    max_amount = Column(Numeric(18, 2), nullable=True)
    levels_required = Column(Integer, default=1, nullable=False)
    allow_self_approval = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    steps = relationship("ApprovalStep", back_populates="workflow", cascade="all, delete-orphan", order_by="ApprovalStep.step_order")


class ApprovalStep(Base):
    __tablename__ = "approval_steps"

    id = Column(Integer, primary_key=True, index=True)
    workflow_id = Column(Integer, ForeignKey("approval_workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    step_order = Column(Integer, nullable=False)
    step_name = Column(String(100), nullable=False)
    required_role_id = Column(Integer, ForeignKey("roles.id", ondelete="SET NULL"), nullable=True)
    required_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    can_post = Column(Boolean, default=True, nullable=False)
    max_approval_limit = Column(Numeric(18, 2), nullable=True)

    workflow = relationship("ApprovalWorkflow", back_populates="steps")
    required_role = relationship("Role")
    required_user = relationship("User")


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id = Column(Integer, primary_key=True, index=True)
    workflow_id = Column(Integer, ForeignKey("approval_workflows.id", ondelete="RESTRICT"), nullable=False)
    module_code = Column(String(64), nullable=False, index=True)
    document_type = Column(String(64), nullable=False, index=True)
    document_id = Column(Integer, nullable=False, index=True)
    document_number = Column(String(64), nullable=False)
    amount = Column(Numeric(18, 2), default=0, nullable=False)
    current_step = Column(Integer, default=1, nullable=False)
    total_steps = Column(Integer, default=1, nullable=False)
    status = Column(String(32), default="pending", nullable=False, index=True)  # pending, approved, rejected, cancelled
    requested_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    workflow = relationship("ApprovalWorkflow")
    history = relationship("ApprovalHistory", back_populates="request", cascade="all, delete-orphan")


class ApprovalHistory(Base):
    __tablename__ = "approval_history"

    id = Column(Integer, primary_key=True, index=True)
    request_id = Column(Integer, ForeignKey("approval_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    step_order = Column(Integer, nullable=False)
    action = Column(String(32), nullable=False)  # submitted, approved, rejected, posted, cancelled
    action_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    comments = Column(Text, nullable=True)
    action_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    request = relationship("ApprovalRequest", back_populates="history")
