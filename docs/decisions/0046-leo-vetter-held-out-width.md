# 0046: Why LEO-Vetter fails slice A's injected planets, and a narrower held-out width

- Date: 2026-12-16
- Status: Accepted by the maintainer on 2026-12-16 (the answer below). Written by the M6 build (Task 8).

## Context

[Decision 0029](0029-triage-completeness.md) measured triage on the 769 planets slice A's inject run recovered
([summary.md](../../results/benchmarks/20261017T040740Z-benchmark-triage-completeness-e6719c6-f34c/summary.md)).
LEO-Vetter passed 637, failed 123 and left 9 inconclusive. Two of the tests that failed them are false-positive tests
a planet should pass: odd_even failed 36 and secondary 24, though an injected planet's transits are identical and it
has no secondary eclipse. From 16 to 40 d LEO-Vetter passed 0.761 of the injections, its lowest share. The
maintainer's answer there (2026-10-22) left the question to the search milestone paired with slice B, and the M6
design (section 4.9) gives it to this record: why those tests fail planets, and whether a value in triage-v1's `[leo]`
or `[leo_metrics]` should change. A value is chosen on injections and the known-planet controls only, never on the
sample's signals.

[`benchmarks/leo_look.py`](../../benchmarks/leo_look.py) plants and searches each of the 769 again as the triage
completeness run did and judges it as triage judges a signal, keeping LEO-Vetter's metrics and, per transit, its
parity, cadence, product and depth sums. Every replay matched the inject run's search and the verdict and failed tests
the run recorded. It judges each injection again with other `[leo_metrics]` values, judges the 17 known planets the
production search recovered the same ways, and plants an eclipsing binary on 60 injections' stars as a negative control.
Nothing runs on the sample's own signals. Its output is
[leo-look-2026-12-16.md](../../results/benchmarks/leo-look-2026-12-16.md), "the look" below, which quotes the code
lines the cause rests on. Every number in this record is the look's, in the section named, unless another file is.

## Why the tests fail planets

### odd_even

The test (LEO-Vetter 1.2.0, `thresholds.py` 142-153) fails a signal when its odd and even box depths differ by more than
3 of LEO-Vetter's sigmas and its trapezoid or transit-model depths do too, or when either fit's odd and even epochs
differ by more than 10. Both numbers are in the code, not in `[leo]`. It fails or leaves unjudged 45 of the 132 lost
injections ("The tests that lose them"), three ways ("The cause", "odd_even"):

- **9 have every transit at an even number of periods from the search's epoch**, which LEO-Vetter calls odd
  (`main.py` 26-29). Their even depths are NaN, and [decision 0012](0012-leo-vetter-configuration.md) makes a test
  that reads a NaN unjudged and the verdict inconclusive. 8 of them are inconclusive on that alone.
- **5 fail on epoch.** The search's period is 4.1 to 60.2 s off the injected one. LEO-Vetter's trapezoid fit starts
  from it and may move it by up to 10% (`fits.py` 36-42), but for these 5 moved it by 0.0 s (`trap dP` in "The epoch
  failures"). Its odd and even fits then hold the period fixed and fit the epoch alone (`oddeven.py` 54-65 and
  139-142), so the period error times the difference of the two parities' mean epoch numbers moves their epochs apart.
  That product matches the fitted difference to within 3.3 min, against fit errors of 0.3 to 1.2 min. All 5 pass at
  the injected ephemeris.
- **31 fail on depth, 29 of them with a transit cut by a gap**, here a transit with no more than 0.9 of its fit window
  on data ("Transits cut by a gap"). The box depths take every in-transit cadence of each parity, with errors from the
  white and red noise measured out of transit (`oddeven.py` 14-39, `main.py` 144-159). LEO-Vetter measures how much of
  each transit's fit window is on data, its `rubble`, but reads it only where it drops transits from `new_MES`
  (`individual.py` 82-87 and 119-143), not here. A transit cut by a gap has a depth error those noise terms leave out.
  Where the gap reaches the transit's own window, the box averages part of a limb-darkened transit; where it reaches
  only the rest of the fit window, the trend under the held-out transit is the location of the cadences on one side of
  it (`src/tess_hunt/leo.py` 190-193, `wotan/slider.py` 52-61). Such transits scatter about their signal's whole
  transits by 5.01 and 2.00 times the variance LEO-Vetter's errors allow, against 0.84 for whole transits. Without such
  transits the box difference of 23 of the 31 falls to 3 or below and 2 lose a parity. Of the 637 passed, that of 7
  rises from 3 or below to above 3, and 10 lose a parity, which 0012's rule makes inconclusive. So dropping such
  transits would not be free even if LEO-Vetter's code could change. Of the other 6, 4 have an expected SNR above
  300, where a few percent between transits exceeds the errors; 3 of those 4 pass at the injected ephemeris.

### secondary

The test (`thresholds.py` 170-189) fails a signal when MS4 holds and MS5 or MS6 does, unless the planet escape applies
("The cause", "secondary"). MS4 holds whenever `Fred` (`modshift.py` 47-53) is above 1.8, a number in the code, and does
so for 15 of the 24; for the other 9 it holds through the secondary's own significance. The escape needs an implied
albedo under 1 (`parameters.py` 45-46), which from 16 to 40 d takes a secondary of 3.9 ppm at the median, so it applies
to none. 16 of the 24 secondaries lie 10 transit durations or more from the primary, where the injected planet puts
nothing: the test reads the star's light curve, not the planet.

Slice B's calibration ([0045](0045-slice-b-calibrated-values.md), "secondary") found 61 of its 68 secondary failures
came through `Fred > 1.8`, with a median `Fred` of 2.01 over every judged injection that didn't rise with period
([analyse.txt](../../results/benchmarks/calibration-b1/T12/leo-diagnostic/analyse.txt), lines 12 and 17-26). Slice A's
rows meet that only in part: `Fred > 1.8` carries 15 of the 24, the median over the 769 is 1.28 (above 1.8 for 118 of
them and for 67 of the 637 passed), and by period the median rises from 1.15 to 1.34 ("secondary").

### The 16 to 40 d bin

LEO-Vetter passes 305 of its 401 injections ("The cause", "The 16 to 40 d bin"). They have 6 transits at the median
against 18 below 16 d, so a transit cut by a gap weighs more in each parity's depth, a dropped transit leaves fewer
than three, and one parity can be empty. Of its 96 lost, odd_even fails or leaves unjudged 34 (11 below 16 d),
invalid_transits fails 24, 22 of them left with fewer than three transits once `rubble` drops the cut ones, and
secondary fails 18.

## Decision (proposed)

1. **`[leo_metrics] hold_out_durations` from 2.0 to 1.0**, in a new `criteria/triage-v2.toml` that is otherwise
   triage-v1. The value is ours, not the paper's (0012): the width around each transit, in transit durations, that
   LEO-Vetter's re-detrend leaves out of its trend. At 1.0 the held-out window is the search's duration, so the trend
   under a transit comes from the cadences beside it rather than from half a duration further out on each side.
   Measured ("The values measured", "Transits cut by a gap", "Whole transits", "The controls", "The eclipsing-binary
   control"):
   - 29 of the 132 lost pass, 17 of them from 16 to 40 d, and 6 of the 637 passed do not (3 on odd_even, 1 each on chi,
     secondary and non_unique). The share LEO-Vetter passes rises in every period bin, from 16 to 40 d from 0.761 to
     0.793.
   - Among the lost, odd_even fails or leaves unjudged 36 instead of 45, data_gapped 10 instead of 15.
   - Transits whose gap reaches only the rest of the fit window scatter by 1.59 instead of 2.00, those cut in their
     own window by 4.60 instead of 5.01, and the whole transits from 16 to 40 d by 1.10 instead of 1.24.
   - Controls: 16 of the 17 pass instead of 15. TOI-747.01, which fails data_gapped at 2.0, passes; TOI-2011.02 fails
     secondary at every width and at its catalog ephemeris. No control that passes at 2.0 fails at 1.0. At 4.0, a
     diagnostic width, TOI-4320.01 and TOI-576.01 fail odd_even.
   - Eclipsing binaries: of the 60 with even eclipses 0.9 as deep as the odd ones, 2 more pass LEO-Vetter (26 not
     passed instead of 28), though odd_even fails 19 at both widths. Of the 60 at 0.7, 2 fewer pass (50 not passed
     instead of 48; odd_even fails 42 instead of 39).
   - 1.5 durations, also measured, brings back 18 of the 132 and loses 3 of the 637, and TOI-747.01 still fails. It
     keeps the 0.9 binaries at 28 not passed, where 1.0 lets 2 more of the 60 pass. 1.0 does better on the injections
     and the controls, 1.5 on the 0.9 binaries.

2. **No change to `[leo]`.** odd_even's limits are in the code. secondary's `Fred > 1.8` and its planet escape are in
   the code; MS5 and MS6 are `[leo]` values, but loosening them passes the secondaries real eclipsing binaries show, and
   this look plants no binary with a secondary eclipse to measure that. The epoch failures come from the search's
   period and the 9 unjudged from 0012's rule; neither is a criteria value.

3. **`rubble` stays 0.75.** At slice B's 0.5 ([0045](0045-slice-b-calibrated-values.md)) 6 more of the 132 pass with
   2.0 durations held out and 36 instead of 29 with 1.0, all of the added ones from 16 to 40 d; no passed injection or
   known planet changes, and one more of the 0.9 binaries passes at either width. It isn't proposed: invalid_transits,
   a false-alarm test the threshold reads, passes 18 of the 26 injections it fails, of which LEO-Vetter then passes 6
   (14 of 22 with 1.0, of which 7 pass), and slice B's case for it, a planet with three transits that one cut transit
   fails, is weaker at slice A's 6 transits from 16 to 40 d. The maintainer can add it with the held-out width; the
   look gives its effect.

4. **On a yes** (M6 design, section 4.9): `criteria/triage-v2.toml`, then a threshold run on M2's null under it. The
   held-out width changes the light curve every false-alarm test reads, so the threshold can move from SDE 20.24. If it
   stays, a triage run on M2's production search under triage-v2; if it rises, slice A's production search reruns
   with its controls at the new threshold (about 15 h) before that triage run; if it would fall, the change isn't made
   in M6. Any signal the change adds goes to M7 with slice B's shortlist.

## The maintainer's answer

Yes, on 2026-12-16: the held-out width at 1.0 in
[`criteria/triage-v2.toml`](../../criteria/triage-v2.toml), triage-v1 with that one value changed. No `[leo]`
change, and `rubble` stays 0.75. What followed, per point 4 above, is below.

## What followed (2026-12-16 and 2026-12-17)

- **The threshold rose.** On M2's null under triage-v2 it is SDE 20.85, against 20.24 under triage-v1, from the same
  null, exclusions and search code
  ([threshold.json](../../results/benchmarks/20261216T124631Z-threshold-f7befff-7e8f/threshold.json)).
- **Slice A's production search ran again** with its controls at 20.85
  ([provenance.json](../../results/benchmarks/20261216T195600Z-search-f7befff-c0d5/provenance.json)). Every required
  control was found at M2's SDE and rank, and the same three controls as M2's were missed, 1097.02, 451.02 and
  451.03, none of them required
  ([controls.csv](../../results/benchmarks/20261216T195600Z-search-f7befff-c0d5/controls.csv)). It gives 30,849
  signals against M2's 31,050, since a star's search stops at the first peak under the threshold.
- **Triage under triage-v2**
  ([summary.md](../../results/triage/20261217T141113Z-triage-f7befff-2793/summary.md)) judged the 2,752 signals at
  or above 20.85. Each is one of the 2,993 M2's triage judged
  ([summary.md](../../results/triage/20261015T155441Z-triage-7b12e25-3f57/summary.md)), at the same period; of the
  other 241, 237 are under 20.85 and 4 are on stars whose search stopped at an earlier signal under it. Novelty's
  outcome is the same for all 2,752. The flux tests' outcome changed on 9: 6 pass that didn't (5 failed, 1 was
  inconclusive with asymmetric unjudged) and 3 fail that passed. Which tests fail changed on 745 more without
  changing the outcome, and the disposition (FA or FP) on 33 in all. The pixel check, built from the light curve
  LEO-Vetter judged (`triage.py` 187 and 201-205), gives the same outcome on every signal it judged in both runs, with
  offsets moved on 4: 423021847-1 from 23.2" to 20.8", 44926986-1 from 10.9" to 10.8", 48010903-1 from 8.3" to
  8.4" and 399023421-1 from 7.9" to 7.8".
- **The shortlist** holds 8 signals, against M2's 9.
  - Added: 469810663-1 (12.691 d, SDE 23.57), whose flux tests M2's triage left inconclusive (asymmetric
    unjudged). It passes
    novelty, the flux tests and pixels, and goes to M7.
  - Gone: 296819076-1, at SDE 20.72, under the new threshold; M3 held it
    ([its call](../../results/vetting/296819076-1/call.toml)). And 410399327-1, which odd_even now fails; M3 killed
    it because its odd transits are missing at the search's period
    ([its call](../../results/vetting/410399327-1/call.toml)). Neither M3 record changes.
- **The second list** (novelty matched only to SPOC TCE or ExoMiner rows, a flux-test pass and a normal RUWE,
  [0033](0033-second-list-decisions.md)) holds 11 rows, against M2's 10
  ([known_to_spoc.csv](../../results/triage/20261217T141113Z-triage-f7befff-2793/known_to_spoc.csv)). Added:
  293099715-1 and 381840503-2, which go to M7. Gone: 337885456-1, which secondary now fails; M3 noted it without
  promoting it, its dip on TIC 337885477.
- **The other changes** put no signal on either list. 190271688-1 passes the flux tests, but novelty is
  inconclusive on a stale catalog epoch; 449793302-2 and 455928993-1 pass them and fail pixels (61.6" and 72.8");
  177077475-1, which novelty fails, now fails secondary.

M2's triage run stays the one M3 vetted from, and nothing it published changes.

## Limitations

- **The injections** are single planets on circular orbits with fixed limb darkening, in random production targets'
  light curves (0029). 29 gained against 6 lost is one draw of 769; the controls are 17.
- **At 1.0 the held-out window is the search's duration exactly.** A transit longer than the search's box leaves its
  ingress and egress in the trend and loses some depth. The look judges on the search's own durations, so that is in
  its counts, but a signal whose duration the search underestimates by more would lose more.
- **The other signals.** `hold_out_durations` also sets how wide the star's other signals are dropped (`leo.py`
  191-192), so 1.0 narrows that too. The replay drops the injections' stars' other signals as the run did, so the
  look's counts include it.
- **The eclipsing-binary control** plants binaries with unequal odd and even eclipses only, on 60 stars, judged at
  their injected ephemeris rather than a search's.
- **What stays.** The transits cut in their own window, the epoch failures and secondary's `Fred` need LEO-Vetter's
  code to change, and it is frozen. The change takes back a part of the 132, not most.
- **`rubble` 0.5's effect** is recomputed from each transit's flags and depth sums, not judged by LEO-Vetter; the
  recount at 0.75 gives LEO-Vetter's own `new_N_transit`, `new_MES` and verdict for every judgement, which the look
  checks before it writes.
- **The threshold** under triage-v2 rose to 20.85, so triage-v2's run judges none of slice A's signals from 20.24 to
  20.85; the change was chosen before that was known, on injections and controls only. What set it: the null signal
  at the threshold, 184687706-1 (35.63 d), passes every false-alarm test under triage-v2 and failed
  `unphysical_duration` under triage-v1 (M2's threshold run's `null_leo.parquet`). What it costs on the injections
  the value was chosen on: 6 of the 769 have SDE under 20.85, of which LEO-Vetter passed 2, failed 3 and left 1
  inconclusive under triage-v1 (the triage completeness run's `rows.csv`), so the 29 regained are counted at 20.24.

## Evidence

- [leo-look-2026-12-16.md](../../results/benchmarks/leo-look-2026-12-16.md), written by
  [benchmarks/leo_look.py](../../benchmarks/leo_look.py) from triage completeness run
  `20261017T040740Z-benchmark-triage-completeness-e6719c6-f34c` and the production search
  `20261014T205855Z-search-fe29585-cdf2`'s controls: every number above but those below. Two replays of all 769
  injections, controls and binaries wrote the same judgements, and the file they give is sha256
  `fef041c48e664827696715f05e9484b04f60dbc734d988f5afeeba0034373107`.
- Unit tests in [tests/test_leo_look.py](../../tests/test_leo_look.py): the lock check, the held-out criteria, the
  recount of `new_N_transit` and `new_MES` at another `rubble`, the box `sig_dep` from transit sums, the depth
  deviations, the planted binary, the replay check and the checks of the transit records against LEO-Vetter's own
  `sig_dep`, `new_N_transit`, `new_MES` and verdicts.
- What followed: the runs it links, triage-v2's threshold, search and triage runs and M2's
  ([threshold](../../results/benchmarks/20261014T175116Z-threshold-0d6748e-40ac/threshold.json),
  [search](../../results/benchmarks/20261014T205855Z-search-fe29585-cdf2/controls.csv) and
  [triage](../../results/triage/20261015T155441Z-triage-7b12e25-3f57/signals.csv)). The comparisons are by tic and
  rank between the two runs' `signals.csv` and `known_to_spoc.csv`. The 4 signals on stars whose search stopped
  sooner are read from M2's `signals.csv`: their stars' previous ranks are at SDE 20.37, 20.71, 20.72 and 20.43.
- [Decision 0029](0029-triage-completeness.md) and its run's
  [summary.md](../../results/benchmarks/20261017T040740Z-benchmark-triage-completeness-e6719c6-f34c/summary.md): the
  769, 637, 123, 9, 36, 24 and 0.761 in Context.
- Slice B's [analyse.txt](../../results/benchmarks/calibration-b1/T12/leo-diagnostic/analyse.txt): its `Fred` figures.
