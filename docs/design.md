# tess-hunt: design

Status: approved 2026-10-08.
Amended for M2 from the M2 design of 2026-10-12 (kept outside the repository): sections 3, 4.1, 4.2, 5.2, 5.4, 5.6,
6.1, 6.2, 7 and 8. Amended for M3 from the M3 design of 2026-10-16 (kept outside the repository) and M3's decisions:
sections 4.1, 5.2, 5.4, 5.7, 5.8, 6, 6.2, 7 and 8. Amended for M4 from the M4 design of 2026-10-27 (kept outside the
repository) and M4's decisions: sections 1.1, 4.1, 7, 8 and 9. Amended for M5 on 2026-11-02 and 2026-11-05 from the
M5 design of 2026-10-30 (kept outside the repository) and M5's decisions: sections 1.1, 3, 4.1, 6.1, 7, 8 and 9.
Amended for M6 on 2026-12-16, 2026-12-17 and 2026-12-21 from the M6 design of 2026-11-12, amended 2026-11-15 (kept
outside the repository), and M6's decisions: sections 1, 1.1, 2, 3, 4.1, 5.2, 5.4, 5.6, 6.2, 7, 8 and 9. Each changed
rule links its decision record in [docs/decisions/](decisions/).
Repo: `kevinlizarazo/tess-hunt` (public since 2026-10-28).

## 1. Goal

Find a new, credible transiting-planet candidate in public NASA TESS data and take it as far as an independent
researcher can:

- a vetted candidate with a reproducible dossier
- a Zenodo preprint and dataset
- transit times preregistered on Zenodo before TESS looks again
- a TESS Director's Discretionary Targets (DDT) proposal for 2-min data

Confirmation (radial velocities, high-resolution imaging) needs other people's telescopes and is out of scope.

Model: Pavel Rabtsevich's TIC 4206066 (2026-10-07): a 3.18 d, ~500 ppm signal on a K dwarf, found by stacking
Sectors 6, 32 and 98. It was vetted over a month of agent-assisted work, preregistered on Zenodo, and TESS approved
his DDT proposal (Program 100) [R1][R2].

Division of work: Claude writes and runs the code. Kevin decides which questions matter, which tests count and every
pass/fail call.

### 1.1 Reporting route (changed in 2026)

ExoFOP paused community candidate (CTOI) uploads on 2026-03-31. It reopened them on 2026-08-19 with this rule:
"Candidates must be published in a peer-reviewed journal that offers online access before being uploaded to ExoFOP."
Upload access needs an approved Published Candidate Upload Request [R3][R4]. The rule read the same on 2026-10-30.

A Research Note of the AAS (RNAAS) qualifies only "if the methodology to detect and vet the candidate has been
previously published in a peer-reviewed journal that is available online and is cited by the Research Note" [R4].
RNAAS is not peer reviewed and is limited to 1,500 words with one figure or table [R5].

Consequences for this design:
- The endpoint is the Zenodo, preregistration and DDT route, not a CTOI. A signal that passes goes out as a Zenodo
  preprint and dataset rendered from its published record (2026-11-02,
  [0043](decisions/0043-the-preprint-for-a-pass.md)).
- Methods stay close to published tools in their published configurations (LEO-Vetter, TRICERATOPS), so a later
  Research Note with more than one candidate can cite them beside a peer-reviewed methods paper. Slice A's search is
  BLS ([0007](decisions/0007-search-engine.md)); slice B's groups single dips
  ([0044](decisions/0044-slice-b-three-transits.md)).
- ExoFOP support answered on 2026-11-18: a Research Note no longer takes a single object found by an open-source
  search, a note with more than one candidate could try, and a CTOI needs either a Research Note that cites
  methodology already peer reviewed or a peer-reviewed paper. ExoFOP's candidate help page says the same of notes
  that use "open data and standard, open source, tools to find transits" [R4]. One passed signal goes out as the
  Zenodo preprint only; a Research Note waits for more than one candidate and a peer-reviewed methods paper to
  cite.
- A peer-reviewed paper on the methods could meet the RNAAS clause. The Journal of Open Source Software (JOSS) is peer
  reviewed and online, and allows generative AI with a disclosure, but takes a repository only once it has "been
  public for more than six months prior to submission" (JOSS's pages, read 2026-10-30, section 9). tess-hunt went
  public on 2026-10-28, so a JOSS submission comes no earlier than 2027-04-29 (2026-11-02). A JOSS paper on the
  pipeline is the way to the peer-reviewed methods a Research Note and a CTOI need, and JOSS's submissions "should
  demonstrate the irreplaceable human contributions" (JOSS's pages, read 2026-10-30).
- The TESS DDT office, which approved 2-min data for TIC 241522065 on 2026-11-15 (section 4.1, publish), asks that a
  paper using them acknowledge the TESS mission and its DDT program, and the AI used in the proposal and the data
  analysis with its version and vendor ([approval.toml](../results/ddt/241522065-1/approval.toml)). Every paper's Use
  of LLMs paragraph names Claude Opus 5.5 by Anthropic, used through Claude Code, for the code, the DDT proposal, the
  paper's text and the reviews it quotes (2026-11-15, [0043](decisions/0043-the-preprint-for-a-pass.md)).
- If the TOI team lists a signal before it passes, there is no CTOI to upload, and the preprint records that
  tess-hunt's public claim came first (2026-11-02, [0042](decisions/0042-listings-after-our-claim.md)).

## 2. Decisions (Kevin, 2026-10-08)

| Topic | Decision |
|---|---|
| Ambition | As far as Pavel: dossier, Zenodo preprint, preregistered predictions, DDT proposal |
| Search slice | A (bright Sun-like dwarfs on the newest sectors) first; B (long-period duo/tri-transits) later as a second search mode. M6: B is 3+ transits from 40 d, pairs listed unvetted ([0044](decisions/0044-slice-b-three-transits.md)) |
| Owner | `kevinlizarazo` personal account, public since 2026-10-28 |
| Licenses | Code MIT, results CC BY 4.0, copyright "Kevin Lizarazo"; `CITATION.cff` carries the same name |
| Commit email | Repo-local GitHub noreply address; global git config untouched |
| Reviews | Fresh read-only Claude sessions using Kevin's reviewer-plus-refuter workflow, on his go-ahead |

## 3. Why slice A

What has been searched (sources in section 9):

- **SPOC:** searches 2-min targets every sector. Its latest multi-sector run is S1-S96 [L1]. It requires MES > 7.1
  and at least 2 transits [L2], and skips transits longer than 15 h [L3].
- **TESS-SPOC FFI light curves:** cover T <= 13.5 and stop at S85 on MAST [L3][L6].
- **QLP:** searches all data multi-sector to T < 13.5, with light curves through S104 [L7][L8]. Its nominal vetting
  goes only to T <= 10.5 [L7].
- **RAVEN:** S1-S55, 0.5-16 d [L16]. **COUNTESS:** S1-S55, northern CVZ, 6.7% of its catalog [L24].
- **eumemic/exoplanets (2026-10-07):**
  - K/M dwarfs with Teff <= 5300 K and T <= 11.5, plus fainter M dwarfs to T = 13.5
  - 6,430 TOI hosts and 14,112 unpromoted TCEs
  - BLS 0.5-30 d, and 20-100 d only for stars with at least 6 sectors [L4]

  At least five groups posted K/M-dwarf candidates between 2026-10-03 and 2026-10-08 [L4][L5][L28][L29].

Slice A is the complement:
- **Sample:** dwarfs with 5300 < Teff <= 6500 K and T <= 10.5, with at least 4 sectors including at least one of
  S97-S107. Year 8 (S97-S107) observed the southern ecliptic hemisphere, so every sample-A star is southern; section
  4.1 gives the size M2 measured.
- **Periods:** 1-40 d, at least 3 transits.
- **Hosts:** bright, quiet stars, the kind RV follow-up needs.

Costs and risks:
- **Shallow dips:** about 3x shallower than on eumemic's hosts of 0.75 solar radii or less. Expect few signals,
  mostly sub-Neptunes.
- **Closing window:** SPOC's next multi-sector run may report the same signals first.
- **Yield:** eumemic found about 2 candidates per 1,000 bright K/M dwarfs [L4]. Slice A will yield fewer
  (estimate, not sourced).

Slice B (M6, 2026-11-12, [0044](decisions/0044-slice-b-three-transits.md)): signals of three or more transits from
40 d up, on the same stars and light curves. It combines Cycles 1 and 3 with Year 8's sixteen consecutive southern
sectors [L25][L30]. BLS's SDE doesn't detect them: run unchanged on TIC 410399327's light curve from 40 to 300 d, it
put the 69.88 d period of that star's transits, at depth SNR 18.2 on five transits, at rank 2,911 of 33,518 periods.
So slice B finds single dips first and then the periods they share, as published two-transit searches do (Hawthorn et
al. 2024 [L25]; Montalto et al. 2020, section 9). The numbers in these slice B paragraphs are 0044's, from the M6
design's probes.

Pairs of dips are listed, never searched for a pass:
- a scramble moves each orbit's cadences intact, so it doesn't break a pair of real transits, and the null can't set
  a threshold for pairs;
- LEO-Vetter fails any signal with fewer than three valid transits (`invalid_transits` in its 1.2.0 code [T10]);
- TESS alone settles almost no two-transit period: none of 395 simulated Year 1 plus Year 3 pairs (Cooke et al. 2021,
  section 9), and 1 of 85 candidates [L25];
- TESS has almost no sector left that could test one. tess-point 0.9.5.post1, whose pointing table ends at Sector 134,
  places 1,430 of 3,000 random sample stars (47.7%) in some sector from 108 to 134, a median of 2 sectors each, and
  none first later than S116. A prediction is fixed on Zenodo only 45 days after publishing (section 4.1, publish), so
  a pair found in December 2026 could be preregistered for S114 at best.

A later decision may take a pair up if TESS schedules a sector that could test it, with data the test could use.

The share of planets that show three transits falls fast with period, and from 100 d up more show exactly two. On
2,000 random stars of M2's production search (median 6 sectors, median baseline 2,554 d), the share of planets at a
random phase with transits on data:

| Period (d) | 2 or more | exactly 2 | 3 or more |
|---|---|---|---|
| 45 | 0.888 | 0.237 | 0.651 |
| 70 | 0.671 | 0.327 | 0.344 |
| 100 | 0.444 | 0.272 | 0.173 |
| 150 | 0.307 | 0.176 | 0.131 |
| 200 | 0.193 | 0.116 | 0.077 |
| 300 | 0.124 | 0.072 | 0.052 |
| 500 | 0.073 | 0.056 | 0.017 |

## 4. Pipeline

One Python package, `tess_hunt`, with one CLI (`tess-hunt <stage>`). Each stage reads the previous stage's output
from a run directory and writes its own.

### 4.1 Stages

| Stage | Input | Output |
|---|---|---|
| `targets` | TIC v8.2 via MAST, sector coverage | Frozen target table (parquet) with the query and its date |
| `fetch` | Target table | Per-star slim light curves plus a manifest |
| `detrend` | Slim light curves | Detrended, quality-masked light curves, known transits masked |
| `search` | Detrended light curves | Up to 3 signals per star with SDE/SNR, period, epoch, depth, duration, transit count |
| `longsearch` | Slim light curves | Slice B: single dips, up to 3 signals per star of 3+ dips from 40 d, and pairs |
| `triage` | Signals | Shortlist after the null-calibrated threshold, novelty check, LEO-Vetter and pixel vetting |
| `vet` | Shortlist | One dossier per signal: fit, checks, plots, pass/fail/inconclusive per check |
| `publish` | Held signals, or a passed candidate | Predictions and a DDT draft; for a pass, the Zenodo preprint too |

**targets**
- Dwarf cut: log g >= 4.0 from TIC v8.2, refined with Gaia DR3. A star whose FLAME log g (from Gaia DR3's FLAME mass
  and radius) is below 4.0 is dropped; a star without FLAME values keeps its TIC verdict. RUWE is recorded and shown
  for binarity, not cut ([0009](decisions/0009-gaia-dr3-dwarf-cut.md)).
- Sector coverage counts only sectors with an available light-curve product (section 4.2). The four-sector minimum
  counts any pointing that observed the star, including special pointings such as sector 1751, TESS's pointing at
  the comet 3I/ATLAS inside Sector 99, which is outside the S97-S107 window
  ([0010](decisions/0010-fetch-route-and-qlp-timing.md)).
- MAST queries cap near 500,000 rows [T27], so the TIC query runs in 18 declination bands of 10 degrees. Each band is
  retried, and a band near the cap is refused.
- Sample size: M2's targets run selected 30,195 stars, all in the southern ecliptic hemisphere
  ([0009](decisions/0009-gaia-dr3-dwarf-cut.md); `n_sample` in
  [threshold.json](../results/benchmarks/20261014T175116Z-threshold-0d6748e-40ac/threshold.json)).

**fetch**
- Product order per sector: SPOC 2-min PDCSAP, then TESS-SPOC PDCSAP, then QLP.
- Availability on 2026-10-08:
  - SPOC 2-min: through S107
  - QLP: through S104
  - TESS-SPOC: through S85

  FFI-only stars therefore get QLP for S86-S104. Our own photometry for S105+ FFI-only stars is out of scope.
- Availability on 2026-10-27, each fact with its source in [facts.toml](../results/ddt/241522065-1/facts.toml): QLP
  through a partial S105 and nothing for S106 or later, with S99-S104 still `v01`; TESS-SPOC still through S85. QLP
  has stalled ([0039](decisions/0039-ddt-for-held-signals.md)), so a new sector of an FFI-only star may never become a
  light curve (section 8).
- A re-vet never overwrites the cache ([0041](decisions/0041-revets-as-versions.md)). `tess-hunt revet fetch` fetches
  each star again and writes the merged light curve into its own run's `lc/`, so a re-vet changes no file an earlier
  run hashed. Each sector of the earlier light curve is kept byte for byte, and a sector only the new fetch has is
  added.
  A sector both have is taken from the new fetch only when the same product comes again clean over a timing-suspect
  file (a QLP S99-S104 redelivery); a better product appearing later for one of M2's sectors is not taken. A sector an
  earlier re-vet added does take a better product when a later fetch finds one, so a predicted sector first fetched
  as QLP can still be tested once SPOC 2-min or TESS-SPOC data land.
- Reads the public bucket `s3://stpubdata` (us-east-1) anonymously. It is free to read and download [T15][T17].
  - SPOC 2-min: `tess/public/tid/sNNNN/...`
  - TESS-SPOC: `mast/hlsp/tess-spoc/sNNNN/...`
  - QLP: `mast/hlsp/qlp/sNNNN/...`
- On a bucket 404, fetches the same file from MAST's download API (`https://mast.stsci.edu/api/v0.1/Download/file`),
  also without credentials and with the same size check. The bucket lacks QLP S99-S104 and TESS-SPOC S82-S85. The
  manifest records the route per file, and production fetches use 4 workers
  ([0010](decisions/0010-fetch-route-and-qlp-timing.md)).
- A product whose error column is entirely non-finite gets errors from its flux scatter, flagged
  `errors_from_scatter` in the manifest ([0010](decisions/0010-fetch-route-and-qlp-timing.md)).
- QLP S99-S104 (`v01`) carry wrong barycentric timestamps [L8]. They are used for detection and flagged
  `timing_suspect`. Every vet check and fit excludes them, as do M4's predicted windows, until MAST redelivers them or
  a correction is validated ([0010](decisions/0010-fetch-route-and-qlp-timing.md),
  [0022](decisions/0022-vet-without-timing-suspect-sectors.md)).
- Keeps only time, flux, flux error, quality flags and per-sector metadata in one compressed file per star, then
  discards the FITS. eumemic moved about 130 GB but stored 12 GB for about 10,000 stars [L4].
- The manifest records each source key and checksum, so any star can be re-fetched exactly.
- Cache location comes from `TESS_HUNT_DATA`, which defaults to `~/.cache/tess-hunt`, never inside the repo.

**detrend**
- wotan biweight per sector, window about 3x the longest searched duration [T6].
- Quality-flag masking and sigma clipping of upward outliers only.
- Known planets and TOIs on the star are masked by ephemeris before the search.
- Cadence differs by era: 30 min (S1-S26), 10 min (S27-S55), 200 s (S56+). Light curves are kept at native
  cadence. The search may bin; the fit does not.

**search**
- BLS on 30-minute bins over the full multi-sector baseline, 1-40 d. M1 benchmarked BLS against TLS on speed and
  injection recovery and chose BLS ([0007](decisions/0007-search-engine.md)); TLS left the search with the search fix
  ([0008](decisions/0008-search-fix.md)).
- Up to 3 signals per star, under the search fix ([0008](decisions/0008-search-fix.md)):
  - at each period, box durations reach at most twice the central transit duration for the star's density;
  - periods at a listed harmonic of an emitted signal are left out of the later ranks;
  - every emitted signal has at least 3 transits with data in them; a peak with fewer is masked and the search
    retried.
- The search goes on to a further rank only while the SDE is at least `continue_sde`, which production takes from
  the null threshold (section 5.4).
- Budget: in the typical-star injection run, each search of a random production target took a median of 38 s
  ([summary.md](../results/benchmarks/20261015T131443Z-benchmark-inject-fe29585-8496/summary.md)).

**longsearch** (slice B, M6; [0044](decisions/0044-slice-b-three-transits.md) says how it finds signals,
[0045](decisions/0045-slice-b-calibrated-values.md) sets its values)
- Criteria: [`criteria/search-b1.toml`](../criteria/search-b1.toml). Its `[sample]`, `[fetch]`, `[null]` and
  `[match]` are search-v2's; its `[detrend]` window, `[search]`, `[artefacts]` and `[benchmark]` are slice B's, each
  value with the measurement it rests on in 0045.
- Stars: sample A's, with the light curves M2's search read. A star whose cached light curve's sha256 differs from
  the one M2's search recorded, or for which M2's search recorded none, is refused (`lc_changed`), not searched.
- Two passes, since the artefact rule needs every star's dips. First, each star's single dips on the detrended light
  curve binned to 30 minutes: boxes of each trial duration, each dip's depth over its red-noise error at least
  `dip_snr_min`. Then dips that more stars on one camera and sector share at one time than chance allows are dropped
  as artefacts, and their boxes leave the data. The rule reads each cadence's real time, in a null too.
- Per star, groups of three or more dips that fall on one period from 40 d up to `period_max_days`, agree in depth and
  keep within the timing tolerance. A period that predicts a dip where the data are flat is vetoed (the data veto). A
  group takes the shortest period the data allow, and the longer periods of the same dips are its `aliases`; a group
  at a multiple of a shorter train of the star's own dips is dropped. Durations keep to
  [0008](decisions/0008-search-fix.md)'s bound. A period under 40 d is slice A's.
- The statistic, the combined depth over its red-noise error at the refined ephemeris, fills the `sde` column, so the
  threshold and triage read it as they read slice A's SDE. Up to 3 signals per star, each group's dips and transits
  masked before the next, stopping after one below `continue_sde`, which production takes from slice B's null
  threshold (section 5.4).
- Pairs of dips no signal took, which agree in depth and keep an alias (the gap over n) through the data veto and the
  duration bound, are kept for the two-transit lists (triage below).
- Each star records its dips, the dips dropped as artefacts, the groups tried, vetoed and dropped as multiples, the
  strongest group's statistic, and whether it had more dips than `max_dips`, the most that enter grouping.
- Signals are named `<tic>-b<rank>`, so slice B's names never collide with slice A's `<tic>-<rank>`.
- Budget: the production search took 3 h 7 min on 16 workers
  ([provenance.json](../results/benchmarks/20261214T184706Z-longsearch-2de7331-3ff6/provenance.json),
  `started_at` and `ended_at`).

**triage**
- **Threshold:** detection threshold from our own null (section 5.4). Triage takes the sample signals at or above it.
  It refuses a search run whose positive controls failed (section 5.6), whose search criteria or search code differ
  from the null's, or whose `continue_sde` is below the threshold
  ([0011](decisions/0011-positive-controls-in-production.md), [0019](decisions/0019-null-threshold.md)).
- **Novelty check** against one frozen, hashed snapshot of every machine-readable source, taken for the triage run and
  refreshed before M3 ([0013](decisions/0013-novelty-sources.md)). Each row has a kind: planet, candidate, community,
  eb (eclipsing binary) or tce.
  - ExoFOP TOIs and CTOIs [T28]
  - the NASA Exoplanet Archive `ps` and `pscomppars` tables [T30] (gotcha: `pscomppars.tic_id` is a string like
    "TIC 281461362")
  - SPOC TCE tables: single-sector S1-S107, multi-sector to S1-S96 [T31] (kind tce)
  - ExoMiner++ catalogs (Zenodo 10.5281/zenodo.15466292 and 10.5281/zenodo.17707413) [T32] (kind tce)
  - the RAVEN and T16 candidate catalogs
  - community searches: eumemic's candidates and its re-measured unpromoted TCEs (kind tce), Cao, and the
    single-object records of Rabtsevich, Thawani, Barve, Ozturk, Chopra and Th0rgal, listed with their parsers in
    `src/tess_hunt/sources.py`. tess-transit-hunter publishes HTML only and is not parsed; the literature search
    covers it, and its one candidate is an M dwarf, outside sample A.
  - eclipsing binaries: the TESS EB catalogs (Prša et al. 2022, Kostov et al. 2025, Justesen and Albrecht 2021),
    Gaia DR3's `vari_eclipsing_binary` for the sample's stars, and VSX's eclipsing types within 5" of each sample star
    through the CDS cross-match service

  Matching covers the same TIC and TIC neighbors within 2.5', period harmonics and epoch consistency. Rows without a
  usable epoch match on period alone ([0002](decisions/0002-catalog-data-quality.md)): Gaia DR3's eclipsing binaries
  (their reference time is not an eclipse time), VSX, and Cao, whose epochs are estimates. A match of any kind but
  tce kills the signal as "known", with the match recorded. A match only to tce rows is inconclusive: the signal is
  not shortlisted and goes to a "known to SPOC" table that the maintainer can promote by hand
  ([0013](decisions/0013-novelty-sources.md)).
- **Literature:** Zenodo, arXiv and OpenAlex, searched by TIC without keys, for shortlisted signals only. Hits are
  evidence, not an outcome ([0013](decisions/0013-novelty-sources.md)). M3's vet searches again by every name, with
  NASA ADS ([0027](decisions/0027-literature-by-name.md)).
- **LEO-Vetter 1.2.0:** its automated false-alarm and false-positive tests [T10] with the thresholds of the paper's
  text, which differ from 1.2.0's code defaults in two tests, each written out in `criteria/triage-v1.toml` [T49].
  Its input is the native-cadence light curve, re-detrended with the signal's transits held out of the trend and the
  star's other signals and known objects dropped. A test whose comparison reads a missing or non-finite metric, or a
  missing stellar value, makes the outcome inconclusive ([0012](decisions/0012-leo-vetter-configuration.md)).
  From M6, slice A's triage reads [`criteria/triage-v2.toml`](../criteria/triage-v2.toml): triage-v1 with the width
  held out of that re-detrend's trend at 1.0 transit durations instead of 2.0, which the maintainer accepted on
  2026-12-16 on injections and controls only. Its threshold is SDE 20.85, so slice A's production search ran again
  at it before triage-v2's run; the signals that run adds go to M7 with slice B's shortlist
  ([0046](decisions/0046-leo-vetter-held-out-width.md)).
- **Pixels:** for signals that pass novelty and the flux tests, LEO-Vetter's pixel vetting: transit-diffImage
  difference-image centroids on the latest five sectors with data. The published rule makes a signal a false positive
  when the best-quality sector's offset exceeds 15". TESS pixels are 21". NaN, no usable sector or an exception is
  inconclusive ([0012](decisions/0012-leo-vetter-configuration.md)).
- **Shortlist:** a novelty pass, a flux-level planet candidate and a pixel pass. Only explicit passes advance (section
  5.1).
- **Slice B** (M6, [0045](decisions/0045-slice-b-calibrated-values.md)): the same steps on a `longsearch` run, under
  [`criteria/triage-b1.toml`](../criteria/triage-b1.toml), with the same refusals: failed controls, criteria or search
  code that differ from the null's (the hash covers the `longsearch` stage's own modules and the shared ones it runs),
  a continuation threshold below the null's, and a threshold run under other LEO-Vetter code. triage-b1 is triage-v1
  with three changes, each recorded in 0045 with its measurement. Novelty's harmonics add 1/n for n from 4 to 46, so a
  catalog row listed at the gap between two of our transits matches. LEO-Vetter's `rubble` is 0.5, not 0.75, since a
  planet with three transits fails `invalid_transits` when one is dropped. LEO-Vetter's input leaves out the cadences
  in the search's flagged artefact bins (`exclude_artefacts`, the maintainer's yes of 2026-12-14). The published
  tables add each signal's name, its dips' times and sectors, its `aliases`, and `n_transits_trusted`, the dips
  outside timing-suspect sectors, which vet-v3 leaves out.
- **The two-transit lists** (slice B, [0044](decisions/0044-slice-b-three-transits.md)): the production search's pairs
  whose combined statistic is at or above slice B's threshold, the positive controls' own rows left out.
  `two_transit.csv` lists every pair on a star whose listed pairs use at most 5 distinct dips: the two dips' times and
  depths, the aliases, novelty at each alias, the sectors from vet-v3's `first_sector` on that tess-point places the
  star in, and each alias's predicted transit times in the sectors `benchmarks/tess_sectors.csv` dates.
  `two_transit_many_dips.csv` gives each other star one row, since its dips are too many to read as two transits. No
  row of either is vetted, a candidate or preregistered, and none has a call. The limit of 5 is an exception to the
  rule that slice B's numbers are chosen only on injections, the positive controls and scrambled light curves
  (section 5.4): the maintainer set it on 2026-12-15 on the production run's pairs, which the threshold alone left at
  46,922 on 259 stars ([summary.md](../results/triage/20261215T165710Z-triage-96f28cd-8148/summary.md)). It sets only
  the published list's size; no detection, vetting or call depends on it.

**vet** (per shortlisted signal, and per second-list row the maintainer promotes)
- **Masks:** vet-v3 masks only the kinds of known object the search masked (TOI, CTOI and archive planets). Every
  other catalogued row stays in the light curve, and the dossier lists each with the signal's transits it overlaps
  ([0021](decisions/0021-vet-masks-search-kinds.md)).
- **Timing-suspect sectors:** every check and both fits run without the sectors fetch flagged `timing_suspect`. An
  evidence-only vet with them in is shown beside the vet and never used for the call
  ([0022](decisions/0022-vet-without-timing-suspect-sectors.md)).
- **Product families:** depths are compared only within one family, crowding-corrected PDCSAP (SPOC 2-min and TESS-SPOC)
  or QLP. Odd/even and sector depths fail if any family fails, and pass if one passes and none fails. A held-out
  season's depth tension is the largest within-family tension over the families whose held-out and training data both
  hold `[holdout] min_points` cadences in predicted transits; with none, the season records `tension_skipped` and is
  judged on detection alone. `signal_present` and the secondary at phase 0.5 use every family, and the fits use PDCSAP
  alone ([0023](decisions/0023-product-families.md)).
- **Fits:** batman plus emcee, twice. The first, with a flat prior on the stellar density, is the one the shape,
  density and radius checks read. The second takes the TIC density as a prior and gives Rp, b, a/R* and the ephemeris
  for the dossier, TRICERATOPS and M4, with each transit in TESS's next sectors predicted from its samples
  ([0024](decisions/0024-density-prior-fit-and-windows.md)).
- **Light-curve checks:**
  - signal present: the combined in-transit depth over its red-noise error
    ([0017](decisions/0017-signal-present-check.md))
  - odd/even depth
  - secondary eclipse
  - per-sector depth consistency
  - shape (V vs U)
  - duration vs stellar density, with the fit error taken on the posterior's side facing the TIC value
    ([0016](decisions/0016-density-error-and-nan-posteriors.md))
  - radius: the fitted Rp/R* times the TIC radius, failing above 22 Earth radii
    ([0018](decisions/0018-deep-eclipsing-binary-rule.md))
- **Held-out-season prediction (Pavel's test):** fit on all seasons but one, predict the hidden season's transits,
  and test only those windows. Repeat for each season. A training season counts only when its data hold
  `[holdout] min_points` cadences inside the transits predicted for it
  ([0035](decisions/0035-holdout-training-seasons.md)).
- **Criteria:** `criteria/vet-v3.toml` for M3, committed before the first control ran
  ([0031](decisions/0031-known-set-control-fails.md)). It adds the rules of
  [0021](decisions/0021-vet-masks-search-kinds.md) to [0027](decisions/0027-literature-by-name.md) to vet-v2's, which
  M2 built with one decision record per rule ([0014](decisions/0014-vet-constants-in-criteria.md) to
  [0018](decisions/0018-deep-eclipsing-binary-rule.md)). M1's vets stay under vet-v1 and M2's under vet-v2.
- **Pixels:** triage's pixel check, read from its evidence. A second-list row, which triage never ran it on, gets the
  same check from `vetting second-list`. Every pass needs a pixel pass (Ruling W,
  [0028](decisions/0028-outcomes-and-calls.md)).
- **Neighbours:** every Gaia DR3 star within 1' of the target's own DR3 position, each with the eclipse depth it would
  need if it were the source, from its TESS magnitude (Gaia G and BP-RP); a star that would need 100% or less is a
  possible host. The table is evidence and never fails. It is inconclusive when the Gaia query fails, the cone can't
  identify the target, a star within 1' has no G, or a required depth is not finite
  ([0025](decisions/0025-neighbours.md), [0034](decisions/0034-neighbour-table-epochs.md)).
- **TRICERATOPS 1.1.0** on every signal no check failed ([0026](decisions/0026-triceratops.md)):
  - input: the vet's light curve, PDCSAP family only (QLP publishes no aperture), folded on the density-prior fit's
    ephemeris; one cadence group at one exposure time, faster sectors averaged to it; apertures from SPOC and from the
    TESS-SPOC light-curve files; ExoFOP's machine-readable contrast curves where they exist, never a curve read off a
    PDF. The fold is averaged into phase bins one exposure wide, about ten times faster than unbinned, with FPP and
    NFPP within about one run-to-run spread of the unbinned run (Ruling G), measured on one star and one seed, where
    NFPP moved upward ([the probe](../results/benchmarks/triceratops-phase-binning-2026-10-17.md));
  - runs: 10, seeded and averaged [L4], each with the paper's N of 10^6;
  - outcomes, from the TRICERATOPS paper [T48]: pass ("likely planet") when mean FPP < 0.5 and mean NFPP < 10^-3,
    fail ("likely nearby false positive") when mean NFPP > 10^-1, otherwise inconclusive. "Validated" (FPP < 0.015 and
    NFPP < 10^-3) is a label recorded only with a contrast curve and 2-min data, never an outcome;
  - inconclusive whatever the numbers when RUWE is over 1.4 or missing, the neighbour table is inconclusive, a
    possible host is not among the stars TRICERATOPS weighed (matched at the TIC's epoch, Ruling S), there is no
    cadence group with 3 transits or no aperture for one of its sectors, the field-star population is missing, a run
    raises, is degenerate or gives a non-finite number, or TRICERATOPS can't weigh the target;
  - the TIC's DUPLICATE and ARTIFACT rows are not weighed ([0036](decisions/0036-triceratops-tic-duplicates.md)).

  Caveat: with 30-min data alone "there does not appear to be a region of parameter space in which planets can be
  confidently validated" [T48].
- **Literature** ([0027](decisions/0027-literature-by-name.md)): every name SIMBAD gives the star in the forms papers
  use (TIC, TOI, HD, HIP, Gaia DR3, 2MASS, TYC and WDS), or without one the TIC and Gaia DR3 names from the targets
  row, each searched in arXiv, OpenAlex and Zenodo; NASA ADS by its object search, which resolves the star through
  SIMBAD and NED; and ExoFOP's target page, read live. The search is inconclusive when a source failed or was not
  searched, when ADS's search was too broad (over 200 hits), or when a by-name search was too broad for a star ADS
  could search only by its TIC phrase. Otherwise it passes with the hits to read. It never fails.
  The published record keeps every identifier but takes paper titles only from open sources (arXiv, OpenAlex,
  Zenodo), and leaves out ExoFOP's comments, file names and observers
  ([0038](decisions/0038-literature-trim-and-username-scrub.md)).
- **Output:** each signal's record under `results/vetting/<tic>-<rank>/`: the published runs, a dossier rendered from
  them (section 5.5), the adversarial review (section 5.8) and the maintainer's call, passed, killed or held
  ([0028](decisions/0028-outcomes-and-calls.md)).
- **Re-vets** ([0041](decisions/0041-revets-as-versions.md)): a held signal is vetted again when new data land, as a
  new version of its record, `results/vetting/<tic>-<rank>/r<N>/` (`r2`, `r3`, ...; the M3 record is the first),
  published beside the earlier ones, none of whose files change. A version vets the same signal at the same ephemeris
  under the same criteria files and triage run, on a light curve that keeps M2's sectors (fetch, above). The pixel
  check is carried from the previous record, not rerun: it judges the latest five sectors with data, so a rerun would
  judge other sectors. The catalog snapshot is refreshed with the same sources and parsers, and the version's dossier
  lists the masks, catalogued rows and novelty matches that changed. TRICERATOPS, the literature search, a fresh
  review and the maintainer's call follow, under the same "passed" bar. `results/vetting/README.md` shows each
  signal's latest standing call and links its earlier versions.
- **When to re-vet** (2026-11-02, step 0 of [0041](decisions/0041-revets-as-versions.md)'s runbook): `tess-hunt revet
  status` runs before any re-vet. For each signal of a deposited predictions package and each predicted sector, it
  lists the light-curve files MAST holds for the star, the one fetch tries first, whether a timing-suspect rule flags
  it and whether the package's test can use it, then says whether every predicted sector has data the test can use.
  It fetches nothing and writes nothing. A predicted signal is re-vetted when every predicted sector is usable, or
  earlier on the maintainer's call. A re-vet run before every predicted sector is usable reports the preregistered
  test as pending; the season is judged at the first re-vet whose light curve is complete, or on 2027-12-31.
- **Listings after our claim** (2026-11-02, [0042](decisions/0042-listings-after-our-claim.md)): a TOI or CTOI does not
  make a re-vetted signal known when it is on the signal's own star, the version's literature run finds ExoFOP first
  listed it after the signal's public claim (strictly after), and each of its ExoFOP dispositions is PC or empty.
  `results/claims.toml` gives each held signal's claim date and the public record a reader can check that date
  against, and changes only with a decision record. `tess-hunt vetting claims` takes the excepted rows out of the
  vetting run's catalog snapshot and runs the unchanged novelty check again, into the version's `claims.json`.
  Novelty's own fail stays in `checks.json` and the dossier; where `claims.json` excepts a row, its rerun stands in
  for novelty in the "passed" bar and the kill rule, and ExoFOP's planet-parameter rows under an excepted listing
  don't count against the bar. Every other match counts as before: a neighbour's listing, an archive planet, a row
  from any other source, a SPOC TCE or ExoMiner row, a listing with another disposition and one the rule can't date.
  A signal with no claim gets no exception. When unsure, a row counts as known.

**publish**
- **Predictions for held signals** ([0040](decisions/0040-predictions-for-held-signals.md)): each held signal with a
  window sector that starts on or after the deposit's lock gets a public prediction of its next season. What is
  preregistered is the prediction vet-v3's held-out check will judge, computed on the M3 light curve before the new data
  exist: the refit ephemeris with the new season held out, its cores, each predicted mid-time, and the training depths
  per product family. The density-prior windows go beside it for observers, marked as not judged. The test is vet-v3's
  `[holdout]` measurement and thresholds with the published prediction and training depths in place of a fresh refit;
  the result is replicated, missed or untested, and pending until the season is judged. Zenodo lets a record's owner
  open an edit of its files within 30 days of publishing and publish it within 45 days
  ([facts.toml](../results/predictions/facts.toml), read 2026-10-28), so a package deposited by 2026-11-05 is fixed by
  2026-12-20 and predicts only sectors that start then or later: 103312990-1's S110 and S111 are left out. A signal is
  judged once, on its complete new season, at the first re-vet whose light curve has data the test can use in every
  predicted sector. The judging date, 2027-12-31, applies to when that light curve was fetched, not when the re-vet
  runs, since a run records when it fetched its data, not when the data went public (2026-11-02): a light curve
  fetched before it that covers every predicted sector is judged whenever the re-vet runs, one fetched on or after it
  completes no season, and a season still missing a sector in a re-vet judged as of that date or later stays untested.
  A result once judged stands, and every later version carries it ([0041](decisions/0041-revets-as-versions.md)).
  `tess-hunt predictions run` makes a package in one production run, `tess-hunt predictions publish` copies it to
  `results/predictions/<run id>/`, and `tess-hunt predictions zenodo` prints the Zenodo deposit form's text from the
  run; that text is not a package file.
- **Judging code stays frozen** (2026-11-02), so that each predicted season is judged with the code and criteria the
  prediction was made with ([0040](decisions/0040-predictions-for-held-signals.md)): `vet.py`, `holdout.py`,
  `prereg.py`, the `checks` package, `novelty.py`, `ephemeris.py`, `fit.py`, `transit.py`, `lightcurve.py`,
  `tricera.py`, `neighbours.py`, `pixels.py`, every file under `criteria/`, the search code (`search.SEARCH_CODE`) and
  `leo.py` stay unchanged until every predicted season is judged or 2027-12-31 passes, whichever comes first. The M5
  design froze the check code, and the M5 plan, which the maintainer approved on 2026-10-30, added `criteria/`, the
  search code and `leo.py`. A test may be added. A change to any of them needs its own decision record and the
  maintainer's yes. New criteria files go beside the frozen ones: M6 added `search-b1.toml`, `triage-b1.toml` and
  `triage-v2.toml`.
- **The DDT ask for a held signal** ([0039](decisions/0039-ddt-for-held-signals.md)): a held signal may go to it, on
  the maintainer's call each time, when 2-min data would supply its deciding evidence: the transit's shape, or a
  season no public light curve will otherwise cover. A hold on blending does not go. `tess-hunt ddt render` fills the
  proposal from the published record and a dated `facts.toml`. Only 241522065-1 qualifies now; its proposal for S112
  to S114 is committed under [results/ddt/241522065-1/](../results/ddt/241522065-1/), and the maintainer sent it to
  the TESS DDT program on 2026-10-28. The DDT office approved it on 2026-11-15: 2-min data for TIC 241522065 in Sectors
  112 to 114, which MIT's DDT page lists as program 105 (read 2026-11-16), recorded in
  [approval.toml](../results/ddt/241522065-1/approval.toml). S112's final 2-min target list holds the star (read
  2026-11-28, section 9). A paper whose light curve holds one of those sectors at 2-min cadence acknowledges the TESS
  mission and the program by its number, and `preprint run` refuses it while the number is empty (2026-11-15,
  [0043](decisions/0043-the-preprint-for-a-pass.md)).
- For a candidate the maintainer passes:
  - **Preregistration:** predicted transit windows with uncertainties for TESS's upcoming sectors, plus the pass/fail
    rule, deposited on Zenodo before the data exists. Not built: it waits for a pass (2026-11-02,
    [0043](decisions/0043-the-preprint-for-a-pass.md)).
  - **Zenodo preprint and dataset** (a held signal gets no preprint): each version is its own record with its own DOI,
    under one concept DOI; 50 GB per record; a license is required [T44][T45]. `tess-hunt preprint run --name NAME`
    renders the paper (Markdown and PDF) and its dataset from the signal's latest published record, and refuses unless
    that record's call is a standing pass, the record is committed unchanged, and any preregistered prediction it
    reports was published before TESS began observing the first sector it predicts. `tess-hunt preprint publish`
    copies a production run's paper, figures, manifest and provenance to `results/preprints/<run id>/`; the dataset
    holds a light curve, so it is deposited from the run directory, and the committed manifest gives each file's sha256.
    `tess-hunt preprint zenodo` prints the deposit form's text. The committed copy is the deposited copy, and a real
    pass's paper gets its own pre-release review before the maintainer deposits it (2026-11-02,
    [0043](decisions/0043-the-preprint-for-a-pass.md)). The paper takes a journal's form, with numbered sections, an
    Abstract that gives each value with its errors, and an author block from `results/preprints/author.toml`. Its
    depth, total duration and planet radius, with their errors, come from the density-prior fit's posterior, which the
    run reproduces from the record's light curve; it refuses unless the reproduced fit's summary equals the record's
    `fit_prior`. The dataset holds the reproduced samples as `posterior-prior.npz` (2026-11-05,
    [0043](decisions/0043-the-preprint-for-a-pass.md)).
  - **DDT proposal:** for 2-min cadence through the TESS DDT page (`https://tess.mit.edu/science/ddt/`).
- **Acknowledgements and DOIs:** per section 6.

### 4.2 Data access facts (verified 2026-10-08)

| Product | Size per file | DOI |
|---|---|---|
| SPOC 2-min LC | ~2.0 MB | 10.17909/t9-nmc8-f686 |
| SPOC TPF | 49-76 MB | 10.17909/t9-yk4w-zc73 |
| SPOC DV (single, multi) | ~11 MB PDF | 10.17909/t9-2tc5-a751, 10.17909/t9-yjj5-4t42 |
| TESS-SPOC FFI LC (CC BY 4.0) | ~1.1 MB | 10.17909/t9-wpz1-8s54 |
| QLP LC (CC BY 4.0) | ~0.5 MB | 10.17909/t9-r086-e880 |

- New sectors reach the bucket monthly. S107 is the latest fully public sector, and S108's FFIs arrive in weekly
  batches through about 2026-10-09 [L39].
- TESScut is limited to 10,000 pixels per cutout and 5 requests per second [T25].
- QLP light curves run through S104. S99-S104 await corrected timestamps, and the files served are still `v01` [L8].
  The bucket lacks QLP S99-S104 and TESS-SPOC S82-S85, which MAST's download API serves (verified 2026-10-12;
  [0010](decisions/0010-fetch-route-and-qlp-timing.md)).

## 5. Rigor

These rules come from the TIC 4206066 thread and its replies. Each is enforced in code, not left as a habit.

### 5.1 Three outcomes per check
Every vetting check returns `pass`, `fail` or `inconclusive`, with the evidence it used (inputs, counts, numbers).
Empty input, a skipped step or a missing dependency gives `inconclusive`, never `pass`. A signal advances only on
explicit passes. The thread's recurring bug was "an empty list wired to pass".

### 5.2 Every check proven to fail
Each check ships with a negative-control test on synthetic data that must make it fail:

| Check | Planted failure |
|---|---|
| Odd/even, secondary | Eclipsing binary at twice the period |
| Odd/even within a product family | Eclipsing binary at twice the period in PDCSAP, beside a diluted QLP sector that passes ([0023](decisions/0023-product-families.md)) |
| Timing-suspect sectors | A flagged QLP sector whose even transits are deeper ([0022](decisions/0022-vet-without-timing-suspect-sectors.md)) |
| Centroids (triage's pixel check) | Offset blend (below) |
| TRICERATOPS | Real nearby eclipsing binaries (below) |
| Held-out season | Wrong period |
| Novelty | A known TOI |
| Duration vs density | A giant-star host |
| LEO-Vetter flux tests (triage) | A variable; eclipsing binaries (below) |
| Radius | A deep eclipse with true Rp/R* 0.6 ([0018](decisions/0018-deep-eclipsing-binary-rule.md)) |
| Positive controls | A run missing a required planet (below) |
| Slice B: not signals | A single dip; a pair of dips, which is listed with its aliases instead |
| Slice B: shared artefacts | Dips that twelve stars on one camera share at the same three times |
| Slice B: the data veto | A period that predicts a dip where the data are flat |
| Slice B: the shortest period | A 10 d planet, and 3 d and 5 d planets, whose dips line up at multiples past 40 d |
| Slice B: depth agreement | Dips of mismatched depth |
| Slice B: positive controls | A run missing a required long-period planet (below) |

Triage's pixel check fails a 16" offset, and the real nearby eclipsing binaries TOI-1175.01 and TOI-1058.01 in
network tests. LEO-Vetter's flux tests reject a sinusoidal variable as a false alarm. Of two eclipsing binaries
searched at half their period, they reject a deep one as a false alarm through the individual-transit test, and a
shallower one as a false positive through odd/even ([0012](decisions/0012-leo-vetter-configuration.md)). A
production search that misses a required positive control is invalid
([0011](decisions/0011-positive-controls-in-production.md)).

Slice B's planted failures are tests in `tests/test_dips.py`, which 0044's Evidence lists
(`test_a_single_dip_never_becomes_a_signal`, `test_a_pair_is_listed_and_never_a_signal`,
`test_a_period_that_predicts_a_dip_on_flat_data_is_vetoed`,
`test_a_short_period_signal_makes_no_group_at_its_multiples`,
`test_a_short_period_train_makes_no_group_at_its_prime_multiples`, `test_dips_of_mismatched_depth_do_not_group`),
and in `tests/test_longsearch.py` (`test_a_dip_many_stars_share_is_dropped`). A slice B production search that misses
a required long-period control is invalid (`test_a_run_missing_a_required_control_is_invalid`), and triage refuses it
as it refuses slice A's ([0011](decisions/0011-positive-controls-in-production.md)). The required controls are five of
the eight known long-period planets in [`benchmarks/known_long_planets.csv`](../benchmarks/known_long_planets.csv):
HD 35843 c, TOI-707 b, TOI-201 b, HD 28109 c and TOI-1221 b. The other three are reported controls, whose miss is a
warning ([0045](decisions/0045-slice-b-calibrated-values.md)): HD 28109 d (the maintainer, 2026-12-09), whose transit
times wander by more than the search's timing tolerance, and NGTS-34 b and HD 22946 d (the maintainer, 2026-12-14),
after the production null set a threshold above their statistics.

vet-v3 passes a planet whose QLP sectors are diluted to 0.6 of its depth, and still fails odd/even on an eclipsing
binary at twice the period in the PDCSAP family ([0023](decisions/0023-product-families.md)). A flagged QLP sector
with deeper even transits reaches no check: the vet's light-curve checks pass, and only the evidence-only vet fails
odd/even on it ([0022](decisions/0022-vet-without-timing-suspect-sectors.md)). TRICERATOPS fails TOI-1399.01, the
nearby eclipsing binary inside the pixel rule's 15". It reads TOI-1058.01 and TOI-1175.01, binaries 20.90" and 23.53"
from their targets, inconclusive rather than fail; the maintainer accepted that on 2026-10-19, since neither can pass
and both fail the pixel check ([0032](decisions/0032-nearby-binary-triceratops.md)). The neighbour table lists each of
the two binaries among its possible hosts ([0025](decisions/0025-neighbours.md)). vet-v3's pass rate per check on the
20 known planets, with each fail understood and no criteria change:
[summary.md](../results/benchmarks/20261023T031548Z-benchmark-controls-cd4e7a2-ca9f/summary.md)
([0031](decisions/0031-known-set-control-fails.md)).

Three checks never fail. `signal_present` asks only whether there is a dip, and a weak dip is a lack of evidence for a
planet, not evidence against one. Its negative control, pure noise at an arbitrary ephemeris, is inconclusive rather
than a fail. The control that matters is the pipeline's: such a signal does not advance (the pure-noise test in
`tests/test_vet.py`; [0017](decisions/0017-signal-present-check.md)). The neighbour table and the literature search
are evidence. A star that could host the signal does not show that it does; deciding among the possible hosts is
TRICERATOPS's job and the review's, and the table's control is that a real blend shows up as a possible host
([0025](decisions/0025-neighbours.md)). A literature hit is a paper that names the star, not one that reports the
signal; the check guards that an incomplete search can't pass, and its control finds Akana Murphy et al. 2023, the
paper on HIP 8152's planets that triage's search by TIC missed ([0027](decisions/0027-literature-by-name.md)).

A check without a passing negative-control test is not merged.

### 5.3 Criteria frozen before the data
- Thresholds and pass/fail rules live in versioned files under `criteria/`. A production run refuses to start if
  the criteria files have uncommitted changes, and it stamps their hash into the run.
- Changing a criterion after seeing results needs an entry in `docs/decisions/` with the reason. Kevin approves it.
- Every dossier names the criteria version it was judged under.

### 5.4 Threshold from our own null, with injection-recovery
- **Threshold:** set by running scrambled light curves through the full pipeline. Sector order and time offsets
  are shuffled so real periodic signals decohere, following LEO-Vetter's method; inverted light curves are rejected
  there because of scattered light and flares [T49]. The threshold rule (null maximum or a stated quantile with an
  expected false-alarm count) is fixed in the criteria file. The threshold is recomputed whenever the null set grows,
  and a run fails if its threshold sits below the current null's value.
- **Scramble (M2):** as in the LEO-Vetter paper [T49], each sector is split into segments at every internal gap
  longer than `[null] segment_gap_days` (in most sectors, its two orbits; the
  [sector structure](../results/benchmarks/sector-structure-2026-10-13.txt) of 500 random fetched stars, from
  `benchmarks/sector_structure.py`), the segments are shuffled within the sector, and then the sectors are shuffled.
  The "time offsets" are the shifts that move each segment into its new slot. Segments within a sector are placed a
  fixed `[null] placement_gap_days` apart (1.0 d in `criteria/search-v2.toml`), above detrend's 0.5 d break
  tolerance, so moved segments are detrended apart as orbits are. Every sample star is scrambled once; the null
  scrambles the raw light curve, with known-object masks following their cadences, then runs the production detrend
  and search ([0019](decisions/0019-null-threshold.md)).
- **Exclusions:** before the threshold is counted, two rules drop null signals. A null signal that matches, on period
  alone at a listed harmonic, a known object of any kind on its own star in the triage snapshot (TCEs and catalogued
  eclipsing binaries included) is dropped. So is every null signal on a star that hosts a catalogued planet,
  candidate, community candidate or eclipsing binary; stars whose only catalogued rows are TCEs stay in the null, the
  maintainer's choice on 2026-10-13. Nothing is removed by hand ([0019](decisions/0019-null-threshold.md)).
- **Rule:** the threshold is the highest SDE among the remaining null signals that pass LEO-Vetter's false-alarm
  tests (`criteria/triage-v1.toml` `[threshold]`); a signal LEO-Vetter cannot judge counts as passing. The expected
  number of false alarms is the sample size over the null's size. Production takes the threshold as its
  `continue_sde`, and triage refuses a search whose criteria or search code differ from the null's, or whose
  `continue_sde` is below the highest threshold computed for them ([0019](decisions/0019-null-threshold.md)). Triage
  also refuses a threshold run made under other LEO-Vetter code (another `uv.lock` or `src/tess_hunt/leo.py`), a search
  whose triaged stars have light curves other than the ones the null searched, and, for a production triage, a
  threshold run that was not production; any later stage that judges signals with LEO-Vetter against a threshold or
  triage run refuses other LEO-Vetter code in the same way ([0020](decisions/0020-threshold-guards.md)). M2's
  threshold, with the null it came from:
  [threshold.json](../results/benchmarks/20261014T175116Z-threshold-0d6748e-40ac/threshold.json).
- **Injection-recovery:** one planet per light curve, injected before detrending:
  - P uniform in 1-40 d
  - Rp log-uniform over 0.5-16 R_Earth
  - b uniform in 0-1
  - epoch uniform in phase, quadratic limb darkening, circular orbits
  - redraw if fewer than 3 transits

  The full detrend and search then reruns, and a match uses the Coughlin et al. criterion [T49]. The output is a
  completeness map in period and radius. M2's map for the sample comes from random production targets searched at
  the production threshold:
  [summary.md](../results/benchmarks/20261015T131443Z-benchmark-inject-fe29585-8496/summary.md).
- **Slice B's values** (M6, [0045](decisions/0045-slice-b-calibrated-values.md)): chosen on planets injected into the
  light curves of 500 sample stars, the scrambled light curves of 1,000 others and the positive controls, never on
  the unscrambled sample's groups or pairs, with TIC 410399327 left out of every set. The artefact rule's bins came
  from a first pass of single dips over the whole sample, 410399327 included, as the production run's first pass
  does. 0045 gives each value with the measurement it rests on, and the trials' tables are in
  [calibration-b1/](../results/benchmarks/calibration-b1/README.md). The maintainer accepted 0045 on 2026-12-14,
  before the null ran. The one number chosen on the unscrambled sample, the two-transit list's limit of 5 dips, sets
  only that list's size (section 4.1, triage).
- **Slice B's null and threshold:** every sample star scrambled once, with the same scramble and `[null]` values and
  seed as slice A's null, then slice B's detrend and search
  ([provenance.json](../results/benchmarks/20261214T144119Z-longsearch-e4ddcd6-74b9/provenance.json): 30,176 stars
  searched, 904 null signals). 0019's rule on slice B's groups, in `criteria/triage-b1.toml`, with the same
  exclusions, set the threshold at a statistic of 16.99, from the 29,344 null stars left after the host exclusion,
  with 1.03 false alarms expected over the sample
  ([threshold.json](../results/benchmarks/20261214T184005Z-threshold-832fb64-532b/threshold.json)). The null group
  that sets it traces back to its star's own transits, as 0019 describes, and the maintainer let it stand on
  2026-12-14 (0045).
- **Slice B's injection-recovery:** on 1,000 random production targets, two planets each, P log-uniform from 40 d to
  the search's cap, Rp log-uniform over 0.5-16 R_Earth, b uniform, epoch uniform in phase, redrawn until three
  transits have the search's minimum coverage on data; a match uses search-b1's `[match]`. At the production threshold
  the search found 0.212 of the 1,987 injections at their period: none below an expected SNR of 15, 0.0101 from 15 to
  20, 0.31 from 20 to 50 and 0.651 above 50
  ([summary.md](../results/benchmarks/20261215T144527Z-benchmark-inject-2de7331-c03b/summary.md)). By radius, none
  below 2 R_Earth, 0.0639 from 2 to 4, 0.382 from 4 to 8 and 0.6 from 8 to 16 (the `search` column of
  [this summary.md](../results/benchmarks/20261215T212815Z-benchmark-triage-completeness-96f28cd-3892/summary.md)).
  The map's period bins run from 40 to 300 d.

### 5.5 Numbers come from code
Dossiers and reports are rendered from run outputs by templates. No number in a dossier, README, preprint draft or
proposal is typed by hand or copied from an agent's summary. A report test fails if a template references a value
missing from the run.

The one exception is quoted, attributed text ([0037](decisions/0037-quoted-text-in-the-dossier.md), the
maintainer's decision of 2026-10-23). A dossier quotes the review and the maintainer's call word for word, and says
so where each begins; their numbers are their authors', not rendered from the runs. A slip found later is noted
beside the quote in the record's `review-notes.toml`, as a dated note that is not part of the review or the call,
never edited in it.

### 5.6 Positive controls in every run
Each production run includes the known-planet set (section 7, M1) with their masks off. If the run does not recover
them at their known periods, it is marked invalid and its signals are not triaged.

In M2 the controls run inside the production search, alongside the sample. Each is classified against its catalog
ephemeris at the production threshold, with search-v2's `[match]` and `[benchmark]` rules; triage has no controls
table of its own. A missed required planet makes the run invalid and triage refuses it; a missed non-required planet
is a warning ([0011](decisions/0011-positive-controls-in-production.md)).

Slice B's production search (M6) ran the eight long-period controls of
[`benchmarks/known_long_planets.csv`](../benchmarks/known_long_planets.csv) the same way, at slice B's threshold
(section 5.2 names the required five). All five were found at their period, each as its star's first group. Of the
reported three, NGTS-34 b and HD 22946 d were found at their period below the threshold, and HD 28109 d at three
times its period, also below it
([controls.csv](../results/benchmarks/20261214T184706Z-longsearch-2de7331-3ff6/controls.csv)).

### 5.7 Provenance
Each run directory carries `provenance.json`:
- git commit, plus a refusal on a dirty tree for production runs
- `uv.lock` hash and criteria hash
- data manifest hash
- command line, start and end time

Runs are immutable once finished. A TRICERATOPS rerun on the same inputs has repeated every outcome but not every digit:
its Gaia DR3 query for the field-star population returns its rows in no fixed order and once returned 13 fewer, so a
seeded run's means can move. In the controls rerun, reordering alone moved TOI-451.03's mean FPP by 1.4e-2 relative, and
TOI-191.01's from 0.297 to 0.397: its single runs land at about 0 or about 1 and one flipped, so a mean near a bar could
cross it ([0036](decisions/0036-triceratops-tic-duplicates.md), item 5).

### 5.8 Independent review
- **Each milestone** ends with Kevin's review workflow: reviewer lenses plus two refuters per finding, fresh
  read-only sessions.
- **Each shortlisted signal**, and each promoted second-list row, gets a fresh read-only session asked to kill it,
  through three lenses: on the star, a planet, and real and new. It rates each finding kill, hold or note, and two
  fresh refuters test each kill or hold finding; a finding no refuter refutes is confirmed. A signal a check already
  killed gets one reviewer asked whether the kill is wrong.
- The review kills and passes nothing. Kevin makes the call (passed, killed or held) in the signal's `call.toml`,
  which must answer every confirmed finding before a pass, and the dossier renders it
  ([0028](decisions/0028-outcomes-and-calls.md)). A finding that shows a check is wrong goes to a decision record,
  never a quiet rerun ([0034](decisions/0034-neighbour-table-epochs.md) to
  [0036](decisions/0036-triceratops-tic-duplicates.md) are three).

## 6. Repo

```
tess-hunt/
  pyproject.toml, uv.lock
  src/tess_hunt/      cli, targets, fetch, detrend, search, triage, novelty, vet/ (one module per check),
                      publish, provenance, report
  criteria/           versioned pass/fail rules (TOML)
  benchmarks/         known-planet set, injection config
  tests/              unit tests and negative controls on synthetic light curves
  docs/               design.md (this spec), decisions/
  results/            CC BY 4.0, except the Gaia data results/README.md lists (CC BY-NC 3.0 IGO): candidate
                      tables, dossiers, plots
  LICENSE (MIT), results/LICENSE (CC BY 4.0), CITATION.cff, ACKNOWLEDGEMENTS.md, README.md
  .github/workflows/ci.yml
```

### 6.1 Environment
Python 3.12 with a uv lockfile. Resolution was checked with uv 0.12.10 on Linux x86_64 [T]. M1 confirmed the
environment by running it, and CI installs it from the lockfile.

| Package | Pin | Note |
|---|---|---|
| transitleastsquares | ==2.0 | Released 2026-10-06 with fixes that change results; batman no longer required |
| triceratops | ==1.1.0 | Changes FPP/NFPP for crowded targets; pins pytransit 2.2. On 3.12 it forces numpy<2, scipy<1.14 and setuptools<81 (pytransit imports pkg_resources); uv resolved astropy 7.2.2, numpy 1.26.4, scipy 1.13.1 |
| lightkurve | 2.6.0 | Caps pandas<3 |
| astroquery | 0.4.11 | |
| wotan | 1.10 | Dormant since 2021; install scikit-learn, not `sklearn` |
| leo-vetter | 1.2.0 | Pixel vetting needs transit-diffImage. GPL-3.0 |
| transit-diffImage | git commit `2b13199` | Not on PyPI; GPL-3.0; see below |
| batman-package | 2.5.3 | |
| emcee | 3.1.6 | |
| numba | 0.68.0 | Requires numpy<2.6 |
| weasyprint | ==70.0 | Optional `preprint` group (`uv sync --group preprint`): renders the preprint's PDF ([0043](decisions/0043-the-preprint-for-a-pass.md), 2026-11-05) |
| markdown | ==3.11.1 | Optional `preprint` group: turns the preprint's Markdown into HTML for WeasyPrint ([0043](decisions/0043-the-preprint-for-a-pass.md), 2026-11-05) |

transit-diffImage's undeclared imports (spiceypy, lightkurve, pandas, matplotlib, requests) are declared in
`pyproject.toml`, and it brings tess-point. It shells out to curl, unzip and rm, so `curl` and `unzip` are system
requirements, and its PRF URL is plain http, which redirects to https.

Without the triceratops pin, uv silently falls back to triceratops 1.0.21. Supported platforms are Linux and macOS;
Windows is supported through WSL only. LEO-Vetter and transit-diffImage are GPL-3.0, and PyTransit 2.2.0, which
TRICERATOPS runs for its transit models, is GPL-2.0; tess-hunt's code is MIT and imports them.

### 6.2 Public-readiness from day one
- **No secrets.** All data is public and S3 is read unsigned. No credentials appear in code, config or CI. The
  vetting stage's NASA ADS search needs the maintainer's token: it is read from `ADS_API_TOKEN` at run time, sent only
  as ADS's bearer header, and never written to code, criteria, a run directory, provenance, a log or CI. Without it,
  ADS is recorded as not searched and the literature search can't pass
  ([0027](decisions/0027-literature-by-name.md)).
- **No machine paths.** The cache comes from `TESS_HUNT_DATA`; nothing assumes a username or drive. Text quoted
  from a machine, a review's paths among it, reads the home directory as `~` and the data directory as
  `$TESS_HUNT_DATA` ([0038](decisions/0038-literature-trim-and-username-scrub.md)).
- **Commits** use a repo-local GitHub noreply email.
- **README** states that every candidate is a candidate, not a confirmed planet.
- **`ACKNOWLEDGEMENTS.md`** carries:
  - the TESS mission acknowledgement text [T40]
  - the product DOIs in section 4.2, cited with sector ranges [T41]
  - ExoFOP's DOI 10.26134/ExoFOP5 [T43]
  - QLP's citations (Huang 2020a,b; Kunimoto 2021, 2022) [T23]; S27+ users are invited, not required, to offer a
    QLP team member co-authorship
  - TESS-SPOC's citation (Caldwell 2020) [T24]
  - the acknowledgement or citation each source M2 added asks for: Gaia DR3, CDS's VizieR and cross-match service,
    VSX, the eclipsing-binary and novelty catalogs, arXiv and OpenAlex, LEO-Vetter, transit-diffImage, tess-point,
    TESScut, SpiceyPy and SPICE
  - the same for the sources M3 added: TRICERATOPS, SIMBAD and NASA ADS, with ExoFOP's DOI for its target pages and
    contrast curves
  - the TESS DDT program 105, which approved 2-min data for TIC 241522065 in Sectors 112 to 114, with the two
    acknowledgements its office asks for, quoted (2026-11-15,
    [approval.toml](../results/ddt/241522065-1/approval.toml))
- **Raw data never enters git.** Only small results go under `results/`.

### 6.3 CI
A GitHub-hosted Ubuntu runner runs lint and unit tests, including every negative control, on synthetic light
curves with no network. Integration runs against real data are local.

## 7. Milestones

Each milestone gets its own implementation plan. The first plan covers M1 only.

**M1: Foundation.**
- Repo, environment, CI, provenance, criteria files and the decision log.
- `fetch`, `detrend`, `search` and the `vet` checks working on a small set: the known-planet set plus about 200
  random sample-A stars.
- The known-planet set is about 20 TOIs with TFOPWG disposition KP or CP, on hosts matching sample A, with periods
  of 1-40 d and depths spread from about 100 ppm up. Pi Men c (TIC 261136679) is the single-sector smoke test.
- BLS vs TLS benchmark.

Done when:
- the known-planet set is recovered at its known periods
- injection-recovery produces a completeness map
- every check's negative control fails as designed
- the search-engine choice is recorded in `docs/decisions/`
- CI is green

**M2: Search sample A.** The search fix ([0008](decisions/0008-search-fix.md)), `targets` for the full sample with
the Gaia DR3 cut, bulk `fetch`, null calibration, the full search with its positive controls, `triage` (novelty,
LEO-Vetter and pixels) and vet-v2's criteria.

Done when:
- the production search's positive controls pass (every required known planet recovered at the production threshold)
- the null threshold is recorded, with the null it came from
- the triage run's shortlist exists, each row with novelty, LEO-Vetter flux and pixel evidence
- the search fix's benchmark reruns and the typical-star completeness map are published under `results/`
- CI is green

**M3: Vetting.** Dossiers for every shortlisted signal, one adversarial review per signal, and Kevin's calls: passed,
killed or held, the last for a signal the public data can't decide, with the evidence that would decide it
([0028](decisions/0028-outcomes-and-calls.md)). Done when each signal is called with reasons in `results/`.

M3 also gave the ten second-list rows (signals novelty matched only to SPOC TCE or ExoMiner rows that passed
LEO-Vetter's flux tests with a normal RUWE) a light check, and promoted five. One of them, 423100454-1, was promoted
past a pixel fail that measured a variable star 121" away. It can't pass on its record, since every pass needs a pixel
pass; any change to that rule comes later, for every signal in a new criteria version, and only if ground-based
photometry clears the star that carries the row's NFPP ([0033](decisions/0033-second-list-decisions.md)). The 14
calls are in
[results/vetting/README.md](../results/vetting/README.md): 4 killed, 10 held, none passed. M3 measured triage's
completeness ([0029](decisions/0029-triage-completeness.md)) and counted the sample stars whose ranks a short-period
variable fills ([0030](decisions/0030-short-period-variables.md)). The treatment for short-period variables
([0008](decisions/0008-search-fix.md)) moves from M3 to the search milestone paired with M5.

**M4: Predictions, the DDT ask and re-vets.** None of M3's 14 signals passed, so the publication planned for M4 had
nothing to publish. The maintainer chose a short M4, then M5 (2026-10-27). M4 built what has a date on it before
Sector 112, and what the held signals need when their data land:
- the DDT rule for held signals and the proposal for 241522065-1 in Sectors 112 to 114, rendered from its record and
  a dated `facts.toml` ([0039](decisions/0039-ddt-for-held-signals.md), [results/ddt/](../results/ddt/));
- the predictions package for the six held signals with a window sector that starts on or after the deposit's lock:
  the prediction vet-v3's held-out check will judge, computed from the M3 light curves, with its test and judging rule
  frozen ([0040](decisions/0040-predictions-for-held-signals.md), [results/predictions/](../results/predictions/)).
  Its production run follows the maintainer's DDT decision, which its `facts.toml` records with its date;
- re-vets as versions `r2`, `r3`, ... beside each M3 record, on light curves that keep M2's sectors, with the
  preregistered test's result beside vet-v3's own held-out result. A result once judged stands, and a light curve
  fetched on or after 2027-12-31 completes no season ([0041](decisions/0041-revets-as-versions.md));
- the M3 build's deferred minors in the code M4 touched. Among them, the UTC conversions behind the windows keep to
  astropy's bundled leap-second table offline, past its expiry
  ([0024](decisions/0024-density-prior-fit-and-windows.md)).

M4 ran no re-vet, since no new data had landed; re-vets run when data land. It ran no search, null, threshold or
triage and changed no criteria file. ExoFOP was asked about the RNAAS route (section 1.1); TFOP membership [T39] and
paid photometry are revisited when ExoFOP answers or a signal passes. Sending the DDT proposal, depositing the package
on Zenodo and making the repository public are the maintainer's steps, outside the repository. The TESS DDT office
approved the proposal on 2026-11-15: 2-min data for TIC 241522065 in Sectors 112 to 114
([approval.toml](../results/ddt/241522065-1/approval.toml)).

Done when:
- the DDT proposal for 241522065-1 is committed under `results/ddt/`, its numbers rendered from the published record,
  and the maintainer has decided whether to send it (by 2026-11-10, six weeks before S112 starts; the DDT page's
  two-week exception reaches S112 until 2026-12-08);
- the predictions package is committed under `results/predictions/`, rendered from the records, deposited on Zenodo by
  2026-11-05 ([0040](decisions/0040-predictions-for-held-signals.md)), and its DOI recorded in the repository: the
  prediction is public before the data exists, for held signals;
- the re-vet path is built and tested, and no light curve a run read, no published record and no finished run
  changed;
- the DDT text and the predictions package each had a review before they went out;
- the deferred minors in the code M4 touched are fixed;
- this spec carries M4's amendments, CI is green, and the milestone review is done.

**M5: Ready for the spring data.** No signal has passed. Sectors 112 to 114 reach MAST between February and April
2027, and of the held signals only 241522065-1 can pass on TESS data alone; every other hold needs ground-based
photometry, high-resolution imaging, radial velocities or CHEOPS. The M5 design, which the maintainer approved on
2026-10-30, kept M5 short so that a re-vet that replicates can go to a published candidate with no rule decided after
its data is seen, and moved slice B to M6. M5 built:
- the rule for a listing made after our claim: a TOI or CTOI on the signal's own star, first listed after tess-hunt's
  public claim and with every ExoFOP disposition PC or empty, doesn't make the signal known. `results/claims.toml`
  holds the claims, `tess-hunt vetting claims` runs novelty again without the excepted rows, and the "passed" bar, the
  kill rule and the dossier read its `claims.json` ([0042](decisions/0042-listings-after-our-claim.md));
- `tess-hunt revet status`, step 0 of the re-vet runbook, which says from MAST's listings whether each predicted
  sector has data the preregistered test can use ([0041](decisions/0041-revets-as-versions.md));
- the preprint and dataset for a pass, `tess-hunt preprint run`, `publish` and `zenodo`, with a specimen rendered from
  a made-up record so that the template was reviewed before any real result exists. The review's 57 confirmed
  findings went into the template, and after the maintainer read the specimen the paper took a journal's form and its
  depth, duration and radius errors from the reproduced posterior (2026-11-05,
  [0043](decisions/0043-the-preprint-for-a-pass.md));
- the re-vet minors: fetch takes the higher QLP version when MAST lists two for a sector, so a `v02` redelivery of
  S99 to S104 reaches a re-vet, and a version's publish stopped between its dossier and the README is finished by the
  same runs ([0041](decisions/0041-revets-as-versions.md)).

M5 runs no search, null, threshold, triage, vetting or TRICERATOPS run, and changes no criteria file or judging code
(section 4.1, publish). After M5 merged, on 2026-11-15, the TESS DDT office approved 2-min data for TIC 241522065 in
Sectors 112 to 114, so 241522065-1's new season has 2-min data coming
([approval.toml](../results/ddt/241522065-1/approval.toml)).

Done when:
- decision 0042 is written and the "passed" bar and the dossier apply it, with tests;
- `tess-hunt revet status` is built and tested, network test included;
- the preprint path is built and tested on a fixture record, and a specimen rendered from that fixture has had a
  pre-release review whose fixes are in the template;
- the re-vet minors are fixed, and the judging code is unchanged since M4;
- this spec carries M5's amendments, CI is green, the milestone review is done, and M5 is merged with a merge commit.

**FFI photometry checkpoint, retired on 2026-11-15.** The checkpoint of 2027-02-15 would have had the maintainer
decide whether to build the project's own FFI photometry if 241522065-1 had no S112 light curve its preregistered
test could use. The DDT office's approval of 2-min data for TIC 241522065 in Sectors 112 to 114 retired it (the
maintainer, 2026-11-15). The question comes back only if those 2-min light curves aren't on MAST by the end of April
2027. Our own photometry couldn't judge the deposited prediction anyway: the package names the products its test uses
(SPOC 2-min or TESS-SPOC for 241522065-1). If it comes back, what the checkpoint weighed on 2026-11-02 still holds:
FFI photometry is a product family vet-v3 doesn't know, so a held-out check on it needs a new criteria version, the
old seasons photometered the same way, a way for a version to run under that criteria version
([0041](decisions/0041-revets-as-versions.md) ties a version to the same criteria files), and the decision record
[0040](decisions/0040-predictions-for-held-signals.md) requires before it touches the held stars.

**Criteria decisions that wait on outside data** (2026-11-02). Not built. Each is a new criteria version, decided on
controls for every signal before any outside data for these stars is looked at:
- cleared stars leaving TRICERATOPS's NFPP: a star that seeing-limited photometry shows did not dim by the depth it
  would need, at a predicted transit, leaves TRICERATOPS's star list (`remove_star`) before its probabilities are
  computed. Controls can come from TFOP's public photometry on known planets and on TOI-1399.01, and the rule must not
  clear a star TFOP found eclipsing ([423100454-1's call](../results/vetting/423100454-1/call.toml));
- imaging lifting the RUWE blocker, for 103312990-1 (RUWE 6.21): it needs imaging nobody has taken. Gaia DR4's
  astrometry may say more about the companion; using DR4 is a new source and its own decision
  ([103312990-1's call](../results/vetting/103312990-1/call.toml));
- a pixel fail that measures a variable neighbour, for 423100454-1: a new version of the pixel check, decided on the
  pixel completeness set ([0033](decisions/0033-second-list-decisions.md), item 5). It matters only with the first
  rule, since 423100454-1's NFPP and neighbour-table blockers stay until stars are cleared.

No one is collecting that data. Paid photometry (LCO's network time costs at least about $9,500 a year) and TFOP,
which wants two or three observational results before a citizen scientist joins [T39], are revisited when a
candidate's only blocker is a neighbour check the maintainer is willing to pay for, or after Gaia DR4 has been looked
at.

**M6: Slice B, the long-period search.** The M6 design, which the maintainer approved on 2026-11-12 and amended on
2026-11-15 after the DDT office's answer, found that the part of slice B the project can judge is narrower than duo-
and tri-transits: signals of three or more transits past 40 d can be searched under the null rule, and those with
transits in three or more seasons can pass vet-v3's bar as it stands (section 8, TESS's few next looks); pairs can't
(section 3). M6 built:
- the spring-path minors from M5's ledger and milestone review, and the density-prior fit's model curve on the
  preprint's fold (2026-11-15, [0043](decisions/0043-the-preprint-for-a-pass.md));
- the DDT approval's record, [approval.toml](../results/ddt/241522065-1/approval.toml), and what it asks of a paper:
  the TESS mission and program 105 acknowledged where a paper's light curve holds the program's data, and the model
  named in every paper's Use of LLMs paragraph (section 1.1; 0043);
- slice B's search, the `longsearch` stage ([0044](decisions/0044-slice-b-three-transits.md)), its calibration and
  criteria ([0045](decisions/0045-slice-b-calibrated-values.md)), and its null, threshold, production search with its
  positive controls, and completeness map (sections 4.1, 5.4 and 5.6);
- slice B's triage and its lists ([summary.md](../results/triage/20261215T165710Z-triage-96f28cd-8148/summary.md)).
  Of the 333 signals at or above the threshold, one is shortlisted: 342784073-b1, at 54.56 d, with three transits, none
  in a timing-suspect sector. The second list is empty: LEO-Vetter called none of the 18 signals novelty matched only
  to SPOC TCE or ExoMiner rows a planet candidate
  ([known_to_spoc.csv](../results/triage/20261215T165710Z-triage-96f28cd-8148/known_to_spoc.csv)). One more signal,
  79531204-b1, passed novelty and LEO-Vetter and failed the pixel check at 18.5". The two-transit lists hold 186 pairs
  on 80 stars, and one row each for 179 stars with more dips;
- triage's completeness past 40 d: LEO-Vetter called 220 of the 421 injections the inject run recovered planet
  candidates, and novelty passed 413
  ([summary.md](../results/benchmarks/20261215T212815Z-benchmark-triage-completeness-96f28cd-3892/summary.md));
- vet-v3 on two long-period controls for M7, TOI-1221.01 and TOI-4189.01, once with search-v2's detrend and once with
  search-b1's (non-production runs `20261215T152842Z-vetting-run-2de7331-2cc2` and
  `20261215T153446Z-vetting-run-2de7331-8482`, not published). Every outcome was the same under both; search-b1's
  longer window kept more of each transit's depth. TOI-1221.01's held-out check predicted all four of its seasons;
  TOI-4189.01's was inconclusive, since its transits fall in only two seasons and the check needs two training seasons
  that hold a transit;
- the LEO-Vetter look for slice A that [0029](decisions/0029-triage-completeness.md) left
  ([0046](decisions/0046-leo-vetter-held-out-width.md), [the look](../results/benchmarks/leo-look-2026-12-16.md)):
  odd_even and secondary fail injected planets on transits cut by gaps, on the search's period error and on the star's
  red noise, not on the planet. The maintainer accepted `criteria/triage-v2.toml`, the held-out width at 1.0, on
  2026-12-16. Under it the threshold on M2's null rose to SDE 20.85
  ([threshold.json](../results/benchmarks/20261216T124631Z-threshold-f7befff-7e8f/threshold.json)), so slice A's
  production search ran again at 20.85 with every required control found
  ([controls.csv](../results/benchmarks/20261216T195600Z-search-f7befff-c0d5/controls.csv)), and triage under
  triage-v2 ([summary.md](../results/triage/20261217T141113Z-triage-f7befff-2793/summary.md)) shortlisted 8 signals.
  It adds 469810663-1 to the shortlist and 293099715-1 and 381840503-2 to the second list; it drops 296819076-1
  (under 20.85, held in M3), 410399327-1 (odd_even, killed in M3) and the second list's 337885456-1. M2's triage run
  stays the one M3 vetted from.

The lead, TIC 410399327's dips at 69.878 d, wasn't used to choose any value. The production search found it
unprompted at that period, as the star's first group, from four of its dips (S13, S67, S93 and S104), but below the
threshold, so triage didn't judge it (search run `20261214T184706Z-longsearch-2de7331-3ff6`'s `signals.parquet`, not
published; the [triage run's signals](../results/triage/20261215T165710Z-triage-96f28cd-8148/signals.csv) have no row
for it). ExoFOP's note on TOI-7925.01 names two of these dips, and any claim on them credits it
([410399327-1's call](../results/vetting/410399327-1/call.toml)). Sector 114's transit, due on 2027-02-25 at both
34.94 d and 69.878 d, is a free check.

M6 ran no vetting, review or call on a slice B signal, searched no two-transit signal for a pass, ran no re-vet and
changed no frozen file or existing criteria file. The treatment for short-period variables
([0030](decisions/0030-short-period-variables.md)) waits for a search milestone after the freeze ends: it changes the
search code, so it needs a new null, a new threshold and a new production search.

Done when:
- decisions 0044, 0045 and 0046 are written, the maintainer accepted 0045 before the null started, and the
  maintainer has answered 0046;
- slice B's null, threshold, production search with its positive controls and injection run exist as production runs,
  with the threshold, the controls' outcome and the completeness map published under `results/`;
- slice B's triage run exists, and its shortlist, second list and two-transit lists are published under `results/`;
- every new check has a negative-control test that makes it fail (section 5.2);
- the spring-path minors are fixed;
- the DDT approval is recorded, and the preprint's acknowledgements and Use of LLMs paragraph read as 0043 says, in a
  specimen rendered again that the maintainer has read;
- every frozen file is unchanged since M5;
- this spec carries M6's amendments, CI is green, the milestone review is done, M6 is merged with a merge commit, and
  the M7 design handoff is written.

**M7: Vetting slice B's shortlist.** Designed once the shortlist exists, as M3 was designed after M2's: vetting
342784073-b1, and the slice A signals triage-v2 adds, 469810663-1 on the shortlist and 293099715-1 and 381840503-2 on
the second list ([0046](decisions/0046-leo-vetter-held-out-width.md)), under vet-v3's "passed" bar as it stands
([0044](decisions/0044-slice-b-three-transits.md)). Its design reads the long-period controls' vets above and
410399327's free check on 2027-02-25; the two-transit lists' pairs stay unvetted (0044). The spring re-vets take the
machine first from February 2027.

## 8. Risks and open questions

- **Timing:** SPOC's next multi-sector run or a QLP release may report our signals first. M2 searched the whole
  sample at once for that reason.
- **Coverage gap and the QLP stall:** TESS-SPOC stops at S85, and QLP on MAST at a partial S105 with nothing for S106
  or later ([facts.toml](../results/ddt/241522065-1/facts.toml), read 2026-10-27), so FFI-only stars have no light
  curves for S106 or later. Our own photometry stays out of scope: the FFI checkpoint was retired on 2026-11-15, and
  its question comes back only if TIC 241522065's 2-min light curves aren't on MAST by the end of April 2027 (section
  7). Five of the six held signals with a sector ahead are FFI-only in those sectors, their stars on none of the 2-min
  target lists read that day; the sixth, 241522065-1, has 2-min data in S112 to S114 under the DDT office's approval
  of 2026-11-15 ([approval.toml](../results/ddt/241522065-1/approval.toml)). S110 to S114 are the six's last sectors
  through S134 ([0039](decisions/0039-ddt-for-held-signals.md), [0040](decisions/0040-predictions-for-held-signals.md)).
  The other five's sectors may never become light curves.
  They would if QLP resumed, if TESS-SPOC reached past S85, or if a later 2-min list added a star (a list can change
  before its sector). MAST's listings read the same on 2026-10-30: MAST's QLP page says S99 to S104 were uploaded again
  as `v02`, but TIC 241522065's files there are still `v01`. `tess-hunt revet status` reads the listings again before
  every re-vet (section 4.1, vet).
- **A listing after our claim:** the TOI team may list a held signal, likeliest 241522065-1 now that the DDT program
  brings it 2-min data. Its novelty check then fails on the TOI row.
  [0042](decisions/0042-listings-after-our-claim.md) keeps that from blocking a pass only for a listing on the
  signal's own star, first listed after the claim, with every disposition PC or empty, and the record still shows
  novelty's fail. The rule can read as self-serving; it is narrow and was decided before any spring data. A SPOC TCE
  from the same 2-min data still leaves novelty at `known_to_spoc`, which blocks a shortlisted signal's pass;
  241522065-1, a promoted second-list row, is not blocked by it. If the TOI team lists a signal before its re-vet
  runs, TFOP's follow-up may decide it first, and the preprint records the order (2026-11-02).
- **30-min data:** a candidate seen mostly in 30-min data cannot be validated by TRICERATOPS alone; that is the case
  for the DDT ask.
- **Unverified estimates:** the yield is an estimate. M2's runs replaced the sample-size and search-cost estimates
  (section 4.1).
- **Real signals in the null:** the scramble keeps each segment's transits in phase and can leave some of a real
  planet's or binary's transits evenly spaced by chance, so an uncatalogued real signal can set a null peak above the
  noise. In the scramble probe, 4 of the 59 scrambled signals passed every false-alarm test, all on a synthetic planet
  star at periods that are no harmonic of its own, the highest at SDE 19.52
  ([output](../results/benchmarks/scramble-leo-probe-2026-10-13.json)). The host exclusion drops stars with
  catalogued objects; a real signal it misses can only raise the threshold, so the error is conservative
  ([0019](decisions/0019-null-threshold.md)).
- **Completeness at the threshold:** injection-recovery on random production targets at the production threshold
  recovered 0.385 of 2,000 injections: none below an expected SNR of 10, 0.0541 from 10 to 15 and 0.43 from 15 to 20
  ([summary.md](../results/benchmarks/20261015T131443Z-benchmark-inject-fe29585-8496/summary.md)).
- **LEO-Vetter's strictness:** its thresholds were tuned on QLP light curves of M dwarfs [T49]. In the production
  triage run it rejected 206 of the 208 signals that match a catalogued eclipsing binary, on their own star or a
  neighbour, at its period or a harmonic, and passed 18 of the 56 that match a catalogued planet candidate at its
  period and no eclipsing binary. The tests failed most often were `non_unique` (1,775 signals) and
  `unphysical_duration` (1,578) ([output](../results/triage/leo-strictness-2026-10-16.txt),
  [0012](decisions/0012-leo-vetter-configuration.md)).
- **Triage's completeness:** M3 measured it ([0029](decisions/0029-triage-completeness.md)). Of the 769 injections
  the inject run recovered at the threshold, novelty passed 766 and LEO-Vetter's flux tests 637. LEO-Vetter called
  0.945 of the recovered injections from 4 to 8 d planet candidates and 0.761 from 16 to 40 d, the bin that holds 401
  of the 769; odd_even and secondary failed 36 and 24 injections whose transits are identical and carry no secondary.
  The pixel check passed 16 of the 20 known planets, and [0033](decisions/0033-second-list-decisions.md) understands
  the four fails. The maintainer's answer on 2026-10-22: no LEO-Vetter change then; M6 looked again. M6's look found
  odd_even failing injected planets on transits cut by gaps, on the search's period error and on parities with no
  transit, and secondary failing them on the star's red noise, and the maintainer accepted triage-v2's held-out width
  of 1.0 durations on 2026-12-16: 29 of the 132 injections triage-v1 lost then pass, and 6 of the 637 it passed don't,
  counted at SDE 20.24; triage-v2's threshold is 20.85, under which 6 of the 769 fall
  ([0046](decisions/0046-leo-vetter-held-out-width.md)). Real planets LEO-Vetter fails for the other causes stay
  missed.
- **Planets on short-period variables:** the search can spend later ranks on a pulsator's other multiples, so
  completeness on those stars is low ([0008](decisions/0008-search-fix.md)). M3 counted them
  ([0030](decisions/0030-short-period-variables.md)): 778 of the 1,994 stars with a signal at or above the threshold
  have every signal there within 1.24% of n/m times one of them under 5 days, n and m from 1 to 5, each failed by
  LEO-Vetter as non_unique or sinusoidal. They hold 1,206 of the 2,993 signals, and the inject run recovered 12 of its
  48 injections on them (0.250) against 757 of 1,952 on the other stars (0.388). The treatment changes the search
  code, so it waits for a search milestone after the freeze ends (section 7, M6).
- **QLP S99-S104 timing:** their timestamps are wrong until MAST redelivers them [L8]. An ephemeris-independent
  comparison with SPOC puts every reliable median offset within 10 minutes, the largest -6.50 min
  ([output](../results/benchmarks/qlp-timing-robust-2026-10-13.txt)). Detection tolerates minutes. vet-v3 leaves those
  sectors out of every check and fit ([0022](decisions/0022-vet-without-timing-suspect-sectors.md)). M4's predictions
  leave them out too ([0040](decisions/0040-predictions-for-held-signals.md)), and no prediction may use them until
  they are redelivered or corrected ([0010](decisions/0010-fetch-route-and-qlp-timing.md)).
- **QLP dilution:** on crowded stars, QLP `sap_flux` depths in S99-S103 read 0.60 to 0.99 of SPOC's
  crowding-corrected depths ([output](../results/benchmarks/qlp-dilution-2026-10-13.txt)). For a signal seen mainly
  in QLP sectors, LEO-Vetter's radius tests can read a planet too small
  ([0012](decisions/0012-leo-vetter-configuration.md)).
- **transit-diffImage's timing:** its bundled SPICE ephemeris ends on 2020-10-26, so for later sectors its in-transit
  window sits minutes off TESScut's barycentric times. On the pixel controls it moved at most 77 of a sector's 698
  in-transit cadences, below the limit of a fifth set before the check
  ([output](../results/triage/pixel-timing-2026-10-14.txt), [0012](decisions/0012-leo-vetter-configuration.md)).
- **The pixel rule's known miss:** TOI-1399.01, a nearby-eclipsing-binary false positive, passes the 15" rule at a
  best-quality offset of 11.63" ([output](../results/triage/pixel-controls-2026-10-16.txt),
  [0012](decisions/0012-leo-vetter-configuration.md)). TRICERATOPS fails it
  ([0032](decisions/0032-nearby-binary-triceratops.md)).
- **The pixel check's one sector:** the rule judges the best-quality sector's offset alone, and the quality measures
  how PRF-like the image is, not how much transit it holds ([0033](decisions/0033-second-list-decisions.md), item 5).
  On 296819076-1 the pass rests on S102, a timing-suspect sector vet-v3 leaves out, at 13.0" and quality 0.53, while
  S65 and S101, at 0.46 and 0.45, read 24.5" and 20.1" ([dossier](../results/vetting/296819076-1/dossier.md)). M3
  keeps the check frozen.
- **TRICERATOPS and nearby binaries:** TRICERATOPS reads TOI-1058.01 and TOI-1175.01, binaries 20" to 25" out,
  inconclusive (mean NFPP 0.0219 and 0.0341 in the controls rerun, between its bars; TOI-1175.01 also on a RUWE of
  1.48), so its NFPP fail is not a reliable kill there. The pixel check, which fails both, catches them. TOI-1175.01's
  NFPP read near 1 in a one-run test on its catalog ephemeris and 0.0341 in production on the density-prior fit's; the
  ephemeris is the likeliest cause, and it was not diagnosed ([0032](decisions/0032-nearby-binary-triceratops.md)).
- **TRICERATOPS's silent failures:** TRICERATOPS 1.1.0 can return numbers that mean nothing without an error. Without
  its Gaia field-star population it skips the DTP, DEB, DEBx2P, BTP, BEB and BEBx2P scenarios and says so only with
  `verbose=1`. It also carries on after a failed TESScut cutout, takes the next star as the target when the target has
  no light in the apertures, and still sets an FPP on NaN or infinite scenario evidence. The wrapper reads each as
  inconclusive ([0026](decisions/0026-triceratops.md)). It weighed the TIC's DUPLICATE and ARTIFACT rows as stars
  until [0036](decisions/0036-triceratops-tic-duplicates.md), which changed no outcome.
- **RUWE and TRICERATOPS's priors:** TRICERATOPS's priors don't condition on an unresolved companion, so a RUWE over
  1.4, or none, makes it inconclusive whatever its numbers ([0026](decisions/0026-triceratops.md)). 103312990-1 (RUWE
  6.21) can't pass under vet-v3, and its call says a pass also needs a recorded decision on how imaging clears that
  blocker ([call](../results/vetting/103312990-1/call.toml)). The field-star population is Gaia DR3's, not a TRILEGAL
  simulation, and TRICERATOPS fills a missing TIC mass, radius or Teff from photometry
  ([0026](decisions/0026-triceratops.md)); for a SPLIT neighbour that photometry is 2MASS's, blended over the split,
  which the TIC paper calls "most likely not reliable" ([0036](decisions/0036-triceratops-tic-duplicates.md)).
- **Possible hosts and TRICERATOPS's stars:** each possible host is matched to the nearest TRICERATOPS star, not one
  to one, so two hosts can match one TIC star ([0026](decisions/0026-triceratops.md)). In the published records, two
  Gaia DR3 hosts 44" out match TIC 399023436 for 399023421-1, and two 31" out match TIC 516066139 for 296819076-1
  (`hosts` in each `triceratops.json`). Both TRICERATOPS results are inconclusive on other grounds.
- **Depth checks across families:** `signal_present` asks whether a dip is there over every product family, while
  odd/even and sector depths pass when one family passes and none fails ([0023](decisions/0023-product-families.md)).
  A depth comparison can then pass on a family whose own dip is too weak to show, the case `signal_present` was added
  to guard ([0017](decisions/0017-signal-present-check.md)).
- **Held-out seasons across families:** a season whose predicted transits hold cadences of a family with no training
  cadences of its own is untestable, not missed, and one such cadence is enough. A dip present in one family and absent
  in the other is then not caught by the held-out check ([0023](decisions/0023-product-families.md)).
- **Masks at catalog ephemerides:** vet-v3 masks a catalogued object at the catalog's ephemeris
  ([0021](decisions/0021-vet-masks-search-kinds.md)), so a wrong catalog period leaves its transits in the light
  curve. TOI-4298.01 is listed at 722.26 d but repeats every 28.896 d, and one of its transits sits unmasked on
  146282666-1's epoch 290; masked at 28.896 d, the depth checks still pass (the review's F3,
  [dossier](../results/vetting/146282666-1/dossier.md)).
- **Catalog snapshot gaps:** the snapshot's SPOC S12 TCE table lacks SPOC's S12 TCE 01 on TIC 423100454 (14.2069 d),
  which MAST holds, so the second list shows no SPOC TCE for 423100454-1
  ([0033](decisions/0033-second-list-decisions.md)).
- **Secondaries away from phase 0.5:** vet-v3's secondary looks at phase 0.5 only; the dossier shows triage's
  LEO-Vetter ModShift result for any phase ([0028](decisions/0028-outcomes-and-calls.md)). On 370977908-1 ModShift
  found a 5.12 sigma dip at phase 0.487 (Fred 1.62), and the review found it, about as deep as the transit, in every
  orbit with data at that phase; only ModShift's red-noise scaling kept LEO-Vetter from flagging it. The signal is held
  as probably an eclipsing binary ([dossier](../results/vetting/370977908-1/dossier.md)).
- **The radius check near the grazing line:** on a fit near the grazing line the radius check turns on the fit's
  seed. On 48010903-1, PDCSAP-only reruns of vet-v3's fit failed it in 3 of 14 without its epoch 28 and in 6 of 8 with
  it (a refuter of the review's F2, [dossier](../results/vetting/48010903-1/dossier.md)); its call names shape and
  radius as the weaker grounds. vet-v3 is frozen in M3.
- **TESS's next looks:** each dossier lists the upcoming sectors tess-point places its star in, with the predicted
  windows. The sector dates are in `benchmarks/tess_sectors.csv`, read 2026-10-16, and future pointings are
  provisional ([0024](decisions/0024-density-prior-fit-and-windows.md)). tess-point 0.9.5.post1, whose pointing table
  ends at Sector 134, places three shortlisted stars and two promoted rows in no upcoming sector, as their dossiers'
  next looks show: [146282666-1](../results/vetting/146282666-1/dossier.md#next-tess-looks),
  [164767175-1](../results/vetting/164767175-1/dossier.md#next-tess-looks) and
  [441010857-1](../results/vetting/441010857-1/dossier.md#next-tess-looks), and
  [277774870-1](../results/vetting/277774870-1/dossier.md#next-tess-looks) and
  [370977908-1](../results/vetting/370977908-1/dossier.md#next-tess-looks). A passed signal there would have no TESS
  sector to preregister and no DDT ask; its route is decided if one passes (section 7,
  [0028](decisions/0028-outcomes-and-calls.md)). The DDT page
  [R2] takes a proposal "at least six weeks before the beginning of the sector", and later "up to two weeks before
  sector start ... under certain circumstances" (read for the M3 design on 2026-10-16), so each sector's normal DDT
  deadline is six weeks before its start in that file.
- **Slow or unstable services:** TESScut is slow and rate-limited [T25], so pixels run only on the few signals that
  reach them. MAST's download API documents no rate limit, so fetch uses 4 workers with retries
  ([0010](decisions/0010-fetch-route-and-qlp-timing.md)). The Gaia archive may be unstable before DR4; the targets
  stage retries each chunk and fails the run rather than write a partial join.
- **Gaia data licence:** Gaia DR3 data are distributed under CC BY-NC 3.0 IGO, not CC BY 4.0. The eclipsing-binary
  rows only drop null signals and fail novelty, and are not republished. The `ruwe` column of the published triage
  tables, M3's neighbour tables and the RUWE and possible hosts in its TRICERATOPS records are Gaia data, so they are
  exceptions to the CC BY 4.0 licence of `results/` and stay under ESA's terms.
  [results/README.md](../results/README.md) lists every one ([0025](decisions/0025-neighbours.md),
  [0026](decisions/0026-triceratops.md), [ACKNOWLEDGEMENTS.md](../ACKNOWLEDGEMENTS.md)).
- **Gaia DR4** is scheduled for December 2026, with epoch photometry for nearly all sources (ESA's DR4 page, section
  9). It will carry new values for the same stars the records hold Gaia DR3 values for: RUWE and any orbit for TIC
  103312990, G magnitudes for stars that lack one, epoch photometry of the stars that carry an NFPP. A read-only look
  comes first; none of it is used until a decision record says how, since DR4 is a new source (2026-11-02).
- **Fragile dependencies:** wotan is dormant and transit-diffImage is unpackaged. If either breaks on the pinned
  stack, the fallback is a decision-log entry, not a silent swap.
- **Leap seconds:** astropy's bundled leap-second table, which `uv.lock` fixes, expires on 2027-06-28. The conversions
  to and from UTC behind the sector edges and the windows' times keep to it offline and warn once it has expired, so
  a leap second announced after it would be missed: one second, beside windows whose widths run to minutes
  ([0024](decisions/0024-density-prior-fit-and-windows.md)).
- **Zenodo's edit window:** a deposit's owner can open an edit of its files within 30 days of publishing and must
  publish it within 45 days, and after that the files change only in duly justified cases
  ([facts.toml](../results/predictions/facts.toml), read 2026-10-28). A prediction is locked only for sectors that
  start 45 days or more after publishing. The package is made for a deposit by 2026-11-05; deposited later, its files
  are fixed later than the lock start it states, and an error found after they are fixed stays in the deposit
  ([0040](decisions/0040-predictions-for-held-signals.md)).
- **Held signals in public:** the DDT ask is public once sent, since the DDT page lists proposals and approved DDT
  observations have no proprietary period ([0039](decisions/0039-ddt-for-held-signals.md)), and the predictions
  package puts six held signals on record before any of them passes
  ([0040](decisions/0040-predictions-for-held-signals.md)). That stakes priority (44926986-1 was killed for being on
  eumemic's list first) and invites others to look, the only free route to the ground photometry they need. It also
  means a held signal can be scooped or dismissed in public.
- **Criteria decisions still open:** three decisions wait on outside evidence that no M4 or M5 step produced
  (section 7): how stars cleared by ground-based photometry leave TRICERATOPS's NFPP
  ([423100454-1's call](../results/vetting/423100454-1/call.toml)), how imaging clears the RUWE blocker
  ([103312990-1's call](../results/vetting/103312990-1/call.toml)), and how a pixel fail that measures a variable
  neighbour is treated ([0033](decisions/0033-second-list-decisions.md)). Each is to be decided on controls for every
  signal before any outside data are used; until then no held signal that needs one can pass.
- **Predictions that may stay untested:** four of the six predicted signals have training data only in the PDCSAP
  family, and TESS-SPOC's FFI light curves stop at S85, so only SPOC 2-min data can test their new season. None of the
  six stars is on the 2-min target lists read on 2026-10-27 ([facts.toml](../results/predictions/facts.toml)). The
  DDT office approved 241522065-1's proposal on 2026-11-15, and S112's final 2-min target list holds TIC 241522065
  (read 2026-11-28), so its season now has 2-min data coming
  ([approval.toml](../results/ddt/241522065-1/approval.toml)); the other five are on none of the lists read. A
  season with no data the test can use in a light curve fetched before 2027-12-31 stays untested
  ([0040](decisions/0040-predictions-for-held-signals.md), [0041](decisions/0041-revets-as-versions.md)).
- **RNAAS eligibility:** ExoFOP support answered on 2026-11-18; section 1.1 gives the answer and what follows from it.
- **LEO-Vetter past 40 d:** LEO-Vetter's paper requires three or more transits and capped its own search at 40 d
  [T49], and slice B's signals have few transits each. triage-b1's `rubble` of 0.5 drops a transit only when half or
  less of its fit window is on data (triage-v1's 0.75 dropped it at three quarters or less), so a planet with three
  transits doesn't fail `invalid_transits` when one has more than half its fit window on data
  ([0045](decisions/0045-slice-b-calibrated-values.md)), and triage's completeness measures what the tests cost:
  LEO-Vetter called 220 of the 421 recovered injections planet candidates, with secondary its most frequent
  false-positive fail (76) and `data_gapped` its most frequent false-alarm fail (39)
  ([summary.md](../results/benchmarks/20261215T212815Z-benchmark-triage-completeness-96f28cd-3892/summary.md)).
- **Long transits and the detrend window:** slice B's boxes run to 20 h, and search-b1's biweight window is 2.0 d
  against search-v2's 1.2 d; the calibration's trial at 3.0 d found fewer injections
  ([0045](decisions/0045-slice-b-calibrated-values.md)). A longer window leaves more of a star's variability in the
  light curve; the null and the injection run measure that cost, since both ran with it. `vet.py` takes its detrend
  from the search criteria file it's given, so M7 chooses the window vet-v3 reads; on the two long-period controls the
  outcomes were the same under both (section 7, M6).
- **Artefacts at long durations:** the artefact rule dropped 149,998 of the production search's 211,089 single dips
  ([provenance.json](../results/benchmarks/20261214T184706Z-longsearch-2de7331-3ff6/provenance.json)). A real transit
  that falls on a flagged time is lost with them; the injection run, which flags the same times, counts that loss in
  its completeness.
- **Real single dips in the null:** a scramble moves each orbit's cadences intact, so a star's real dips survive it as
  dips and can line up into a null group. The null group that sets the threshold traces back to its star's own
  transits: 69% of its in-transit cadences fall in the transits of a 49.41 d signal the unscrambled search finds on
  that star, and the maintainer let it stand ([0045](decisions/0045-slice-b-calibrated-values.md),
  [threshold.json](../results/benchmarks/20261214T184005Z-threshold-832fb64-532b/threshold.json)). As in slice A, a
  real signal the host exclusion misses can only raise the threshold, so the error is conservative.
- **Two-transit planets missed by design:** from 100 d up, more planets show exactly two transits than three or more
  (section 3), and slice B searches none of them for a pass. The two-transit lists publish the pairs at or above the
  threshold, without vetting.
- **Planets slice B misses:** the search found 0.212 of its injections and none below an expected SNR of 15 (section
  5.4). Two of its known long-period planets, NGTS-34 b and HD 22946 d, sit below the threshold, and HD 28109 d,
  whose transit times wander, was found only at three times its period, below the threshold too (section 5.6).
- **TESS's few next looks:** fewer than half the sample stars get any sector from 108 to 134, a median of 2 each
  (section 3), so a slice B signal's next transit may fall in no sector. vet-v3's held-out check needs two tested
  seasons (`src/tess_hunt/checks/holdout.py`), each with two training seasons that hold a transit
  (`min_training_seasons` in `criteria/vet-v3.toml`'s `[holdout]`), so a slice B signal with transits in fewer than
  three seasons can't pass it (section 7, M6).

## 9. Sources

Facts marked [R], [L] and [T] were fetched on 2026-10-08. The [L] and [T] numbers come from unpublished working notes,
which is why they have gaps; only the URLs listed here are the sources.

- [R1] Reddit thread "I think I found a planet nobody knew existed", and
  https://x.com/p_rabtsevich/status/2107803696058822742
- [R2] https://gist.github.com/MrBoostie/b7a34b9ec96fbfb37e8fd250ba6debba; preprint
  https://doi.org/10.5281/zenodo.22967456; predictions https://doi.org/10.5281/zenodo.23175179;
  https://tess.mit.edu/science/ddt/
- [R3] https://exofop.ipac.caltech.edu/tess/news.php
- [R4] https://exofop.ipac.caltech.edu/tess/candidate_help.php
- [R5] https://journals.aas.org/research-notes/
- [L1] https://archive.stsci.edu/tess/bulk_downloads/bulk_downloads_ffi-tp-lc-dv.html
- [L2] https://arxiv.org/abs/2103.12538
- [L3] https://archive.stsci.edu/hlsp/tess-spoc
- [L4] https://github.com/eumemic/exoplanets
- [L5] https://github.com/eumemic/exoplanets/blob/main/results_public/novelty_check.md
- [L6] MAST CAOM count query for TESS-SPOC products, 2026-10-08 (0 products for S86-S120)
- [L7] https://tess.mit.edu/qlp
- [L8] https://archive.stsci.edu/hlsp/qlp
- [L16] https://arxiv.org/abs/2603.22597 (RAVEN)
- [L24] https://arxiv.org/abs/2606.13789 (COUNTESS I)
- [L25] https://arxiv.org/abs/2310.17268 (duotransits)
- [L28] https://gist.github.com/MrBoostie/b7a34b9ec96fbfb37e8fd250ba6debba
- [L29] https://comdex4.github.io/tess-transit-hunter/findings.html
- [L30] https://tess.mit.edu/observations/sector-107/
- [L39] https://outerspace.stsci.edu/display/TESS/TESS+Holdings+Available+by+MAST+Service
- [T6] https://github.com/hippke/wotan
- [T10] https://github.com/mkunimoto/LEO-Vetter
- [T15] https://registry.opendata.aws/mast-tess/
- [T17] https://outerspace.stsci.edu/x/GAPvCw
- [T23] https://archive.stsci.edu/hlsp/qlp
- [T24] https://archive.stsci.edu/hlsp/tess-spoc
- [T25] https://mast.stsci.edu/tesscut/docs/getting_started.html
- [T27] https://mast.stsci.edu/api/v0/
- [T28] https://exofop.ipac.caltech.edu/tess/Introduction_to_ExoFOP_php_functions.php
- [T30] https://exoplanetarchive.ipac.caltech.edu/docs/TAP/usingTAP.html
- [T31] https://archive.stsci.edu/tess/bulk_downloads/bulk_downloads_tce.html
- [T32] https://github.com/nasa/ExoMiner/releases
- [T39] https://tess.mit.edu/followup/apply-join-tfop/
- [T40] https://archive.stsci.edu/publishing/mission-acknowledgements
- [T41] https://archive.stsci.edu/publishing/doi
- [T43] https://exofop.ipac.caltech.edu/tess/pcp.php
- [T44] https://about.zenodo.org/policies/
- [T45] https://help.zenodo.org/docs/deposit/manage-versions/
- [T48] https://arxiv.org/abs/2002.00691 (TRICERATOPS)
- [T49] https://arxiv.org/abs/2509.10619 (LEO-Vetter)
- [T] uv dependency resolution, run 2026-10-08

M4's facts were read on 2026-10-27 from the pages below, the M4 design's sources. The facts the repository states
from them are in [results/ddt/241522065-1/facts.toml](../results/ddt/241522065-1/facts.toml) and
[results/predictions/facts.toml](../results/predictions/facts.toml), each with its own source and read date.

- https://archive.stsci.edu/hlsp/qlp, https://archive.stsci.edu/hlsps/qlp/, https://archive.stsci.edu/hlsp/tess-spoc
- https://archive.stsci.edu/hlsp/tglc, https://archive.stsci.edu/hlsp/gsfc-eleanor-lite
- https://outerspace.stsci.edu/display/TESS/TESS+Holdings+Available+by+MAST+Service
- https://tess.mit.edu/observations/sector-110/ to sector-116/
- https://tess.mit.edu/public/target_lists/target_lists.html
- https://tess.mit.edu/science/ddt/ and its template
- https://tess.mit.edu/followup/apply-join-tfop/ (TFOP Charter and Publication Policy v21)
- https://exofop.ipac.caltech.edu/tess/candidate_help.php, https://exofop.ipac.caltech.edu/tess/news.php, and the
  target JSON for the ten held stars
- https://help.zenodo.org/docs/deposit/manage-files/
- DACE CHEOPS database (dace-query 3.0.2, public mode); https://archive-api.lco.global/frames/
- https://www.itelescope.net/telescope-rates-premium, /standard-plans, /pricing-premium

M5's facts were read on 2026-10-30 from the pages below, the M5 design's sources, and added here on 2026-11-02.

- https://exofop.ipac.caltech.edu/tess/news.php and https://exofop.ipac.caltech.edu/tess/candidate_help.php: the CTOI
  and RNAAS rules (section 1.1), unchanged
- https://joss.readthedocs.io/en/latest/submitting.html and https://joss.readthedocs.io/en/latest/policies.html:
  JOSS's six-month rule, its policy on generative AI and its ask that submissions show the human contributions
  (section 1.1)
- https://lco.global/sales/networktime/: LCO's network time prices (section 7)
- https://www.cosmos.esa.int/en/web/gaia/dr4: Gaia DR4's content, read from search results (section 8)
- MAST's QLP and TESS-SPOC HLSP directories and SPOC's bulk download scripts, read with curl (section 8)

M6's sources, from the M6 design and its build, added here on 2026-12-16.

- Hawthorn et al. 2024 [L25] and Montalto et al. 2020, https://arxiv.org/abs/2008.09832: published two-transit
  searches, single dips first (section 3)
- Cooke et al. 2021, https://arxiv.org/abs/2011.05832: TESS's two-transit periods (section 3)
- Kunimoto et al. 2025 [T49] and LEO-Vetter 1.2.0's code [T10]: three transits, the 40 d cap (sections 3 and 8)
- https://tess.mit.edu/science/ddt/: the DDT program's number, 105, read 2026-11-16 (section 4.1, publish)
- https://tess.mit.edu/public/target_lists/target_lists.html: S112's final 2-min target list, `all_targets_S112_v1.csv`,
  read 2026-11-28 (sections 4.1 and 8)
- The TESS DDT office's approval of 2026-11-15, an email, recorded in
  [results/ddt/241522065-1/approval.toml](../results/ddt/241522065-1/approval.toml)
- ExoFOP support's answer of 2026-11-18, an email, and [R4] (section 1.1)
