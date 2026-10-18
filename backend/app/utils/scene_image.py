"""A true-colour picture of the water, cut from the Sentinel-2 scene an assessment used.

Microsoft Planetary Computer renders any window of a scene's ``visual`` asset (the true-colour image
ESA ships with every Level-2A product) on request, so the picture costs nothing to store: it is a URL.
The window is the water body's outline with a margin around it, widened to a 3:2 frame so every card
and header has the same shape; ``bbox`` lets the web app draw the outline on top of the picture.
"""

from __future__ import annotations

import math
from typing import Any
from urllib.parse import urlencode

from pydantic import BaseModel

from app.utils.geo import bounds

RENDER_URL = "https://planetarycomputer.microsoft.com/api/data/v1/item/bbox"
WIDTH, HEIGHT = 720, 480
MARGIN = 0.35  # of the outline's larger side, on every side
MIN_SPAN_M = 1500.0  # a small pond still shows its surroundings


class SceneImage(BaseModel):
    url: str
    bbox: tuple[float, float, float, float]
    """minx, miny, maxx, maxy (degrees) of the picture."""
    width: int = WIDTH
    height: int = HEIGHT


def scene_image(scene_id: str | None, geometry: dict[str, Any] | None) -> SceneImage | None:
    """The picture of ``geometry`` in Sentinel-2 scene ``scene_id``, or None (no real scene)."""
    if not scene_id or not geometry or not scene_id.startswith(("S2A_", "S2B_", "S2C_")):
        return None
    try:
        minx, miny, maxx, maxy = bounds(geometry)
    except (ValueError, TypeError, KeyError):
        return None
    lat = (miny + maxy) / 2
    m_per_deg_x = 111_320.0 * max(math.cos(math.radians(lat)), 0.01)
    m_per_deg_y = 110_574.0
    width_m = (maxx - minx) * m_per_deg_x
    height_m = (maxy - miny) * m_per_deg_y
    side = max(width_m, height_m, MIN_SPAN_M)
    frame_w = max(width_m + 2 * MARGIN * side, MIN_SPAN_M)
    frame_h = max(height_m + 2 * MARGIN * side, MIN_SPAN_M)
    # Widen whichever side is short so the frame is 3:2.
    if frame_w / frame_h < WIDTH / HEIGHT:
        frame_w = frame_h * WIDTH / HEIGHT
    else:
        frame_h = frame_w * HEIGHT / WIDTH
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    half_x, half_y = frame_w / 2 / m_per_deg_x, frame_h / 2 / m_per_deg_y
    box = (
        round(cx - half_x, 5),
        round(max(cy - half_y, -85.0), 5),
        round(cx + half_x, 5),
        round(min(cy + half_y, 85.0), 5),
    )
    query = urlencode(
        {
            "collection": "sentinel-2-l2a",
            "item": scene_id,
            "assets": "visual",
            "asset_bidx": "visual|1,2,3",
            "nodata": "0",
        }
    )
    path = f"{RENDER_URL}/{box[0]},{box[1]},{box[2]},{box[3]}/{WIDTH}x{HEIGHT}.jpg"
    return SceneImage(url=f"{path}?{query}", bbox=box)
