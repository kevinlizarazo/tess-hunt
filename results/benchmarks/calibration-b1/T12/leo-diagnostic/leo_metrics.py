"""Calibration diagnostic (Task 5 Step 4): LEO-Vetter's metrics and per-transit arrays for every recovered
injection and control a triage calibration judged, replayed exactly as calibration.py replays them, plus a
second judgement with the artefact rule's flagged bins also excluded from LEO-Vetter's input. Injections
and controls only. Usage: leo_metrics.py T12 TRIAGE_CRITERIA OUT_DIR"""

import json
import math
import sys
from argparse import Namespace
from pathlib import Path

import numpy as np
import pandas as pd

from tess_hunt import calibration, completeness, leo, longsearch, triage
from tess_hunt.config import load_criteria
from tess_hunt.pool import run_jobs

C = Path.home() / ".cache/tess-hunt/m6-scratch/calib"
SNAP_MASK = Path.home() / ".cache/tess-hunt/catalogs/2026-10-13"
ARRAYS = ("chases", "rubble", "SES", "redchi2")


def scalars(d: dict) -> dict:
    return {k: float(v) for k, v in d.items() if isinstance(v, (int, float, np.integer, np.floating))}


def artefact_mask(time, sector, art) -> np.ndarray:
    if art is None:
        return np.zeros(len(time), bool)
    out = np.zeros(len(time), bool)
    w = art["window"]
    for s in np.unique(sector):
        cam = art["cameras"].get(int(s), longsearch.UNPLACED)
        sel = sector == s
        for grid in longsearch.GRIDS:
            flagged = art["flagged"].get((grid, int(s), cam))
            if not flagged:
                continue
            idx = np.floor((time[sel] - longsearch._offset(grid, w)) / w).astype(int)
            out[np.flatnonzero(sel)[np.isin(idx, list(flagged))]] = True
    return out


def describe(res) -> dict:
    result, outcome, tlc = res
    out = {"outcome": str(result.outcome), "disposition": result.evidence.get("disposition"),
           "fa_failed": outcome.fa_failed if outcome else [], "fp_failed": outcome.fp_failed if outcome else [],
           "unknown": outcome.unknown if outcome else []}
    if tlc is not None:
        out["metrics"] = scalars(tlc.metrics)
        for a in ARRAYS:
            out[a] = [float(x) for x in getattr(tlc, a, [])]
        out["tran_epochs"] = [int(x) for x in getattr(tlc, "tran_epochs", [])]
    return out


def patched(module, job: dict, call):
    """Runs call() with module.judge_flux recording both judgements."""
    seen = {}
    orig = module.judge_flux

    def wrapped(lc, star, eph, others, known, crit_detrend, crit_triage):
        res = orig(lc, star, eph, others, known, crit_detrend, crit_triage)
        seen["base"] = describe(res)
        art = job.get("artefacts")
        exclude = triage.known_mask(lc.time, known, crit_detrend["known_mask_width"])
        exclude |= artefact_mask(lc.time, lc.sector, art)
        seen["n_art_cadences"] = int(artefact_mask(lc.time, lc.sector, art).sum())
        try:
            seen["noart"] = describe(leo.leo_flux(lc, star, eph, others, exclude, crit_detrend, crit_triage))
        except Exception as exc:
            seen["noart"] = {"outcome": f"raised {type(exc).__name__}: {exc}"}
        return res

    module.judge_flux = wrapped
    try:
        out = call()
    finally:
        module.judge_flux = orig
    return out, seen


def inj_job(job: dict) -> dict:
    out, seen = patched(completeness, job, lambda: completeness.replay_job(job))
    return {"kind": "injection", "tic": int(job["row"]["tic"]), "injection": int(job["row"]["injection"]),
            "inj_period": float(job["row"]["inj_period"]), "expected_snr": float(job["row"]["expected_snr"]),
            "replay": out.get("replay"), **seen}


def ctl_job(job: dict) -> dict:
    out, seen = patched(calibration, job, lambda: calibration.control_job(job))
    return {"kind": "control", "toi": job["toi"], "tic": job["tic"], "period": float(job["signal"]["period"]), **seen}


if __name__ == "__main__":
    trial, crit_triage_path, out_dir = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = {l.split()[0]: l.split()[1] for l in (C / "trials" / trial / "trial.txt").read_text().splitlines()
             if l.split() and l.split()[0] in ("inject", "controls")}
    crit_triage = load_criteria(crit_triage_path)
    args = Namespace(inject_run=Path(lines["inject"]), targets=C / "targets_inject.parquet", mask_catalogs=SNAP_MASK,
                     controls_run=Path(lines["controls"]), control_targets=C / "targets_controls.parquet", workers=16)
    inj = calibration.Injections.open(args)
    ctl = calibration.Controls.open(args, crit_triage)
    captured = {}
    completeness.run_jobs = lambda fn, jobs, workers: captured.setdefault("jobs", jobs)
    completeness._replays(inj.recovered, pd.read_parquet(args.targets).set_index("tic"), SNAP_MASK, inj.crit,
                          crit_triage, inj.level, inj.continue_sde, inj.artefacts, 16)
    jobs = captured["jobs"]
    window = inj.crit["artefacts"]["artefact_window_days"]
    flagged = longsearch.flagged_bins(inj.artefacts, window)
    placed = longsearch.cameras([triage._star(ctl.stars, int(j["tic"])) for j in ctl.jobs])
    for j in ctl.jobs:
        j["artefacts"] = {"flagged": flagged, "cameras": placed.get(int(j["tic"]), {}), "window": window}
    results = run_jobs(inj_job, jobs, 16) + run_jobs(ctl_job, ctl.jobs, 8)
    with open(out_dir / "leo_metrics.json", "w") as f:
        json.dump(results, f, default=float)
    print(len(results), "rows ->", out_dir / "leo_metrics.json")
