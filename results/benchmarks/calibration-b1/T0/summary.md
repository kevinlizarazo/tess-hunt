# Longsearch calibration trial

Not a production run. Written by benchmarks/longsearch_calibration.py at commit 288b7b6 (uncommitted: none). Runs read: inject `20261117T185628Z-benchmark-inject-288b7b6-d186`; scrambled `20261117T190054Z-longsearch-288b7b6-8f4a`; pass1 `20261117T171100Z-longsearch-fe55419-0fba`; controls-run `20261117T190845Z-longsearch-288b7b6-5dae`.

## Injections (`20261117T185628Z-benchmark-inject-288b7b6-d186`)

999 injections searched; the draw refused 1 (no period put `min_transits` transits on data). Recovered at the injected period: 185; at an alias of the group only: 67; only at a harmonic: 2; missed: 745. Each way holds the matched signal to the level the run recovered at. benchmark's completeness map counts only the first.

| status | injections |
|---|---|
| ok | 999 |
| no_draw | 1 |

### By injected period (days)

| bin | searched | period | group_alias | harmonic | missed | share_period | share_group_alias | share_harmonic |
|---|---|---|---|---|---|---|---|---|
| [40, 60) | 596 | 129 | 17 | 1 | 449 | 0.216 | 0.0285 | 0.00168 |
| [60, 90) | 239 | 41 | 20 | 1 | 177 | 0.172 | 0.0837 | 0.00418 |
| [90, 135) | 110 | 9 | 18 | 0 | 83 | 0.0818 | 0.164 | 0 |
| [135, 200) | 38 | 3 | 9 | 0 | 26 | 0.0789 | 0.237 | 0 |
| [200, 300) | 16 | 3 | 3 | 0 | 10 | 0.188 | 0.188 | 0 |
| < 40 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |
| >= 300 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |

### By injected radius (Earth radii)

| bin | searched | period | group_alias | harmonic | missed | share_period | share_group_alias | share_harmonic |
|---|---|---|---|---|---|---|---|---|
| [0.5, 1.0) | 189 | 0 | 0 | 0 | 189 | 0 | 0 | 0 |
| [1.0, 2.0) | 191 | 1 | 0 | 0 | 190 | 0.00524 | 0 | 0 |
| [2.0, 4.0) | 201 | 21 | 6 | 0 | 174 | 0.104 | 0.0299 | 0 |
| [4.0, 8.0) | 217 | 68 | 31 | 0 | 118 | 0.313 | 0.143 | 0 |
| [8.0, 16.0) | 201 | 95 | 30 | 2 | 74 | 0.473 | 0.149 | 0.00995 |
| < 0.5 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |
| >= 16 | 0 | 0 | 0 | 0 | 0 | nan | nan | nan |

## Controls (`20261117T190845Z-longsearch-288b7b6-5dae`)

8 controls, 8 required, held to a statistic of 9. Every required control recovered at its period: no: 282.03 (harmonic). `sde` is the matched signal's statistic and `rank` its rank on the star (0: no signal matched, and nothing of the star's own groups is shown).

| toi | tic | period | required | recovered_as | found_period | sde | rank | group_alias_period |
|---|---|---|---|---|---|---|---|---|
| NGTS-34 b | 147277741 | 43.1 | True | period | 43.1 | 11.6 | 1 | nan |
| 4189.01 | 7422496 | 47 | True | period | 47 | 19.2 | 1 | nan |
| HD 22946 d | 100990000 | 47.4 | True | period | 47.4 | 12.9 | 1 | nan |
| 707.01 | 167342439 | 52.8 | True | period | 52.8 | 21.5 | 1 | nan |
| 201.01 | 350618622 | 53 | True | period | 53 | 207 | 1 | nan |
| 282.01 | 29781292 | 56 | True | period | 56 | 36.6 | 1 | nan |
| 282.03 | 29781292 | 84.3 | True | harmonic | 253 | 11.2 | 2 | nan |
| 1221.01 | 349095149 | 91.7 | True | period | 91.7 | 20.4 | 1 | nan |

## False groups (`20261117T190054Z-longsearch-288b7b6-8f4a`, scramble seed 20261117)

133 groups on 999 scrambled stars searched; top statistic 954. Counted before the threshold's exclusions of known objects and their hosts.

| scramble | stars_searched | groups | stars_with_groups | statistic_n | statistic_q50 | statistic_q90 | statistic_q99 | statistic_max | dips | dips_dropped |
|---|---|---|---|---|---|---|---|---|---|---|
| 20261117 | 999 | 133 | 81 | 133 | 13.4 | 34.3 | 935 | 954 | 10650 | 7111 |

## Dips and artefacts (`20261117T171100Z-longsearch-fe55419-0fba`)

30176 sample stars searched for dips; 301321 dips, of which the artefact rule drops 204561 on the bins of `20261117T171100Z-longsearch-fe55419-0fba` (2626 bins of 0.3 d on two grids). Per star, over the stars searched:

| per_star | total | n | q50 | q90 | q99 | max |
|---|---|---|---|---|---|---|
| dips | 301321 | 30176 | 8 | 18 | 51 | 689 |
| dropped | 204561 | 30176 | 6 | 13 | 27 | 78 |

Flagged bins per grid (each sector and camera's in artefact_bins.csv): grid 0: 1305, grid 1: 1321.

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
| 20261117T185628Z-benchmark-inject-288b7b6-d186 | inject | inject | 500 | recorded | 264 | 16 | 0.528 | 8.45 | 999 | 0.0346 | 0.125 | 1.52 | 9.31 |
| 20261117T190054Z-longsearch-288b7b6-8f4a | scrambled | 1 and 3 | 1000 | recorded | 469 | 16 | 0.469 | 7.5 | nan | nan | nan | nan | nan |
| 20261117T171100Z-longsearch-fe55419-0fba | pass1 | 1 | 30195 | recorded | 6.27e+03 | 16 | 0.208 | 3.32 | nan | nan | nan | nan | nan |
| 20261117T190845Z-longsearch-288b7b6-5dae | controls-run | 1 and 3 | 7 | recorded | 63.5 | 8 | 9.07 | 72.6 | nan | nan | nan | nan | nan |

## Memory

Peak RSS in `scrambled.log`: 0.52 GiB. /usr/bin/time reports the largest single process, not the sum over a pool's workers.

## Red-noise factors (`20261117T190054Z-longsearch-288b7b6-8f4a`)

200 of 200 sampled stars read (seed 20261117), each scrambled with the run's seed 20261117 and prepared as it searched them, the boxes of the dips the artefact rule drops taken out as its search takes them out; not read: none. One row per box width over every star-sector; red_noise_factors.csv has each with the dips the run found there.

| width_hours | n | q50 | q90 | q99 | max |
|---|---|---|---|---|---|
| 2 | 1880 | 1.31 | 3.8 | 7.06 | 9.33 |
| 3 | 1880 | 1.41 | 4.56 | 8.87 | 11.2 |
| 4.5 | 1880 | 1.52 | 5.42 | 10.6 | 13.9 |
| 6 | 1880 | 1.62 | 6.17 | 12 | 15.7 |
| 8 | 1880 | 1.68 | 6.84 | 13.5 | 17.7 |
| 10 | 1880 | 1.7 | 7.48 | 14.8 | 19.7 |
| 13 | 1880 | 1.68 | 8.35 | 16.1 | 21.4 |
| 16 | 1880 | 1.57 | 8.37 | 17 | 44.6 |
| 20 | 1880 | 1.14 | 7.32 | 17.3 | 24.4 |
