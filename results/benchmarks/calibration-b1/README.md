# Slice B's calibration (decision 0045)

Not production runs. These are the tables of the calibration that set `criteria/search-b1.toml` and
`criteria/triage-b1.toml` ([decision 0045](../../../docs/decisions/0045-slice-b-calibrated-values.md)). The runs
themselves stayed in the build's cache; their ids are in each `summary.md`.

Every value was measured on planets injected into the light curves of 500 sample stars (two each, seed 20261117),
the light curves of 1,000 other sample stars scrambled with seed 20261117, and the positive controls in
`benchmarks/known_long_planets.csv`. Both star sets were drawn with seed 20261117 from M2's targets without TIC
410399327. Two reads touch other sample stars, as the design allows: the controls' hosts are sample stars, searched
unscrambled for their known planets; and the artefact rule's bins come from a first pass that found the single dips
of every sample star, 410399327's among them, as the production run's first pass will. No other unscrambled sample
star's groups or pairs were read, with one exception: the threshold previews' trace-backs searched the 12 judged
scrambled-set stars unscrambled, as [0019](../../../docs/decisions/0019-null-threshold.md) does, and their
`threshold.json` files publish the unscrambled group found for 3 of them (TIC 940147672, 279157429 and 260266504).
No value was chosen on them.

- `T0` to `T13`: one directory per trial. `criteria.toml` is the trial's search criteria. The other files are what
  `benchmarks/longsearch_calibration.py` wrote: `summary.md` and its tables (injections by period and radius, the
  controls, the false groups in the scrambled set, the dips the artefact rule drops, seconds per star, memory, the
  red-noise factors by box width). Each trial's per-star red-noise factors (`red_noise_factors.csv`, 1.4 MB each)
  are left out; `red_noise_by_width.csv` summarises them.
- `T0` ran at commit 288b7b6, before the red-noise fix (bcb17c4); the rest ran at 87250e0.
- `T1` read the bins of the whole-sample first pass `20261207T144729Z-longsearch-87250e0-cbf6`. `T2` to `T8`, `T12`
  and `T13` read bins computed from that pass's single dips under the trial's artefact rule (`C1-*` in the
  summaries), not from a pass of their own: the dips don't depend on the rule. `T9`, `T10` and `T11` changed a value
  the first pass reads, so each ran its own first pass and read its bins. `T0` read the bins of the first pass before
  the fix, `20261117T171100Z-longsearch-fe55419-0fba`.
- `T13/triage`: `tess-hunt benchmark triage-calibration` on T13's recovered injections and controls under
  `triage-b1.rubble05.toml`, whose values are `criteria/triage-b1.toml`'s. `T13/triage-leo-v1` and `T12/triage` are
  the same under `triage-b1.draft.toml`, which keeps triage-v1's LEO-Vetter `rubble` (0.75); they leave out
  `rows.csv`.
- `T13/threshold`: `tess-hunt triage threshold` on T13's 1,000 scrambled stars (not production) under
  `triage-b1.rubble05.toml`, with `null_leo.csv` holding LEO-Vetter's false-alarm verdict on each null group it
  judged. `T13/threshold-leo-v1` and `T12/threshold` are the same under `triage-b1.draft.toml`.
- `T13/triage-final` and `T13/threshold-final`: the same two measurements at be6357a under `criteria/triage-b1.toml` as
  committed (`triage-b1.final.toml` in the runs), which also leaves the flagged artefact times out of LEO-Vetter's
  input (`exclude_artefacts`).
- `T12/leo-diagnostic`: LEO-Vetter's metrics and per-transit arrays for T12's recovered injections and controls,
  replayed as the triage calibration replays them by `leo_metrics.py` (its output, `leo_metrics.json`, stayed in the
  cache; `leo_metrics_flat.csv` is its table), with a second verdict on each with the artefact rule's flagged bins
  also left out of LEO-Vetter's input. `analyse.py` and `period_checks.py` read it; `analyse.txt` and
  `period_checks.txt` are their output. All three scripts ran in the build's cache, outside the package.
- `T1/misses_snr20.csv`: each transit of the strong injections T1 missed, with its box SNR and whether a dip was
  kept, dropped by the artefact rule or not found. `T1/dips_by_duration.csv`: the share of the first pass's dips at
  each box width, before and after the red-noise fix.
- `T4/hd28109d_dips.csv`: HD 28109 d's dips on T4's controls run within 12 h of its catalog ephemeris (P 84.2899 d,
  t0 BTJD 1355.5685), with each one's offset.
