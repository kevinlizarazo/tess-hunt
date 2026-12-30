# Triage calibration (20261210T040938Z-benchmark-triage-calibration-87250e0-a5e7)

Not a production run. Novelty and LEO-Vetter's flux tests judged under `triage-b1.draft.toml` (sha256 in provenance.json), with no triage run: its `[novelty]`, `[leo]` and `[leo_metrics]` are the ones measured.

## Injections

Inject run `20261210T034428Z-benchmark-inject-87250e0-a9d2`: 994 injections searched, 257 recovered at a statistic (its group's combined depth over the red-noise error) of 7.00 or above. Each recovered injection was planted and searched again as the inject run did it, then judged on the signal the search matched to the injection, with the star's other signals at or above that level dropped. rows.csv leaves out what a row says of the star's own groups.

Judged: 257. Not reproduced: 0 (the search did not match the injection at the rank, period and statistic the inject run recorded). Errors: 0. Only judged injections enter the shares below.

| step | pass | fail | inconclusive |
|---|---|---|---|
| novelty | 255 | 0 | 2 |
| leo_flux | 97 | 148 | 12 |

`search` is the inject run's search completeness over the injections it searched. `leo_pc`, `novelty_pass` and `triage_pass` (both passed) are shares of the judged injections; `product` is `search` times `triage_pass`. Pixels are not replayed: an injected transit is not in the pixels, so `benchmark pixel-completeness` measures that step on the known planets.

## By expected SNR

| engine | bin | searched | search | judged | leo_pc | novelty_pass | triage_pass | product |
|---|---|---|---|---|---|---|---|---|
| dips | [0.0, 5.0) | 396 | 0 | 0 | nan | nan | nan | nan |
| dips | [5.0, 7.0) | 47 | 0 | 0 | nan | nan | nan | nan |
| dips | [7.0, 10.0) | 47 | 0 | 0 | nan | nan | nan | nan |
| dips | [10.0, 15.0) | 49 | 0.0816 | 4 | 0 | 1 | 0 | 0 |
| dips | [15.0, 20.0) | 55 | 0.291 | 16 | 0.188 | 1 | 0.188 | 0.0545 |
| dips | [20.0, 50.0) | 132 | 0.485 | 64 | 0.375 | 1 | 0.375 | 0.182 |
| dips | [50.0, inf) | 268 | 0.646 | 173 | 0.405 | 0.988 | 0.399 | 0.257 |

## By injected period (days)

| engine | bin | searched | search | judged | leo_pc | novelty_pass | triage_pass | product |
|---|---|---|---|---|---|---|---|---|
| dips | [40, 60) | 610 | 0.303 | 185 | 0.416 | 0.995 | 0.416 | 0.126 |
| dips | [60, 90) | 228 | 0.215 | 49 | 0.286 | 1 | 0.286 | 0.0614 |
| dips | [90, 135) | 100 | 0.14 | 14 | 0.214 | 1 | 0.214 | 0.03 |
| dips | [135, 200) | 36 | 0.111 | 4 | 0.75 | 0.75 | 0.5 | 0.0556 |
| dips | [200, 300) | 9 | 0.222 | 2 | 0 | 1 | 0 | 0 |
| dips | < 40 | 0 | nan | 0 | nan | nan | nan | nan |
| dips | >= 300 | 11 | 0.273 | 3 | 0 | 1 | 0 | 0 |

## By injected radius (Earth radii)

| engine | bin | searched | search | judged | leo_pc | novelty_pass | triage_pass | product |
|---|---|---|---|---|---|---|---|---|
| dips | [0.5, 1.0) | 204 | 0 | 0 | nan | nan | nan | nan |
| dips | [1.0, 2.0) | 184 | 0.00543 | 1 | 1 | 1 | 1 | 0.00543 |
| dips | [2.0, 4.0) | 198 | 0.172 | 34 | 0.265 | 1 | 0.265 | 0.0455 |
| dips | [4.0, 8.0) | 214 | 0.467 | 100 | 0.4 | 0.99 | 0.39 | 0.182 |
| dips | [8.0, 16.0) | 194 | 0.629 | 122 | 0.385 | 0.992 | 0.385 | 0.242 |

## LEO-Vetter tests failed or not judged

| kind | test | injections |
|---|---|---|
| fa_failed | bad_fit | 2 |
| fa_failed | chases | 32 |
| fa_failed | chi | 4 |
| fa_failed | data_gapped | 9 |
| fa_failed | dmm | 2 |
| fa_failed | invalid_transits | 30 |
| fa_failed | non_unique | 39 |
| fa_failed | single_event | 3 |
| fa_failed | weak | 4 |
| fp_failed | odd_even | 5 |
| fp_failed | secondary | 68 |
| unknown | asymmetric | 2 |
| unknown | odd_even | 17 |

## Controls

Controls run `20261210T035621Z-longsearch-87250e0-52de`: 8 controls, 7 recovered at a statistic (its group's combined depth over the red-noise error) of 7.00 or above, 7 judged. Each recovered control's matched signal was judged on its host's light curve with the host's other catalogued objects excluded, as triage excludes them, its own catalog entries kept, and the host's other signals at or above that level dropped. Novelty judges a control as it would a new signal, so a catalogued planet does not pass it.

| step | pass | fail | inconclusive |
|---|---|---|---|
| novelty | 0 | 7 | 0 |
| leo_flux | 5 | 2 | 0 |

| toi | tic | required | found_period | sde | rank | leo_flux | leo_disposition | novelty | novelty_category | fa_failed | fp_failed | unknown | masked_periods |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| NGTS-34 b | 147277741 | True | 43.1 | 13.1 | 1 | fail | FA | fail | known | non_unique |  |  |  |
| 4189.01 | 7422496 | True | 47 | 19.2 | 1 | fail | FA | fail | known | invalid_transits |  |  | 9.8991 |
| HD 22946 d | 100990000 | True | 47.4 | 14 | 1 | pass | PC | fail | known |  |  |  | 4.0403, 4.0403, 9.57308, 9.57308 |
| 707.01 | 167342439 | True | 52.8 | 21.4 | 1 | pass | PC | fail | known |  |  |  | 17.4757 |
| 201.01 | 350618622 | True | 53 | 224 | 1 | pass | PC | fail | known |  |  |  | 5.84889, 5.84924, 2890 |
| 282.01 | 29781292 | True | 56 | 39.1 | 1 | pass | PC | fail | known |  |  |  | 22.891, 22.8911, 31.3231, 84.2608, 84.2899 |
| 1221.01 | 349095149 | True | 91.7 | 21.4 | 1 | pass | PC | fail | known |  |  |  |  |

### LEO-Vetter tests failed or not judged, on the controls

| kind | test | controls |
|---|---|---|
| fa_failed | invalid_transits | 1 |
| fa_failed | non_unique | 1 |
