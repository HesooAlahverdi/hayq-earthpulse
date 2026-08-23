"""Tests for the minimal windowed COG reader, against local synthetic
TIFF fixtures only -- no live internet, no rasterio/GDAL/tifffile.
"""

import numpy as np
import pytest

from app.services.quality.tiff_reader import (
    AffineTransform,
    UnsupportedTiffError,
    compute_pixel_window,
    parse_tiff_ifd,
    read_window,
)
from tests.helpers.synthetic_cog import build_minimal_cog


class LocalRangeSource:
    """A RangeSource backed by an in-memory buffer, tracking every byte
    "transferred" exactly like a real HTTP range source would, and
    recording each requested (offset, length) so tests can assert only
    small, targeted ranges were ever fetched (never the whole file).
    """

    def __init__(self, buf: bytes) -> None:
        self.buf = buf
        self.bytes_read = 0
        self.requests: list[tuple[int, int]] = []

    def read_range(self, offset: int, length: int) -> bytes:
        chunk = self.buf[offset : offset + length]
        self.bytes_read += len(chunk)
        self.requests.append((offset, length))
        return chunk


def _make_scl_raster(size: int = 20) -> np.ndarray:
    values = np.full((size, size), 4, dtype=np.uint8)  # vegetation everywhere
    values[0:5, 0:5] = 8  # medium cloud block
    values[size - 5 : size, size - 5 : size] = 0  # no-data block
    return values


def test_parses_header_and_geotiff_tags():
    raster = _make_scl_raster()
    data = build_minimal_cog(
        pixel_values=raster,
        tile_width=8,
        tile_length=8,
        epsg=32638,
        origin_x=600000.0,
        origin_y=4400000.0,
        pixel_size=20.0,
        compression=8,
        predictor=1,
    )
    ifd = parse_tiff_ifd(LocalRangeSource(data))

    assert ifd.width == 20
    assert ifd.height == 20
    assert ifd.tile_width == 8
    assert ifd.tile_length == 8
    assert ifd.compression == 8
    assert ifd.predictor == 1
    assert ifd.bits_per_sample == 8
    assert ifd.epsg == 32638
    assert len(ifd.tile_offsets) == 9  # 3x3 tiles for a 20x20 raster with 8x8 tiles
    assert len(ifd.tile_byte_counts) == 9


@pytest.mark.parametrize("compression,predictor", [(8, 1), (8, 2), (1, 1)])
def test_read_window_full_extent_matches_original(compression, predictor):
    raster = (np.arange(20 * 20) % 12).reshape(20, 20).astype(np.uint8)
    data = build_minimal_cog(
        pixel_values=raster,
        tile_width=8,
        tile_length=8,
        epsg=32638,
        origin_x=0.0,
        origin_y=0.0,
        pixel_size=20.0,
        compression=compression,
        predictor=predictor,
    )
    source = LocalRangeSource(data)
    ifd = parse_tiff_ifd(source)
    window = read_window(source, ifd, 0, 20, 0, 20)

    assert np.array_equal(window, raster)


def test_read_window_partial_matches_and_reads_far_fewer_bytes_than_full_file():
    raster = _make_scl_raster()
    data = build_minimal_cog(
        pixel_values=raster,
        tile_width=8,
        tile_length=8,
        epsg=32638,
        origin_x=0.0,
        origin_y=0.0,
        pixel_size=20.0,
        compression=8,
        predictor=1,
    )
    source = LocalRangeSource(data)
    ifd = parse_tiff_ifd(source)

    window = read_window(source, ifd, 0, 5, 0, 5)

    assert np.array_equal(window, raster[0:5, 0:5])
    # Only the header read + exactly the one overlapping tile were fetched
    # -- never all 9 tiles that make up the full raster.
    assert len(source.requests) == 2  # header chunk, then one tile
    tile_requests_only = source.requests[1:]
    assert len(tile_requests_only) < len(ifd.tile_offsets)


def test_full_raster_read_still_transfers_less_than_a_naive_full_download_would():
    """A larger synthetic raster (multiple tiles) makes the "windowed, not
    full download" property meaningful: reading a small sub-window must
    only fetch the tiles it overlaps, not all of them.
    """
    raster = _make_scl_raster(size=64)
    data = build_minimal_cog(
        pixel_values=raster,
        tile_width=16,
        tile_length=16,
        epsg=32638,
        origin_x=0.0,
        origin_y=0.0,
        pixel_size=20.0,
        compression=8,
        predictor=1,
    )
    source = LocalRangeSource(data)
    ifd = parse_tiff_ifd(source)

    # Only the top-left 16x16 tile.
    window = read_window(source, ifd, 0, 16, 0, 16)

    assert np.array_equal(window, raster[0:16, 0:16])
    tiles_across = (64 + 16 - 1) // 16
    total_tiles = tiles_across * tiles_across
    assert total_tiles > 1
    # Requested exactly one tile's worth of tile data, not all of them.
    tile_requests = source.requests[1:]  # first request is the header
    assert len(tile_requests) == 1


def test_no_data_block_round_trips_correctly():
    raster = _make_scl_raster()
    data = build_minimal_cog(
        pixel_values=raster,
        tile_width=8,
        tile_length=8,
        epsg=32638,
        origin_x=0.0,
        origin_y=0.0,
        pixel_size=20.0,
        compression=8,
        predictor=1,
    )
    source = LocalRangeSource(data)
    ifd = parse_tiff_ifd(source)
    window = read_window(source, ifd, 15, 20, 15, 20)

    assert np.all(window == 0)


def test_compute_pixel_window_clamps_to_raster_bounds():
    # Raster spans x:[600000, 600400], y:[4399600, 4400000] (20x20 px @ 20m).
    transform = AffineTransform(20.0, 0.0, 600000.0, 0.0, -20.0, 4400000.0)
    # A bounding box that genuinely encompasses the whole raster and then
    # some, on every side.
    row_start, row_end, col_start, col_end = compute_pixel_window(
        transform,
        width=20,
        height=20,
        minx=0,
        miny=0,
        maxx=2_000_000,
        maxy=8_000_000,
    )
    assert (row_start, row_end, col_start, col_end) == (0, 20, 0, 20)


def test_compute_pixel_window_small_box():
    transform = AffineTransform(20.0, 0.0, 600000.0, 0.0, -20.0, 4400000.0)
    row_start, row_end, col_start, col_end = compute_pixel_window(
        transform, width=20, height=20, minx=600010, miny=4399910, maxx=600090, maxy=4399990
    )
    assert (row_start, row_end, col_start, col_end) == (0, 5, 0, 5)


def test_bigtiff_is_rejected():
    raster = _make_scl_raster()
    data = bytearray(
        build_minimal_cog(
            pixel_values=raster,
            tile_width=8,
            tile_length=8,
            epsg=32638,
            origin_x=0.0,
            origin_y=0.0,
            pixel_size=20.0,
        )
    )
    data[2:4] = (43).to_bytes(2, "little")  # BigTIFF magic number

    with pytest.raises(UnsupportedTiffError, match="BigTIFF"):
        parse_tiff_ifd(LocalRangeSource(bytes(data)))


def test_bad_byte_order_marker_is_rejected():
    with pytest.raises(UnsupportedTiffError, match="byte-order"):
        parse_tiff_ifd(LocalRangeSource(b"XX" + b"\x00" * 30))


def test_unsupported_compression_is_rejected():
    raster = _make_scl_raster()
    data = build_minimal_cog(
        pixel_values=raster,
        tile_width=8,
        tile_length=8,
        epsg=32638,
        origin_x=0.0,
        origin_y=0.0,
        pixel_size=20.0,
        compression=5,  # LZW -- not supported by this minimal reader
    )
    source = LocalRangeSource(data)
    ifd = parse_tiff_ifd(source)

    with pytest.raises(UnsupportedTiffError, match="compression"):
        read_window(source, ifd, 0, 20, 0, 20)


def test_window_entirely_outside_raster_raises():
    raster = _make_scl_raster()
    data = build_minimal_cog(
        pixel_values=raster,
        tile_width=8,
        tile_length=8,
        epsg=32638,
        origin_x=600000.0,
        origin_y=4400000.0,
        pixel_size=20.0,
    )
    source = LocalRangeSource(data)
    ifd = parse_tiff_ifd(source)

    with pytest.raises(UnsupportedTiffError, match="does not overlap"):
        read_window(source, ifd, 1000, 1010, 1000, 1010)


def test_rotated_transform_is_rejected():
    with pytest.raises(UnsupportedTiffError, match="rotated"):
        AffineTransform(20.0, 5.0, 0.0, 0.0, -20.0, 0.0)


# --- 15/16-bit reflectance-band support (Milestone 5C-1) ----------------


def test_16bit_byte_aligned_round_trips_with_predictor():
    raster = (np.arange(20 * 20) % 5000 + 100).reshape(20, 20).astype(np.uint16)
    data = build_minimal_cog(
        pixel_values=raster,
        tile_width=8,
        tile_length=8,
        epsg=32638,
        origin_x=600000.0,
        origin_y=4400000.0,
        pixel_size=10.0,
        compression=8,
        predictor=2,
        bits_per_sample=16,
    )
    source = LocalRangeSource(data)
    ifd = parse_tiff_ifd(source)

    assert ifd.bits_per_sample == 16
    window = read_window(source, ifd, 0, 20, 0, 20)
    assert window.dtype == np.uint16
    assert np.array_equal(window, raster)


@pytest.mark.parametrize("predictor", [1, 2])
def test_15bit_packed_reflectance_band_round_trips(predictor):
    """Real Sentinel-2 L2A COGs on Microsoft Planetary Computer declare
    `BitsPerSample=15` (Sentinel-2's native radiometric resolution) with
    samples bit-packed, not byte-aligned -- found during live verification
    against the real catalog. This is the regression test for that."""
    raster = (np.arange(20 * 20) % 30000 + 50).reshape(20, 20).astype(np.uint32)
    data = build_minimal_cog(
        pixel_values=raster,
        tile_width=8,
        tile_length=8,
        epsg=32638,
        origin_x=600000.0,
        origin_y=4400000.0,
        pixel_size=10.0,
        compression=8,
        predictor=predictor,
        bits_per_sample=15,
    )
    source = LocalRangeSource(data)
    ifd = parse_tiff_ifd(source)

    assert ifd.bits_per_sample == 15
    window = read_window(source, ifd, 0, 20, 0, 20)
    assert np.array_equal(window, raster)

    partial = read_window(source, ifd, 5, 12, 3, 9)
    assert np.array_equal(partial, raster[5:12, 3:9])


def test_15bit_row_is_byte_padded_independently():
    """Each tile row is byte-aligned independently per TIFF 6.0 -- a
    non-multiple-of-8 tile_width still round-trips correctly."""
    raster = (np.arange(9 * 9) % 30000).reshape(9, 9).astype(np.uint32)
    data = build_minimal_cog(
        pixel_values=raster,
        tile_width=9,
        tile_length=9,
        epsg=32638,
        origin_x=0.0,
        origin_y=0.0,
        pixel_size=10.0,
        compression=1,
        predictor=1,
        bits_per_sample=15,
    )
    source = LocalRangeSource(data)
    ifd = parse_tiff_ifd(source)
    window = read_window(source, ifd, 0, 9, 0, 9)
    assert np.array_equal(window, raster)


def test_bits_per_sample_out_of_supported_range_is_rejected():
    raster = np.zeros((8, 8), dtype=np.uint32)
    data = build_minimal_cog(
        pixel_values=raster,
        tile_width=8,
        tile_length=8,
        epsg=32638,
        origin_x=0.0,
        origin_y=0.0,
        pixel_size=10.0,
        bits_per_sample=15,
    )
    source = LocalRangeSource(data)
    ifd = parse_tiff_ifd(source)
    ifd.bits_per_sample = 33

    with pytest.raises(UnsupportedTiffError, match="bits_per_sample"):
        read_window(source, ifd, 0, 8, 0, 8)
