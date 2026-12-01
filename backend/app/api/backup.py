from datetime import datetime
from pathlib import Path
import shutil
import sqlite3
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permission
from app.core.audit import record_audit_log
from app.core.config import BACKEND_DIR, settings
from app.core.database import engine, get_db
from app.models.admin import User

router = APIRouter(prefix="/api/backup", tags=["Backup & Restore"])


def _get_sqlite_path() -> Path:
    url = settings.resolved_database_url
    if not url.startswith("sqlite:///"):
        raise HTTPException(status_code=400, detail="File backup endpoint applies only to SQLite databases")
    return Path(url.replace("sqlite:///", ""))


@router.get("/download")
def download_backup(
    request: Request,
    current_user: User = Depends(require_permission("system_settings", "configure")),
    db: Session = Depends(get_db),
):
    db_path = _get_sqlite_path()
    backup_dir = (BACKEND_DIR / "backups").resolve()
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = backup_dir / f"tally_erp_backup_{ts}.db"

    # Use SQLite online backup API for consistency
    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(backup_file))
    with dst:
        src.backup(dst)
    dst.close()
    src.close()

    record_audit_log(
        db,
        user_id=current_user.id,
        username=current_user.username,
        action="DATABASE_BACKUP",
        module="system_settings",
        ip_address=get_client_ip(request),
        details=f"Created backup {backup_file.name}",
    )
    db.commit()
    return FileResponse(path=str(backup_file), filename=backup_file.name, media_type="application/octet-stream")


@router.post("/restore")
def restore_backup(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission("system_settings", "configure")),
    db: Session = Depends(get_db),
):
    db_path = _get_sqlite_path()
    temp_path = db_path.parent / "restore_upload.tmp.db"
    with open(temp_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    # Validate SQLite header
    with open(temp_path, "rb") as f:
        header = f.read(16)
    if header != b"SQLite format 3\x00":
        temp_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Invalid SQLite backup file")

    db.close()
    engine.dispose()
    shutil.copyfile(temp_path, db_path)
    temp_path.unlink(missing_ok=True)
    return {"ok": True, "message": "Database restored successfully"}
