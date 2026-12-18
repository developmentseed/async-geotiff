"""Test fetching tiles from a GeoTIFF."""

from __future__ import annotations

from typing import TYPE_CHECKING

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
