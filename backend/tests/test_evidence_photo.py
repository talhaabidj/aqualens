"""Field-evidence photos are stored without their EXIF metadata (GPS, device)."""

from __future__ import annotations

import io

from fastapi import UploadFile
from PIL import Image
from starlette.datastructures import Headers

from app.core.config import get_settings
from app.services.evidence_handler import save_photo


def test_gps_exif_is_stripped_and_the_picture_kept():
    original = Image.new("RGB", (40, 30), (10, 90, 120))
    exif = Image.Exif()
    exif[0x8825] = {2: (33.0, 42.0, 0.0)}  # GPSInfo: latitude
    exif[0x0110] = "Field phone"  # camera model
    buf = io.BytesIO()
    original.save(buf, format="PNG", exif=exif)
    assert Image.open(io.BytesIO(buf.getvalue())).getexif()  # the upload does carry EXIF

    upload = UploadFile(
        io.BytesIO(buf.getvalue()), filename="x.png", headers=Headers({"content-type": "image/png"})
    )
    url = save_photo("s-1", upload)
    saved = Image.open(get_settings().upload_dir / url.removeprefix("/uploads/"))
    assert not saved.getexif()
    assert saved.size == original.size and saved.tobytes() == original.tobytes()
