"""Authenticated download of field-evidence photos.

Photos used to be mounted as static files. The URL is still
``/uploads/{session_id}/{filename}``, and the owner key is required.
"""

from __future__ import annotations

import re
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlmodel import Session

from app.core.config import get_settings
from app.core.database import get_session
from app.core.owner import load_owned_session, require_owner

router = APIRouter(tags=["uploads"])

_FILENAME = re.compile(r"[0-9a-f]{24}\.(jpg|png|webp)\Z")
_MEDIA = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


@router.get("/uploads/{session_id}/{filename}")
def get_upload(
    session_id: UUID,
    filename: str,
    db: Session = Depends(get_session),
    owner_hash: str = Depends(require_owner),
) -> FileResponse:
    if _FILENAME.fullmatch(filename) is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    load_owned_session(db, session_id, owner_hash)

    root = get_settings().upload_dir.resolve()
    path = (root / str(session_id) / filename).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(status_code=404, detail="Photo not found")
    suffix = path.suffix
    return FileResponse(path, media_type=_MEDIA[suffix])
