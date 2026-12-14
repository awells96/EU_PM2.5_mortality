#!/usr/bin/env python3
"""
Aggregate a fine GeoTIFF (e.g. FuturePop 1 km, EPSG:4326) onto the grid of a coarser
target NetCDF (e.g. the EMEP/CAMS file), by exact block aggregation.

Why not interpolate? Population is a COUNT per cell. Bilinear/nearest resampling does not
conserve counts (you'd get totals that are wrong by large factors). Summing the fine pixels
inside each coarse cell conserves the total. Use method="mean" only if the raster is a
density (people per km2), not a count.

This only works when the target cell edges fall on source pixel edges and the cell size is an
integer multiple of the source pixel size. That is checked, and a clear error is raised if not
(true for the EMEP/CAMS grid: 0.1 x 0.05 deg cells = 12 x 6 pixels of 1/120 deg).

Requires tif_to_netcdf.py (same folder) plus: rioxarray xarray netCDF4 dask

Notebook use:
    from regrid_tif_to_target import regrid_tif_to_target
    out = regrid_tif_to_target(tif, target_nc, name="F_0_4", out_path="pop_on_emep_grid.nc")
CLI:
    python regrid_tif_to_target.py input.tif target.nc -o out.nc --name F_0_4
"""
import argparse
from pathlib import Path

import numpy as np
import xarray as xr

from tif_to_netcdf import tif_to_dataarray


def _check_int(x, what, tol=1e-3):
    r = round(x)
    if abs(x - r) > tol:
        raise ValueError(
            f"Target grid is not aligned with the source grid: {what} = {x:.5f} "
            f"(needs to be a whole number). Block aggregation would be inexact; use an "
            f"area-weighted regridder (e.g. xESMF conservative) instead."
        )
    return int(r)


def regrid_tif_to_target(tif_path, target_nc, name=None, out_path=None,
                         method="sum", target_lat="latitude", target_lon="longitude"):
    if method not in ("sum", "mean"):
        raise ValueError("method must be 'sum' or 'mean'")

    src = tif_to_dataarray(tif_path, name=name)          # dims (lat, lon), lat descending
    with xr.open_dataset(target_nc) as t:
        tlat = t[target_lat].values.astype("float64")
        tlon = t[target_lon].values.astype("float64")
        tlat_attrs, tlon_attrs = dict(t[target_lat].attrs), dict(t[target_lon].attrs)
    if not (np.all(np.diff(tlat) > 0) and np.all(np.diff(tlon) > 0)):
        raise ValueError("Target lat/lon are expected to be ascending")

    # Source geometry. Pixel size is taken as the *nominal* size (rounded), because the TIFF stores
    # a slightly truncated value (0.0083333333 vs 1/120), which would otherwise cause tiny misalignment.
    dy = abs(float(src.lat[1] - src.lat[0])); dx = abs(float(src.lon[1] - src.lon[0]))
    dy_n, dx_n = 1.0 / round(1.0 / dy), 1.0 / round(1.0 / dx)
    if abs(dy - dy_n) > 1e-8 or abs(dx - dx_n) > 1e-8:
        raise ValueError(f"Source pixel size {dx},{dy} not close to 1/N degrees")
    src_top = float(src.lat[0]) + dy_n / 2             # top edge of first row
    src_left = float(src.lon[0]) - dx_n / 2            # left edge of first column

    # Target geometry (cell centres -> edges)
    tdy = float(np.median(np.diff(tlat))); tdx = float(np.median(np.diff(tlon)))
    t_top = tlat[-1] + tdy / 2
    t_left = tlon[0] - tdx / 2

    fy = _check_int(tdy / dy_n, "target/source cell height ratio")
    fx = _check_int(tdx / dx_n, "target/source cell width ratio")
    row0 = _check_int((src_top - t_top) / dy_n, "row offset of target top edge")
    col0 = _check_int((t_left - src_left) / dx_n, "column offset of target left edge")
    nrows, ncols = tlat.size * fy, tlon.size * fx
    if row0 < 0 or col0 < 0 or row0 + nrows > src.sizes["lat"] or col0 + ncols > src.sizes["lon"]:
        raise ValueError("Target grid extends beyond the source raster; cannot aggregate exactly.")
    print(f"Block size: {fy} rows x {fx} cols per target cell; window rows {row0}:{row0+nrows}, cols {col0}:{col0+ncols}")

    win = src.isel(lat=slice(row0, row0 + nrows), lon=slice(col0, col0 + ncols)).load()  # ~135 MB here
    win = win.drop_vars(["lat", "lon"])                 # block ops are positional; coords re-attached below
    cw = win.coarsen(lat=fy, lon=fx)
    if method == "sum":
        agg = cw.sum(skipna=True)
        valid = win.notnull().coarsen(lat=fy, lon=fx).sum()
        agg = agg.where(valid > 0)                      # all-nodata blocks stay NaN, not 0
    else:
        agg = cw.mean(skipna=True)

    agg = agg.isel(lat=slice(None, None, -1))           # source is north->south, target is south->north
    agg = agg.assign_coords(lat=tlat, lon=tlon).rename({"lat": target_lat, "lon": target_lon})
    agg[target_lat].attrs, agg[target_lon].attrs = tlat_attrs, tlon_attrs
    agg = agg.astype("float32")
    agg.name = src.name
    agg.attrs = dict(src.attrs)
    agg.attrs["regridding"] = f"{method} of source pixels within each target cell ({fy}x{fx} block aggregation)"
    agg.attrs["cell_methods"] = "area: sum" if method == "sum" else "area: mean"
    agg = agg.drop_vars("spatial_ref", errors="ignore")

    if method == "sum":  # conservation check
        a, b = float(win.sum(skipna=True)), float(agg.sum(skipna=True))
        print(f"Total in window: {a:,.1f}   total on target grid: {b:,.1f}   rel. diff: {abs(a-b)/max(abs(a),1e-30):.2e}")

    if out_path:
        enc = dict(dtype="float32", _FillValue=np.float32(-99999.0), zlib=True, complevel=4, shuffle=True)
        agg.to_dataset().to_netcdf(out_path, encoding={agg.name: enc})
        print(f"Wrote {out_path}")
    return agg


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tif"); p.add_argument("target_nc")
    p.add_argument("-o", "--output"); p.add_argument("--name")
    p.add_argument("--method", choices=["sum", "mean"], default="sum")
    args, _ = p.parse_known_args()   # tolerant of Jupyter's extra argv
    out = args.output or str(Path(args.tif).with_suffix("")) + "_regridded.nc"
    regrid_tif_to_target(args.tif, args.target_nc, name=args.name, out_path=out, method=args.method)


if __name__ == "__main__":
    main()
