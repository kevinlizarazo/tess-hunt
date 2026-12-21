# Test fixtures

Two public light curves of Pi Mensae (TIC 261136679), TESS Sector 1, downloaded unchanged from the public TESS
bucket on AWS (`s3://stpubdata`).

| File | Product | License | DOI | Cite |
|---|---|---|---|---|
| `hlsp_qlp_tess_ffi_s0001-0000000261136679_tess_v01_llc.fits` | QLP | CC BY 4.0 | 10.17909/t9-r086-e880 | Huang et al. 2020a, 2020b |
| `hlsp_tess-spoc_tess_phot_0000000261136679-s0001_tess_v1_lc.fits` | TESS-SPOC | CC BY 4.0 | 10.17909/t9-wpz1-8s54 | Caldwell et al. 2020 |

`m4-refactor/holdout.json` and `m4-refactor/vet.json` hold the held-out check's evidence and vet's report on the
synthetic light curves of `test_holdout.py` and `test_vet.py` (vet's fit stopped before sampling), written by the code
as it stood before M4 lifted vet's light-curve preparation and the held-out judgement out of their functions. The
tests compare to them, so a change to either output fails.

`m6-longsearch/bls-injections.csv` holds `benchmark.injection_job`'s rows for two injections into a synthetic star
with the `bls30` and `bls10` engines (`test_benchmark.py`'s `test_bls_engines_unchanged`), written by the code at
4088f38, before M6 taught the benchmark slice B's `dips` engine. The run time and the light curve's sha256 are left
out: neither is reproducible.

`m6-triage/slice-a/` holds a slice A triage run's CSVs, summary, evidence, file names, provenance keys and summary
counts on `test_triage.py`'s fixture with sector 98 timing-suspect (`test_slice_a_triage_outputs_unchanged`), written
by the code at fa9a63f, before triage learned slice B's two-transit list, trusted dips and names. The run id in the
summary reads `RUN_ID`.
