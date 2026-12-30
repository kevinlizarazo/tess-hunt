"""benchmarks/known_long_planets.csv from build_controls.py's draft, the second of two steps,
and the controls' host rows of the targets table, which a longsearch run's --control-targets
reads.

It keeps the file's columns and leaves `depth_ppm` empty for the planets with no TOI Planet SNR.
The `required` flags were changed by hand after it ran, on the maintainer's calls in decision
0045: HD 28109 d's on 2026-12-09, NGTS-34 b's and HD 22946 d's at 2de7331.

Usage, from the repository root:
    uv run python benchmarks/finalize_controls.py DRAFT_CSV TARGETS_PARQUET CONTROLS_CSV \
        HOSTS_PARQUET
"""

import sys

import numpy as np
import pandas as pd

d = pd.read_csv(sys.argv[1], dtype={"toi": str})
# A catalog column keeps catalog values: the two planets without one keep NaN, and box_snr holds
# the measurement.
d.loc[d.planet_snr.isna(), "depth_ppm"] = np.nan
cols = [
    "toi",
    "name",
    "tic",
    "period",
    "t0",
    "duration",
    "depth_ppm",
    "planet_snr",
    "tmag",
    "teff",
    "required",
    "n_transits",
    "n_transits_trusted",
    "box_snr",
]
d[cols].to_csv(sys.argv[3], index=False)
t = pd.read_parquet(sys.argv[2])
h = t[t.tic.isin(d.tic)]
h.to_parquet(sys.argv[4], index=False)
print(d[cols].to_string(index=False))
print(len(h), "host rows")
