# Longsearch calibration trial

Not a production run. Written by benchmarks/longsearch_calibration.py at commit 87250e0 (uncommitted: none). Runs read: inject `20261210T003122Z-benchmark-inject-87250e0-6272`; scrambled `20261210T003551Z-longsearch-87250e0-cd4c`; pass1 `20261209T225539Z-longsearch-87250e0-aa9f`; controls-run `20261210T004322Z-longsearch-87250e0-e61c`.

## Injections (`20261210T003122Z-benchmark-inject-87250e0-6272`)

999 injections searched; the draw refused 1 (no period put `min_transits` transits on data). Recovered at the injected period: 238; at an alias of the group only: 81; only at a harmonic: 0; missed: 680. Each way holds the matched signal to the level the run recovered at. benchmark's completeness map counts only the first.

| status | injections |
|---|---|
| ok | 999 |
| no_draw | 1 |

### By injected period (days)

| bin | searched | period | group_alias | harmonic | missed | share_period | share_group_alias | share_harmonic |
|---|---|---|---|---|---|---|---|---|
| [40, 60) | 594 | 169 | 18 | 0 | 407 | 0.285 | 0.0303 | 0 |
| [60, 90) | 243 | 51 | 25 | 0 | 167 | 0.21 | 0.103 | 0 |
| [90, 135) | 106 | 12 | 25 | 0 | 69 | 0.113 | 0.236 | 0 |
| [135, 200) | 41 | 3 | 11 | 0 | 27 | 0.0732 | 0.268 | 0 |
| [200, 300) | 15 | 3 | 2 | 0 | 10 | 0.2 | 0.133 | 0 |
| < 40 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |
| >= 300 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |

### By injected radius (Earth radii)

| bin | searched | period | group_alias | harmonic | missed | share_period | share_group_alias | share_harmonic |
|---|---|---|---|---|---|---|---|---|
| [0.5, 1.0) | 188 | 0 | 0 | 0 | 188 | 0 | 0 | 0 |
| [1.0, 2.0) | 183 | 1 | 0 | 0 | 182 | 0.00546 | 0 | 0 |
| [2.0, 4.0) | 211 | 22 | 8 | 0 | 181 | 0.104 | 0.0379 | 0 |
| [4.0, 8.0) | 221 | 94 | 38 | 0 | 89 | 0.425 | 0.172 | 0 |
| [8.0, 16.0) | 196 | 121 | 35 | 0 | 40 | 0.617 | 0.179 | 0 |
| < 0.5 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |
| >= 16 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |

## Controls (`20261210T004322Z-longsearch-87250e0-e61c`)

8 controls, 7 required, held to a statistic of 9. Every required control recovered at its period: yes. `sde` is the matched signal's statistic and `rank` its rank on the star (0: no signal matched, and nothing of the star's own groups is shown).

| toi | tic | period | required | recovered_as | found_period | sde | rank | group_alias_period |
|---|---|---|---|---|---|---|---|---|
| NGTS-34 b | 147277741 | 43.1 | True | period | 43.1 | 13.1 | 1 | nan |
| 4189.01 | 7422496 | 47 | True | period | 47 | 19.2 | 1 | nan |
| HD 22946 d | 100990000 | 47.4 | True | period | 47.4 | 14 | 1 | nan |
| 707.01 | 167342439 | 52.8 | True | period | 52.8 | 21.4 | 1 | nan |
| 201.01 | 350618622 | 53 | True | period | 53 | 224 | 1 | nan |
| 282.01 | 29781292 | 56 | True | period | 56 | 37.7 | 1 | nan |
| 282.03 | 29781292 | 84.3 | False | harmonic | 253 | 11.2 | 2 | nan |
| 1221.01 | 349095149 | 91.7 | True | period | 91.7 | 21.4 | 1 | nan |

## False groups (`20261210T003551Z-longsearch-87250e0-cd4c`, scramble seed 20261117)

36 groups on 999 scrambled stars searched; top statistic 1.02e+03. Counted before the threshold's exclusions of known objects and their hosts.

| scramble | stars_searched | groups | stars_with_groups | statistic_n | statistic_q50 | statistic_q90 | statistic_q99 | statistic_max | dips | dips_dropped |
|---|---|---|---|---|---|---|---|---|---|---|
| 20261117 | 999 | 36 | 24 | 36 | 10.5 | 82.9 | 987 | 1.02e+03 | 7364 | 5182 |

## Dips and artefacts (`20261209T225539Z-longsearch-87250e0-aa9f`)

30176 sample stars searched for dips; 212056 dips, of which the artefact rule drops 149960 on the bins of `20261209T225539Z-longsearch-87250e0-aa9f` (2030 bins of 0.15 d on two grids). Per star, over the stars searched:

| per_star | total | n | q50 | q90 | q99 | max |
|---|---|---|---|---|---|---|
| dips | 212056 | 30176 | 5 | 14 | 35.2 | 689 |
| dropped | 149960 | 30176 | 4 | 10 | 22 | 40 |

Flagged bins per grid (each sector and camera's in artefact_bins.csv): grid 0: 1011, grid 1: 1019.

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
| 20261210T003122Z-benchmark-inject-87250e0-6272 | inject | inject | 500 | recorded | 263 | 16 | 0.525 | 8.4 | 999 | 0.0275 | 0.111 | 0.772 | 12.7 |
| 20261210T003551Z-longsearch-87250e0-cd4c | scrambled | 1 and 3 | 1000 | recorded | 447 | 16 | 0.447 | 7.14 | nan | nan | nan | nan | nan |
| 20261209T225539Z-longsearch-87250e0-aa9f | pass1 | 1 | 30195 | recorded | 5.74e+03 | 16 | 0.19 | 3.04 | nan | nan | nan | nan | nan |
| 20261210T004322Z-longsearch-87250e0-e61c | controls-run | 1 and 3 | 7 | recorded | 62 | 8 | 8.85 | 70.8 | nan | nan | nan | nan | nan |

## Memory

Peak RSS in `scrambled.log`: 0.50 GiB. /usr/bin/time reports the largest single process, not the sum over a pool's workers.

## Red-noise factors (`20261210T003551Z-longsearch-87250e0-cd4c`)

200 of 200 sampled stars read (seed 20261117), each scrambled with the run's seed 20261117 and prepared as it searched them, the boxes of the dips the artefact rule drops taken out as its search takes them out; not read: none. One row per box width over every star-sector; red_noise_factors.csv has each with the dips the run found there.

| width_hours | n | q50 | q90 | q99 | max |
|---|---|---|---|---|---|
| 2 | 1880 | 1.34 | 3.86 | 7.08 | 9.33 |
| 3 | 1880 | 1.45 | 4.57 | 8.8 | 11.2 |
| 4.5 | 1880 | 1.57 | 5.49 | 10.7 | 13.9 |
| 6 | 1880 | 1.67 | 6.32 | 12.2 | 15.7 |
| 8 | 1880 | 1.74 | 6.97 | 13.3 | 17.7 |
| 10 | 1880 | 1.79 | 7.67 | 14.7 | 19.7 |
| 13 | 1880 | 1.81 | 8.43 | 16.1 | 30.1 |
| 16 | 1880 | 1.84 | 8.71 | 17.1 | 51.3 |
| 20 | 1880 | 1.83 | 9.11 | 17.4 | 50.9 |
