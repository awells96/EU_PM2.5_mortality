"""
Regrid every FuturePop sex/age-bracket GeoTIFF in one directory onto a target grid and save ONE
NetCDF with a single variable `population(sex, age_bracket, latitude, longitude)`.

Needs tif_to_netcdf.py and regrid_tif_to_target.py in the same folder.
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from regrid_tif_to_target import regrid_tif_to_target


def _age_sort_key(age):
    """'0_4' < '5_9' < ... < '85_plus' : sort on the first integer in the label."""
    m = re.match(r"\d+", age)
    return (int(m.group()) if m else 10**9, age)


def regrid_directory(tiff_dir, target_nc, scenario, year, out_nc, overwrite=False):
    tiff_dir, out_nc = Path(tiff_dir), Path(out_nc)
    if out_nc.exists() and not overwrite:
        print(f"[skip] {out_nc} exists")
        return xr.open_dataset(out_nc)

    # File names are FuturePop_{sex}_{age}_{YEAR}_{SCENARIO}_1km_R2026A_v1_0.tif  (year BEFORE scenario)
    pat = re.compile(
        rf"FuturePop_(?P<sex>[FM])_(?P<age>.+)_{re.escape(str(year))}_{re.escape(str(scenario))}"
        r"_1km_R2026A_v1_0\.tif"
    )
    found = {}
    for tif in sorted(tiff_dir.glob("FuturePop_*.tif")):
        m = pat.fullmatch(tif.name)
        if m:
            found[(m["sex"], m["age"])] = tif
    if not found:
        raise FileNotFoundError(f"No FuturePop files for {scenario} {year} in {tiff_dir}")

    sexes = sorted({s for s, _ in found})
    ages = sorted({a for _, a in found}, key=_age_sort_key)
    missing = [(s, a) for s in sexes for a in ages if (s, a) not in found]
    if missing:
        raise FileNotFoundError(f"{tiff_dir}: missing sex/age combinations: {missing}")
    print(f"{scenario} {year}: {len(found)} files; sexes={sexes}; ages={ages}")

    das = {}
    for (sex, age), tif in found.items():
        print(f"  -> {tif.name}")
        das[(sex, age)] = regrid_tif_to_target(tif, target_nc, name=f"{sex}_{age}", method="sum")

    pop = xr.concat(
        [xr.concat([das[(s, a)] for a in ages], dim=pd.Index(ages, name="age_bracket")) for s in sexes],
        dim=pd.Index(sexes, name="sex"),
    )
    pop.name = "population"
    pop.attrs = {  # concat would otherwise keep the first file's attrs, which would be misleading
        "long_name": "population per target grid cell (sum of 1 km pixels)",
        "scenario": str(scenario), "year": int(year),
        "source": "FuturePop 1km R2026A v1.0, aggregated by block-sum onto target grid",
        "source_dir": str(tiff_dir),
    }

    out_nc.parent.mkdir(parents=True, exist_ok=True)
    enc = dict(dtype="float32", _FillValue=np.float32(-99999.0), zlib=True, complevel=4, shuffle=True)
    pop.to_dataset().to_netcdf(out_nc, encoding={"population": enc})
    print(f"Wrote {out_nc}  (total over all sex/age: {float(pop.sum()):,.0f})")
    return pop.to_dataset()
