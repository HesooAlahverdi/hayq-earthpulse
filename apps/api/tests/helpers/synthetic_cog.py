"""Builds minimal, valid, tiled classic-TIFF byte strings for tests --
just enough GeoTIFF structure for `app.services.quality.tiff_reader` to
parse, with no real geospatial library involved. This lets tests exercise
real TIFF parsing/tile-decoding/predictor logic against local synthetic
data, with no live internet and no dependency on rasterio/GDAL/tifffile.
"""

from __future__ import annotations

import struct
import zlib

import numpy as np

_GEO_KEY_HEADER_VERSION = 1
_GEO_KEY_REVISION = 1
_GEO_KEY_MINOR_REVISION = 0
_GT_MODEL_TYPE_GEO_KEY = 1024
_GT_RASTER_TYPE_GEO_KEY = 1025
_PROJECTED_CS_TYPE_GEO_KEY = 3072


def _apply_horizontal_predictor(tile: np.ndarray, *, bits_per_sample: int) -> np.ndarray:
    dtype = np.uint8 if bits_per_sample == 8 else np.uint16
    work_dtype = np.int32
    diffed = tile.astype(work_dtype).copy()
    diffed[:, 1:] = tile[:, 1:].astype(work_dtype) - tile[:, :-1].astype(work_dtype)
    modulus = 1 << bits_per_sample
    return (diffed % modulus).astype(dtype)


def _pack_bits_msb_first(tile: np.ndarray, *, bits_per_sample: int) -> bytes:
    """Packs a `(tile_length, tile_width)` array of integer sample values
    (each in `[0, 2**bits_per_sample)`) into TIFF's bit-packed row layout:
    samples packed MSB-first, each row independently padded to a byte
    boundary -- the encoder-side mirror of
    `app.services.quality.tiff_reader._decode_tile`'s generic bit-unpacking
    path, used here to build non-byte-aligned (e.g. real Sentinel-2 15-bit)
    synthetic test rasters.
    """
    tile_length, tile_width = tile.shape
    bit_planes = ((tile[:, :, None] >> np.arange(bits_per_sample - 1, -1, -1)) & 1).astype(np.uint8)
    flat_bits = bit_planes.reshape(tile_length, tile_width * bits_per_sample)
    pad = (-flat_bits.shape[1]) % 8
    if pad:
        flat_bits = np.concatenate(
            [flat_bits, np.zeros((tile_length, pad), dtype=np.uint8)], axis=1
        )
    packed_rows = np.packbits(flat_bits, axis=1, bitorder="big")
    return packed_rows.tobytes()


def build_minimal_cog(
    *,
    pixel_values: np.ndarray,
    tile_width: int,
    tile_length: int,
    epsg: int,
    origin_x: float,
    origin_y: float,
    pixel_size: float,
    compression: int = 8,
    predictor: int = 1,
    nodata: int | None = None,
    bits_per_sample: int = 8,
) -> bytes:
    """Returns the raw bytes of a minimal tiled classic TIFF (little-endian)
    with just enough GeoTIFF tags for `parse_tiff_ifd`/`read_window` to
    read it. `pixel_values` is a 2D array (the full raster): `uint8` for
    `bits_per_sample=8` (e.g. SCL), `uint16` for `bits_per_sample=16` (e.g.
    Sentinel-2 reflectance bands as delivered by some providers), or any
    other value from 1-32 -- bit-packed MSB-first, matching real Sentinel-2
    L2A COGs on Microsoft Planetary Computer, which declare
    `bits_per_sample=15`.
    """
    byte_aligned = bits_per_sample in (8, 16)
    if bits_per_sample == 8:
        dtype = np.uint8
    elif bits_per_sample == 16:
        dtype = np.uint16
    else:
        dtype = np.uint32
    height, width = pixel_values.shape
    tiles_across = (width + tile_width - 1) // tile_width
    tiles_down = (height + tile_length - 1) // tile_length

    tile_payloads: list[bytes] = []
    for tile_row in range(tiles_down):
        for tile_col in range(tiles_across):
            tile = np.zeros((tile_length, tile_width), dtype=dtype)
            r0, r1 = tile_row * tile_length, min(height, (tile_row + 1) * tile_length)
            c0, c1 = tile_col * tile_width, min(width, (tile_col + 1) * tile_width)
            tile[: r1 - r0, : c1 - c0] = pixel_values[r0:r1, c0:c1]

            if predictor == 2:
                if byte_aligned:
                    tile = _apply_horizontal_predictor(tile, bits_per_sample=bits_per_sample)
                else:
                    modulus = 1 << bits_per_sample
                    diffed = tile.astype(np.int64)
                    diffed[:, 1:] = tile[:, 1:].astype(np.int64) - tile[:, :-1].astype(np.int64)
                    tile = (diffed % modulus).astype(dtype)

            if byte_aligned:
                # This builder always writes a little-endian ("II")
                # header, so byte-aligned tile sample bytes must be
                # little-endian too.
                little_endian_dtype = np.dtype(dtype).newbyteorder("<")
                raw = tile.astype(little_endian_dtype).tobytes()
            else:
                raw = _pack_bits_msb_first(tile, bits_per_sample=bits_per_sample)
            payload = zlib.compress(raw) if compression == 8 else raw
            tile_payloads.append(payload)

    geokeys = (
        _GEO_KEY_HEADER_VERSION,
        _GEO_KEY_REVISION,
        _GEO_KEY_MINOR_REVISION,
        3,
        _GT_MODEL_TYPE_GEO_KEY,
        0,
        1,
        1,
        _GT_RASTER_TYPE_GEO_KEY,
        0,
        1,
        1,
        _PROJECTED_CS_TYPE_GEO_KEY,
        0,
        1,
        epsg,
    )

    num_tiles = len(tile_payloads)

    tags: list[tuple[int, int, int, object]] = [
        (256, 3, 1, width),  # ImageWidth (SHORT)
        (257, 3, 1, height),  # ImageLength
        (258, 3, 1, bits_per_sample),  # BitsPerSample
        (259, 3, 1, compression),  # Compression
        (262, 3, 1, 1),  # PhotometricInterpretation
        (277, 3, 1, 1),  # SamplesPerPixel
        (317, 3, 1, predictor),  # Predictor
        (322, 3, 1, tile_width),  # TileWidth
        (323, 3, 1, tile_length),  # TileLength
        (324, 4, num_tiles, "TILE_OFFSETS"),  # TileOffsets (LONG array, filled below)
        (325, 4, num_tiles, "TILE_BYTE_COUNTS"),  # TileByteCounts (LONG array)
        (339, 3, 1, 1),  # SampleFormat = unsigned int
        (33550, 12, 3, (pixel_size, pixel_size, 0.0)),  # ModelPixelScaleTag
        (33922, 12, 6, (0.0, 0.0, 0.0, origin_x, origin_y, 0.0)),  # ModelTiepointTag
        (34735, 3, len(geokeys), geokeys),  # GeoKeyDirectoryTag
    ]
    if nodata is not None:
        nodata_bytes = str(nodata).encode("ascii") + b"\x00"
        tags.append((42113, 2, len(nodata_bytes), nodata_bytes))

    endian = "<"
    header_size = 8
    ifd_size = 2 + len(tags) * 12 + 4
    ifd_offset = header_size
    arrays_offset = ifd_offset + ifd_size

    array_offsets: dict[int, int] = {}
    cursor = arrays_offset
    array_blobs: list[bytes] = []
    for tag, typ, count, value in tags:
        size = {1: 1, 2: 1, 3: 2, 4: 4, 12: 8}[typ]
        total = size * count
        if total <= 4:
            continue
        array_offsets[tag] = cursor
        if value in ("TILE_OFFSETS", "TILE_BYTE_COUNTS"):
            array_blobs.append(b"")  # placeholder, filled in below
        elif typ == 12:
            array_blobs.append(struct.pack(endian + f"{count}d", *value))
        elif typ == 3:
            array_blobs.append(struct.pack(endian + f"{count}H", *value))
        elif typ == 2:
            array_blobs.append(value)
        else:
            raise AssertionError(f"unhandled array tag type {typ}")
        cursor += total

    tile_data_offset = cursor
    tile_offsets = []
    running = tile_data_offset
    for payload in tile_payloads:
        tile_offsets.append(running)
        running += len(payload)
    tile_byte_counts = [len(p) for p in tile_payloads]

    # Now that we know real tile offsets/counts, materialize those two
    # arrays' bytes (they were placeholders above).
    resolved_blobs = []
    blob_iter = iter(array_blobs)
    for _tag, typ, count, value in tags:
        size = {1: 1, 2: 1, 3: 2, 4: 4, 12: 8}[typ]
        total = size * count
        if total <= 4:
            continue
        blob = next(blob_iter)
        if value == "TILE_OFFSETS":
            blob = struct.pack(endian + f"{count}I", *tile_offsets)
        elif value == "TILE_BYTE_COUNTS":
            blob = struct.pack(endian + f"{count}I", *tile_byte_counts)
        resolved_blobs.append(blob)

    def inline_or_offset(tag: int, typ: int, count: int, value: object) -> bytes:
        size = {1: 1, 2: 1, 3: 2, 4: 4, 12: 8}[typ]
        total = size * count
        if total <= 4:
            if value == "TILE_OFFSETS":
                packed = struct.pack(endian + f"{count}I", *tile_offsets)
            elif value == "TILE_BYTE_COUNTS":
                packed = struct.pack(endian + f"{count}I", *tile_byte_counts)
            elif typ == 3:
                values = value if isinstance(value, tuple) else (value,)
                packed = struct.pack(endian + f"{count}H", *values)
            elif typ == 4:
                values = value if isinstance(value, tuple) else (value,)
                packed = struct.pack(endian + f"{count}I", *values)
            else:
                raise AssertionError(f"unhandled inline tag type {typ}")
            return packed.ljust(4, b"\x00")
        return struct.pack(endian + "I", array_offsets[tag])

    ifd = struct.pack(endian + "H", len(tags))
    for tag, typ, count, value in tags:
        ifd += struct.pack(endian + "HHI", tag, typ, count)
        ifd += inline_or_offset(tag, typ, count, value)
    ifd += struct.pack(endian + "I", 0)  # no next IFD

    header = b"II" + struct.pack(endian + "H", 42) + struct.pack(endian + "I", ifd_offset)

    body = header + ifd + b"".join(resolved_blobs)
    body = body.ljust(tile_data_offset, b"\x00")
    body += b"".join(tile_payloads)
    return body
