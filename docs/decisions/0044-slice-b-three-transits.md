# 0044: Slice B searches for three or more transits from 40 days up; pairs are listed, never passed

- Date: 2026-11-16
- Status: Accepted. Made in the M6 design (sections 4.2 and 4.3), approved by the maintainer with it on 2026-11-12.
  The search's provisional values, and the choices the M6 build made in `src/tess_hunt/dips.py` within the design's
  steps, all stated under "How the search finds them", are the build's: its controller's rulings of 2026-11-16
  (`max_submultiple` reaching at least `period_max_days` / 10; a statistic for each pair; each group's dips recorded
  as `dip_t` and `dip_sectors`; the red-noise estimator; `depth_tolerance`; leaving deep outliers out of the
  statistic; what a shorter period's dip does to a group), its rulings of 2026-11-17 on the task's review (the
  shortest period the data allow, with the longer ones as aliases; trains of the star's own dips; `iter_mask_width`;
  the pair's statistic), its ruling of 2026-11-28 in Task 5's calibration (the red-noise factor at a width a sector
  has too few bins for), and the choices of the Claude session that wrote `dips.py`, with no acceptance by the
  maintainer recorded.
  The red-noise estimator departs from the M6 plan, which counted every cadence. The maintainer's acceptance of
  decision 0045 on 2026-12-14, before the null ran, covers it: 0045 keeps `red_noise_clip_sigma` at 5 (the
  maintainer agreed to this reading on 2026-12-21). Decision 0045 sets the values after the calibration.

## Context

The spec's slice B is a second search mode on sample A's stars for long-period signals with few transits
([docs/design.md](../design.md), sections 2, 3 and 7). Slice A searched 1 to 40 d with box least squares
([0007](0007-search-engine.md), [0008](0008-search-fix.md)). The M6 design session (2026-11-10; its section 3, kept
outside the repository) found three things that shape slice B.

**BLS's SDE doesn't detect long periods.** `search.search_star`, called unchanged on TIC 410399327's light curve with
periods 40 to 300 d, durations 2 to 16 h and `min_transits` 3, emitted 88.41 d, 46.57 d and 41.91 d at SDE 3.94, 5.49
and 4.75: noise. In the same spectrum 69.8785 d had depth SNR 18.2 and five transits on data, but SDE 1.47, rank 2,911
of 33,518 periods; the peaks above it came from a few deep dips that some period lines up. So slice B finds single dips
first and then the periods they share. Published searches for two transits work that way too: they find single dips
with a box or a template and then pair them, and none uses BLS, which returns wrong periods on two transits (Montalto
et al. 2020).

**Few planets past 40 d show three transits.** On 2,000 random stars of M2's production search (median 6 sectors,
median baseline 2,554 d, minimum 355 d), the share of planets at a random phase with transits on data:

| Period (d) | 2 or more | exactly 2 | 3 or more |
|---|---|---|---|
| 45 | 0.888 | 0.237 | 0.651 |
| 70 | 0.671 | 0.327 | 0.344 |
| 100 | 0.444 | 0.272 | 0.173 |
| 150 | 0.307 | 0.176 | 0.131 |
| 200 | 0.193 | 0.116 | 0.077 |
| 300 | 0.124 | 0.072 | 0.052 |
| 500 | 0.073 | 0.056 | 0.017 |

**A signal with two transits can't be judged under the project's rules.**
- The threshold comes from scrambled light curves ([0019](0019-null-threshold.md)). A scramble moves each orbit's
  cadences intact, so it doesn't break a pair of real transits: both dips survive as dips, and two dips fit some alias
  wherever they land. None of the single-dip or two-transit searches the design read uses a scrambled null.
- LEO-Vetter, triage's flux check, fails any signal with fewer than three valid transits (`invalid_transits` in its
  1.2.0 code; `criteria/triage-v1.toml` sets `N_transit = 3`). Its paper requires three or more transits and capped its
  own search at 40 d (Kunimoto et al. 2025).
- TESS alone settles almost no two-transit period: none of 395 simulated Year 1 plus Year 3 pairs (Cooke et al. 2021),
  and 1 of 85 candidates (Hawthorn et al. 2024). Confirmations came from NGTS, CHEOPS and radial velocities.
- TESS has almost no sector left that could test one. tess-point 0.9.5.post1 on 3,000 random sample stars, whose table
  ends at Sector 134, places 1,430 (47.7%) in some sector from 108 to 134, a median of 2 sectors each, and for none does
  the first of them come later than S116. A prediction is fixed on Zenodo only 45 days after publishing (spec section
  4.1), and S114 ends on 2027-03-14 (`benchmarks/tess_sectors.csv`), so a pair found this winter could be preregistered
  for S114 at best.

## Decision

- **Stars and light curves.** Sample A's 30,195 stars and the light curves M2's production search read. A star whose
  cached light curve's sha256 differs from the `lc_sha256` M2's search recorded for it is refused, not searched.
- **Signals.** Three or more dips on data that fall on one period, from 40 d up to the cap decision 0045 sets. A period
  under 40 d is slice A's.
- **Not signals.** A single dip, and a pair. A pair that survives the search's own vetoes at one or more of its period
  aliases goes on the two-transit list with those aliases, and is never vetted, preregistered or called.
- **Names.** `<tic>-b<rank>`, so slice B's names never collide with slice A's `<tic>-<rank>`.
- **The bar.** vet-v3's "passed" bar as it stands ([0028](0028-outcomes-and-calls.md), with
  [0042](0042-listings-after-our-claim.md)'s claims rule), held-out check included. M7 vets slice B's shortlist, and
  the maintainer makes the calls.
- **The lead.** TIC 410399327's dips at 69.878 d, in Sectors 13, 67, 93, 101 and 104 (design section 3). M3 killed
  410399327-1 at 34.94 d because its odd epochs are flat ([its call](../../results/vetting/410399327-1/call.toml)). It
  is not a control, and no value is chosen on it: the calibration leaves the star out of every set. The production run
  should find it unprompted, and whatever it does is reported as it is. Any record of the signal credits ExoFOP's note
  on TOI-7925.01, which names two of the dips: "potential deeper unrelated transits near TBJD 3134 and 3833", as
  [410399327-1's dossier](../../results/vetting/410399327-1/dossier.md) quotes it.
- **What would change the pair rule.** A TESS sector scheduled where a pair could be tested, with data the test could
  use. A later decision may then take that pair up.

### How the search finds them

`src/tess_hunt/dips.py`, per star, on the detrended light curve binned to 30 minutes. The names in code type are the
`[search]` keys of `criteria/search-b1.toml`.

1. **Single dips.** A box of each trial duration slides in steps of `step_fraction` of its width. Its depth is the
   inverse-variance mean below 1, and its error the white-noise error times the sector's red-noise factor at that
   width. A box with at least `min_coverage` of its bins on data and a depth over error of at least `dip_snr_min` is a
   dip when its box enters no stronger dip's neighbourhood, a full width either side of that dip's centre, and no
   stronger dip's box enters its own; so a transit's wing or tail leaves no second dip beside it.
2. **The red-noise factor** is decision [0006](0006-red-noise-depth-errors.md)'s estimator, the scatter of a sector's
   bin means at the box's width over what white noise gives, with 0006's bins and floors, after leaving out bin means
   more than `red_noise_clip_sigma` robust standard deviations (1.4826 times the median absolute deviation) from their
   median, in one pass; never below 1. 0006 leaves the signal under test out, and a dip search has no ephemeris to
   leave out. Counting every bin mean let a dip's own bin inflate its error: in the light curve of
   `test_a_long_strong_dip_keeps_its_white_noise_snr` (a 20 h, 1,500 ppm dip on white noise of 300 ppm per 30
   minutes), the dip's 20 h box has a white-noise SNR of 29.6; with every bin mean counted it measures 7.5, and with
   outlying bin means left out 26.7. Counted, the dip's own bin also let shorter boxes inside a long transit outscore
   the matched box, so one transit became several dips. Where a sector has too few bins at a width for 0006's floors,
   the factor there is the largest the sector measured at a narrower trial width (1 when it measured none), not the 1
   that 0006's floors give: red noise grows with timescale, so a narrower width's factor is a lower bound, where 1
   asserts white noise the data never showed. Task 5's first trial found this: 42% of the dips in pass 1 over the
   sample (run `20261117T171100Z-longsearch-fe55419-0fba`) were 20 h boxes, and a count of 30-minute bins per
   star-sector over sample A's stars, from their times alone, put 25% of star-sectors under 0006's floors at 20 h.
3. **Shared artefacts.** Dips that more stars on one camera and sector share at one time than chance allows are
   dropped, by the `longsearch` stage's rule, which decision 0045 sets; their boxes leave the data, so an artefact can't
   count as a transit or veto a period.
4. **Groups.** Each pair of dips is tried as a group's outermost two, at every period in range that puts them a whole
   number of epochs apart. The dips between them within `timing_tolerance` times the pair's best box of a predicted
   time join, then every dip the fitted ephemeris reaches. The group has one duration: the trial duration at which its
   members are strongest together, among those [0008](0008-search-fix.md)'s bound allows at the period
   (`duration_factor` times the central transit duration for the star's density), so a set of dips gets the same
   duration whichever pair found it. A member's epoch must have at least `min_coverage` of the box on data. While any
   member's depth differs from the rest's by more than `depth_sigma`, the furthest is dropped; a group left with fewer
   than `min_transits` ends. Members must stay within `timing_tolerance` times the duration of the refined ephemeris.
5. **Depth comparisons** (members against the rest, a pair's two dips, the data veto and the shortest period's "as
   deep") add `depth_tolerance` times the reference depth in quadrature to the errors, for what box timing and a
   box's mismatch with the transit's duration do to a depth: the design asks depths to agree within their errors, and
   those are errors too. `depth_tolerance` must stay below 1/`veto_sigma`, or flat data could never fall `veto_sigma`
   below a strong group; the search refuses criteria that break that.
6. **The data veto.** Any other epoch of the period with the box on data whose depth falls more than `veto_sigma` below
   the group's rules the period out. An epoch with less than `min_coverage` of the box on data can't.
7. **The shortest period.** The group's period must be the shortest the data allow (design section 4.3). For k from 2
   to `max_submultiple`, P/k is refined as the group's period is: if the epochs it adds, combined, show a dip of at
   least `dip_snr_min` that is as deep as the group's (within `depth_sigma`), the group is dropped. Under
   `period_min_days` that leaves the signal to slice A; at or above it, the P/k group is a candidate of its own, found
   from the same dips. A dip must be there for P/k to drop the group at P: epochs never observed, or too noisy to rule
   a dip out, leave it standing. P then stands alone if P/k is under `period_min_days` or no P/k group survives. But a
   P/k group of the same dips at or above `period_min_days`, whose own added epochs the data can't rule on either,
   survives beside it. The data then allow both, so the shorter is emitted and the group at P becomes one of its
   aliases, the longer periods of the same dips. P/k no longer than the duration isn't tried. `max_submultiple`
   reaches at least `period_max_days` / 10, so a 10 d planet makes no group at any multiple up to the cap.
8. **Trains of the star's own dips.** A short signal's dips also line up at its prime multiples above
   `max_submultiple`, which no small k divides, and at half-multiples whose odd epochs fell in gaps (a 3 d train's
   dips 123 d apart group at 61.5 d). So for each member, the dips around it within `period_min_days` that lie on a
   train through it at its nearest dip's gap give a spacing g. For n from 1 to 3, s = span / N for N within one of
   n x span / g, where the span runs from the first member to the last. When every member sits on that s-train
   within `timing_tolerance` times the duration, the train's other epochs between the first and last member are
   tested as P/k's are, unrefined, since the members pin them there; a dip as deep drops the group. A train that
   keeps within the timing tolerance of P/k across the span, for k up to `max_submultiple`, is left to step 7, which
   has judged P/k on all the data, refined: read only between the members, one unrelated dip near a member would
   overrule it.
9. **The statistic.** The combined depth over its red-noise error, over every epoch of the ephemeris with the box on
   data, at the best of `refine_steps` periods within `timing_tolerance` of the members' times. At each trial period an
   epoch more than `depth_sigma` deeper than the members' depth there is left out, so a deep outlier (an artefact, an
   eclipse) can't raise a group's rank; a shallower one stays in, and may veto. The statistic fills the `sde` column,
   so `threshold.py` and `triage.py` sort on it as on slice A's. The members' combined depth over its error fills
   `depth_snr`, and their count `n_transits`.
10. **Ranks.** Up to `max_signals` groups, stopping after a group whose statistic is below `continue_sde`, as slice
    A's search stops. Before the next, each emitted group's dips leave the dip list and its transits, `iter_mask_width`
    times its duration wide, leave the data, as slice A masks them.
11. **Pairs.** Among the dips no signal took: two dips at least `alias_min_days` apart whose depths agree, within
    `depth_sigma`, at each one's own best width and at their common one, listed with the aliases gap/n from
    `alias_min_days` up to the gap that pass the data veto and the duration bound. A pair's statistic is its two dips'
    combined depth over its error at their common width, on the light curve its agreement and vetoes read.

At most `max_dips` dips per star enter steps 4 to 11, the strongest, and the star records when that cap bites; every
dip the artefact rule leaves, capped or not, counts toward step 8's trains. Each star records its dips, dips dropped as
artefacts, groups tried, groups vetoed, groups dropped as multiples, the strongest group's statistic and the cap.

## Limitations

- Every value is provisional until 0045. The tests use box-shaped dips on white noise; the calibration measures the
  search on injected limb-darkened transits in real light curves.
- A real group can fail its depth check on noise alone, more often the tighter `depth_sigma` is; the calibration
  measures that loss on injections.
- The red-noise factor's clip runs once. In a sector with many strong dips, bin means that hold part of a dip stay in
  and raise the factor at long widths, which weakens long boxes there.
- `n_transits` counts the dips that make the group. An epoch whose transit fell below `dip_snr_min` adds to the
  statistic but not to that count.
- Pairs are listed whenever an alias survives the data veto and the duration bound, including the transits of a star's
  short-period signal; the two-transit list's cut at slice B's threshold (design section 4.7) bounds what is published.
  Added on 2026-12-16, without changing this decision: the threshold alone left 46,922 pairs on 259 stars, and the
  maintainer limited `two_transit.csv` to stars whose listed pairs use at most 5 distinct dips (2026-12-15), giving
  each other star one row in `two_transit_many_dips.csv`
  ([the triage run's summary](../../results/triage/20261215T165710Z-triage-96f28cd-8148/summary.md)). The limit was
  chosen on the unscrambled sample's pairs, an exception to the rule that slice B's values are chosen only on
  injections, controls and scrambled light curves; it sets only the published list's size, and no detection, vetting
  or call depends on it.
- Dips beyond `max_dips` don't group, but their epochs still count in the vetoes and the statistic.
- Where P/k's epochs were never observed, a planet at P is emitted at the shortest such P/k at or above
  `period_min_days`, with P among its aliases; the period is ambiguous there, and the aliases say so.
- The train rule sees only trains whose dips pass `dip_snr_min` one by one and lie within `period_min_days` of a
  member, two or fewer of them missing between found ones. A short-period signal too weak to give single dips, or
  found only far from the group's members, can still put a group at a multiple above `max_submultiple`.

## Evidence

- The M6 design (`tess-hunt-m6-design.md`, approved 2026-11-12, kept outside the repository), section 3, for every
  number under Context; its section 9 lists the literature.
- Unit tests in [tests/test_dips.py](../../tests/test_dips.py), on synthetic light curves:
  - signals: `test_three_transits_past_40_days_make_one_signal` (a 70 d planet with three transits years apart gives
    one signal at 70 d with `n_transits` 3), `test_ranks_mask_each_emitted_groups_dips` (planets at 60 d and 110 d give
    ranks 1 and 2 with no dip shared), `test_each_signal_comes_with_its_group`,
    `test_ranks_mask_each_emitted_groups_transits` (an emitted planet's transit can't veto a later pair's alias);
  - not signals (spec 5.2): `test_a_single_dip_never_becomes_a_signal`, `test_a_pair_is_listed_and_never_a_signal`
    (its aliases include the truth);
  - pairs: `test_a_pair_with_no_surviving_alias_is_not_listed`,
    `test_a_pair_of_mismatched_depths_is_not_listed` (3 sigma apart in the comparison's own sigma),
    `test_a_pairs_statistic_is_measured_at_its_common_width`;
  - the data veto (spec 5.2): `test_a_period_that_predicts_a_dip_on_flat_data_is_vetoed`;
  - the shortest period (spec 5.2): `test_a_short_period_signal_makes_no_group_at_its_multiples`,
    `test_a_short_period_train_makes_no_group_at_its_prime_multiples` (3 d and 5 d planets),
    `test_an_unrelated_dip_near_a_member_leaves_the_period_alone` (a stray dip 35 d before a 70 d transit),
    `test_the_longer_period_wins_when_the_half_period_epochs_are_flat` (and its half-period light curve flags the
    group as a multiple), `test_a_multiple_gives_way_to_its_shorter_period_group`,
    `test_the_period_is_the_shortest_the_data_allow` (a 110 d planet whose 55 d epochs went unobserved is emitted
    at 55 d with 110 d among its aliases);
  - depths (spec 5.2): `test_dips_of_mismatched_depth_do_not_group`, `test_a_deep_outlier_leaves_the_statistic`,
    `test_a_depth_tolerance_that_would_stop_every_veto_is_refused`;
  - partial boxes: `test_a_partial_box_is_neither_a_dip_nor_a_veto`;
  - the duration bound: `test_a_box_longer_than_the_star_allows_is_not_tried`;
  - the artefact rule's hook: `test_dropped_dips_never_group`, `test_a_dropped_dips_box_leaves_the_data`;
  - red noise: `test_red_noise_factors_see_correlated_noise`, `test_a_constant_sector_skips_the_clip`,
    `test_a_long_strong_dip_keeps_its_white_noise_snr`;
  - a width a sector can't measure: `test_a_width_too_wide_to_measure_takes_the_largest_narrower_factor`,
    `test_a_sector_measured_at_no_width_gets_one_at_every_width`, `test_widths_out_of_order_get_the_same_factors`,
    `test_a_box_too_wide_to_measure_carries_the_narrower_factor_into_its_error`,
    `test_a_six_hour_transit_stays_six_hours_where_twenty_hour_bins_are_too_few` (a 9,400 ppm, 6 h transit in a
    16-day sector of correlated noise is found as a dip of 4.5 to 8 h within an hour of the transit; with 1 at 20 h
    it was a 20 h box 6 h late).
- Literature, as the design read it: Hawthorn et al. 2024, arXiv 2310.17268; Montalto et al. 2020, arXiv 2008.09832;
  Cooke et al. 2021, arXiv 2011.05832; Kunimoto et al. 2025 (LEO-Vetter), arXiv 2509.10619.

