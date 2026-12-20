"""Test fetching tiles from a GeoTIFF."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pytest
import rasterio
from async_tiff.store import LocalStore
from rasterio.transform import from_origin
from rasterio.windows import Window

import async_geotiff
from async_geotiff.exceptions import WindowError

from .image_list import ALL_COG_IMAGES, ALL_DATA_IMAGES

if TYPE_CHECKING:
    from pathlib import Path

    from .conftest import LoadGeoTIFF, LoadRasterio


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("variant", "file_name"),
    ALL_DATA_IMAGES,
)
async def test_read_single_tile(
    load_geotiff: LoadGeoTIFF,
    load_rasterio: LoadRasterio,
    variant: str,
    file_name: str,
) -> None:
    """Test reading a window that fits within a single tile."""
    geotiff = await load_geotiff(file_name, variant=variant)

    # Read a small region within the first tile
    window = async_geotiff.Window(col_off=0, row_off=0, width=32, height=32)
    result = await geotiff.read(window=window)

    rasterio_window = Window(0, 0, 32, 32)
    with load_rasterio(file_name, variant=variant) as rasterio_ds:
        rasterio_data = rasterio_ds.read(window=rasterio_window)

    np.testing.assert_array_equal(result.data, rasterio_data)
    assert result.width == 32
    assert result.height == 32
    assert result.crs == geotiff.crs


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("variant", "file_name"),
    ALL_DATA_IMAGES,
)
async def test_read_spanning_tiles(
    load_geotiff: LoadGeoTIFF,
    load_rasterio: LoadRasterio,
    variant: str,
    file_name: str,
) -> None:
    """Test reading a window that spans multiple tiles."""
    geotiff = await load_geotiff(file_name, variant=variant)

    # Read a region that spans tile boundaries
    tile_width = geotiff.tile_width
    tile_height = geotiff.tile_height

    # Start in middle of first tile, end in middle of second tile
    col_start = tile_width // 2
    col_stop = min(tile_width + tile_width // 2, geotiff.width)
    row_start = tile_height // 2
    row_stop = min(tile_height + tile_height // 2, geotiff.height)

    window = async_geotiff.Window(
        col_off=col_start,
        row_off=row_start,
        width=col_stop - col_start,
        height=row_stop - row_start,
    )
    result = await geotiff.read(window=window)

    rasterio_window = Window(
        col_start,
        row_start,
        col_stop - col_start,
        row_stop - row_start,
    )
    with load_rasterio(file_name, variant=variant) as rasterio_ds:
        rasterio_data = rasterio_ds.read(window=rasterio_window)

    np.testing.assert_array_equal(result.data, rasterio_data)
    assert result.width == col_stop - col_start
    assert result.height == row_stop - row_start


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("variant", "file_name"),
    ALL_COG_IMAGES,
)
async def test_read_overview(
    load_geotiff: LoadGeoTIFF,
    load_rasterio: LoadRasterio,
    variant: str,
    file_name: str,
) -> None:
    """Test reading from an overview level."""
    geotiff = await load_geotiff(file_name, variant=variant)
    overview = geotiff.overviews[0]

    window = async_geotiff.Window(col_off=0, row_off=0, width=32, height=32)
    result = await overview.read(window=window)

    rasterio_window = Window(0, 0, 32, 32)
    with load_rasterio(file_name, variant=variant, OVERVIEW_LEVEL=0) as rasterio_ds:
        rasterio_data = rasterio_ds.read(window=rasterio_window)

    np.testing.assert_array_equal(result.data, rasterio_data)
    assert result.width == 32
    assert result.height == 32


@pytest.mark.asyncio
async def test_read_bounds_validation(
    load_geotiff: LoadGeoTIFF,
) -> None:
    """Test that read raises WindowError for invalid windows."""
    geotiff = await load_geotiff("uint8_rgb_deflate_block64_cog", variant="rasterio")

    # Negative start index
    with pytest.raises(WindowError, match="non-negative"):
        await geotiff.read(
            window=async_geotiff.Window(col_off=-1, row_off=0, width=10, height=10),
        )

    # Window extends past image bounds
    with pytest.raises(WindowError, match="outside image bounds"):
        await geotiff.read(
            window=async_geotiff.Window(
                col_off=0,
                row_off=0,
                width=10,
                height=geotiff.height + 1,
            ),
        )

    # Zero-size window
    with pytest.raises(WindowError, match="positive"):
        await geotiff.read(
            window=async_geotiff.Window(col_off=0, row_off=0, width=0, height=10),
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("variant", "file_name"),
    ALL_DATA_IMAGES,
)
async def test_read_full(
    load_geotiff: LoadGeoTIFF,
    load_rasterio: LoadRasterio,
    variant: str,
    file_name: str,
) -> None:
    geotiff = await load_geotiff(file_name, variant=variant)
    array = await geotiff.read()

    with load_rasterio(file_name, variant=variant) as rasterio_ds:
        rasterio_data = rasterio_ds.read()

    np.testing.assert_array_equal(array.data, rasterio_data)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("variant", "file_name"),
    ALL_DATA_IMAGES,
)
async def test_read_full_as_masked(
    load_geotiff: LoadGeoTIFF,
    load_rasterio: LoadRasterio,
    variant: str,
    file_name: str,
) -> None:
    geotiff = await load_geotiff(file_name, variant=variant)
    array = await geotiff.read()
    masked_array = array.as_masked()

    with load_rasterio(file_name, variant=variant) as rasterio_ds:
        rasterio_data = rasterio_ds.read(masked=True)

    np.testing.assert_array_equal(masked_array.mask, rasterio_data.mask)
    np.testing.assert_array_equal(masked_array.data, rasterio_data.data)
    assert masked_array.shape == rasterio_data.shape
    assert masked_array.dtype == rasterio_data.dtype


@pytest.mark.asyncio
@pytest.mark.parametrize("nodata", [np.nan, 0.1, -9999.0])
async def test_read_as_masked_float_nodata(tmp_path: Path, nodata: float) -> None:
    """Float nodata values are matched in the dtype of the data, including NaN."""
    data = np.arange(32 * 32, dtype=np.float32).reshape(32, 32)
    data[:4] = nodata
    path = tmp_path / "nodata.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=32,
        height=32,
        count=1,
        dtype=data.dtype,
        crs="EPSG:32633",
        transform=from_origin(500_000, 5_000_000, 10, 10),
        nodata=nodata,
        tiled=True,
        blockxsize=16,
        blockysize=16,
    ) as dst:
        dst.write(data, 1)

    geotiff = await async_geotiff.GeoTIFF.open(path.name, store=LocalStore(tmp_path))
    masked_array = (await geotiff.read()).as_masked()

    with rasterio.open(path) as src:
        rasterio_data = src.read(masked=True)

    assert masked_array.mask.sum() == 4 * 32
    np.testing.assert_array_equal(masked_array.mask, rasterio_data.mask)
    np.testing.assert_equal(masked_array.fill_value, rasterio_data.fill_value)
