from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.models.admin import AuditLog


def _serialize_value(val: Any) -> Any:
    if val is None or isinstance(val, (str, int, float, bool)):
        return val
    if isinstance(val, dict):
        return {str(k): _serialize_value(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [_serialize_value(v) for v in val]
    return str(val)


def record_audit_log(
    db: Session,
    *,
    user_id: Optional[int],
    username: Optional[str],
    action: str,
    module: str,
    record_id: Optional[Any] = None,
    record_type: Optional[str] = None,
    previous_values: Optional[Dict[str, Any]] = None,
    updated_values: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    details: Optional[str] = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        username=username,
        action=action,
        module=module,
        record_id=str(record_id) if record_id is not None else None,
        record_type=record_type,
        previous_values=_serialize_value(previous_values) if previous_values is not None else None,
        updated_values=_serialize_value(updated_values) if updated_values is not None else None,
        ip_address=ip_address,
        details=details,
    )
    db.add(entry)
    db.flush()
    return entry
