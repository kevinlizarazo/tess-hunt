"""The draft of benchmarks/known_long_planets.csv, slice B's positive controls (decision 0045),
the first of two steps; finalize_controls.py is the second.

For each known planet past 40 d on a sample star with three or more transits on data: the
catalog ephemeris and depth from the snapshot's archive rows, the TOI table's Planet SNR, the
star's Tmag and Teff from the targets table, and three measurements on the light curve the search
reads (detrended under criteria/search-b1.toml's [detrend] with the planet held out of the trend,
binned to [search] bin_minutes): the box SNR at the catalog ephemeris against the robust
out-of-transit scatter, the transits on data and those outside timing-suspect sectors. A transit
counts with at least two bins within its duration (ephemeris.transit_times_in_data), not by the
search's min_coverage. `required` is a Planet SNR of at least 12, or for a planet without one a
box SNR of at least 12.

It reads the cached light curves (config.lc_dir). It ran on 2026-11-17 with the catalog snapshot
2026-10-17T142814Z and the targets of run 20261013T031523Z-targets-cce2f6e-b0d4.

Usage, from the repository root:
    uv run python benchmarks/build_controls.py SNAPSHOT_DIR TARGETS_PARQUET DRAFT_CSV
"""

import sys

import numpy as np
import pandas as pd

from tess_hunt.config import lc_dir, load_criteria
from tess_hunt.detrend import detrend, known_mask
from tess_hunt.ephemeris import Ephemeris, in_transit, transit_times_in_data
from tess_hunt.lightcurve import LightCurve
from tess_hunt.search import bin_lightcurve

SNAP = sys.argv[1]
TARGETS = sys.argv[2]
CRIT = load_criteria("criteria/search-b1.toml")
# (name, tic, TOI or ""): the known planets past 40 d on sample stars with three or more transits on
# data, as Task 0's probes of the M6 design found them
PLANETS = [
    ("NGTS-34 b", 147277741, ""),
    ("HD 35843 c", 7422496, "4189.01"),
    ("HD 22946 d", 100990000, ""),
    ("TOI-707 b", 167342439, "707.01"),
    ("TOI-201 b", 350618622, "201.01"),
    ("HD 28109 c", 29781292, "282.01"),
    ("HD 28109 d", 29781292, "282.03"),
    ("TOI-1221 b", 349095149, "1221.01"),
]
known = pd.read_parquet(f"{SNAP}/known.parquet")
arch = known[known.source == "archive"]
toi = pd.read_csv(f"{SNAP}/raw/TOI/toi.csv", comment="#", low_memory=False)
toi["key"] = toi["TOI"].map(lambda v: f"{v:.2f}")
targets = pd.read_parquet(TARGETS).set_index("tic")
rows = []
for name, tic, toi_id in PLANETS:
    r = arch[(arch.tic == tic) & (arch.name == name)].iloc[0]
    eph = Ephemeris(float(r.period), float(r.t0), float(r.duration))
    lc = LightCurve.load(lc_dir() / f"{tic}.npz")
    flat = detrend(
        lc,
        CRIT["detrend"],
        hold_out=known_mask(lc.time, [eph], CRIT["detrend"]["known_mask_width"]),
    )
    b = bin_lightcurve(flat, CRIT["search"]["bin_minutes"])
    inside = in_transit(b.time, eph)
    out = ~known_mask(b.time, [eph], CRIT["detrend"]["known_mask_width"])
    base = np.median(b.flux[out])
    sigma = 1.4826 * np.median(np.abs(b.flux[out] - base))
    depth = base - np.mean(b.flux[inside])
    box_snr = depth / sigma * np.sqrt(inside.sum())
    times = transit_times_in_data(b.time, eph, 2)
    suspect = {int(s) for s, src in lc.sources.items() if src.get("timing_suspect")}
    secs = [int(b.sector[np.argmin(np.abs(b.time - t))]) for t in times]
    trow = toi[toi["key"] == toi_id].iloc[0] if toi_id else None
    snr = float(trow["Planet SNR"]) if trow is not None else np.nan
    cat_depth = (
        float(r.depth_ppm)
        if pd.notna(r.depth_ppm)
        else (float(trow["Depth (ppm)"]) if trow is not None else np.nan)
    )
    rows.append(
        dict(
            toi=toi_id or name,
            name=name,
            tic=tic,
            period=float(r.period),
            t0=float(r.t0),
            duration=float(r.duration),
            depth_ppm=cat_depth if np.isfinite(cat_depth) else round(depth * 1e6, 1),
            planet_snr=snr,
            tmag=float(targets.loc[tic, "tmag"]),
            teff=float(targets.loc[tic, "teff"]),
            n_transits=len(times),
            n_transits_trusted=sum(s not in suspect for s in secs),
            box_snr=round(float(box_snr), 2),
            measured_depth_ppm=round(depth * 1e6, 1),
            n_in_bins=int(inside.sum()),
            sigma_ppm=round(sigma * 1e6, 1),
        )
    )
df = pd.DataFrame(rows)
df["required"] = np.where(df.planet_snr.notna(), df.planet_snr >= 12, df.box_snr >= 12)
pd.set_option("display.width", 250)
print(df.drop(columns=["t0"]).to_string(index=False))
df.to_csv(sys.argv[3], index=False)
