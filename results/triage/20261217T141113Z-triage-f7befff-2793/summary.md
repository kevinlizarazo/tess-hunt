# Triage (20261217T141113Z-triage-f7befff-2793)

Search `20261216T195600Z-search-f7befff-c0d5`: 30849 sample signals. Threshold: SDE 20.85 from `20261216T124631Z-threshold-f7befff-7e8f`. Signals at or above it: 2752.

| step | ran | pass | fail | inconclusive |
|---|---|---|---|---|
| novelty | 2752 | 1959 | 300 | 493 |
| leo_flux | 2752 | 57 | 2692 | 3 |
| pixels | 15 | 8 | 7 | 0 |

Pixels ran on the signals that passed novelty and the flux tests.
Novelty inconclusive by category: known_to_spoc 456, stale_catalog_epoch 28, no_period_object 9.
LEO-Vetter tests left unknown, in signals: asymmetric 58, chi 1, non_unique 131, odd_even 5, sinusoidal 29, unphysical_duration 25.
Signals with transits in timing-suspect sectors: 1660.
Known to SPOC only: 456. Shortlisted: 8.

## Shortlist

| tic | rank | period | t0 | duration | depth | sde | timing_suspect_transits | ruwe |
|---|---|---|---|---|---|---|---|---|
| 44926986 | 1 | 24.1145 | 1556.36 | 0.125 | 0.000776382 | 45.5103 | 1 | 0.847611 |
| 48010903 | 1 | 24.9484 | 1566.05 | 0.125 | 0.00457499 | 23.7899 | 0 | 1.01895 |
| 103312990 | 1 | 7.5232 | 1545.94 | 0.0833333 | 0.000363959 | 22.6159 | 2 | 6.20795 |
| 146282666 | 1 | 9.99509 | 1389.32 | 0.1875 | 0.000233411 | 26.0904 | 0 | 1.03945 |
| 164767175 | 1 | 5.83922 | 1387.26 | 0.125 | 0.000180262 | 20.8865 | 0 | 0.825586 |
| 399023421 | 1 | 3.92696 | 1600.85 | 0.125 | 0.000298222 | 30.6353 | 21 | 0.948516 |
| 441010857 | 1 | 24.0539 | 1613.84 | 0.0625 | 0.0013762 | 26.585 | 0 | 1.13092 |
| 469810663 | 1 | 12.691 | 1662.16 | 0.1875 | 0.000456753 | 23.5663 | 0 | 1.03087 |

Literature searched for 8 shortlisted stars (`literature/`); incomplete for: none.

## Passed novelty and the flux tests, not pixels

| tic | rank | sde | ruwe | pixels | pixels_reason |
|---|---|---|---|---|---|
| 2962943 | 1 | 29.065 | 1.02087 | fail | centroid offset 19.5" exceeds 15" |
| 18008872 | 1 | 30.0699 | 0.920792 | fail | centroid offset 15.6" exceeds 15" |
| 94738387 | 1 | 32.1639 | 0.999255 | fail | centroid offset 25.9" exceeds 15" |
| 305752375 | 1 | 26.2738 | 0.777716 | fail | centroid offset 92.8" exceeds 15" |
| 423021847 | 1 | 48.3333 | 0.931037 | fail | centroid offset 20.8" exceeds 15" |
| 449793302 | 2 | 23.5463 | 1.09896 | fail | centroid offset 61.6" exceeds 15" |
| 455928993 | 1 | 21.7698 | 0.906476 | fail | centroid offset 72.8" exceeds 15" |

Every row is a candidate signal, not a confirmed planet.
