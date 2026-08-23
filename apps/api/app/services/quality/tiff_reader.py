"""A minimal, from-scratch, windowed reader for tiled Cloud-Optimized
GeoTIFFs (COGs) served over HTTP range requests.

This exists specifically so scene quality assessment (Milestone 5B-1) and
exploratory spectral comparison (Milestone 5C-1) can read *only* the tiles
covering a small search AOI -- never a complete band, SAFE archive, or
Sentinel product. It intentionally supports only the subset of TIFF
actually used by Sentinel-2 L2A COGs on Microsoft Planetary Computer:
classic (non-Big) TIFF, tiled, single-band, either 8-bit unsigned (SCL) or
16-bit unsigned (reflectance bands B02/B03/B04/B08/B11/B12), uncompressed
or Adobe Deflate compression, horizontal-differencing predictor or none.
Anything else raises `UnsupportedTiffError` rather than guessing -- see
docs/scene-quality-assessment.md and docs/spectral-comparison.md for the
documented limitations this implies.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from typing import Protocol

import numpy as np


class UnsupportedTiffError(Exception):
    """Raised when a raster uses a TIFF feature this minimal reader does
    not implement (BigTIFF, stripped layout, multi-band, unsupported
    compression/predictor, ...). Callers should treat this as a failed
    quality assessment for that scene, with the message preserved as
    `error_message` -- not as a silent fallback to a wrong answer.
    """


class RangeSource(Protocol):
    """Anything that can serve byte ranges and track how many bytes it has
    served, so callers can report real bytes-transferred figures."""

    bytes_read: int

    def read_range(self, offset: int, length: int) -> bytes: ...


class HttpRangeSource:
    """Reads byte ranges from a remote URL via HTTP `Range` requests."""

    def __init__(self, client, url: str) -> None:
        self._client = client
        self._url = url
        self.bytes_read = 0

    def read_range(self, offset: int, length: int) -> bytes:
        end = offset + length - 1
        response = self._client.get(self._url, headers={"Range": f"bytes={offset}-{end}"})
        response.raise_for_status()
        data = response.content
        self.bytes_read += len(data)
        return data


@dataclass(frozen=True)
class AffineTransform:
    """A north-up (no rotation/shear) affine pixel->CRS transform:
    x = c + a*col, y = f + e*row. Matches the shape of a STAC item's
    `proj:transform` (first 6 elements).
    """

    a: float
    b: float
    c: float
    d: float
    e: float
    f: float

    def __post_init__(self) -> None:
        if self.b != 0 or self.d != 0:
            raise UnsupportedTiffError("rotated/sheared raster transforms are not supported")

    def to_pixel(self, x: float, y: float) -> tuple[float, float]:
        col = (x - self.c) / self.a
        row = (y - self.f) / self.e
        return col, row

    def to_geo(self, col: float, row: float) -> tuple[float, float]:
        return self.c + col * self.a, self.f + row * self.e


@dataclass
class TiffIFD:
    width: int
    height: int
    tile_width: int
    tile_length: int
    tile_offsets: list[int]
    tile_byte_counts: list[int]
    compression: int
    predictor: int
    bits_per_sample: int
    sample_format: int
    epsg: int | None
    nodata: float | None
    # "<" (little-endian) or ">" (big-endian) -- needed to correctly decode
    # multi-byte (16-bit) samples; irrelevant for 8-bit rasters like SCL.
    endian: str = "<"


_TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 11: 4, 12: 8}
_TYPE_FMT = {1: "B", 3: "H", 4: "I", 12: "d"}

_TAG_IMAGE_WIDTH = 256
_TAG_IMAGE_LENGTH = 257
_TAG_BITS_PER_SAMPLE = 258
_TAG_COMPRESSION = 259
_TAG_SAMPLES_PER_PIXEL = 277
_TAG_PREDICTOR = 317
_TAG_TILE_WIDTH = 322
_TAG_TILE_LENGTH = 323
_TAG_TILE_OFFSETS = 324
_TAG_TILE_BYTE_COUNTS = 325
_TAG_SAMPLE_FORMAT = 339
_TAG_MODEL_PIXEL_SCALE = 33550
_TAG_MODEL_TIEPOINT = 33922
_TAG_GEO_KEY_DIRECTORY = 34735
_TAG_GDAL_NODATA = 42113

_GEO_KEY_PROJECTED_CS_TYPE = 3072


def _read_ifd_entries(
    buf: bytes, ifd_offset: int, endian: str
) -> dict[int, tuple[int, int, bytes]]:
    num_entries = struct.unpack_from(endian + "H", buf, ifd_offset)[0]
    entries: dict[int, tuple[int, int, bytes]] = {}
    for i in range(num_entries):
        entry_offset = ifd_offset + 2 + i * 12
        tag, typ, count = struct.unpack_from(endian + "HHI", buf, entry_offset)
        raw = buf[entry_offset + 8 : entry_offset + 12]
        entries[tag] = (typ, count, raw)
    return entries


def _extract_epsg_from_geokeys(geokeys: tuple[int, ...]) -> int | None:
    if len(geokeys) < 4:
        return None
    num_keys = geokeys[3]
    for i in range(num_keys):
        base = 4 + i * 4
        if base + 4 > len(geokeys):
            break
        key_id, tag_location, _count, value = geokeys[base : base + 4]
        if key_id == _GEO_KEY_PROJECTED_CS_TYPE and tag_location == 0:
            return value
    return None


def parse_tiff_ifd(source: RangeSource, initial_chunk_size: int = 65536) -> TiffIFD:
    """Parses just enough of a tiled GeoTIFF's header/IFD to plan a
    windowed read -- one small range request for the vast majority of
    single-band Sentinel-2 SCL COGs, since COG files deliberately cluster
    their metadata near the front of the file.
    """
    buf = source.read_range(0, initial_chunk_size)
    if len(buf) < 8:
        raise UnsupportedTiffError("file too small to be a valid TIFF")

    byte_order = buf[0:2]
    if byte_order == b"II":
        endian = "<"
    elif byte_order == b"MM":
        endian = ">"
    else:
        raise UnsupportedTiffError(f"not a TIFF file (unexpected byte-order marker {byte_order!r})")

    magic = struct.unpack_from(endian + "H", buf, 2)[0]
    if magic == 43:
        raise UnsupportedTiffError("BigTIFF is not supported")
    if magic != 42:
        raise UnsupportedTiffError(f"unexpected TIFF magic number {magic}")

    ifd_offset = struct.unpack_from(endian + "I", buf, 4)[0]
    if ifd_offset + 2 > len(buf):
        raise UnsupportedTiffError(
            "IFD is located beyond the initial header window; unsupported by this minimal reader"
        )

    entries = _read_ifd_entries(buf, ifd_offset, endian)

    def fetch_bytes(offset: int, length: int) -> bytes:
        if offset + length <= len(buf):
            return buf[offset : offset + length]
        return source.read_range(offset, length)

    def get(tag: int):
        if tag not in entries:
            return None
        typ, count, raw = entries[tag]
        size = _TYPE_SIZE.get(typ)
        if size is None:
            raise UnsupportedTiffError(f"unsupported TIFF tag type {typ} for tag {tag}")
        total = size * count
        if total <= 4:
            data = raw[:total]
        else:
            data = fetch_bytes(struct.unpack(endian + "I", raw)[0], total)
        if typ == 2:  # ASCII
            return data.split(b"\x00", 1)[0].decode("ascii", errors="replace")
        fmt = _TYPE_FMT.get(typ)
        if fmt is None:
            raise UnsupportedTiffError(f"unsupported TIFF tag type {typ} for tag {tag}")
        return struct.unpack(endian + f"{count}{fmt}", data)

    width = get(_TAG_IMAGE_WIDTH)[0]
    height = get(_TAG_IMAGE_LENGTH)[0]
    bits_per_sample = get(_TAG_BITS_PER_SAMPLE)[0] if get(_TAG_BITS_PER_SAMPLE) else 8
    compression = get(_TAG_COMPRESSION)[0] if get(_TAG_COMPRESSION) else 1
    samples_per_pixel = get(_TAG_SAMPLES_PER_PIXEL)[0] if get(_TAG_SAMPLES_PER_PIXEL) else 1
    if samples_per_pixel != 1:
        raise UnsupportedTiffError(
            f"expected a single-band raster (SCL), got {samples_per_pixel} samples per pixel"
        )
    predictor = get(_TAG_PREDICTOR)[0] if get(_TAG_PREDICTOR) else 1

    tile_width_vals = get(_TAG_TILE_WIDTH)
    tile_length_vals = get(_TAG_TILE_LENGTH)
    if not tile_width_vals or not tile_length_vals:
        raise UnsupportedTiffError("raster is not tiled (stripped TIFFs are not supported)")

    tile_offsets = get(_TAG_TILE_OFFSETS)
    tile_byte_counts = get(_TAG_TILE_BYTE_COUNTS)
    if not tile_offsets or not tile_byte_counts:
        raise UnsupportedTiffError("tiled raster is missing tile offset/byte-count tags")

    sample_format = get(_TAG_SAMPLE_FORMAT)[0] if get(_TAG_SAMPLE_FORMAT) else 1

    geokeys = get(_TAG_GEO_KEY_DIRECTORY)
    epsg = _extract_epsg_from_geokeys(geokeys) if geokeys else None

    nodata_str = get(_TAG_GDAL_NODATA)
    nodata = None
    if nodata_str not in (None, ""):
        try:
            nodata = float(nodata_str)
        except ValueError:
            nodata = None

    return TiffIFD(
        width=width,
        height=height,
        tile_width=tile_width_vals[0],
        tile_length=tile_length_vals[0],
        tile_offsets=list(tile_offsets),
        tile_byte_counts=list(tile_byte_counts),
        compression=compression,
        predictor=predictor,
        bits_per_sample=bits_per_sample,
        sample_format=sample_format,
        epsg=epsg,
        nodata=nodata,
        endian=endian,
    )


def compute_pixel_window(
    transform: AffineTransform,
    width: int,
    height: int,
    minx: float,
    miny: float,
    maxx: float,
    maxy: float,
) -> tuple[int, int, int, int]:
    """Returns (row_start, row_end, col_start, col_end) -- a half-open pixel
    window covering the given CRS bounding box, clamped to the raster's
    actual extent. Pure/geometry-only: no I/O.
    """
    col_a, row_a = transform.to_pixel(minx, maxy)
    col_b, row_b = transform.to_pixel(maxx, miny)

    import math

    col_start = max(0, int(math.floor(min(col_a, col_b))))
    col_end = min(width, int(math.ceil(max(col_a, col_b))))
    row_start = max(0, int(math.floor(min(row_a, row_b))))
    row_end = min(height, int(math.ceil(max(row_a, row_b))))
    return row_start, row_end, col_start, col_end


_SUPPORTED_SAMPLE_DTYPES: dict[int, np.dtype] = {
    8: np.dtype(np.uint8),
    16: np.dtype(np.uint16),
}
# Real Sentinel-2 L2A COGs on Microsoft Planetary Computer declare
# BitsPerSample=15 (not 16) for reflectance bands -- Sentinel-2's raw
# radiometric resolution -- with samples bit-packed (not byte-aligned).
# Anything from 1 to 32 bits/sample is supported via generic bit
# unpacking; 8 and 16 use a faster byte-aligned path instead (see
# `_decode_tile` below).
_MIN_BITS_PER_SAMPLE = 1
_MAX_BITS_PER_SAMPLE = 32


def _tile_row_byte_width(tile_width: int, bits_per_sample: int) -> int:
    """Per TIFF 6.0: each row of a tile starts on a byte boundary, but no
    other padding is added -- so a row's byte width is the bit width of
    `tile_width` samples, rounded up to the next byte."""
    return (tile_width * bits_per_sample + 7) // 8


def _decode_tile(
    decoded: bytes, ifd: TiffIFD, *, out_dtype: np.dtype
) -> np.ndarray:
    """Decodes one already-decompressed tile's raw bytes into a
    `(tile_length, tile_width)` array of raw (pre-predictor) sample values,
    in native byte order.
    """
    if ifd.bits_per_sample in _SUPPORTED_SAMPLE_DTYPES:
        bytes_per_sample = ifd.bits_per_sample // 8
        source_dtype = np.dtype(out_dtype).newbyteorder(
            ifd.endian if bytes_per_sample > 1 else "="
        )
        expected_size = ifd.tile_width * ifd.tile_length * bytes_per_sample
        if len(decoded) != expected_size:
            raise UnsupportedTiffError(
                f"decoded tile has {len(decoded)} bytes, expected {expected_size}"
            )
        return (
            np.frombuffer(decoded, dtype=source_dtype)
            .reshape(ifd.tile_length, ifd.tile_width)
            .astype(out_dtype)
        )

    # Generic bit-packed path (e.g. Sentinel-2's 15-bit reflectance
    # samples): each row is byte-padded independently, samples are packed
    # MSB-first (TIFF FillOrder default), and the file's own byte-order
    # marker is irrelevant -- bit packing is defined at the bit level, not
    # in terms of multi-byte words.
    row_byte_width = _tile_row_byte_width(ifd.tile_width, ifd.bits_per_sample)
    expected_size = row_byte_width * ifd.tile_length
    if len(decoded) != expected_size:
        raise UnsupportedTiffError(
            f"decoded tile has {len(decoded)} bytes, expected {expected_size} "
            f"(bit-packed {ifd.bits_per_sample}-bit samples)"
        )
    byte_grid = np.frombuffer(decoded, dtype=np.uint8).reshape(ifd.tile_length, row_byte_width)
    all_bits = np.unpackbits(byte_grid, axis=1, bitorder="big")
    bits = all_bits[:, : ifd.tile_width * ifd.bits_per_sample]
    bits = bits.reshape(ifd.tile_length, ifd.tile_width, ifd.bits_per_sample)
    weights = (1 << np.arange(ifd.bits_per_sample - 1, -1, -1)).astype(np.uint32)
    return (bits.astype(np.uint32) * weights).sum(axis=2).astype(out_dtype)


def read_window(
    source: RangeSource,
    ifd: TiffIFD,
    row_start: int,
    row_end: int,
    col_start: int,
    col_end: int,
) -> np.ndarray:
    """Reads only the tiles intersecting [row_start:row_end, col_start:col_end]
    -- never the whole raster -- decompresses them, and assembles exactly
    the requested window as a 2D array, always in native machine byte
    order. Byte-aligned rasters (8-bit SCL, 16-bit reflectance bands, where
    present) use a fast path; any other bit depth from 1-32 (e.g. real
    Sentinel-2 L2A COGs' 15-bit reflectance samples) is decoded via generic
    bit unpacking -- see `_decode_tile`.
    """
    if ifd.compression not in (1, 8):
        raise UnsupportedTiffError(
            f"unsupported TIFF compression {ifd.compression} (only none=1 or Adobe Deflate=8)"
        )
    if ifd.predictor not in (1, 2):
        raise UnsupportedTiffError(f"unsupported TIFF predictor {ifd.predictor}")
    if not (_MIN_BITS_PER_SAMPLE <= ifd.bits_per_sample <= _MAX_BITS_PER_SAMPLE):
        raise UnsupportedTiffError(
            f"unsupported bits_per_sample {ifd.bits_per_sample} "
            f"(must be between {_MIN_BITS_PER_SAMPLE} and {_MAX_BITS_PER_SAMPLE})"
        )
    if ifd.sample_format not in (1, 2):
        raise UnsupportedTiffError(
            f"unsupported sample_format {ifd.sample_format} (only unsigned=1 or signed=2 integers)"
        )

    row_start = max(0, row_start)
    col_start = max(0, col_start)
    row_end = min(ifd.height, row_end)
    col_end = min(ifd.width, col_end)
    if row_end <= row_start or col_end <= col_start:
        raise UnsupportedTiffError("requested window does not overlap the raster")

    tiles_across = (ifd.width + ifd.tile_width - 1) // ifd.tile_width

    tile_row_start = row_start // ifd.tile_length
    tile_row_end = (row_end - 1) // ifd.tile_length
    tile_col_start = col_start // ifd.tile_width
    tile_col_end = (col_end - 1) // ifd.tile_width

    out_dtype = _SUPPORTED_SAMPLE_DTYPES.get(ifd.bits_per_sample, np.dtype(np.uint32))
    predictor_dtype = np.uint64 if out_dtype == np.uint32 else np.uint32
    predictor_modulus = 1 << ifd.bits_per_sample

    out = np.zeros((row_end - row_start, col_end - col_start), dtype=out_dtype)

    for tile_row in range(tile_row_start, tile_row_end + 1):
        for tile_col in range(tile_col_start, tile_col_end + 1):
            tile_index = tile_row * tiles_across + tile_col
            if tile_index >= len(ifd.tile_offsets):
                raise UnsupportedTiffError(f"tile index {tile_index} out of range")

            offset = ifd.tile_offsets[tile_index]
            length = ifd.tile_byte_counts[tile_index]
            if length == 0:
                # A sparse/empty tile (COG allows zero-length tiles for
                # fully-nodata regions) -- treat as all-nodata (zero).
                continue

            raw = source.read_range(offset, length)
            decoded = zlib.decompress(raw) if ifd.compression == 8 else raw

            tile_array = _decode_tile(decoded, ifd, out_dtype=out_dtype)
            if ifd.predictor == 2:
                tile_array = np.cumsum(tile_array.astype(predictor_dtype), axis=1).astype(
                    predictor_dtype
                )
                tile_array = (tile_array % predictor_modulus).astype(out_dtype)

            tile_row0 = tile_row * ifd.tile_length
            tile_col0 = tile_col * ifd.tile_width
            r0, r1 = max(row_start, tile_row0), min(row_end, tile_row0 + ifd.tile_length)
            c0, c1 = max(col_start, tile_col0), min(col_end, tile_col0 + ifd.tile_width)

            out[r0 - row_start : r1 - row_start, c0 - col_start : c1 - col_start] = tile_array[
                r0 - tile_row0 : r1 - tile_row0, c0 - tile_col0 : c1 - tile_col0
            ]

    return out
