"""Test fetching tiles from a GeoTIFF."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import rasterio
from async_tiff.store import LocalStore
from rasterio.enums import ColorInterp
from rasterio.transform import from_origin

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
async def test_nir_colorinterp(tmp_path: Path) -> None:
    path = tmp_path / "rgb_nir.tif"
    colors = (ColorInterp.red, ColorInterp.green, ColorInterp.blue, ColorInterp.nir)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=16,
        height=16,
        count=4,
        dtype="uint8",
        crs="EPSG:4326",
        transform=from_origin(0, 16, 1, 1),
        tiled=True,
        photometric="RGB",
    ) as dst:
        dst.colorinterp = colors

    geotiff = await GeoTIFF.open(path.name, store=LocalStore(tmp_path))
    assert geotiff.colorinterp == colors
