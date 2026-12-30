# Longsearch calibration trial

Not a production run. Written by benchmarks/longsearch_calibration.py at commit 87250e0 (uncommitted: none). Runs read: inject `20261207T191447Z-benchmark-inject-87250e0-7e4b`; scrambled `20261207T191922Z-longsearch-87250e0-32de`; pass1 `C1-w0.15-p1e-6`; controls-run `20261207T192704Z-longsearch-87250e0-5914`.

## Injections (`20261207T191447Z-benchmark-inject-87250e0-7e4b`)

999 injections searched; the draw refused 1 (no period put `min_transits` transits on data). Recovered at the injected period: 240; at an alias of the group only: 80; only at a harmonic: 1; missed: 678. Each way holds the matched signal to the level the run recovered at. benchmark's completeness map counts only the first.

| status | injections |
|---|---|
| ok | 999 |
| no_draw | 1 |

### By injected period (days)

| bin | searched | period | group_alias | harmonic | missed | share_period | share_group_alias | share_harmonic |
|---|---|---|---|---|---|---|---|---|
| [40, 60) | 596 | 170 | 18 | 1 | 407 | 0.285 | 0.0302 | 0.00168 |
| [60, 90) | 239 | 52 | 25 | 0 | 162 | 0.218 | 0.105 | 0 |
| [90, 135) | 110 | 12 | 24 | 0 | 74 | 0.109 | 0.218 | 0 |
| [135, 200) | 38 | 3 | 11 | 0 | 24 | 0.0789 | 0.289 | 0 |
| [200, 300) | 16 | 3 | 2 | 0 | 11 | 0.188 | 0.125 | 0 |
| < 40 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |
| >= 300 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |

### By injected radius (Earth radii)

| bin | searched | period | group_alias | harmonic | missed | share_period | share_group_alias | share_harmonic |
|---|---|---|---|---|---|---|---|---|
| [0.5, 1.0) | 189 | 0 | 0 | 0 | 189 | 0 | 0 | 0 |
| [1.0, 2.0) | 191 | 1 | 0 | 0 | 190 | 0.00524 | 0 | 0 |
| [2.0, 4.0) | 201 | 21 | 8 | 0 | 172 | 0.104 | 0.0398 | 0 |
| [4.0, 8.0) | 217 | 95 | 37 | 0 | 85 | 0.438 | 0.171 | 0 |
| [8.0, 16.0) | 201 | 123 | 35 | 1 | 42 | 0.612 | 0.174 | 0.00498 |
| < 0.5 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |
| >= 16 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |

## Controls (`20261207T192704Z-longsearch-87250e0-5914`)

8 controls, 8 required, held to a statistic of 9. Every required control recovered at its period: no: 282.03 (harmonic). `sde` is the matched signal's statistic and `rank` its rank on the star (0: no signal matched, and nothing of the star's own groups is shown).

| toi | tic | period | required | recovered_as | found_period | sde | rank | group_alias_period |
|---|---|---|---|---|---|---|---|---|
| NGTS-34 b | 147277741 | 43.1 | True | period | 43.1 | 11.3 | 1 | nan |
| 4189.01 | 7422496 | 47 | True | period | 47 | 19.2 | 1 | nan |
| HD 22946 d | 100990000 | 47.4 | True | period | 47.4 | 12.9 | 1 | nan |
| 707.01 | 167342439 | 52.8 | True | period | 52.8 | 21.4 | 1 | nan |
| 201.01 | 350618622 | 53 | True | period | 53 | 224 | 1 | nan |
| 282.01 | 29781292 | 56 | True | period | 56 | 37.7 | 1 | nan |
| 282.03 | 29781292 | 84.3 | True | harmonic | 253 | 11.2 | 2 | nan |
| 1221.01 | 349095149 | 91.7 | True | period | 91.7 | 20.4 | 1 | nan |

## False groups (`20261207T191922Z-longsearch-87250e0-32de`, scramble seed 20261117)

30 groups on 999 scrambled stars searched; top statistic 1.02e+03. Counted before the threshold's exclusions of known objects and their hosts.

| scramble | stars_searched | groups | stars_with_groups | statistic_n | statistic_q50 | statistic_q90 | statistic_q99 | statistic_max | dips | dips_dropped |
|---|---|---|---|---|---|---|---|---|---|---|
| 20261117 | 999 | 30 | 18 | 30 | 15.9 | 169 | 993 | 1.02e+03 | 7336 | 5425 |

## Dips and artefacts (`C1-w0.15-p1e-6`)

30176 sample stars searched for dips; 211089 dips, of which the artefact rule drops 156799 on the bins of `C1-w0.15-p1e-6` (2643 bins of 0.15 d on two grids). Per star, over the stars searched:

| per_star | total | n | q50 | q90 | q99 | max |
|---|---|---|---|---|---|---|
| dips | 211089 | 30176 | 5 | 14 | 35 | 689 |
| dropped | 156799 | 30176 | 4 | 11 | 23 | 46 |

Flagged bins per grid (each sector and camera's in artefact_bins.csv): grid 0: 1327, grid 1: 1316.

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
| 20261207T191447Z-benchmark-inject-87250e0-7e4b | inject | inject | 500 | recorded | 272 | 16 | 0.544 | 8.71 | 999 | 0.0295 | 0.116 | 0.73 | 11.6 |
| 20261207T191922Z-longsearch-87250e0-32de | scrambled | 1 and 3 | 1000 | recorded | 459 | 16 | 0.459 | 7.35 | nan | nan | nan | nan | nan |
| C1-w0.15-p1e-6 | pass1 | 1 | 30195 | recorded | 5.92e+03 | 16 | 0.196 | 3.14 | nan | nan | nan | nan | nan |
| 20261207T192704Z-longsearch-87250e0-5914 | controls-run | 1 and 3 | 7 | recorded | 65.8 | 8 | 9.41 | 75.3 | nan | nan | nan | nan | nan |

## Memory

Peak RSS in `scrambled.log`: 0.51 GiB. /usr/bin/time reports the largest single process, not the sum over a pool's workers.

## Red-noise factors (`20261207T191922Z-longsearch-87250e0-32de`)

200 of 200 sampled stars read (seed 20261117), each scrambled with the run's seed 20261117 and prepared as it searched them, the boxes of the dips the artefact rule drops taken out as its search takes them out; not read: none. One row per box width over every star-sector; red_noise_factors.csv has each with the dips the run found there.

| width_hours | n | q50 | q90 | q99 | max |
|---|---|---|---|---|---|
| 2 | 1880 | 1.34 | 3.86 | 7.08 | 9.33 |
| 3 | 1880 | 1.44 | 4.57 | 8.8 | 11.2 |
| 4.5 | 1880 | 1.57 | 5.49 | 10.6 | 13.9 |
| 6 | 1880 | 1.67 | 6.32 | 12 | 15.7 |
| 8 | 1880 | 1.73 | 6.97 | 13.3 | 17.7 |
| 10 | 1880 | 1.78 | 7.67 | 14.7 | 19.7 |
| 13 | 1880 | 1.81 | 8.43 | 16.1 | 30.6 |
| 16 | 1880 | 1.84 | 8.71 | 17.1 | 51.3 |
| 20 | 1880 | 1.83 | 9.11 | 17.4 | 51.2 |
