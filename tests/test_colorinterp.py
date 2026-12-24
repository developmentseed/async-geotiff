"""Test fetching tiles from a GeoTIFF."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pytest
import rasterio
from async_tiff.store import LocalStore
from rasterio.enums import ColorInterp

from async_geotiff import GeoTIFF

from .image_list import ALL_TEST_IMAGES

if TYPE_CHECKING:
    from pathlib import Path

    from .conftest import LoadGeoTIFF, LoadRasterio


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("variant", "file_name"),
    ALL_TEST_IMAGES,
)
async def test_colorinterp(
    load_geotiff: LoadGeoTIFF,
    load_rasterio: LoadRasterio,
    variant: str,
    file_name: str,
) -> None:
    if (variant == "vantor" and file_name == "maxar_opendata_yellowstone_visual") or (
        variant == "rio-tiler" and file_name == "cog_rgb_with_stats"
    ):
        pytest.skip("Should our colorinterp map YCbCr to RGB?")

    geotiff = await load_geotiff(file_name, variant=variant)
    colorinterp = geotiff.colorinterp
    assert colorinterp is not None, "Expected color interpretation to be present."

    with load_rasterio(file_name, variant=variant) as rasterio_ds:
        rasterio_colorinterp = rasterio_ds.colorinterp

    assert rasterio_colorinterp == colorinterp


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "color",
    [color for color in ColorInterp if color >= ColorInterp.Y],
    ids=lambda color: color.name,
)
async def test_gdal_colorinterp_name(tmp_path: Path, color: ColorInterp) -> None:
    """Read each YCbCr, spectral and SAR band name as GDAL writes it."""
    with rasterio.open(
        tmp_path / "image.tif",
        "w",
        driver="GTiff",
        width=64,
        height=64,
        count=1,
        dtype="uint8",
        crs="EPSG:4326",
        transform=rasterio.transform.from_origin(0, 0, 0.01, 0.01),
        tiled=True,
        blockxsize=64,
        blockysize=64,
    ) as dst:
        dst.colorinterp = [color]

    geotiff = await GeoTIFF.open("image.tif", store=LocalStore(tmp_path))

    assert geotiff.colorinterp == (color,)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("count", "dtype"),
    [(2, "uint8"), (3, "uint8"), (2, "float32")],
)
async def test_gray_alpha(tmp_path: Path, count: int, dtype: str) -> None:
    """Find the alpha band of a gray image from its ExtraSamples tag."""
    data = np.full((count, 64, 64), 200, dtype=dtype)
    data[1, :32] = 0
    path = tmp_path / "image.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=64,
        height=64,
        count=count,
        dtype=dtype,
        crs="EPSG:4326",
        transform=rasterio.transform.from_origin(0, 0, 0.01, 0.01),
        tiled=True,
        blockxsize=64,
        blockysize=64,
        photometric="MINISBLACK",
        alpha="YES",
    ) as dst:
        dst.write(data)

    geotiff = await GeoTIFF.open(path.name, store=LocalStore(tmp_path))
    masked_array = (await geotiff.read()).as_masked()

    with rasterio.open(path) as src:
        assert geotiff.colorinterp == src.colorinterp
        rasterio_mask = np.ma.getmaskarray(src.read(masked=True))

    np.testing.assert_array_equal(np.ma.getmaskarray(masked_array), rasterio_mask)
