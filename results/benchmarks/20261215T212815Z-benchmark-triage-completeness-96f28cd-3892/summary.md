# Triage completeness (20261215T212815Z-benchmark-triage-completeness-96f28cd-3892)

Inject run `20261215T144527Z-benchmark-inject-2de7331-c03b`: 1987 injections searched, 421 recovered at a statistic (its group's combined depth over the red-noise error) of 16.99 or above (the threshold from `20261214T184005Z-threshold-832fb64-532b`). Each recovered injection was planted and searched again as the inject run did it, then judged by novelty and LEO-Vetter's flux tests as triage run `20261215T165710Z-triage-96f28cd-8148` judged its signals, on the signal the search matched to the injection, with the star's other signals at or above the threshold dropped.

Judged: 421. Not reproduced: 0 (the search did not match the injection at the rank, period and statistic the inject run recorded). Errors: 0. Only judged injections enter the shares below.

| step | pass | fail | inconclusive |
|---|---|---|---|
| novelty | 413 | 0 | 8 |
| leo_flux | 220 | 163 | 38 |

`search` is the inject run's search completeness over the injections it searched. `leo_pc`, `novelty_pass` and `triage_pass` (both passed) are shares of the judged injections; `product` is `search` times `triage_pass`. Pixels are not replayed: an injected transit is not in the pixels, so `benchmark pixel-completeness` measures that step on the known planets.

## By expected SNR

| engine | bin | searched | search | judged | leo_pc | novelty_pass | triage_pass | product |
|---|---|---|---|---|---|---|---|---|
| dips | [0.0, 5.0) | 793 | 0 | 0 | nan | nan | nan | nan |
| dips | [5.0, 7.0) | 93 | 0 | 0 | nan | nan | nan | nan |
| dips | [7.0, 10.0) | 104 | 0 | 0 | nan | nan | nan | nan |
| dips | [10.0, 15.0) | 118 | 0 | 0 | nan | nan | nan | nan |
| dips | [15.0, 20.0) | 99 | 0.0101 | 1 | 0 | 1 | 0 | 0 |
| dips | [20.0, 50.0) | 258 | 0.31 | 80 | 0.5 | 1 | 0.5 | 0.155 |
| dips | [50.0, inf) | 522 | 0.651 | 340 | 0.529 | 0.976 | 0.521 | 0.339 |

## By injected period (days)

| engine | bin | searched | search | judged | leo_pc | novelty_pass | triage_pass | product |
|---|---|---|---|---|---|---|---|---|
| dips | [40, 60) | 1163 | 0.253 | 294 | 0.537 | 0.983 | 0.534 | 0.135 |
| dips | [60, 90) | 513 | 0.199 | 102 | 0.49 | 0.98 | 0.471 | 0.0936 |
| dips | [90, 135) | 197 | 0.0609 | 12 | 0.583 | 1 | 0.583 | 0.0355 |
| dips | [135, 200) | 66 | 0.106 | 7 | 0.429 | 0.857 | 0.429 | 0.0455 |
| dips | [200, 300) | 37 | 0.135 | 5 | 0.4 | 1 | 0.4 | 0.0541 |
| dips | < 40 | 0 | nan | 0 | nan | nan | nan | nan |
| dips | >= 300 | 11 | 0.0909 | 1 | 0 | 1 | 0 | 0 |

## By injected radius (Earth radii)

| engine | bin | searched | search | judged | leo_pc | novelty_pass | triage_pass | product |
|---|---|---|---|---|---|---|---|---|
| dips | [0.5, 1.0) | 372 | 0 | 0 | nan | nan | nan | nan |
| dips | [1.0, 2.0) | 411 | 0 | 0 | nan | nan | nan | nan |
| dips | [2.0, 4.0) | 407 | 0.0639 | 26 | 0.538 | 0.923 | 0.5 | 0.0319 |
| dips | [4.0, 8.0) | 382 | 0.382 | 146 | 0.562 | 0.966 | 0.548 | 0.209 |
| dips | [8.0, 16.0) | 415 | 0.6 | 249 | 0.498 | 0.996 | 0.498 | 0.299 |

## LEO-Vetter tests failed or not judged

| kind | test | injections |
|---|---|---|
| fa_failed | bad_shape | 1 |
| fa_failed | chases | 24 |
| fa_failed | chi | 1 |
| fa_failed | data_gapped | 39 |
| fa_failed | invalid_transits | 11 |
| fa_failed | non_unique | 23 |
| fa_failed | single_event | 2 |
| fa_failed | weak | 3 |
| fp_failed | odd_even | 10 |
| fp_failed | secondary | 76 |
| unknown | odd_even | 49 |
