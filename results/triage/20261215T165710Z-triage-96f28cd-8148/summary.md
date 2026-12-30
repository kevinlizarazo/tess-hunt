# Triage (20261215T165710Z-triage-96f28cd-8148)

Search `20261214T184706Z-longsearch-2de7331-3ff6`: 711 sample signals. Threshold: SDE 16.99 from `20261214T184005Z-threshold-832fb64-532b`. Signals at or above it: 333.

| step | ran | pass | fail | inconclusive |
|---|---|---|---|---|
| novelty | 333 | 304 | 3 | 26 |
| leo_flux | 333 | 2 | 330 | 1 |
| pixels | 2 | 1 | 1 | 0 |

Pixels ran on the signals that passed novelty and the flux tests.
Novelty inconclusive by category: known_to_spoc 18, no_period_object 7, stale_catalog_epoch 1.
LEO-Vetter tests left unknown, in signals: asymmetric 4, odd_even 7.
Signals with transits in timing-suspect sectors: 154.
Known to SPOC only: 18. Shortlisted: 1.

Slice B's signals are named `<tic>-b<rank>`. `n_transits_trusted` counts a signal's dips outside timing-suspect sectors, which vet-v3 leaves out.

## Shortlist

| name | tic | rank | period | t0 | duration | depth | sde | timing_suspect_transits | n_transits_trusted | ruwe |
|---|---|---|---|---|---|---|---|---|---|---|
| 342784073-b1 | 342784073 | 1 | 54.5613 | 2371.5 | 0.0833333 | 0.00699578 | 25.7821 | 0 | 3 | 1.51927 |

Literature searched for 1 shortlisted stars (`literature/`); incomplete for: TIC 342784073 (arxiv).

## Passed novelty and the flux tests, not pixels

| name | tic | rank | sde | ruwe | pixels | pixels_reason |
|---|---|---|---|---|---|---|
| 79531204-b1 | 79531204 | 1 | 17.588 | 0.942124 | fail | centroid offset 18.5" exceeds 15" |

Every row is a candidate signal, not a confirmed planet.

## Two-transit lists

Pairs of dips whose combined statistic is at or above the threshold (16.99), control hosts left out: 46922 on 259 stars.
`two_transit.csv` lists the 186 pairs on the 80 stars whose pairs there use at most 5 distinct dips, with novelty at each period alias, the sectors from 110 on that tess-point places the star in, as vetting places a signal's (vet-v3's `first_sector`), and each alias's predicted transit times (BTJD) in those of them that `benchmarks/tess_sectors.csv` dates.
`two_transit_many_dips.csv` has one row for each of the other 179 stars, without its pairs: these stars have too many dips to read as two transits.
The limit of 5 dips is the maintainer's judgment on the production run's pairs (2026-12-15), not a calibrated value.

No row of either list is vetted, a candidate or preregistered, and none has a call.
