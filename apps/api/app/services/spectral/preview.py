"""Temporary, from-scratch visual previews for a dry-run spectral
comparison -- no PIL/Pillow/matplotlib dependency, consistent with this
project's minimal-dependency raster tooling (see
app/services/quality/tiff_reader.py). Writes plain baseline (non-interlaced,
filter-type-0) 8-bit RGB PNGs using only `struct`/`zlib`/`numpy`.

Every panel gets an in-image caption bar (acquisition date(s), scale bar,
north arrow, source attribution, AOI disclaimer, and "EXPLORATORY - NOT
VALIDATED.") so an exported image never circulates without that context.
Comparable before/after panels are always stretched identically -- see
`percentile_stretch_range` -- so a visual difference reflects the data, not
a different color scale.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

AOI_DISCLAIMER_TEXT = (
    "EXPLORATORY SEARCH AOI - NOT THE FACILITY BOUNDARY, IMPACT ZONE, OR RISK ZONE."
)
NOT_VALIDATED_TEXT = "EXPLORATORY - NOT VALIDATED."

_CAPTION_BG = (12, 14, 18)
_CAPTION_FG = (235, 235, 235)
_MARGIN = 4
_GLYPH_W, _GLYPH_H = 5, 7
_GLYPH_SCALE = 2
_LINE_HEIGHT = (_GLYPH_H * _GLYPH_SCALE) + 4

# A minimal 5x7 dot-matrix font -- only the glyphs captions actually use.
# Each glyph is 7 rows of a 5-character '0'/'1' string (left column first).
_FONT: dict[str, tuple[str, ...]] = {
    " ": ("00000",) * 7,
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    ":": ("00000", "00100", "00000", "00000", "00000", "00100", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    ",": ("00000", "00000", "00000", "00000", "00000", "01100", "01000"),
    "/": ("00001", "00010", "00010", "00100", "01000", "01000", "10000"),
    "%": ("11001", "11010", "00010", "00100", "01000", "01011", "10011"),
    "(": ("00010", "00100", "01000", "01000", "01000", "00100", "00010"),
    ")": ("01000", "00100", "00010", "00010", "00010", "00100", "01000"),
    "+": ("00000", "00100", "00100", "11111", "00100", "00100", "00000"),
    "'": ("01100", "01100", "01000", "00000", "00000", "00000", "00000"),
    "_": ("00000", "00000", "00000", "00000", "00000", "00000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11111", "00010", "00100", "00010", "00001", "10001", "01110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    "D": ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01111", "10000", "10000", "10011", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10101", "10011", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
}


def _char_pixels(ch: str) -> tuple[str, ...]:
    return _FONT.get(ch.upper(), _FONT[" "])


def text_width_px(text: str) -> int:
    return len(text) * (_GLYPH_W + 1) * _GLYPH_SCALE


def _set_pixel(canvas: np.ndarray, py: int, px: int, color: tuple[int, int, int]) -> None:
    """Sets one pixel's RGB channels, forcing full opacity if `canvas` is
    RGBA -- annotations (text, scale bar, north arrow, AOI outline) are
    always drawn fully opaque, regardless of what's underneath.
    """
    if canvas.shape[-1] == 4:
        canvas[py, px, :3] = color
        canvas[py, px, 3] = 255
    else:
        canvas[py, px] = color


def draw_text(canvas: np.ndarray, x: int, y: int, text: str, color: tuple[int, int, int]) -> None:
    """Draws `text` (left baseline at pixel `(x, y)`) directly onto an
    HxWx3 (RGB) or HxWx4 (RGBA) uint8 `canvas`, clipping silently at the
    canvas edge.
    """
    height, width, _ = canvas.shape
    cursor_x = x
    for ch in text:
        rows = _char_pixels(ch)
        for row_idx, row in enumerate(rows):
            for col_idx, bit in enumerate(row):
                if bit != "1":
                    continue
                for sy in range(_GLYPH_SCALE):
                    for sx in range(_GLYPH_SCALE):
                        px = cursor_x + col_idx * _GLYPH_SCALE + sx
                        py = y + row_idx * _GLYPH_SCALE + sy
                        if 0 <= px < width and 0 <= py < height:
                            _set_pixel(canvas, py, px, color)
        cursor_x += (_GLYPH_W + 1) * _GLYPH_SCALE


def write_png(path: str | Path, image: np.ndarray) -> int:
    """Writes `image` as a baseline, uncompressed-filter-0 PNG. Accepts
    either HxWx3 uint8 (RGB, color type 2) or HxWx4 uint8 (RGBA, color
    type 6 -- used for panels with an outside-AOI transparency channel).
    Returns the number of bytes written.
    """
    if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] not in (3, 4):
        raise ValueError("image must be an HxWx3 (RGB) or HxWx4 (RGBA) uint8 array")
    height, width, channels = image.shape
    color_type = 2 if channels == 3 else 6

    def _chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    signature = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)

    raw = bytearray()
    for row in range(height):
        raw.append(0)  # filter type 0 (none) for every scanline
        raw.extend(image[row].tobytes())
    idat = zlib.compress(bytes(raw), level=6)

    png_bytes = signature + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    Path(path).write_bytes(png_bytes)
    return len(png_bytes)


def percentile_stretch_range(
    values_by_date: list[np.ndarray], *, low_pct: float = 2.0, high_pct: float = 98.0
) -> tuple[float, float]:
    """Computes one shared `(vmin, vmax)` stretch from the *combined* valid
    values across all supplied dates, so before/after panels of the same
    kind are always stretched identically (a real difference in pixel
    brightness reflects the data, not a re-scaled color range).
    """
    combined = np.concatenate([v[np.isfinite(v)].ravel() for v in values_by_date])
    if combined.size == 0:
        return 0.0, 1.0
    vmin, vmax = np.percentile(combined, [low_pct, high_pct])
    if vmax <= vmin:
        vmax = vmin + 1e-6
    return float(vmin), float(vmax)


def _apply_stretch(band: np.ndarray, valid: np.ndarray, vmin: float, vmax: float) -> np.ndarray:
    scaled = (band - vmin) / (vmax - vmin)
    scaled = np.clip(scaled, 0.0, 1.0)
    out = (scaled * 255.0).astype(np.uint8)
    out = np.where(valid, out, 0).astype(np.uint8)
    return out


def make_rgb_composite(
    *,
    red: np.ndarray,
    green: np.ndarray,
    blue: np.ndarray,
    valid: np.ndarray,
    stretch: tuple[float, float],
) -> np.ndarray:
    """Builds an HxWx3 uint8 composite from three reflectance grids using
    one shared `(vmin, vmax)` stretch across all three channels (a real
    color-balance property, not per-channel auto-stretch).
    """
    vmin, vmax = stretch
    r = _apply_stretch(red, valid, vmin, vmax)
    g = _apply_stretch(green, valid, vmin, vmax)
    b = _apply_stretch(blue, valid, vmin, vmax)
    return np.stack([r, g, b], axis=-1)


def diverging_colormap(
    values: np.ndarray, valid: np.ndarray, *, vmin: float, vmax: float
) -> np.ndarray:
    """Blue (low) - white (0) - red (high) diverging colormap, symmetric
    around zero (`vmin`/`vmax` should be `-limit`/`+limit`). Invalid pixels
    are mid-gray, not a color that could be misread as a real "no change".
    """
    limit = max(abs(vmin), abs(vmax), 1e-9)
    # Invalid pixels (including nan from outside-AOI/outside-intersection
    # masking) are overwritten with gray below regardless -- sanitized to
    # 0 first only so the intermediate float->uint8 cast never sees a nan
    # (which is undefined behavior, not just cosmetically noisy).
    safe_values = np.where(valid, values, 0.0)
    normalized = np.clip(safe_values / limit, -1.0, 1.0)

    r = np.where(normalized >= 0, 255, np.round(255 * (1 + normalized))).astype(np.float64)
    g = np.round(255 * (1 - np.abs(normalized))).astype(np.float64)
    b = np.where(normalized <= 0, 255, np.round(255 * (1 - normalized))).astype(np.float64)

    rgb = np.stack([r, g, b], axis=-1).astype(np.uint8)
    gray = np.full_like(rgb, 128)
    return np.where(valid[..., None], rgb, gray).astype(np.uint8)


def valid_mask_image(valid: np.ndarray) -> np.ndarray:
    gray = np.where(valid, 255, 0).astype(np.uint8)
    return np.stack([gray, gray, gray], axis=-1)


AOI_OUTLINE_COLOR = (255, 255, 0)  # bright yellow, distinct from any data colormap used here
_OUTSIDE_AOI_DIM_FACTOR = 0.15


def aoi_outline_mask(aoi_mask: np.ndarray) -> np.ndarray:
    """Boolean array, same shape as `aoi_mask`, `True` on every pixel
    immediately at the AOI boundary (a pixel whose 4-neighbor inside/
    outside status differs from its own) -- used to draw a visible AOI
    outline ring on every preview, independent of whatever else is masked
    or dimmed underneath it.
    """
    padded = np.pad(aoi_mask, 1, mode="constant", constant_values=False)
    up = padded[:-2, 1:-1]
    down = padded[2:, 1:-1]
    left = padded[1:-1, :-2]
    right = padded[1:-1, 2:]
    return (up != aoi_mask) | (down != aoi_mask) | (left != aoi_mask) | (right != aoi_mask)


def apply_aoi_overlay(rgb: np.ndarray, aoi_mask: np.ndarray) -> np.ndarray:
    """Converts an HxWx3 RGB composite to HxWx4 RGBA: every pixel outside
    the actual circular search AOI is both dimmed (still visible as
    surrounding context, never confusable with real in-AOI data) and made
    fully transparent (`alpha=0` -- never rendered as if it were ordinary
    opaque, valid, zero-valued data), and the AOI's real boundary is drawn
    as a visible, always-opaque outline ring on top of everything else.
    """
    if rgb.shape[:2] != aoi_mask.shape:
        raise ValueError("rgb and aoi_mask must have the same height/width")

    alpha = np.where(aoi_mask, 255, 0).astype(np.uint8)
    dimmed_rgb = (rgb.astype(np.float64) * _OUTSIDE_AOI_DIM_FACTOR).astype(np.uint8)
    dimmed = np.where(aoi_mask[..., None], rgb, dimmed_rgb)

    outline = aoi_outline_mask(aoi_mask)
    dimmed = dimmed.copy()
    dimmed[outline] = AOI_OUTLINE_COLOR
    alpha = alpha.copy()
    alpha[outline] = 255

    return np.dstack([dimmed, alpha])


@dataclass(frozen=True)
class CaptionInfo:
    title: str
    acquisition_dates: list[str]
    resolution_m: float
    source_attribution: str


def _draw_scale_bar(canvas: np.ndarray, *, x: int, y: int, resolution_m: float) -> None:
    """A horizontal bar representing a round number of meters, with its
    pixel length derived from the panel's actual `resolution_m` (never a
    fixed pixel length independent of the data's real ground sampling
    distance).
    """
    target_m = 500.0
    bar_px = max(10, int(round(target_m / resolution_m)))
    for dx in range(bar_px):
        px = x + dx
        if 0 <= px < canvas.shape[1]:
            for py in range(y, y + 3):
                if 0 <= py < canvas.shape[0]:
                    _set_pixel(canvas, py, px, _CAPTION_FG)
    if x >= 0:
        draw_text(canvas, x, y - 12, f"{int(target_m)} M", _CAPTION_FG)


def _draw_north_arrow(canvas: np.ndarray, *, x: int, y: int) -> None:
    """A simple upward-pointing triangle. Valid because every raster this
    module reads uses a north-up affine transform -- see
    `app.services.quality.tiff_reader.AffineTransform.__post_init__`, which
    rejects rotated/sheared transforms outright.
    """
    for row in range(10):
        half_width = row // 2
        for col in range(-half_width, half_width + 1):
            px, py = x + col, y + row
            if 0 <= px < canvas.shape[1] and 0 <= py < canvas.shape[0]:
                _set_pixel(canvas, py, px, _CAPTION_FG)
    draw_text(canvas, x - 2, y + 12, "N", _CAPTION_FG)


def _wrap_line(text: str, max_width_px: int) -> list[str]:
    words = text.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and text_width_px(candidate) > max_width_px:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines or [""]


def compose_panel_with_caption(image: np.ndarray, info: CaptionInfo) -> np.ndarray:
    """Appends a caption bar below `image` (HxWx3 RGB or HxWx4 RGBA uint8)
    with the title, acquisition date(s), a scale bar, a north arrow,
    source attribution, the AOI disclaimer, and the "exploratory, not
    validated" notice. Long lines are word-wrapped to the panel's own
    width so the disclaimer is never silently clipped off the edge of a
    narrow panel. The caption bar itself is always fully opaque, even when
    `image` carries an alpha channel for outside-AOI transparency.
    """
    height, width, channels = image.shape
    raw_lines = [
        info.title,
        "ACQUIRED: " + ", ".join(info.acquisition_dates),
        info.source_attribution,
        AOI_DISCLAIMER_TEXT,
        NOT_VALIDATED_TEXT,
    ]
    max_text_width = max(width - 2 * _MARGIN, text_width_px("W"))
    lines = [wrapped for raw in raw_lines for wrapped in _wrap_line(raw, max_text_width)]
    caption_height = _MARGIN * 2 + _LINE_HEIGHT * len(lines) + 20

    canvas = np.zeros((height + caption_height, width, channels), dtype=np.uint8)
    canvas[:, :, 0] = _CAPTION_BG[0]
    canvas[:, :, 1] = _CAPTION_BG[1]
    canvas[:, :, 2] = _CAPTION_BG[2]
    if channels == 4:
        canvas[:, :, 3] = 255  # caption bar is always fully opaque
    canvas[:height, :, :] = image

    text_y = height + _MARGIN
    for line in lines:
        draw_text(canvas, _MARGIN, text_y, line, _CAPTION_FG)
        text_y += _LINE_HEIGHT

    _draw_scale_bar(canvas, x=width - 140, y=height + _MARGIN, resolution_m=info.resolution_m)
    _draw_north_arrow(canvas, x=width - 20, y=_MARGIN)

    return canvas
