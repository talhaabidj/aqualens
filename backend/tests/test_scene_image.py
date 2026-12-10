"""The scene picture URL: the web app renders smaller copies by changing its size segment."""

from __future__ import annotations

import re

from app.utils.scene_image import HEIGHT, WIDTH, scene_image

SQUARE = {
    "type": "Polygon",
    "coordinates": [[[73.1, 33.7], [73.2, 33.7], [73.2, 33.8], [73.1, 33.8], [73.1, 33.7]]],
}


def test_the_url_carries_its_size_where_the_web_app_resizes_it():
    # frontend/lib/scene-image.ts rewrites "/{width}x{height}.{format}" before the query.
    image = scene_image("S2B_MSIL2A_20261012T055631_R091_T42RUQ_20261012T102111", SQUARE)
    assert image is not None
    assert re.search(rf"/{WIDTH}x{HEIGHT}\.jpg\?", image.url)
    assert (image.width, image.height) == (WIDTH, HEIGHT)


def test_no_picture_without_a_real_scene():
    assert scene_image(None, SQUARE) is None
    assert scene_image("SAMPLE_SCENE", SQUARE) is None
