# Longsearch calibration trial

Not a production run. Written by benchmarks/longsearch_calibration.py at commit 87250e0 (uncommitted: none). Runs read: inject `20261209T223117Z-benchmark-inject-87250e0-ffb7`; scrambled `20261209T223723Z-longsearch-87250e0-62e2`; pass1 `20261209T201757Z-longsearch-87250e0-3348`; controls-run `20261209T224748Z-longsearch-87250e0-1c05`.

## Injections (`20261209T223117Z-benchmark-inject-87250e0-ffb7`)

999 injections searched; the draw refused 1 (no period put `min_transits` transits on data). Recovered at the injected period: 221; at an alias of the group only: 71; only at a harmonic: 0; missed: 707. Each way holds the matched signal to the level the run recovered at. benchmark's completeness map counts only the first.

| status | injections |
|---|---|
| ok | 999 |
| no_draw | 1 |

### By injected period (days)

| bin | searched | period | group_alias | harmonic | missed | share_period | share_group_alias | share_harmonic |
|---|---|---|---|---|---|---|---|---|
| [40, 60) | 594 | 155 | 16 | 0 | 423 | 0.261 | 0.0269 | 0 |
| [60, 90) | 239 | 50 | 23 | 0 | 166 | 0.209 | 0.0962 | 0 |
| [90, 135) | 110 | 10 | 20 | 0 | 80 | 0.0909 | 0.182 | 0 |
| [135, 200) | 40 | 3 | 10 | 0 | 27 | 0.075 | 0.25 | 0 |
| [200, 300) | 16 | 3 | 2 | 0 | 11 | 0.188 | 0.125 | 0 |
| < 40 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |
| >= 300 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |

### By injected radius (Earth radii)

| bin | searched | period | group_alias | harmonic | missed | share_period | share_group_alias | share_harmonic |
|---|---|---|---|---|---|---|---|---|
| [0.5, 1.0) | 189 | 0 | 0 | 0 | 189 | 0 | 0 | 0 |
| [1.0, 2.0) | 191 | 1 | 0 | 0 | 190 | 0.00524 | 0 | 0 |
| [2.0, 4.0) | 202 | 17 | 5 | 0 | 180 | 0.0842 | 0.0248 | 0 |
| [4.0, 8.0) | 218 | 83 | 33 | 0 | 102 | 0.381 | 0.151 | 0 |
| [8.0, 16.0) | 199 | 120 | 33 | 0 | 46 | 0.603 | 0.166 | 0 |
| < 0.5 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |
| >= 16 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |

## Controls (`20261209T224748Z-longsearch-87250e0-1c05`)

8 controls, 7 required, held to a statistic of 9. Every required control recovered at its period: yes. `sde` is the matched signal's statistic and `rank` its rank on the star (0: no signal matched, and nothing of the star's own groups is shown).

| toi | tic | period | required | recovered_as | found_period | sde | rank | group_alias_period |
|---|---|---|---|---|---|---|---|---|
| NGTS-34 b | 147277741 | 43.1 | True | period | 43.1 | 11.8 | 1 | nan |
| 4189.01 | 7422496 | 47 | True | period | 47 | 18.3 | 1 | nan |
| HD 22946 d | 100990000 | 47.4 | True | period | 47.4 | 11 | 1 | nan |
| 707.01 | 167342439 | 52.8 | True | period | 52.8 | 20.4 | 1 | nan |
| 201.01 | 350618622 | 53 | True | period | 53 | 172 | 1 | nan |
| 282.01 | 29781292 | 56 | True | period | 56 | 34.3 | 1 | nan |
| 282.03 | 29781292 | 84.3 | False | harmonic | 253 | 10.6 | 2 | nan |
| 1221.01 | 349095149 | 91.7 | True | period | 91.7 | 21.5 | 1 | nan |

## False groups (`20261209T223723Z-longsearch-87250e0-62e2`, scramble seed 20261117)

26 groups on 999 scrambled stars searched; top statistic 585. Counted before the threshold's exclusions of known objects and their hosts.

| scramble | stars_searched | groups | stars_with_groups | statistic_n | statistic_q50 | statistic_q90 | statistic_q99 | statistic_max | dips | dips_dropped |
|---|---|---|---|---|---|---|---|---|---|---|
| 20261117 | 999 | 26 | 16 | 26 | 21.3 | 292 | 569 | 585 | 6834 | 4865 |

## Dips and artefacts (`20261209T201757Z-longsearch-87250e0-3348`)

30176 sample stars searched for dips; 200312 dips, of which the artefact rule drops 144247 on the bins of `20261209T201757Z-longsearch-87250e0-3348` (2065 bins of 0.15 d on two grids). Per star, over the stars searched:

| per_star | total | n | q50 | q90 | q99 | max |
|---|---|---|---|---|---|---|
| dips | 200312 | 30176 | 5 | 14 | 34 | 683 |
| dropped | 144247 | 30176 | 4 | 11 | 21 | 43 |

Flagged bins per grid (each sector and camera's in artefact_bins.csv): grid 0: 1028, grid 1: 1037.

Star-sectors per camera, over every star searched and each sector MAST listed for it (camera 0: tess-point places the star in no camera that sector; each sector's in camera_spread.csv):

| camera | star_sectors |
|---|---|
| 0 | 56 |
| 1 | 38628 |
| 2 | 73719 |
| 3 | 50773 |
| 4 | 90668 |

## Seconds per star (P1)

From each run's started_at and ended_at; no stage records a star's own time. `worker_s_per_star` is the wall time times the workers over the stars. An inject run's `search_s_` columns are each injection's own search time, on one worker.

| run | role | passes | stars | timing | wall_s | workers | wall_s_per_star | worker_s_per_star | search_s_n | search_s_q50 | search_s_q90 | search_s_q99 | search_s_max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261209T223117Z-benchmark-inject-87250e0-ffb7 | inject | inject | 500 | recorded | 364 | 16 | 0.727 | 11.6 | 999 | 0.0258 | 0.102 | 0.531 | 10.4 |
| 20261209T223723Z-longsearch-87250e0-62e2 | scrambled | 1 and 3 | 1000 | recorded | 621 | 16 | 0.621 | 9.94 | nan | nan | nan | nan | nan |
| 20261209T201757Z-longsearch-87250e0-3348 | pass1 | 1 | 30195 | recorded | 7.99e+03 | 16 | 0.265 | 4.24 | nan | nan | nan | nan | nan |
| 20261209T224748Z-longsearch-87250e0-1c05 | controls-run | 1 and 3 | 7 | recorded | 85.1 | 8 | 12.2 | 97.3 | nan | nan | nan | nan | nan |

## Memory

Peak RSS in `scrambled.log`: 0.50 GiB. /usr/bin/time reports the largest single process, not the sum over a pool's workers.

## Red-noise factors (`20261209T223723Z-longsearch-87250e0-62e2`)

200 of 200 sampled stars read (seed 20261117), each scrambled with the run's seed 20261117 and prepared as it searched them, the boxes of the dips the artefact rule drops taken out as its search takes them out; not read: none. One row per box width over every star-sector; red_noise_factors.csv has each with the dips the run found there.

| width_hours | n | q50 | q90 | q99 | max |
|---|---|---|---|---|---|
| 2 | 1880 | 1.56 | 4.87 | 7.46 | 9.59 |
| 3 | 1880 | 1.74 | 5.89 | 9.37 | 11.7 |
| 4.5 | 1880 | 1.95 | 7.2 | 11.4 | 14.2 |
| 6 | 1880 | 2.12 | 8.22 | 12.8 | 16.3 |
| 8 | 1880 | 2.33 | 9.38 | 14.6 | 18.3 |
| 10 | 1880 | 2.43 | 10.4 | 15.9 | 20.3 |
| 13 | 1880 | 2.58 | 11.4 | 17.6 | 38.5 |
| 16 | 1880 | 2.68 | 12.2 | 19.1 | 43.5 |
| 20 | 1880 | 2.75 | 12.7 | 20.6 | 43.2 |
