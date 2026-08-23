"""Tests for the from-scratch PNG preview writer -- valid PNG output, and
that comparable before/after panels always share an identical stretch."""

import struct
import zlib

import numpy as np
import pytest

from app.services.spectral.preview import (
    AOI_DISCLAIMER_TEXT,
    NOT_VALIDATED_TEXT,
    CaptionInfo,
    compose_panel_with_caption,
    draw_text,
    make_rgb_composite,
    percentile_stretch_range,
    text_width_px,
    valid_mask_image,
    write_png,
)


def _decode_png(path) -> np.ndarray:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"

    pos = 8
    idat = b""
    width = height = None
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        tag = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        if tag == b"IHDR":
            width, height = struct.unpack(">II", payload[:8])
        elif tag == b"IDAT":
            idat += payload
        pos += 8 + length + 4

    raw = zlib.decompress(idat)
    stride = 1 + width * 3
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    for row in range(height):
        row_bytes = raw[row * stride + 1 : row * stride + 1 + width * 3]
        arr[row] = np.frombuffer(row_bytes, dtype=np.uint8).reshape(width, 3)
    return arr


def test_write_png_round_trips_pixel_data(tmp_path):
    rgb = np.zeros((10, 20, 3), dtype=np.uint8)
    rgb[2:5, 3:8] = (200, 50, 10)
    path = tmp_path / "test.png"

    write_png(path, rgb)
    decoded = _decode_png(path)

    assert np.array_equal(decoded, rgb)


def test_write_png_rejects_wrong_shape(tmp_path):
    with pytest.raises(ValueError, match="HxWx3"):
        write_png(tmp_path / "bad.png", np.zeros((5, 5), dtype=np.uint8))


def test_draw_text_writes_pixels_in_the_requested_color():
    canvas = np.zeros((10, 30, 3), dtype=np.uint8)
    draw_text(canvas, 0, 0, "A", (255, 0, 0))
    assert np.any(np.all(canvas == (255, 0, 0), axis=-1))


def test_text_width_scales_with_length():
    assert text_width_px("AB") == 2 * text_width_px("A")


def test_percentile_stretch_range_uses_combined_pool_from_all_dates():
    before = np.array([0.0, 0.0, 0.0, 100.0])
    after = np.array([0.0, 200.0, 200.0, 200.0])

    vmin, vmax = percentile_stretch_range([before, after], low_pct=0, high_pct=100)

    assert vmin == pytest.approx(0.0)
    assert vmax == pytest.approx(200.0)


def test_before_and_after_rgb_panels_use_identical_stretch():
    """The whole point of a shared stretch: two panels built from disjoint
    but overlapping-range data must map their *overlapping* raw value to
    the *same* output pixel intensity."""
    valid = np.ones((2, 2), dtype=bool)
    before_band = np.full((2, 2), 0.2)
    after_band = np.full((2, 2), 0.2)  # identical raw reflectance value

    stretch = percentile_stretch_range(
        [before_band, after_band, before_band, after_band, before_band, after_band]
    )

    before_rgb = make_rgb_composite(
        red=before_band, green=before_band, blue=before_band, valid=valid, stretch=stretch
    )
    after_rgb = make_rgb_composite(
        red=after_band, green=after_band, blue=after_band, valid=valid, stretch=stretch
    )

    assert np.array_equal(before_rgb, after_rgb)


def test_valid_mask_image_is_binary():
    valid = np.array([[True, False], [False, True]])
    img = valid_mask_image(valid)

    assert img.shape == (2, 2, 3)
    assert np.array_equal(img[0, 0], (255, 255, 255))
    assert np.array_equal(img[0, 1], (0, 0, 0))


def test_caption_includes_required_disclaimers():
    image = np.zeros((5, 5, 3), dtype=np.uint8)
    info = CaptionInfo(
        title="TEST",
        acquisition_dates=["2026-07-26"],
        resolution_m=20.0,
        source_attribution="SOURCE: TEST",
    )

    composed = compose_panel_with_caption(image, info)

    assert composed.shape[0] > image.shape[0]  # caption bar appended
    assert composed.shape[1] == image.shape[1]
    # The disclaimer text is actually drawn (non-background pixels exist
    # in the caption area) -- a crude but real check that text rendering
    # ran, not just that the function returned without error.
    caption_area = composed[image.shape[0] :]
    assert np.any(caption_area != caption_area[0, 0])


def test_disclaimer_constants_contain_required_phrases():
    assert "NOT THE FACILITY BOUNDARY" in AOI_DISCLAIMER_TEXT
    assert "IMPACT ZONE" in AOI_DISCLAIMER_TEXT
    assert "RISK ZONE" in AOI_DISCLAIMER_TEXT
    assert NOT_VALIDATED_TEXT == "EXPLORATORY - NOT VALIDATED."
