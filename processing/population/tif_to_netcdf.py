#!/usr/bin/env python3
"""
Convert a single-band GeoTIFF into a NetCDF file via an xarray DataArray.

Written for the FuturePop 1 km rasters (global, EPSG:4326, float32, nodata=-99999,
43200 x 17280 px ~ 3 GB uncompressed), but works for any single-band GeoTIFF.

Requirements:
    pip install rioxarray xarray netCDF4 dask

Usage:
    python tif_to_netcdf.py input.tif                 # writes input.nc
    python tif_to_netcdf.py input.tif -o out.nc --name F_0_4
    # or from Python:
    #   from tif_to_netcdf import tif_to_dataarray
    #   da = tif_to_dataarray("input.tif")
"""
import argparse
from pathlib import Path

import numpy as np
import rioxarray as rxr  # noqa: F401  (registers the .rio accessor)
import xarray as xr


def tif_to_dataarray(tif_path, name=None, chunk=2048):
    """Open a single-band GeoTIFF lazily as a CF-friendly xarray.DataArray (dims: lat, lon)."""
    tif_path = Path(tif_path)

    # masked=True -> nodata pixels become NaN (instead of -99999 polluting any stats).
    # chunks -> dask-backed, so the ~3 GB array is never fully in memory at once.
    da = rxr.open_rasterio(tif_path, masked=True, chunks={"x": chunk, "y": chunk})

    if da.sizes["band"] != 1:
        raise ValueError(
            f"Expected 1 band, found {da.sizes['band']}. "
            "Select one with da.sel(band=...) or extend this script."
        )
    da = da.squeeze("band", drop=True)

    # CF-style dimension names for geographic (lat/lon) data
    if da.rio.crs is not None and da.rio.crs.is_geographic:
        da = da.rename({"x": "lon", "y": "lat"})
        da["lon"].attrs.update(standard_name="longitude", long_name="longitude", units="degrees_east", axis="X")
        da["lat"].attrs.update(standard_name="latitude", long_name="latitude", units="degrees_north", axis="Y")

    da.name = name or tif_path.stem

    # Preserve the TIFF's own descriptive tags (title, licence, etc.)
    tags = da.attrs.copy()
    da.attrs = {k: v for k, v in tags.items() if k not in ("_FillValue", "scale_factor", "add_offset")}
    da.attrs["source_file"] = tif_path.name
    return da


def dataarray_to_netcdf(da, out_path, complevel=4):
    """Write with zlib compression and chunking that matches the raster's tiling."""
    ny, nx = da.shape
    ds = da.to_dataset()
    ds.encoding = {}
    ds[da.name].encoding.update(
        dtype="float32",
        _FillValue=np.float32(-99999.0),  # keep the source's nodata convention on disk
        zlib=True,
        complevel=complevel,
        shuffle=True,
        chunksizes=(min(512, ny), min(512, nx)),
    )
    ds.attrs["Conventions"] = "CF-1.8"
    ds.to_netcdf(out_path, format="NETCDF4")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tif")
    p.add_argument("-o", "--output", help="output .nc path (default: <tif stem>.nc)")
    p.add_argument("--name", help="variable name (default: tif file stem)")
    p.add_argument("--complevel", type=int, default=4, help="zlib level 0-9")
    args = p.parse_args()

    out = Path(args.output) if args.output else Path(args.tif).with_suffix(".nc")
    da = tif_to_dataarray(args.tif, name=args.name)
    print(da)
    dataarray_to_netcdf(da, out, complevel=args.complevel)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
