# 0045: Slice B's calibrated values: the search, its floor, triage-b1 and the positive controls

- Date: 2026-12-10
- Status: Accepted by the maintainer on 2026-12-14. Written by the M6 build (Task 5). The maintainer decided one
  part on 2026-12-09: HD 28109 d is a reported control, not a required one (below). The question left open below was
  answered yes on 2026-12-14. After the production null, on 2026-12-14, the maintainer let the threshold row stand and
  made NGTS-34 b and HD 22946 d reported controls (the last section before Evidence).

## Context

[Decision 0044](0044-slice-b-three-transits.md) set out slice B's search, single dips grouped into three or more
transits from 40 d up, with provisional values. The M6 design (section 4.4) says how those values are set: on planets
injected into sample light curves, on the positive controls, and on scrambled light curves, never on the unscrambled
sample's groups or pairs, with TIC 410399327 left out of every calibration set. This decision records each value
and the measurement it rests on.

**The calibration sets.** Seed 20261117 drew, from M2's targets (30,195 stars) without 410399327, 500 stars for
injections (two planets each, 1,000 draws) and 1,000 other stars for scrambled runs (scramble seed 20261117, not the
production null's seed). A first pass over the whole sample found single dips only, as the plan allows, for the
artefact rule's bins.

**A trial** changed one family of values from the one before, then ran the injections, the scrambled set and the
controls, and `benchmarks/longsearch_calibration.py` wrote its tables. Every trial's tables are in
[`results/benchmarks/calibration-b1/`](../../results/benchmarks/calibration-b1/README.md), with the trial's criteria.
Below, **strong** means an injection with an expected SNR of 20 or more found at its period or as an alias of a group
at its period, out of about 400 such injections; **false groups** are the groups in the 999 scrambled stars searched,
with the number of stars holding them.

**The trials** (each from the row above unless it says otherwise):

| Trial | Change | Strong | False groups (stars) | Top false group |
|---|---|---|---|---|
| [T0](../../results/benchmarks/calibration-b1/T0/summary.md) | the draft values, before the red-noise fix | 236/401 | 133 (81) | 954 |
| [T1](../../results/benchmarks/calibration-b1/T1/summary.md) | the draft values, after the fix | 274/401 | 25 (13) | 1,022 |
| [T2](../../results/benchmarks/calibration-b1/T2/summary.md) | artefact p 1e-8 | 291/401 | 26 (15) | 1,022 |
| [T3](../../results/benchmarks/calibration-b1/T3/summary.md) | artefact window 0.15 d, p 1e-6 (from T1) | 302/401 | 30 (18) | 1,022 |
| [T4](../../results/benchmarks/calibration-b1/T4/summary.md) | artefact window 0.15 d, p 1e-10 (from T1) | 304/401 | 33 (21) | 1,022 |
| [T5](../../results/benchmarks/calibration-b1/T5/summary.md) | timing tolerance 0.75 (from T4) | 306/401 | 40 (27) | 1,022 |
| [T6](../../results/benchmarks/calibration-b1/T6/summary.md) | timing tolerance 1.0 (from T4) | 306/401 | 49 (35) | 1,022 |
| [T7](../../results/benchmarks/calibration-b1/T7/summary.md) | depth sigma 3.0 (from T4) | 306/401 | 35 (22) | 1,022 |
| [T8](../../results/benchmarks/calibration-b1/T8/summary.md) | veto sigma 4.0 (from T4) | 304/401 | 44 (33) | 1,022 |
| [T9](../../results/benchmarks/calibration-b1/T9/summary.md) | detrend window 3.0 d (from T4) | 279/393 | 26 (16) | 585 |
| [T10](../../results/benchmarks/calibration-b1/T10/summary.md) | minimum coverage 0.6 (from T4) | 301/400 | 36 (24) | 1,022 |
| [T11](../../results/benchmarks/calibration-b1/T11/summary.md) | dip floor 3.5 (from T4) | 307/401 | 97 (82) | 1,022 |
| [T12](../../results/benchmarks/calibration-b1/T12/summary.md) | period cap 500 d (from T4) | 300/400 | 33 (21) | 1,022 |
| [T13](../../results/benchmarks/calibration-b1/T13/summary.md) | continuation floor 7.0 (from T12) | 300/400 | 34 (21) | 1,022 |

The top false group in every trial from T1 on sits on TIC 401889117, which hosts a catalogued eclipsing binary, so the
threshold's host exclusion drops it. T9 and T10 change what the draw counts as a covered transit (the detrend
window, the coverage rule) and T12 and T13 draw over the longer period range, so their injections differ from the
others' and their strong counts compare only roughly.

## Decision

### The positive controls

[`benchmarks/known_long_planets.csv`](../../benchmarks/known_long_planets.csv) holds the eight known planets past 40 d
on sample stars with three or more transits on data: NGTS-34 b, HD 35843 c (TOI-4189.01), HD 22946 d, TOI-707 b,
TOI-201 b, HD 28109 c (TOI-282.01), HD 28109 d (TOI-282.03) and TOI-1221 b. TOI-2447 b and HD 136352 d have two
transits on data and TOI-2449 b one, so they aren't controls. TIC 410399327 isn't in the file.

- **Required**, the run invalid without it: a planet with a TOI "Planet SNR" of at least 12 (`[benchmark]
  required_recovery_snr`), as slice A. NGTS-34 b and HD 22946 d have no TOI SNR; for them the rule is the box SNR at
  the catalog ephemeris on the light curve the search reads (detrended with the planet held out of the trend, 30 min
  bins, robust out-of-transit scatter) of at least 12. They measure 20.7 and 33.3. The six with a TOI SNR measure box
  SNRs of 19.0 to 384, all above 12 as their TOI SNRs are, so the rule agrees with the TOI's where both exist.
- **HD 28109 d is reported, not required** (the maintainer, 2026-12-09). Its transit times wander by up to about 10 h
  from a fixed period ([its dips on T4's controls run](../../results/benchmarks/calibration-b1/T4/hd28109d_dips.csv);
  it is near the 3:2 resonance with HD 28109 c), more than the search's timing tolerance of half the 8 to 10 h
  duration allows. In every trial but T7 (depth sigma 3.0, where it made no group) the search found three of its
  transits at three times its period (252.8 d, the star's second group). T5 and T6 widened the timing tolerance to
  0.75 and 1.0: it still wasn't found at its period, and the false groups rose to 40 and 49. A search for a fixed
  period can't follow it.
- The transit counts in the file (`n_transits`, `n_transits_trusted`) count transits on the detrended, binned light
  curve the search reads, rather than on the raw light curve: a transit counts with at least two 30-min bins within
  its duration ([`benchmarks/build_controls.py`](../../benchmarks/build_controls.py)), not by the search's
  `min_coverage`. Under `min_coverage` TOI-707 b, HD 28109 c and HD 28109 d would each count one fewer (14, 20 and
  8). Nothing reads the counts.

- **NGTS-34 b and HD 22946 d became reported, not required** (the maintainer, 2026-12-14), after the production
  null set a threshold above their statistics (the last section before Evidence).

At the chosen values all seven controls then required (five since 2de7331) are found at their period, each as its
star's strongest group
([T13 controls](../../results/benchmarks/calibration-b1/T13/controls.csv)).

### The search: `criteria/search-b1.toml`

| Value | Draft | Set | What it rests on |
|---|---|---|---|
| `artefact_window_days` | 0.3 | 0.15 | T1 to T4: strong 274 to 304; false groups 25 to 33, their median statistic down from 26.4 to 15.8 and the top one unchanged. Of the 126 strong injections T1 missed, 68 would have had three transits but for the artefact rule ([T1 misses](../../results/benchmarks/calibration-b1/T1/misses_snr20.csv)). The dips the rule drops from the whole sample's first pass fall from 166,711 to 149,998 of 211,089 (each trial's `summary.md`). |
| `artefact_p` | 1e-4 | 1e-10 | as above |
| `window_days` (detrend) | 2.0 | 2.0 | T9 (3.0 d): strong 279 of 393, five points below T4, and its first pass took 2 h 13 min against 1 h 36 min for T10's and T11's, which kept 2.0 d (each trial's `seconds_per_star.csv`). |
| `dip_snr_min` | 4.0 | 4.0 | T11 (3.5): 3 more strong injections for 97 false groups on 82 stars against 33 on 21. |
| `min_coverage` | 0.75 | 0.75 | T10 (0.6): 3 fewer strong, 3 more false groups. |
| `timing_tolerance` | 0.5 | 0.5 | T5 and T6 (0.75, 1.0): 2 more strong for 7 and 16 more false groups; HD 28109 d still not at its period. |
| `depth_sigma` | 2.5 | 2.5 | T7 (3.0): 2 more strong, 2 more false groups. A difference of 2 in 400 is within one draw's noise, so the draft stays. |
| `veto_sigma` | 3.0 | 3.0 | T8 (4.0): the same injections found, 11 more false groups. It is also the sigma of the shortest-period test's veto. |
| `period_max_days` | 300 | 500 | T12: of the 6 strong injections drawn from 300 to 400 d, 5 were found (3 at their period, 2 as an alias of a group at it). The scrambled set gained no group (one group on 734505586, an excluded host, moved from 230 d to 454 d) and no time. Design 4.4 puts the cap where injections stop being found and the coverage table ends; its last row is 500 d, where 1.7% of planets at a random phase show three transits. The longest injection drawn was 445.5 d. |
| `continue_sde` | 9.0 | 7.0 | The floor the threshold never falls below. T13: 4 more injections found (expected SNR 10 to 20, 22 against 18), 1 more false group, no more time. The threshold run on T12's and T13's scrambled sets (below) found no null group that passes LEO-Vetter's false-alarm tests at 9 or at 7, so the threshold was the floor both times. While LEO-Vetter rejects every null group, the floor is the threshold, and the null measures every level down to it. |
| `provisional_sde` | 9.0 | 7.0 | The level non-production runs hold injections and controls to; kept equal to the floor. |
| `max_dips` | 60 | 60 | T13: 4 of 1,000 scrambled stars have more than 60 dips left after the artefact rule (`budget_exhausted` in the scrambled run `20261210T034853Z-longsearch-87250e0-f454`'s `stars.parquet`); no injection's star does. |
| `max_signals` | 3 | 3 | T13: 6 scrambled stars reach three groups, all six on hosts the threshold excludes. |

The rest keep 0044's values, untried here: `durations_hours` (2 to 20 h), `duration_factor` 2, `step_fraction` 0.25,
`depth_tolerance` 0.1, `red_noise_clip_sigma` 5, `max_submultiple` 30, `alias_min_days` 40, `refine_steps` 21 and
`iter_mask_width` 2. A trial of the duration ladder needs a first pass of its own (1 h 40 min each), and none of T1's
strong misses was a duration the ladder lacks ([T1
misses](../../results/benchmarks/calibration-b1/T1/misses_snr20.csv)): they lost a transit to the artefact rule (68),
had a transit under the dip floor (47, a median box SNR of 2.0) or kept three dips that made no group (11).

**What the search costs** (P1, T13's [seconds per
star](../../results/benchmarks/calibration-b1/T13/seconds_per_star.csv)): the first pass over the sample takes 3.1
worker-seconds a star and the scrambled search 7.1, so a null over the sample takes about 4 h on 16 workers. The
largest worker's peak memory was 0.51 GiB in the search ([T13
memory](../../results/benchmarks/calibration-b1/T13/memory.csv)) and 0.69 GiB in the first pass (`/usr/bin/time` on
`20261207T144729Z-longsearch-87250e0-cbf6`).

**At the chosen values** ([T13](../../results/benchmarks/calibration-b1/T13/summary.md)): of 994 injections searched
(the draw found no period with three covered transits for 6 of the 1,000), 322 were found at their period or as a
group's alias, 300 of the 400 strong ones. By radius, 0 of 204 below 1 Earth radius, 1 of 184 from 1 to 2, 38 of
198 from 2 to 4, 126 of 214 from 4 to 8 and 157 of 194 from 8 to 16.

### The red-noise fix

T0 found that a sector with too few bins to measure the red noise at a wide box gave that box no red noise at all,
so the widest boxes looked strongest: 42% of T0's first-pass dips were 20 h boxes, and 7% after the fix
([dips by duration](../../results/benchmarks/calibration-b1/T1/dips_by_duration.csv)). 0044's ruling of 2026-11-28 gives
such a width the largest factor measured at a narrower width. The median factor at 20 h went from 1.14
([T0](../../results/benchmarks/calibration-b1/T0/red_noise_by_width.csv)) to 1.83
([T1](../../results/benchmarks/calibration-b1/T1/red_noise_by_width.csv)), and with the same values the strong count
rose from 236 to 274 and the false groups fell from 133 to 25.

### Triage: `criteria/triage-b1.toml`

Triage-v1's `[threshold]`, `[leo]`, `[leo_metrics]` and `[pixels]`, with two changes in `[leo_metrics]`: LEO-Vetter's
`rubble` is 0.5, not 0.75, and `exclude_artefacts` leaves the cadences in flagged artefact bins out of LEO-Vetter's
input (the maintainer's answer, below). `[novelty]` adds to triage-v1's harmonics 1/n for n from 4 to 46 (46 is the
longest TOI period on a sample star, 1,838 d, over slice B's 40 d floor), 48 values in all, so a catalog row listed
at a multiple of our period matches.

Measured on T13's recovered injections and the controls
([T13 triage](../../results/benchmarks/calibration-b1/T13/triage/summary.md); with triage-v1's `rubble`,
[T13 triage-leo-v1](../../results/benchmarks/calibration-b1/T13/triage-leo-v1/summary.md)):

- **Novelty** passes 255 of the 257 recovered injections and fails none. Of the 2 inconclusive, one is a chance match
  the wider list makes: a 196.9 d injection on TIC 271595489 matches, on period alone, that star's SPOC TCE at
  1,564.2 d, eight times longer, which sends it to the second list. The other has no harmonic in it. Novelty fails
  all seven controls, as it should: they are catalogued.
- **LEO-Vetter** calls 101 of the 257 recovered injections planet candidates (0.39; 97 with triage-v1's `rubble`):
  0.43 from 40 to 60 d, 0.29 from 60 to 90 d, 0.29 from 90 to 135 d, and 3 of 4, 1 of 2 and 0 of 3 in the longer
  bins. The tests that fail them: secondary 74, non_unique 39, chases 32, data_gapped 9, invalid_transits 8,
  odd_even 5, and 15 others. It passes six of the seven controls; NGTS-34 b fails non_unique.

Design 4.6 allows a slice B value for a LEO-Vetter test that fails planets for a reason of period alone. LEO-Vetter's
metrics for each injection and control were replayed on T12, the same injections less the 3 the 7.0 floor added, to
find which ([LEO diagnostic](../../results/benchmarks/calibration-b1/T12/leo-diagnostic/period_checks.txt), with its
scripts and table):

- **rubble** (inside invalid_transits) drops a transit with no more than `rubble` of the cadences expected in its fit
  window, four durations wide, and invalid_transits fails a signal left with fewer than three. Slice B's planets have
  three transits on data at the median in every period bin but 135 to 200 d (4 injections, median 5), so one dropped
  transit fails the signal; at slice A's periods the same planet would keep many. The window also widens with the
  duration, and so with the period. The counts by period show that only weakly: injections with a transit dropped
  are 47 of 182 from 40 to 60 d, 10 of 49 from 60 to 90 d, 5 of 14 from 90 to 135 d, 2 of 4 from 135 to 200 d and 3 of
  5 past 200 d (past 90 d 10 of 23 against 47 of 182, one-sided p about 0.07). The case rests on the mechanism and on
  HD 35843 c, a required control at 47 d, which failed on one of its three transits with 59% of its window on data.
  On T13 at 0.5, invalid_transits fails 8 injections instead of 30; of the 22 it no longer fails, 4 become planet
  candidates, 1 is inconclusive and 17 still fail, 6 of them now on secondary. HD 35843 c passes. In the T12 replay,
  values from 0.5 down to 0 give the same verdicts (`period_checks.txt`). A transit still needs half its fit window on
  data, two durations' worth, more than the search's own rule (75% of one duration).
- **chases** looks for rival events from one duration to a tenth of the period from each transit, a window of 4 d at
  40 d and 30 d at 300 d, hard-coded in LEO-Vetter 1.2.0 (`individual.py`). Of its 31 failures on T12, 28 also fail
  with a fixed 4 d window: the rivals sit within about three days, so the period isn't the reason, and its threshold
  stays. At 0.5 or lower it would add 6 planet candidates of 254 (`analyse.txt`).
- **data_gapped** fails 6 of 182 injections from 40 to 60 d and 3 of 72 past 60 d (2 of 23 past 90 d): too few past
  90 d to tell. It stays.
- **secondary**: 61 of its 68 failures come from the red-noise branch of its first condition (LEO-Vetter's `Fred`
  above 1.8, hard-coded), and the median `Fred` doesn't rise with period (`analyse.txt`). It stays. Task 8 looks at
  the same test on slice A's injections (decision 0046).

### The threshold

0019's rule on slice B's groups: the highest statistic among null groups that pass LEO-Vetter's false-alarm tests,
after dropping null groups that match a known object on their own star at triage-b1's `exclude_harmonics` (1, 1/2,
2, 1/3, 3) and every null group on a star that hosts a catalogued planet, candidate, community object or eclipsing
binary; never below the floor, `continue_sde` 7.0. Measured on T13's scrambled set, not production
([threshold](../../results/benchmarks/calibration-b1/T13/threshold/threshold.json),
[verdicts](../../results/benchmarks/calibration-b1/T13/threshold/null_leo.csv)): of 34 null groups, 1 matched a
TCE at a harmonic and 21 sat on stars that host a catalogued object (32 such stars in the set); LEO-Vetter judged the
other 12 and rejected all of them, each on 3 to 7 false-alarm tests (non_unique in all 12, unphysical_duration in 9),
with triage-v1's `rubble` as with 0.5. The threshold was the floor. The production null searches about 30 times as
many stars and sets the threshold that counts.

## Limitations

- **Size.** One injection draw of 1,000 (994 searched), one scrambled set of 999 stars and seven required controls.
  Differences of two or three strong injections between trials are within the draw's noise; the families were read
  for differences larger than that.
- **The injections** are planets on circular orbits with fixed limb darkening, planted in real light curves of sample
  stars, which may hold real signals of their own. Past 300 d the cap rests on 11 injections, 6 of them strong, and
  LEO-Vetter's shares past 135 d on 9.
- **The artefact rule's reach.** It drops 71% of the sample's single dips. A real transit that falls in a flagged bin
  is lost, and that loss is in the strong counts above. The trials' bins came from one first pass's dips under each
  trial's rule, not from a pass of their own (the dips don't depend on the rule). The production run bins its own
  dips under these values.
- **LEO-Vetter past 40 d.** With `rubble` alone it called 39% of the recovered injections planet candidates, against
  0.76 in slice A's 16 to 40 d bin ([0029](0029-triage-completeness.md)), failing them mostly on secondary, non_unique
  and chases. `rubble` and `exclude_artefacts` are the two values changed (above), chosen on 257 injections and seven
  controls. With both it calls 137 of the 257 on T13, and 220 of the 421 injections recovered at 16.99 or above in
  the completeness run of Task 7, `20261215T212815Z-benchmark-triage-completeness-96f28cd-3892`
  ([summary](../../results/benchmarks/20261215T212815Z-benchmark-triage-completeness-96f28cd-3892/summary.md)), whose
  pass share is what the papers report.
- **The threshold** above is a preview on 1,000 stars; the production null decides it.
- **HD 28109 d** shows the search misses planets whose transit times wander by more than its timing tolerance.
- **Two workarounds the calibration needed**, neither in production: `benchmark triage-calibration` reloads the search
  criteria by the name provenance records, which for a file outside the repository is its bare name, so the
  calibration ran it from the criteria's directory; and it finds an inject run's artefact bins under the runs
  directory by run id, so the trial bins were linked there.

## Open for the maintainer

The largest change to LEO-Vetter's verdicts seen in the calibration isn't a value. LEO-Vetter sees the light curve
with the search's flagged artefact times still in it, and reads some of those artefacts as a secondary eclipse or a
rival event. With the flagged bins also left out of its input (measured on T12 with triage-v1's `rubble`), its planet
candidates rise from 97 to 122 of 254 (34 of the 68 secondary failures and 5 of the 37 non_unique ones pass) and
NGTS-34 b passes ([LEO diagnostic](../../results/benchmarks/calibration-b1/T12/leo-diagnostic/analyse.txt)). That
would be a change to `triage.py` for slice B (`leo.py` stays frozen), outside the plan, and the threshold preview
would need rerunning under it. This decision doesn't make it; the maintainer decides.

The maintainer answered yes on 2026-12-14: slice B's triage leaves the search's flagged artefact times out of
LEO-Vetter's input. The change and its measurements follow in a section added to this record.

## The maintainer's answer: artefact times left out of LEO-Vetter's input

The change (be6357a, with ea73732): `criteria/triage-b1.toml` sets `exclude_artefacts = true` in `[leo_metrics]`.
Wherever slice B runs LEO-Vetter's flux tests (the threshold, triage, triage completeness and this calibration's
mode), a cadence whose observed time falls in a flagged artefact bin of the star's sector and camera is left out of
LEO-Vetter's input, beside the known objects' transits. These are the bins and the test the search drops a dip by; in
a null, a scrambled cadence is placed by its observed time. A triage refuses a threshold that differs from it on the
switch or on the mask's code (`src/tess_hunt/leo_artefacts.py`), as it refuses a different `leo.py`. Slice A's
criteria have no switch, and nothing it runs or accepts changes.

Measured again on T13 at be6357a, not production
([T13 triage, final](../../results/benchmarks/calibration-b1/T13/triage-final/summary.md)). These figures replace the
LEO-Vetter ones under Triage above for the values as committed.

- **Injections:** LEO-Vetter calls 137 of 257 planet candidates, against 101 with `rubble` 0.5 alone and 97 at
  triage-v1's values. 105 fail and 15 are not judged (143 and 13 before).
- **By test:** secondary fails 36 (74 before), non_unique 24 (39), chases 23 (32). data_gapped rises to 26 (9): an
  injected transit on a flagged bin now leaves a gap in LEO-Vetter's input, and the test counts it.
- **Controls:** all 7 required controls pass as planet candidates, NGTS-34 b among them (6 of 7 before).
- **Threshold** ([threshold, final](../../results/benchmarks/calibration-b1/T13/threshold-final/threshold.json),
  [verdicts](../../results/benchmarks/calibration-b1/T13/threshold-final/null_leo.csv)): the same 12 null groups
  are judged, and none passes the false-alarm tests. The threshold stays at the floor, 7.0.

The production threshold is counted at ea73732 or later, since a triage refuses one counted before the mask existed.
The production null started at 14:41:19 UTC on 2026-12-14, and `exclude_artefacts` and `leo_artefacts.py` were
committed at 15:04:20 UTC (be6357a), after the maintainer's yes; the null reads neither, and the threshold ran after
both, at 18:40:05 UTC.

## After the null: the threshold row and two reported controls

The production null (`20261214T144119Z-longsearch-e4ddcd6-74b9`, scramble seed 1) and threshold
(`20261214T184005Z-threshold-832fb64-532b`) set the threshold at 16.99, not the floor. The full null has 29,344 stars
after the host exclusion, against the calibration's 1,000, and three of the 200 highest null groups pass LEO-Vetter's
false-alarm tests, at 16.99, 16.79 and 11.72.

- **The threshold row stands.** TIC 271518064's 66.69 d group (rank 2) traces back to the star's own transits, as
  [0019](0019-null-threshold.md) describes: 69% of its 117 in-transit cadences fall in the transits of a 49.41 d signal
  at 16.41 that the unscrambled search finds. The star's only catalog row is an ExoMiner FFI TCE at 3.29 d. 0019 has
  the maintainer review such a row, and the maintainer let it stand on 2026-12-14. Set aside, the threshold would be
  16.79 (TIC 387426463's 53.29 d group, which doesn't trace back), which changes none of the counts below.
- **Two controls became reported.** On T13's controls run NGTS-34 b's group is at 13.07 and HD 22946 d's at 14.01,
  below 16.99. With them required, the production search would miss them and be invalid. Both were required only by
  this decision's box-SNR rule for planets without a TOI SNR; the five required by TOI SNR are at 19.15 or above. The
  maintainer made both reported controls on 2026-12-14. This came after the null was seen, and it marks a limit: at
  this threshold slice B doesn't find planets as faint as these two.
- **What the threshold costs**, on T13's injections: 216 of the 257 recovered at their period are at 16.99 or above,
  and 121 of those pass novelty and LEO-Vetter, against 136 of the 257.

## Evidence

- The calibration's tables, criteria and outputs:
  [`results/benchmarks/calibration-b1/`](../../results/benchmarks/calibration-b1/README.md), with LEO-Vetter's
  replayed metrics in
  [`T12/leo-diagnostic/`](../../results/benchmarks/calibration-b1/T12/leo-diagnostic/period_checks.txt).
- The criteria: [`criteria/search-b1.toml`](../../criteria/search-b1.toml),
  [`criteria/triage-b1.toml`](../../criteria/triage-b1.toml).
- The controls: [`benchmarks/known_long_planets.csv`](../../benchmarks/known_long_planets.csv), written by
  [`build_controls.py`](../../benchmarks/build_controls.py) and
  [`finalize_controls.py`](../../benchmarks/finalize_controls.py). Its sha256 at e4ddcd6, the file T13's controls run
  `20261210T035621Z-longsearch-87250e0-52de` read, is
  `b158ae208b974e573d6a1271b8057e23641ffbcbec58258a4392813feefb7d24`; at 2de7331, the file the production search
  `20261214T184706Z-longsearch-2de7331-3ff6` read, it is
  `9fde2c6f9812ee2ded7f8ffbd2300172f1de1ed6a3c16ada2d491f7d96c4a92e`.
- The artefact mask: `src/tess_hunt/leo_artefacts.py` (be6357a, ea73732).
- The script: [`benchmarks/longsearch_calibration.py`](../../benchmarks/longsearch_calibration.py); the triage mode:
  `src/tess_hunt/calibration.py`.
- The whole-sample first passes: `20261117T171100Z-longsearch-fe55419-0fba` (before the fix, T0's bins) and
  `20261207T144729Z-longsearch-87250e0-cbf6` (after it, the bins of T1 to T13 except T9 to T11).