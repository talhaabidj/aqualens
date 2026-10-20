"""Storage for field-evidence photos."""

from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError

from app.core.config import get_settings

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_BYTES = 10 * 1024 * 1024  # 10 MB
# A phone photo is 12-50 megapixels; decoding is about 3 bytes a pixel, so the pixel count is checked
# from the header before any decoding, and what is kept is at most 2,560 px on its long side.
MAX_PIXELS = 60_000_000
MAX_SIDE_PX = 2560


def save_photo(session_id: str, upload: UploadFile) -> str:
    """Persist an evidence photo and return a relative URL.

    EXIF metadata is stripped to remove embedded GPS or device info
    before saving.
    """
    settings = get_settings()
    if upload.content_type not in ALLOWED_TYPES:
        raise ValueError(f"unsupported upload type: {upload.content_type}")

    data = upload.file.read()
    if len(data) > MAX_BYTES:
        raise ValueError("photo exceeds 10 MB limit")

    try:
        image = Image.open(_BytesReader(data))
        if image.width * image.height > MAX_PIXELS:
            raise ValueError(
                f"photo is {image.width} x {image.height} pixels; the limit is "
                f"{MAX_PIXELS // 1_000_000} megapixels"
            )
        image.draft("RGB", (MAX_SIDE_PX, MAX_SIDE_PX))  # JPEG: decode at a reduced scale
        image.load()
    except Image.DecompressionBombError as exc:  # Pillow refuses it at open: far over the limit
        raise ValueError(
            f"photo is larger than the {MAX_PIXELS // 1_000_000} megapixel limit"
        ) from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("uploaded file is not a recognised image") from exc
    image.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))

    suffix = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[upload.content_type]
    filename = f"{secrets.token_hex(12)}{suffix}"
    target_dir: Path = settings.upload_dir / session_id
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / filename

    # Re-save without EXIF (GPS, device): copy only the pixel bytes into a fresh image.
    stripped = Image.frombytes(image.mode, image.size, image.tobytes())
    fmt = {".jpg": "JPEG", ".png": "PNG", ".webp": "WEBP"}[suffix]
    stripped.save(target, format=fmt, quality=85)

    return f"/uploads/{session_id}/{filename}"


def delete_photo(photo_url: str) -> None:
    """Remove a stored photo given its ``/uploads/...`` URL; a path outside the folder is ignored."""
    root = get_settings().upload_dir.resolve()
    target = (root / photo_url.removeprefix("/uploads/")).resolve()
    if target.is_relative_to(root) and target.is_file():
        target.unlink()


class _BytesReader:
    """Tiny adapter so PIL can read from a bytes buffer with .read/.seek."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._pos = 0

    def read(self, n: int = -1) -> bytes:
        if n < 0:
            chunk = self._data[self._pos :]
            self._pos = len(self._data)
            return chunk
        chunk = self._data[self._pos : self._pos + n]
        self._pos += len(chunk)
        return chunk

    def seek(self, pos: int, whence: int = 0) -> int:
        if whence == 0:
            self._pos = pos
        elif whence == 1:
            self._pos += pos
        elif whence == 2:
            self._pos = len(self._data) + pos
        return self._pos

    def tell(self) -> int:
        return self._pos
