"""Why LEO-Vetter's flux tests fail planets injected into slice A, and what a change to triage-v1's
`[leo_metrics]` would do to them (decision 0046).

Every injection the triage completeness run judged is planted and searched again as that run did it
(completeness.replay_job) and judged by LEO-Vetter as triage judges a signal. The script stops unless
every replay matches the inject run's search and gives the verdict and failed tests the run's
rows.csv records. For each judgement it keeps LEO-Vetter's metrics and, per transit, the epoch, its
parity, the cadence, product and sector, and the box depth with its weights. Each injection is judged
again with the signal's transits held out of the re-detrend over 1.0 and 1.5 durations instead of
triage-v1's 2.0; the ones LEO-Vetter did not pass also over 4.0 durations and at their injected
ephemeris. The known-planet controls the production search recovered are judged the same ways, on
the signal the search matched to them. A negative control plants an eclipsing binary at twice each
of the first injections' periods, with odd and even eclipses of unequal depth, and judges it at the
injected ephemeris under each held-out width. Nothing runs on the sample's own signals.

The replay takes about four hours on six workers; --raw keeps every judgement, and --from-raw writes
the output from such a file without replaying. From the repository root:
    uv run python benchmarks/leo_look.py results/benchmarks/<triage completeness run> --workers 6 \
        --raw RAW.json --out results/benchmarks/leo-look-<date>.md
"""

import os

# One thread a worker: the pool supplies the parallelism, and a fixed thread count keeps the fits'
# floating point the same from run to run.
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMBA_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
import textwrap  # noqa: E402
import tomllib  # noqa: E402
from collections import Counter  # noqa: E402
from importlib import metadata  # noqa: E402
from pathlib import Path  # noqa: E402

import leo_vetter  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import wotan  # noqa: E402

from tess_hunt import completeness, leo  # noqa: E402
from tess_hunt.calibration import neighbours  # noqa: E402
from tess_hunt.catalogs import known_ephemerides, load_known, snapshot_inputs  # noqa: E402
from tess_hunt.config import data_dir, lc_dir, load_criteria, runs_dir  # noqa: E402
from tess_hunt.ephemeris import Ephemeris  # noqa: E402
from tess_hunt.lightcurve import LightCurve  # noqa: E402
from tess_hunt.pool import run_jobs  # noqa: E402
from tess_hunt.provenance import repo_root, sha256_file  # noqa: E402
from tess_hunt.threshold import check_leo_code, check_light_curves, leo_wrappers  # noqa: E402
from tess_hunt.transit import light_curve  # noqa: E402
from tess_hunt.triage import _eph, _star, judge_flux  # noqa: E402

LEO_VETTER = "1.2.0"
# Held-out widths, in transit durations, every injection and control is judged at besides
# triage-v1's own; the injections LEO-Vetter did not pass are also judged at the wider DIAGNOSTIC.
HOLD_OUTS = (1.0, 1.5)
DIAGNOSTIC = 4.0
# The eclipsing-binary control: the even eclipse's depth over the odd one's, on the first EB_STARS
# judged injections in (tic, injection) order.
EB_RATIOS = (0.9, 0.7)
EB_STARS = 60


def _resolved(argv: list[str], flag: str) -> Path:
    return Path(argv[argv.index(flag) + 1].replace("$TESS_HUNT_DATA", str(data_dir())))


def _checked(path: Path, sha256: str, what: str) -> Path:
    if sha256_file(path) != sha256:
        raise SystemExit(f"{path.name} is not the {what}")
    return path


def locked(text: str) -> dict[str, str]:
    """Each package's locked version in a uv.lock."""
    return {p["name"]: p.get("version", "") for p in tomllib.loads(text).get("package", [])}


def lock_changes(then: str, now: str) -> list[str]:
    """The packages a run's uv.lock held that the current one drops or locks at another version;
    packages added since cannot change what the run imported."""
    before, after = locked(then), locked(now)
    return sorted(
        f"{name} {version} -> {after.get(name, 'gone')}"
        for name, version in before.items()
        if after.get(name) != version
    )


def held(crit_triage: dict, hold: float) -> dict:
    return {
        **crit_triage,
        "leo_metrics": {**crit_triage["leo_metrics"], "hold_out_durations": hold},
    }


def _scalars(metrics: dict) -> dict:
    return {
        k: float(v)
        for k, v in metrics.items()
        if isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool)
    }


def facts(lc: LightCurve, done) -> dict:
    """One LEO-Vetter judgement: its verdict and metrics, and per transit what the output reads."""
    result, outcome, tlc = done
    out = {
        "outcome": str(result.outcome),
        "disposition": result.evidence.get("disposition"),
        "fa_failed": list(outcome.fa_failed) if outcome else [],
        "fp_failed": list(outcome.fp_failed) if outcome else [],
        "unknown": list(outcome.unknown) if outcome else [],
    }
    if tlc is None:
        return out
    # LEO-Vetter's cadences are the re-detrended light curve's, a subset of lc's in the same times.
    order = np.argsort(lc.time, kind="stable")
    at = order[np.searchsorted(lc.time, tlc.time, sorter=order)]
    if not np.array_equal(lc.time[at], tlc.time):
        raise ValueError("LEO-Vetter's cadences are not the light curve's")
    sector = lc.sector[at]
    exposure = lc.exposure_days()[at]
    weight = 1.0 / tlc.flux_err**2
    transits = []
    for i, epoch in enumerate(tlc.tran_epochs):
        inside = tlc.in_tran & (tlc.epochs == epoch)
        s = int(sector[inside][0])
        transits.append(
            {
                "epoch": int(epoch),
                # LEO-Vetter's odd transits are those at an even number of periods from its epoch.
                "odd": int(epoch) % 2 == 0,
                "n_in": int(inside.sum()),
                "sum_w": float(weight[inside].sum()),
                "sum_wf": float((weight * tlc.flux)[inside].sum()),
                "exposure_min": float(np.round(np.median(exposure[inside]) * 1440.0, 3)),
                "sector": s,
                "provenance": str(lc.sources[str(s)].get("provenance", "")),
                "SES": float(tlc.SES[i]),
                "rubble": float(tlc.rubble[i]),
                "chases": float(tlc.chases[i]),
                "redchi2": float(tlc.redchi2[i]),
            }
        )
    return out | {"metrics": _scalars(tlc.metrics), "transits": transits}


def _judged(lc, star, eph, others, known, crit_detrend, crit_triage) -> dict:
    return facts(lc, judge_flux(lc, star, eph, others, known, crit_detrend, crit_triage))


def _variants(lc, star, eph, truth, others, known, crit_detrend, crit_triage, diagnose) -> dict:
    out = {}
    for hold in HOLD_OUTS + ((DIAGNOSTIC,) if diagnose else ()):
        args = (lc, star, eph, others, known, crit_detrend, held(crit_triage, hold))
        out[f"hold {hold:g}"] = _judged(*args)
    if diagnose:
        out["truth"] = _judged(lc, star, truth, others, known, crit_detrend, crit_triage)
    return out


def injection_job(job: dict) -> dict:
    """completeness.replay_job on one injection, with its LEO-Vetter judgement kept and repeated
    under the other held-out widths."""
    row = job["row"]
    truth = Ephemeris(float(row["inj_period"]), float(row["inj_t0"]), float(row["inj_duration"]))
    seen = {}

    def judge(lc, star, eph, others, known, crit_detrend, crit_triage, artefacts=None):
        done = judge_flux(lc, star, eph, others, known, crit_detrend, crit_triage, artefacts)
        seen["base"] = facts(lc, done)
        seen.update(
            _variants(
                lc, star, eph, truth, others, known, crit_detrend, crit_triage, job["diagnose"]
            )
        )
        seen["n_others"] = len(others)
        return done

    # replay_job keeps only the verdict; judging through it keeps its search, its other signals and
    # its check that the search is the inject run's.
    original = completeness.judge_flux
    completeness.judge_flux = judge
    try:
        replayed = completeness.replay_job(job)
    finally:
        completeness.judge_flux = original
    keep = ("replay", "replay_reason", "period", "t0", "duration", "leo_flux", "fa_failed")
    keep += ("fp_failed", "unknown")
    return (
        {"tic": int(row["tic"]), "injection": int(row["injection"])}
        | {k: replayed.get(k) for k in keep}
        | seen
    )


def control_job(job: dict) -> dict:
    """One recovered control's matched signal, judged as calibration.control_job judges it."""
    lc = LightCurve.load(lc_dir() / f"{job['tic']}.npz")
    eph, others = _eph(job["signal"]), [_eph(o) for o in job["others"]]
    args = (job["star"], eph, others, job["known"], job["detrend"], job["triage"])
    seen = {"base": _judged(lc, *args)}
    seen |= _variants(
        lc,
        job["star"],
        eph,
        job["catalog"],
        others,
        job["known"],
        job["detrend"],
        job["triage"],
        True,
    )
    return {"toi": job["toi"], "tic": job["tic"], "period": job["signal"]["period"]} | seen


def eclipsing_binary(lc: LightCurve, row: dict, ratio: float, u: tuple[float, float]) -> LightCurve:
    """`lc` with an eclipsing binary at twice the injection's period: the injected transit at even
    epochs and, at odd epochs, one whose depth is `ratio` times it, each lasting as the injection
    does."""
    period, t0 = float(row["inj_period"]), float(row["inj_t0"])
    rp, a, b = float(row["inj_rp_rs"]), float(row["inj_a_rs"]), float(row["inj_b"])
    exposure = lc.exposure_days()
    # Twice the period over twice the scaled distance keeps each eclipse's duration.
    odd = light_curve(lc.time, exposure, t0, 2 * period, rp, 2 * a, b, *u)
    even = light_curve(
        lc.time, exposure, t0 + period, 2 * period, rp * np.sqrt(ratio), 2 * a, b, *u
    )
    return LightCurve(lc.tic, lc.time, lc.flux * odd * even, lc.flux_err, lc.sector, lc.sources)


def eb_job(job: dict) -> dict:
    row = job["row"]
    lc = LightCurve.load(lc_dir() / f"{int(row['tic'])}.npz")
    planted = eclipsing_binary(lc, row, job["ratio"], job["u"])
    eph = Ephemeris(float(row["inj_period"]), float(row["inj_t0"]), float(row["inj_duration"]))
    args = (planted, job["star"], eph, [], job["known"], job["detrend"])
    out = {"tic": int(row["tic"]), "injection": int(row["injection"]), "ratio": job["ratio"]}
    out["base"] = _judged(*args, job["triage"])
    for hold in HOLD_OUTS:
        out[f"hold {hold:g}"] = _judged(*args, held(job["triage"], hold))
    return out


def load_inputs(run: Path, workers: int) -> dict:
    """The triage completeness run's inputs, each refused unless it is the file the run read."""
    provenance = completeness._finished(run, "benchmark-triage-completeness")
    argv = provenance["argv"]
    crit = {}
    for entry in provenance["criteria"]:
        loaded = load_criteria(entry["file"])
        if loaded.sha256 != entry["sha256"]:
            raise SystemExit(f"{entry['file']} has changed since {provenance['run_id']}")
        crit[Path(entry["file"]).stem] = loaded
    crit_search, crit_triage = crit["search-v2"], crit["triage-v1"]
    inputs = provenance["inputs"]
    inject_dir = _resolved(argv, "--inject-run")
    _checked(inject_dir / "injections.csv", inputs["injections"]["sha256"], "injections file")
    targets = _checked(_resolved(argv, "--targets"), inputs["targets"]["sha256"], "targets file")
    masks = _resolved(argv, "--mask-catalogs")
    for name, path in snapshot_inputs(masks).items():
        _checked(path, inputs[f"mask_{name}"]["sha256"], f"mask snapshot's {name}")
    root = repo_root()
    commit = provenance["git"]["commit"]
    then = subprocess.run(
        ["git", "show", f"{commit}:uv.lock"], cwd=root, capture_output=True, text=True, check=True
    ).stdout
    changed = lock_changes(then, (root / "uv.lock").read_text())
    leo_code = [
        p
        for p in check_leo_code(provenance, root, *leo_wrappers(provenance, root, crit_triage))
        if not p.startswith("uv.lock")
    ]
    if changed or leo_code or metadata.version("leo-vetter") != LEO_VETTER:
        raise SystemExit(f"LEO-Vetter would not judge as in {run.name}: {changed + leo_code}")
    triaged = completeness._finished(runs_dir() / provenance["triage_run"], "triage")
    search_dir = _resolved(triaged["argv"], "--search")
    search = completeness._finished(search_dir, "search")
    control_targets = _checked(
        _resolved(search["argv"], "--control-targets"),
        search["inputs"]["control_targets"]["sha256"],
        "control targets file",
    )
    _, recovered = completeness._recovered(inject_dir, workers)
    return {
        "provenance": provenance,
        "crit_search": crit_search,
        "crit_triage": crit_triage,
        "level": float(provenance["threshold"]["value"]),
        "rows": pd.read_csv(run / "rows.csv", float_precision="round_trip"),
        "recovered": recovered,
        "stars": pd.read_parquet(targets).set_index("tic"),
        "known": load_known(masks),
        "search_dir": search_dir,
        "control_stars": pd.read_parquet(control_targets).set_index("tic"),
        "lock_added": sorted(set(locked((root / "uv.lock").read_text())) - set(locked(then))),
    }


def injection_jobs(i: dict) -> list[dict]:
    """replay_job's jobs as completeness._replays builds them for a slice A run (no artefact bins)."""
    crit_search, level = i["crit_search"], i["level"]
    detrend_cfg = crit_search["detrend"]
    crit = {**crit_search.values, "search": {**crit_search["search"], "continue_sde": level}}
    verdicts = i["rows"].set_index(["tic", "injection"])["leo_flux"]
    jobs = []
    for row in i["recovered"].sort_values(["tic", "injection"]).to_dict("records"):
        tic = int(row["tic"])
        jobs.append(
            {
                "row": row,
                "star": _star(i["stars"], tic),
                "known": known_ephemerides(
                    i["known"],
                    tic,
                    detrend_cfg["fallback_duration_days"],
                    tuple(detrend_cfg["mask_sources"]),
                ),
                "criteria": crit,
                "triage": i["crit_triage"].values,
                "level": level,
                "leo_artefacts": None,
                "diagnose": verdicts.loc[(tic, int(row["injection"]))] != "pass",
            }
        )
    return jobs


def control_jobs(i: dict, workers: int) -> list[dict]:
    """The controls the production search recovered, on the signal it matched to each."""
    search_dir, level = i["search_dir"], i["level"]
    table = pd.read_csv(
        search_dir / "controls.csv", dtype={"toi": str}, float_precision="round_trip"
    )
    control = [("control", "==", True)]
    signals = pd.read_parquet(search_dir / "signals.parquet", filters=control)
    hosts = pd.read_parquet(search_dir / "stars.parquet", filters=control)
    recovered = table[table["recovered"].astype(bool)]
    check_light_curves(
        hosts.assign(control=False), sorted({int(t) for t in recovered["tic"]}), workers, "search"
    )
    planets = pd.read_csv(repo_root() / "benchmarks" / "known_planets.csv", dtype={"toi": str})
    planets = planets.set_index("toi")
    jobs = []
    for r in recovered.to_dict("records"):
        tic, rank = int(r["tic"]), int(r["rank"])
        own = signals[signals["tic"] == tic]
        p = planets.loc[r["toi"]]
        jobs.append(
            {
                "toi": r["toi"],
                "tic": tic,
                "signal": own[own["rank"] == rank].iloc[0].to_dict(),
                "others": own[(own["rank"] != rank) & (own["sde"] >= level)].to_dict("records"),
                "known": neighbours(i["known"], tic, float(r["period"]), i["crit_search"]),
                "catalog": Ephemeris(float(p["period"]), float(p["t0"]), float(p["duration"])),
                "star": _star(i["control_stars"], tic),
                "detrend": i["crit_search"]["detrend"],
                "triage": i["crit_triage"].values,
            }
        )
    return jobs


def eb_jobs(i: dict) -> list[dict]:
    crit_search = i["crit_search"]
    detrend_cfg = crit_search["detrend"]
    bench = crit_search["benchmark"]
    rows = i["recovered"].sort_values(["tic", "injection"]).head(EB_STARS).to_dict("records")
    return [
        {
            "row": row,
            "ratio": ratio,
            "u": (bench["inject_u1"], bench["inject_u2"]),
            "star": _star(i["stars"], int(row["tic"])),
            "known": known_ephemerides(
                i["known"],
                int(row["tic"]),
                detrend_cfg["fallback_duration_days"],
                tuple(detrend_cfg["mask_sources"]),
            ),
            "detrend": detrend_cfg,
            "triage": i["crit_triage"].values,
        }
        for ratio in EB_RATIOS
        for row in rows
    ]


def replay(run: Path, workers: int) -> dict:
    i = load_inputs(run, workers)
    injections = run_jobs(injection_job, injection_jobs(i), workers)
    controls = run_jobs(control_job, control_jobs(i, workers), workers)
    binaries = run_jobs(eb_job, eb_jobs(i), workers)
    p = i["provenance"]
    return {
        "run_id": p["run_id"],
        "inputs": {
            "commit": p["git"]["commit"],
            "inject_run": p["inject_run"],
            "triage_run": p["triage_run"],
            "search_run": i["search_dir"].name,
            "threshold_run": p["threshold"]["run_id"],
            "level": i["level"],
            "criteria": p["criteria"],
            "lock_added": i["lock_added"],
            "detrend_window_days": i["crit_search"]["detrend"]["window_days"],
            "hold_out_durations": i["crit_triage"]["leo_metrics"]["hold_out_durations"],
            "leo_metrics_rubble": i["crit_triage"]["leo_metrics"]["rubble"],
            "leo": dict(i["crit_triage"]["leo"]),
        },
        "rows": i["rows"].to_dict("records"),
        "injections": injections,
        "controls": controls,
        "binaries": binaries,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", type=Path, help="the published triage completeness run directory")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--raw", type=Path, help="where to keep every judgement")
    parser.add_argument("--from-raw", type=Path, help="write the output from an earlier --raw")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.from_raw:
        raw = json.loads(args.from_raw.read_text())
    else:
        raw = replay(args.run, args.workers)
        if args.raw:
            args.raw.write_text(json.dumps(raw, sort_keys=True, default=float))
    check_replay(raw)
    args.out.write_text(report(raw))
    return 0


VERDICTS = {"PC": "pass", "FA": "fail", "FP": "fail", None: "inconclusive"}
# Period bins as triage completeness's tables (benchmark.PERIOD_EDGES).
PERIOD_BINS = [(1, 2), (2, 4), (4, 8), (8, 16), (16, 40)]
LONG = (16, 40)
# A transit with more of its fit window on data than this counts as whole in the depth scatter.
WHOLE = 0.9
CHI2_1_MEDIAN = 0.45493642311957283
FAMILIES = {"SPOC": "pdcsap", "TESS-SPOC": "pdcsap", "QLP": "qlp"}
# triage-v1's [leo_metrics] chases and redchi2, which recompute_MES also reads; report() checks them
# by giving every verdict LEO-Vetter gave from triage-v1's rubble.
CHASES, REDCHI2 = 0.01, 5.0
# The lines the cause rests on: package, file, first and last line, what they do. LEO-Vetter's
# and wotan's are read from the installed packages, ours from the repository.
CODE = [
    ("leo_vetter", "thresholds.py", 142, 153, "odd_even: its comparisons, fixed at 3 and 10"),
    ("leo_vetter", "main.py", 26, 29, "the odd and even transits' cadences"),
    ("leo_vetter", "oddeven.py", 8, 39, "the box depths per parity, their errors and difference"),
    ("leo_vetter", "main.py", 144, 159, "sig_w and sig_r, from the cadences out of transit"),
    ("leo_vetter", "individual.py", 60, 69, "each transit's depth and error"),
    ("leo_vetter", "individual.py", 82, 87, "rubble: the share of a transit's fit window on data"),
    ("leo_vetter", "individual.py", 119, 143, "the only place rubble drops a transit"),
    (
        "leo_vetter",
        "fits.py",
        36,
        42,
        "the trapezoid fit starts from the search's period, free to move 10%",
    ),
    ("leo_vetter", "oddeven.py", 54, 65, "the odd and even trapezoid fits hold the period fixed"),
    ("leo_vetter", "oddeven.py", 139, 142, "as do the odd and even transit-model fits"),
    ("leo_vetter", "thresholds.py", 170, 189, "secondary, with Fred > 1.8 fixed in MS4"),
    ("leo_vetter", "modshift.py", 47, 53, "Fred"),
    ("leo_vetter", "parameters.py", 45, 46, "the albedo a secondary implies"),
    (
        "tess_hunt",
        "leo.py",
        190,
        193,
        "the re-detrend holds the signal's transits out of the trend",
    ),
    ("tess_hunt", "ephemeris.py", 22, 23, "over hold_out_durations times the duration"),
    ("tess_hunt", "detrend.py", 24, 31, "held-out cadences are kept but left out of the trend"),
    (
        "wotan",
        "slider.py",
        52,
        61,
        "the trend at a cadence is the location of the unmasked cadences around it",
    ),
]
# A secondary this many transit durations or more from the primary is not the injected planet's.
FAR = 10
# An expected SNR above which a few percent between transits exceeds LEO-Vetter's errors.
BRIGHT = 300


def has_partial(judged: dict) -> bool:
    """Whether a judgement has a transit cut by a gap."""
    return any(t["rubble"] <= WHOLE for t in judged["transits"])


def dropped_below_three(judged: dict, rubble: float) -> bool:
    """Whether recompute_MES's rubble drop leaves a judgement fewer than three transits."""
    return (
        "metrics" in judged
        and any(t["rubble"] <= rubble for t in judged["transits"])
        and judged["metrics"]["new_N_transit"] < 3
    )


def median_transits(xs: list[dict]) -> float:
    return float(
        np.median([x["base"]["metrics"]["N_transit"] for x in xs if "metrics" in x["base"]])
    )


def split_deviations(
    look: "Look", key: str, partial: bool, short: bool
) -> list[tuple[float, float]]:
    """Each transit's deviation from its signal's whole transits (deviations()), for the transits
    cut by a gap or not (`partial`) whose own window is cut short or not (`short`)."""
    return [
        (z, rel)
        for x in look.items
        for t, (rubble, z, rel) in zip(x[key].get("transits", []), deviations(x[key]), strict=False)
        if (rubble <= WHOLE) == partial and cut_short(t, float(x["row"]["duration"])) == short
    ]


def chi_scatter(dev: list[tuple[float, float]]) -> float | None:
    """The median squared deviation in LEO-Vetter's errors over a chi-square's median."""
    return float(np.median([z * z for z, _ in dev])) / CHI2_1_MEDIAN if dev else None


def box_trade(look: "Look", depth_failed: list[dict], cut: float) -> dict:
    """The box test from the transits above `cut` alone: the depth failures it brings to 3 or
    below, those it leaves without a parity, the passed injections it takes from 3 or below to
    above 3, those it leaves without a parity, and how many passed are above 3 with it in all."""
    fixed = [(x, box_sig_dep(x["base"], cut)) for x in depth_failed]
    judged = [x["base"] for x in look.passed if "metrics" in x["base"]]
    after = [(box_sig_dep(j, cut), j["metrics"]["sig_dep"]) for j in judged]
    return {
        "cleared": [x for x, v in fixed if v <= 3],
        "parity lost": [x for x, v in fixed if not np.isfinite(v)],
        "rose": sum(v > 3 and not before > 3 for v, before in after),
        "passed parity lost": sum(not np.isfinite(v) for v, _ in after),
        "above": sum(v > 3 for v, _ in after),
        "judged": len(judged),
    }


def odd_even_branch(m: dict) -> str:
    """Which of odd_even's comparisons (thresholds.py 142-153) fail a signal."""
    depth = m["sig_dep"] > 3 and (m["trap_sig_dep"] > 3 or m["transit_sig_dep"] > 3)
    epoch = m["trap_sig_epo"] > 10 or m["transit_sig_epo"] > 10
    return "depth and epoch" if depth and epoch else "depth" if depth else "epoch"


def apart(m: dict) -> float:
    """The secondary's distance from the primary, in transit durations."""
    phase = abs(m["phs_sec"] - m["phs_pri"]) % 1
    return min(phase, 1 - phase) / m["qtran"]


def outcome_of(disposition) -> str:
    return VERDICTS[disposition]


def listed(value) -> list[str]:
    """A rows.csv list of tests, empty for an empty cell."""
    if not isinstance(value, str):
        return []
    return [t.split(":")[0] for t in value.split(", ") if t]


def check_replay(raw: dict) -> None:
    """Stops unless every injection was replayed and judged as rows.csv records."""
    rows = {(int(r["tic"]), int(r["injection"])): r for r in raw["rows"] if r["replay"] == "ok"}
    if len(rows) != len(raw["injections"]):
        raise SystemExit(f"{len(raw['injections'])} replays for {len(rows)} judged injections")
    for x in raw["injections"]:
        r = rows[(x["tic"], x["injection"])]
        same = x["replay"] == "ok" and x["leo_flux"] == r["leo_flux"]
        same &= all(listed(x[k]) == listed(r[k]) for k in ("fa_failed", "fp_failed", "unknown"))
        same &= x.get("base", {}).get("outcome") == r["leo_flux"]
        if not same:
            raise SystemExit(
                f"TIC {x['tic']} injection {x['injection']} was not judged as rows.csv"
            )


def fmt(value, digits: int = 2) -> str:
    if value is None or not np.isfinite(value):
        return "nan"
    return f"{value:.{digits}f}"


def table(header: list[str], rows: list[list]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]


def depths(judged: dict) -> np.ndarray:
    m = judged["metrics"]
    return np.array([m["zpt"] - t["sum_wf"] / t["sum_w"] for t in judged["transits"]])


def depth_scatter(judged: dict) -> float:
    """How the whole transits' depths scatter about their weighted mean, in LEO-Vetter's own
    per-transit errors (individual.py): the median squared deviation over a chi-square's median, 1
    when they scatter as those errors say. NaN with fewer than three whole transits."""
    if "metrics" not in judged:
        return np.nan
    m, transits = judged["metrics"], judged["transits"]
    whole = np.array([t["rubble"] > WHOLE for t in transits], dtype=bool)
    if whole.sum() < 3:
        return np.nan
    n_in = np.array([t["n_in"] for t in transits])[whole]
    err = np.sqrt(m["sig_w"] ** 2 / n_in + m["sig_r"] ** 2)
    d = depths(judged)[whole]
    w = 1.0 / err**2
    z = (d - np.sum(w * d) / np.sum(w)) / err
    return float(np.median(z**2) / CHI2_1_MEDIAN)


def deviations(judged: dict) -> list[tuple[float, float, float]]:
    """Each transit's rubble, and its depth's deviation from the mean of the signal's whole
    transits, in its LEO-Vetter error (individual.py) and as a share of that mean. Empty with fewer
    than two whole transits."""
    if "metrics" not in judged:
        return []
    m, transits = judged["metrics"], judged["transits"]
    whole = [t for t in transits if t["rubble"] > WHOLE]
    if len(whole) < 2:
        return []
    mean = m["zpt"] - sum(t["sum_wf"] for t in whole) / sum(t["sum_w"] for t in whole)
    out = []
    for t, d in zip(transits, depths(judged), strict=True):
        err = np.sqrt(m["sig_w"] ** 2 / t["n_in"] + m["sig_r"] ** 2)
        out.append((t["rubble"], float((d - mean) / err), float((d - mean) / mean)))
    return out


def cut_short(transit: dict, duration: float) -> bool:
    """Whether a transit misses cadences inside its own window, the search's duration: more than
    one fewer than the duration holds at its exposure."""
    return transit["n_in"] < duration * 1440.0 / transit["exposure_min"] - 1


def box_sig_dep(judged: dict, rubble: float | None = None) -> float:
    """oddeven.py's box sig_dep (lines 14-39) from the transits with more than `rubble` of their fit
    window on data, or from all of them: each parity's depth from its in-transit sums, its error
    from sig_w over its cadences and sig_r over its transits. NaN when a parity has none."""
    m = judged["metrics"]
    parity = []
    for odd in (True, False):
        ts = [
            t
            for t in judged["transits"]
            if t["odd"] == odd and (rubble is None or t["rubble"] > rubble)
        ]
        if not ts:
            return np.nan
        n_in = sum(t["n_in"] for t in ts)
        depth = m["zpt"] - sum(t["sum_wf"] for t in ts) / sum(t["sum_w"] for t in ts)
        parity.append((depth, np.sqrt(m["sig_w"] ** 2 / n_in + m["sig_r"] ** 2 / len(ts))))
    (a, err_a), (b, err_b) = parity
    return float(abs(a - b) / np.sqrt(err_a**2 + err_b**2))


def parity_t(judged: dict) -> float:
    """Welch's t between the odd and even transits' depths, from their own scatter; NaN without two
    transits of each parity."""
    if "metrics" not in judged:
        return np.nan
    d = depths(judged)
    odd = np.array([t["odd"] for t in judged["transits"]], dtype=bool)
    a, b = d[odd], d[~odd]
    if len(a) < 2 or len(b) < 2:
        return np.nan
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    return float(abs(a.mean() - b.mean()) / np.sqrt(va + vb))


def recounted(metrics: dict, transits: list[dict], rubble: float) -> tuple[int, float]:
    """new_N_transit and new_MES as recompute_MES (individual.py 119-143) gives them at `rubble`,
    from each transit's flags and depth sums."""
    few = len(transits) <= 5
    good = [
        t
        for t in transits
        if not (
            t["rubble"] <= rubble
            or t["SES"] < 0
            or t["redchi2"] > REDCHI2
            or (few and t["chases"] < CHASES)
        )
    ]
    if not good:
        return 0, 0.0
    n_in = sum(t["n_in"] for t in good)
    dep = metrics["zpt"] - sum(t["sum_wf"] for t in good) / sum(t["sum_w"] for t in good)
    sig_w, sig_r = metrics["sig_w"], metrics["sig_r"]
    return len(good), float(dep / np.sqrt(sig_w**2 / n_in + sig_r**2 / len(good)))


def recomputed(judged: dict, thresholds: dict, rubble: float) -> str:
    """The verdict at another rubble; no other metric LEO-Vetter's tests read depends on it."""
    m = dict(judged["metrics"])
    m["new_N_transit"], m["new_MES"] = recounted(m, judged["transits"], rubble)
    return outcome_of(leo.evaluate(m, thresholds).disposition)


def tests_of(judged: dict) -> list[str]:
    return [t.split(":")[0] for t in judged["fa_failed"] + judged["fp_failed"] + judged["unknown"]]


def parity_facts(judged: dict) -> dict:
    """Transits, product families and cadences (minutes) per parity."""
    out = {}
    for name, odd in (("odd", True), ("even", False)):
        ts = [t for t in judged.get("transits", []) if t["odd"] == odd]
        out[name] = len(ts)
        out[f"{name}_families"] = "+".join(
            sorted({FAMILIES.get(t["provenance"], t["provenance"]) for t in ts})
        )
        out[f"{name}_cadences"] = ",".join(
            f"{c:g}" for c in sorted({round(t["exposure_min"], 1) for t in ts})
        )
    return out


def binned(period: float) -> str:
    for lo, hi in PERIOD_BINS:
        if lo <= period < hi:
            return f"[{lo}, {hi})"
    return "outside"


def code_lines() -> list[str]:
    """The lines in CODE."""
    roots = {
        "leo_vetter": ("leo_vetter", Path(leo_vetter.__file__).parent),
        "wotan": ("wotan", Path(wotan.__file__).parent),
        "tess_hunt": ("src/tess_hunt", repo_root() / "src" / "tess_hunt"),
    }
    out = []
    for package, name, first, last, what in CODE:
        label, root = roots[package]
        text = (root / name).read_text().splitlines()[first - 1 : last]
        out += [f"`{label}/{name}`, lines {first} to {last}: {what}.", "", "```python"]
        out += [f"{first + k:4d}  {line}" for k, line in enumerate(text)] + ["```", ""]
    return out


class Look:
    """The replay's records, with each injection's rows.csv entry."""

    def __init__(self, raw: dict):
        self.raw = raw
        self.inputs = raw["inputs"]
        self.thresholds = raw["inputs"]["leo"]
        self.hold = raw["inputs"]["hold_out_durations"]
        self.window = raw["inputs"]["detrend_window_days"]
        self.rubble = raw["inputs"]["leo_metrics_rubble"]
        rows = {(int(r["tic"]), int(r["injection"])): r for r in raw["rows"]}
        self.items = []
        for x in sorted(raw["injections"], key=lambda x: (x["tic"], x["injection"])):
            r = rows[(x["tic"], x["injection"])]
            self.items.append(x | {"row": r, "bin": binned(float(r["inj_period"]))})
        self.lost = [x for x in self.items if x["leo_flux"] != "pass"]
        self.passed = [x for x in self.items if x["leo_flux"] == "pass"]

    def outcome(self, x: dict, variant: str) -> str:
        """An injection's or control's verdict under a variant: a judged held-out width, or the
        offline rubble recomputation on one ("rubble 0.5 at hold 1")."""
        if variant.startswith("rubble"):
            value, at = variant.removeprefix("rubble ").split(" at ")
            judged = x["base"] if at == f"hold {self.hold:g}" else x[at]
            if "metrics" not in judged:
                return judged["outcome"]
            return recomputed(judged, self.thresholds, float(value))
        return x[variant]["outcome"]

    def held_out(self, x: dict) -> str:
        """The held-out width in hours, and as a share of the biweight window."""
        width = self.hold * float(x["row"]["duration"])
        return f"{width * 24:.1f} h ({width / self.window:.2f})"


def _header(look: Look) -> list[str]:
    i = look.inputs
    criteria = " and ".join(f"`{c['file']}` (sha256 `{c['sha256'][:12]}`)" for c in i["criteria"])
    added = ", ".join(i["lock_added"]) or "none"
    return [
        "# LEO-Vetter on slice A's injected planets",
        "",
        f"Written by `benchmarks/leo_look.py` from triage completeness run `{look.raw['run_id']}` "
        f"(commit `{i['commit'][:7]}`), with its inject run `{i['inject_run']}`, triage run "
        f"`{i['triage_run']}`, threshold run `{i['threshold_run']}` (SDE {i['level']:.2f}) and "
        f"criteria {criteria}; the controls come from search run `{i['search_run']}`. "
        f"LEO-Vetter {LEO_VETTER}, wotan {metadata.version('wotan')}. Decision 0046 reads it.",
        "",
        f"Each of the {len(look.items)} injections the run judged was planted and searched again as "
        "the run did it and judged by LEO-Vetter as triage judges a signal; each matched the inject "
        "run's rank, period and SDE and got the verdict and failed tests the run's `rows.csv` "
        f"records. `uv.lock` has gained packages since the run ({added}) and changed none it held.",
        "",
        f"Below, *lost* means the {len(look.lost)} injections LEO-Vetter failed or left "
        "inconclusive, *SNR* the injection's expected SNR, *MES* LEO-Vetter's, *odd/even* its count "
        "of transits at an even and an odd number of periods from the search's epoch, *families* "
        "decision 0023's (`pdcsap` for SPOC and TESS-SPOC, `qlp` for QLP) and *cadences* the "
        "exposures in minutes. *Held out* is the width left out of the re-detrend's trend around "
        f"each transit, triage-v1's {look.hold:.1f} durations of the search's duration, in hours and "
        f"as a share of the {look.window:g} d biweight window.",
        "",
    ]


def _tests(look: Look) -> list[str]:
    counts: dict[str, list[int]] = {}
    for x in look.lost:
        for t in tests_of(x["base"]):
            counts.setdefault(t, [0, 0])[0] += 1
            counts[t][1] += x["bin"] == f"[{LONG[0]}, {LONG[1]})"
    long_lost = sum(x["bin"] == f"[{LONG[0]}, {LONG[1]})" for x in look.lost)
    rows = [[t, a, b] for t, (a, b) in sorted(counts.items(), key=lambda kv: (-kv[1][0], kv[0]))]
    return [
        "## The tests that lose them",
        "",
        f"Injections failing each test or leaving it unjudged, of the {len(look.lost)} lost and of "
        f"the {long_lost} lost from {LONG[0]} to {LONG[1]} d (one injection can fail several):",
        "",
        *table(["test", "lost", f"lost, {LONG[0]} to {LONG[1]} d"], rows),
        "",
    ]


def _lost_table(look: Look) -> list[str]:
    rows = []
    for x in sorted(look.lost, key=lambda x: (float(x["row"]["inj_period"]), x["tic"])):
        r, b = x["row"], x["base"]
        p = parity_facts(b)
        m = b.get("metrics", {})
        rows.append(
            [
                x["tic"],
                x["injection"],
                fmt(float(r["inj_period"])),
                fmt(float(r["expected_snr"]), 0),
                fmt(m.get("MES"), 0),
                f"{p['odd']}/{p['even']}",
                f"{p['odd_families']} / {p['even_families']}",
                f"{p['odd_cadences']} / {p['even_cadences']}",
                look.held_out(x),
                ", ".join(tests_of(b)),
                look.outcome(x, "hold 1"),
            ]
        )
    header = ["TIC", "inj", "P (d)", "SNR", "MES", "odd/even", "families", "cadences", "held out"]
    return [
        "## Every lost injection",
        "",
        "In order of period, with the tests that lose each and its verdict with 1.0 durations held "
        "out:",
        "",
        *table(header + ["tests", "held out 1.0"], rows),
        "",
    ]


def _cause(look: Look) -> list[str]:
    """The cause, in words, with its numbers from the sections below."""
    label = f"[{LONG[0]}, {LONG[1]})"
    fails = [x for x in look.lost if "odd_even" in x["base"]["fp_failed"]]
    unjudged = [x for x in look.lost if "odd_even" in x["base"]["unknown"]]
    alone = [x for x in unjudged if x["leo_flux"] == "inconclusive"]
    epoch = [x for x in fails if "epoch" in odd_even_branch(x["base"]["metrics"])]
    depth = [x for x in fails if "depth" in odd_even_branch(x["base"]["metrics"])]
    shifts, misses, errors, moved = [], [], [], []
    for x in epoch:
        m, ts = x["base"]["metrics"], x["base"]["transits"]
        dp = (float(x["row"]["period"]) - float(x["row"]["inj_period"])) * 1440
        dn = np.mean([t["epoch"] for t in ts if not t["odd"]]) - np.mean(
            [t["epoch"] for t in ts if t["odd"]]
        )
        shifts.append(abs(dp) * 60)
        misses.append(abs(-dn * dp - (m["trap_even_epo"] - m["trap_odd_epo"]) * 1440))
        errors += [m["trap_odd_epo_err"] * 1440, m["trap_even_epo_err"] * 1440]
        moved.append(abs(m["trap_per"] - float(x["row"]["period"])) * 86400)

    def scatter(partial, short, key="base"):
        return fmt(chi_scatter(split_deviations(look, key, partial, short)))

    with_partial = sum(has_partial(x["base"]) for x in depth)
    trade = box_trade(look, depth, WHOLE)
    settled = trade["cleared"] + trade["parity lost"]
    rest = [x for x in depth if x not in settled]
    bright = [x for x in rest if float(x["row"]["expected_snr"]) > BRIGHT]
    secondary = [x for x in look.lost if "secondary" in x["base"]["fp_failed"]]
    red = sum(x["base"]["metrics"]["Fred"] > 1.8 for x in secondary)
    escape = sum(x["base"]["metrics"]["albedo"] < 1 for x in secondary)
    far = sum(apart(x["base"]["metrics"]) >= FAR for x in secondary)
    long_ms = [x["base"]["metrics"] for x in look.items if x["bin"] == label]
    albedo_one = np.median(
        [
            m["dep_sec"] / m["albedo"]
            for m in long_ms
            if np.isfinite(m["albedo"]) and m["albedo"] > 0
        ]
    )
    long_items = [x for x in look.items if x["bin"] == label]
    short_items = [x for x in look.items if x["bin"] != label]
    long_lost = [x for x in long_items if x["leo_flux"] != "pass"]

    def failing(test, xs):
        return sum(test in tests_of(x["base"]) for x in xs)

    dropped = sum(dropped_below_three(x["base"], look.rubble) for x in long_items)
    return [
        "## The cause",
        "",
        "**odd_even** (`thresholds.py` 142-153) fails a signal when its box depths for the odd and "
        "even transits differ by more than 3 of LEO-Vetter's sigmas and its trapezoid or "
        "transit-model depths do too, or when either fit's odd and even epochs differ by more than "
        "10. Neither number is in `[leo]`. It loses injected planets three ways.",
        "",
        f"- {len(unjudged)} have every transit at an even number of periods from the search's epoch, "
        "which `main.py` 26-29 calls odd, so the even depths and every comparison read NaN, and "
        "`tess_hunt.leo` counts a test that reads a non-finite metric as unjudged, the verdict "
        f"inconclusive (decision 0012). Inconclusive on that alone: {len(alone)} of the "
        f"{len(unjudged)}.",
        f"- {len(epoch)} fail on epoch. The search's period is off by {fmt(min(shifts), 1)} to "
        f"{fmt(max(shifts), 1)} s. LEO-Vetter's trapezoid fit starts from it and may move it by "
        f"up to 10% (`fits.py` 36-42), but moved it by {fmt(max(moved), 1)} s at most for these "
        f"{len(epoch)} (`trap dP`). The odd and even fits then hold the period fixed and fit the "
        "epoch alone (`oddeven.py` 54-65, 139-142), so a period error moves the two parities' "
        "epochs apart by it times the difference of their mean epoch numbers. That product "
        "matches the fitted difference to "
        f"within {fmt(max(misses), 1)} min, against fit errors of {fmt(min(errors), 1)} to "
        f"{fmt(max(errors), 1)} min. At the injected ephemeris "
        f"{sum(look.outcome(x, 'truth') == 'pass' for x in epoch)} of the {len(epoch)} pass.",
        f"- {len(depth)} fail on depth. The box depths take every in-transit cadence of each "
        "parity (`oddeven.py` 14-39), with errors from the white noise over the cadences and the "
        "red noise over the transits, both measured out of transit (`main.py` 144-159). LEO-Vetter "
        "measures how much of each transit's fit window is on data (`rubble`, `individual.py` "
        "82-87) but reads it only where it drops transits from `new_MES` (`individual.py` 119-143), "
        "not here. A transit cut by a gap carries a depth error those errors leave out. Where the "
        "gap reaches the transit's own window, the box averages part of a limb-darkened transit; "
        "where it reaches only the rest of the fit window, the re-detrend's trend under the "
        "transit, held out of the fit (`leo.py` 190-193, `detrend.py` 24-31), is the location of "
        "the cadences left on one side (`wotan/slider.py` 52-61). Such transits scatter about their "
        f"signal's whole transits by {scatter(True, True)} and {scatter(True, False)} times the "
        f"variance LEO-Vetter's errors allow, against {scatter(False, False)} for whole transits. "
        f"{with_partial} of the {len(depth)} have such a transit. Without them the box difference "
        f"falls to 3 or below for {len(trade['cleared'])} and {len(trade['parity lost'])} lose a "
        f"parity, while of the {trade['judged']} passed it rises above 3 for {trade['rose']} and "
        f"{trade['passed parity lost']} lose a parity, which makes them inconclusive. Of "
        f"the other {len(rest)}, {len(bright)} have an "
        f"expected SNR above {BRIGHT}, where a few percent between transits, from a long exposure "
        "smearing the transit or the search's ephemeris drifting across the box, is more than the "
        f"errors allow; at the injected ephemeris {sum(look.outcome(x, 'truth') == 'pass' for x in bright)} "
        f"of the {len(bright)} pass. A narrower held-out window leaves the trend's cadences closer "
        f"to the transit: with 1.0 durations held out the {scatter(True, False)} falls to "
        f"{scatter(True, False, 'hold 1')} and the {scatter(True, True)} to "
        f"{scatter(True, True, 'hold 1')}.",
        "",
        "**secondary** (`thresholds.py` 170-189) fails a signal when MS4 holds and MS5 or MS6 "
        "does, unless the planet escape applies. MS4 holds whenever `Fred` (`modshift.py` 47-53, "
        "the red noise of the folded light curve at the transit's width) is above 1.8, a number "
        f"fixed in the code, as it is for {red} of the {len(secondary)}. The escape needs an implied "
        "albedo under 1 (`parameters.py` 45-46), which from 16 to 40 d takes a secondary of "
        f"{fmt(float(albedo_one) * 1e6, 1)} ppm at the median, so it applies to {escape}. "
        f"{far} of the {len(secondary)} secondaries lie {FAR} durations or more from the primary, "
        "where the injected planet puts nothing: the test reads the star's light curve, not the "
        "planet.",
        "",
        f"**The {LONG[0]} to {LONG[1]} d bin.** LEO-Vetter passes {len(long_items) - len(long_lost)} "
        f"of its {len(long_items)} injections. They have {fmt(median_transits(long_items), 0)} "
        f"transits at the median against {fmt(median_transits(short_items), 0)} below {LONG[0]} d, "
        "so a transit cut by a gap weighs more in each parity's depth, a dropped transit leaves "
        "fewer than three, and one "
        f"parity can be empty. Of its {len(long_lost)} lost, odd_even fails or leaves unjudged "
        f"{failing('odd_even', long_lost)} ({failing('odd_even', short_items)} below {LONG[0]} d), "
        f"invalid_transits {failing('invalid_transits', long_lost)} ({dropped} left with fewer "
        f"than three transits by `rubble`) and secondary {failing('secondary', long_lost)}.",
        "",
    ]


def _odd_even(look: Look) -> list[str]:
    failed = [x for x in look.lost if "odd_even" in x["base"]["fp_failed"]]
    unjudged = [x for x in look.lost if "odd_even" in x["base"]["unknown"]]

    branches = [odd_even_branch(x["base"]["metrics"]) for x in failed]
    no_even = sum(parity_facts(x["base"])["even"] == 0 for x in unjudged)
    no_odd = sum(parity_facts(x["base"])["odd"] == 0 for x in unjudged)
    rows = []
    for x, br in sorted(zip(failed, branches, strict=True), key=lambda p: (p[1], p[0]["tic"])):
        b = x["base"]
        m = b["metrics"]
        partial = sum(t["rubble"] <= WHOLE for t in b["transits"])
        rows.append(
            [
                x["tic"],
                x["injection"],
                fmt(float(x["row"]["inj_period"])),
                fmt(float(x["row"]["expected_snr"]), 0),
                br,
                fmt(m["sig_dep"]),
                fmt(m["trap_sig_dep"]),
                fmt(m["transit_sig_dep"]),
                fmt(m["trap_sig_epo"]),
                fmt(m["transit_sig_epo"]),
                f"{partial}/{len(b['transits'])}",
                fmt(box_sig_dep(b, WHOLE)),
                fmt(parity_t(b)),
                look.outcome(x, "truth"),
                look.outcome(x, "hold 1"),
            ]
        )
    depth_failed = [x for x, br in zip(failed, branches, strict=True) if "depth" in br]
    t_fail = [parity_t(x["base"]) for x in depth_failed]
    t_pass = [parity_t(x["base"]) for x in look.passed]
    sig_pass = [x["base"]["metrics"]["sig_dep"] for x in look.passed]
    lines = [
        "## odd_even",
        "",
        f"It fails {len(failed)} injections and leaves {len(unjudged)} unjudged. Of the "
        f"{len(unjudged)}, {no_even} have no transit at an odd number of periods from the epoch and "
        f"{no_odd} none at an even number, so one parity has no depth to compare. Of the "
        f"{len(failed)}, {branches.count('depth')} fail on depth alone, "
        f"{branches.count('epoch')} on epoch alone and {branches.count('depth and epoch')} on both.",
        "",
        "`box`, `trap` and `model` are LEO-Vetter's odd-even depth differences in its own sigmas "
        "(`sig_dep`, `trap_sig_dep`, `transit_sig_dep`), `trap epo` and `model epo` its epoch "
        f"differences. `partial` counts the transits with no more than {WHOLE:g} of their fit "
        "window on data (LEO-Vetter's `rubble`), out of all, and `box, whole` is `box` from the "
        "other transits alone, by oddeven.py's own sums. `|t|` is Welch's t between the odd and "
        "even transits' box depths from the depths' own scatter (two transits of each parity at "
        "least); `true eph` the verdict at the injected ephemeris.",
        "",
        *table(
            ["TIC", "inj", "P (d)", "SNR", "branch", "box", "trap", "model", "trap epo"]
            + ["model epo", "partial", "box, whole", "|t|", "true eph", "held out 1.0"],
            rows,
        ),
        "",
        f"Over the {len(depth_failed)} that fail on depth, |t| is above 3 for "
        f"{sum(t > 3 for t in t_fail if np.isfinite(t))} of the "
        f"{sum(np.isfinite(t) for t in t_fail)} with two transits of each parity. Over the "
        f"{len(look.passed)} injections LEO-Vetter passed, the box `sig_dep` has median "
        f"{fmt(float(np.nanmedian(sig_pass)))} (half a normal's absolute values lie under 0.67) and "
        f"|t| is above 3 for {sum(t > 3 for t in t_pass if np.isfinite(t))} of "
        f"{sum(np.isfinite(t) for t in t_pass)}.",
        "",
    ]
    return (
        lines
        + _partial(look, depth_failed)
        + _scatter(look)
        + _epochs(look, [x for x, br in zip(failed, branches, strict=True) if "epoch" in br])
    )


def _partial(look: Look, depth_failed: list[dict]) -> list[str]:
    """How far a transit cut by a gap sits from its signal's whole transits, and what the box test
    reads without such transits."""
    edges = [(0.0, 0.5), (0.5, 0.75), (0.75, WHOLE), (WHOLE, np.inf)]
    rows = []
    for lo, hi in edges:
        row = [f"({lo:g}, {hi:g}]" if np.isfinite(hi) else f"above {lo:g}"]
        for key in ("base", "hold 1"):
            dev = [
                (z, rel)
                for x in look.items
                for rubble, z, rel in deviations(x[key])
                if lo < rubble <= hi
            ]
            row += [
                len(dev),
                fmt(chi_scatter(dev)),
                fmt(float(np.median([abs(r) for _, r in dev])) if dev else None, 3),
            ]
        rows.append(row)
    kinds = []
    for partial, short in ((False, False), (False, True), (True, False), (True, True)):
        row = [
            f"{'at most' if partial else 'above'} {WHOLE:g}",
            "cut short" if short else "all on data",
        ]
        for key in ("base", "hold 1"):
            dev = split_deviations(look, key, partial, short)
            row += [
                len(dev),
                fmt(chi_scatter(dev)),
                fmt(float(np.median([abs(r) for _, r in dev])) if dev else None, 3),
            ]
        kinds.append(row)
    judged = [x for x in look.passed if "metrics" in x["base"]]
    cuts = []
    for cut in (look.rubble, WHOLE):
        trade = box_trade(look, depth_failed, cut)
        cuts.append(
            [
                f"{cut:g}",
                f"{len(trade['cleared'])}/{len(depth_failed)}",
                len(trade["parity lost"]),
                f"{trade['rose']}/{trade['judged']}",
                f"{trade['passed parity lost']}/{trade['judged']}",
                f"{trade['above']}/{trade['judged']}",
            ]
        )
    already = sum(x["base"]["metrics"]["sig_dep"] > 3 for x in judged)
    with_partial = sum(has_partial(x["base"]) for x in depth_failed)
    passed_partial = sum(has_partial(x["base"]) for x in judged)
    return [
        "### Transits cut by a gap",
        "",
        f"{with_partial} of the {len(depth_failed)} that fail on depth have a transit with no more "
        f"than {WHOLE:g} of its fit window on data, as do {passed_partial} of the {len(judged)} "
        "passed. Each transit's box depth against the mean of its signal's whole transits, by "
        "`rubble`, with 2.0 and 1.0 durations held out: `scatter` is the median squared deviation "
        "in the transit's LEO-Vetter error over a chi-square's median (1 when the depths scatter as "
        "those errors say), `share` the median absolute deviation over the mean:",
        "",
        *table(
            ["rubble", "transits, 2.0", "scatter, 2.0", "share, 2.0"]
            + ["transits, 1.0", "scatter, 1.0", "share, 1.0"],
            rows,
        ),
        "",
        "The same, by whether the gap reaches into the transit's own window (the search's "
        "duration; `cut short` when it holds more than one cadence fewer than the duration does at "
        "its exposure) or only into the rest of its fit window:",
        "",
        *table(
            ["rubble", "own window", "transits, 2.0", "scatter, 2.0", "share, 2.0"]
            + ["transits, 1.0", "scatter, 1.0", "share, 1.0"],
            kinds,
        ),
        "",
        "The box test with only the transits above a `rubble` (triage-v1's, and whole transits): "
        "how many of the depth failures fall to 3 or below, how many lose a parity, how many "
        "passed injections rise from 3 or below to above 3, how many lose a parity (which makes "
        "odd_even unjudged and the verdict inconclusive), and how many passed are above 3 in all "
        f"({already} passed injections are above 3 with every transit, passing on the trapezoid "
        "and model depths). The box alone; the trapezoid and model fits, which the depth branch "
        "also needs, cannot be redone from the record:",
        "",
        *table(
            ["rubble above", "failures at 3 or below", "a parity lost", "passed rising above 3"]
            + ["passed losing a parity", "passed above 3"],
            cuts,
        ),
        "",
    ]


def _scatter(look: Look) -> list[str]:
    def med(xs, key):
        values = [depth_scatter(x[key]) for x in xs if key in x]
        values = [v for v in values if np.isfinite(v)]
        return fmt(float(np.median(values))) if values else "nan"

    rows = []
    for lo, hi in PERIOD_BINS:
        xs = [x for x in look.items if x["bin"] == f"[{lo}, {hi})"]
        lost = [x for x in xs if x["leo_flux"] != "pass"]
        shares = [look.hold * float(x["row"]["duration"]) / look.window for x in xs]
        rows.append(
            [f"[{lo}, {hi})", len(xs), fmt(float(np.median(shares)) if xs else None)]
            + [med(xs, k) for k in ("hold 1", "hold 1.5", "base")]
            + [len(lost), med(lost, "base"), med(lost, f"hold {DIAGNOSTIC:g}")]
        )
    smear = []
    ratios = [(0, 0.05), (0.05, 0.1), (0.1, 0.2), (0.2, 0.5), (0.5, np.inf)]
    for lo, hi in ratios:
        rel = []
        for x in look.items:
            if "metrics" not in x["base"]:
                continue
            d = depths(x["base"])
            whole = np.array([t["rubble"] > WHOLE for t in x["base"]["transits"]], dtype=bool)
            if whole.sum() < 2:
                continue
            mean = np.mean(d[whole])
            for t, dt in zip(x["base"]["transits"], d, strict=True):
                ratio = t["exposure_min"] / 1440.0 / float(x["row"]["duration"])
                if t["rubble"] > WHOLE and lo <= ratio < hi:
                    rel.append(dt / mean)
        smear.append(
            [f"[{lo:g}, {hi:g})", len(rel), fmt(float(np.median(rel)) if rel else None, 3)]
        )
    snr_rows = []
    for lo, hi in ((10, 50), (50, 100), (100, 200), (200, np.inf)):
        xs = [x for x in look.items if lo <= float(x["row"]["expected_snr"]) < hi]
        snr_rows.append([f"[{lo:g}, {hi:g})", len(xs), med(xs, "base"), med(xs, "hold 1")])
    return [
        "### Whole transits",
        "",
        "The median depth scatter of the whole transits alone (as `scatter` above, about their own "
        "mean; three whole transits at least) by injected period, with 1.0, 1.5 and 2.0 durations "
        f"held out, and over the lost injections at 2.0 and {DIAGNOSTIC:.1f}; `share` is the median "
        "held-out width over the biweight window at 2.0:",
        "",
        *table(
            ["period (d)", "judged", "share", "1.0", "1.5", "2.0", "lost", "lost, 2.0"]
            + [f"lost, {DIAGNOSTIC:.1f}"],
            rows,
        ),
        "",
        "By expected SNR, at 2.0 and 1.0 durations:",
        "",
        *table(["SNR", "judged", "2.0", "1.0"], snr_rows),
        "",
        "Each whole transit's box depth over the mean of its signal's whole transits, at 2.0 "
        "durations, by the exposure over the search's duration (a long exposure smears the transit "
        "into the box's edges):",
        "",
        *table(["exposure / duration", "transits", "median depth / mean"], smear),
        "",
    ]


def _epochs(look: Look, xs: list[dict]) -> list[str]:
    rows = []
    for x in sorted(xs, key=lambda x: x["tic"]):
        m, r = x["base"]["metrics"], x["row"]
        ts = x["base"]["transits"]
        odd = [t["epoch"] for t in ts if t["odd"]]
        even = [t["epoch"] for t in ts if not t["odd"]]
        dp = float(r["period"]) - float(r["inj_period"])
        dn = float(np.mean(even) - np.mean(odd))
        rows.append(
            [
                x["tic"],
                x["injection"],
                fmt(float(r["inj_period"])),
                fmt(dp * 86400, 1),
                fmt((m["trap_per"] - float(r["period"])) * 86400, 1),
                fmt(dn, 1),
                fmt(-dn * dp * 1440, 1),
                fmt((m["trap_even_epo"] - m["trap_odd_epo"]) * 1440, 1),
                fmt(m["trap_odd_epo_err"] * 1440, 1) + ", " + fmt(m["trap_even_epo_err"] * 1440, 1),
                look.outcome(x, "truth"),
            ]
        )
    return [
        "### The epoch failures",
        "",
        "`dP` is the search's period less the injected one and `trap dP` the trapezoid fit's less "
        "the search's, in seconds; `dn` the even transits' mean epoch number less the odd ones'; "
        "`-dn x dP` the difference that period error puts between the two parities' fitted epochs "
        "when each fit holds the search's period, and `even - odd` the trapezoid fits' epoch "
        "difference with its two errors, in minutes:",
        "",
        *table(
            ["TIC", "inj", "P (d)", "dP (s)", "trap dP (s)", "dn", "-dn x dP (min)"]
            + ["even - odd (min)", "errors (min)", "true eph"],
            rows,
        ),
        "",
    ]


def _secondary(look: Look) -> list[str]:
    failed = [x for x in look.lost if "secondary" in x["base"]["fp_failed"]]
    rows, red, sig, near = [], 0, 0, 0
    for x in sorted(failed, key=lambda x: float(x["row"]["inj_period"])):
        m = x["base"]["metrics"]
        ms4 = m["sig_sec"] / m["Fred"] - m["FA1"]
        red += m["Fred"] > 1.8
        sig += ms4 > look.thresholds["MS4"]
        near += apart(m) < FAR
        rows.append(
            [
                x["tic"],
                x["injection"],
                fmt(float(x["row"]["inj_period"])),
                fmt(float(x["row"]["expected_snr"]), 0),
                fmt(m["Fred"]),
                fmt(ms4),
                fmt(m["sig_sec"] - m["sig_ter"] - m["FA2"]),
                fmt(m["sig_sec"] - m["sig_pos"] - m["FA2"]),
                fmt(m["albedo"], 0),
                fmt(m["dep_sec"] / m["dep"]),
                fmt(apart(m), 1),
                look.outcome(x, "truth"),
                look.outcome(x, "hold 1"),
            ]
        )
    albedo_ok = sum(x["base"]["metrics"]["albedo"] < 1 for x in failed)
    fred = [x["base"]["metrics"]["Fred"] for x in look.items if "metrics" in x["base"]]
    fred_pass = [x["base"]["metrics"]["Fred"] for x in look.passed]
    escape = []
    for lo, hi in PERIOD_BINS:
        ms = [x["base"]["metrics"] for x in look.items if x["bin"] == f"[{lo}, {hi})"]
        # The secondary depth at which the implied albedo reaches 1 (parameters.py).
        limit = [
            m["dep_sec"] / m["albedo"] for m in ms if np.isfinite(m["albedo"]) and m["albedo"] > 0
        ]
        escape.append(
            [
                f"[{lo}, {hi})",
                len(ms),
                fmt(float(np.median([m["Fred"] for m in ms]))),
                fmt(float(np.mean([m["Fred"] > 1.8 for m in ms]))),
                fmt(float(np.median(limit)) * 1e6, 1) if limit else "nan",
            ]
        )
    return [
        "## secondary",
        "",
        f"It fails {len(failed)} injections. Its first condition, MS4, holds through `Fred > 1.8` "
        f"for {red} and through the secondary's own significance (`sig_sec / Fred - FA1` above "
        f"{look.thresholds['MS4']:g}) for {sig}; MS5 or MS6 holds for all of them. The planet "
        f"escape, which needs an implied albedo under 1, applies to {albedo_ok}. {near} of the "
        f"secondaries lie within {FAR} transit durations of the primary.",
        "",
        "`MS4`, `MS5` and `MS6` are the margins LEO-Vetter compares with 0, -1 and -1; `albedo` the "
        "one the secondary implies; `apart` the secondary's distance from the primary in durations:",
        "",
        *table(
            ["TIC", "inj", "P (d)", "SNR", "Fred", "MS4", "MS5", "MS6", "albedo", "dep_sec/dep"]
            + ["apart", "true eph", "held out 1.0"],
            rows,
        ),
        "",
        f"`Fred` over the {len(fred)} judged injections has median {fmt(float(np.median(fred)))} "
        f"and is above 1.8 for {sum(f > 1.8 for f in fred)}; over the {len(look.passed)} passed, "
        f"{sum(f > 1.8 for f in fred_pass)}. By period, with the median secondary depth at which "
        "the implied albedo reaches 1 (`albedo 1 at`, ppm), over every judged injection with a "
        "secondary:",
        "",
        *table(["period (d)", "judged", "Fred median", "Fred > 1.8", "albedo 1 at (ppm)"], escape),
        "",
    ]


def _long(look: Look) -> list[str]:
    label = f"[{LONG[0]}, {LONG[1]})"
    rows = []
    for name, xs in (
        ("1 to 16 d", [x for x in look.items if x["bin"] != label]),
        (f"{LONG[0]} to {LONG[1]} d", [x for x in look.items if x["bin"] == label]),
    ):
        dropped = [x for x in xs if dropped_below_three(x["base"], look.rubble)]
        count = {
            t: sum(t in tests_of(x["base"]) for x in xs)
            for t in ("odd_even", "secondary", "invalid_transits", "non_unique", "data_gapped")
        }
        rows.append(
            [name, len(xs), sum(x["leo_flux"] == "pass" for x in xs), fmt(median_transits(xs), 0)]
            + [count[t] for t in count]
            + [len(dropped)]
        )
    return [
        f"## The {LONG[0]} to {LONG[1]} d bin",
        "",
        "Injections judged and passed, their median count of transits, how many each test failed or "
        f"left unjudged, and how many have a transit with no more than triage-v1's `rubble` ({look.rubble:g}) "
        "of its fit window on data and fewer than three transits left (`new_N_transit`):",
        "",
        *table(
            ["periods", "judged", "passed", "transits", "odd_even", "secondary"]
            + ["invalid_transits", "non_unique", "data_gapped", "dropped below 3"],
            rows,
        ),
        "",
    ]


def rubble_cleared(look: Look, key: str, value: float) -> tuple[int, int, int]:
    """How many injections invalid_transits fails under a variant, how many of them it passes at
    another rubble, and how many of those LEO-Vetter then passes."""
    failing = [x[key] for x in look.items if "invalid_transits" in tests_of(x[key])]
    cleared = passed = 0
    for judged in failing:
        m = dict(judged["metrics"])
        m["new_N_transit"], m["new_MES"] = recounted(m, judged["transits"], value)
        o = leo.evaluate(m, look.thresholds)
        if "invalid_transits" not in [*o.fa_failed, *o.fp_failed, *o.unknown]:
            cleared += 1
            passed += outcome_of(o.disposition) == "pass"
    return cleared, len(failing), passed


def _variants_table(look: Look) -> list[str]:
    variants = [
        ("base", "triage-v1 (2.0 durations held out, rubble 0.75)"),
        ("hold 1", "1.0 durations held out"),
        ("hold 1.5", "1.5 durations held out"),
        (f"rubble 0.5 at hold {look.hold:g}", "rubble 0.5"),
        ("rubble 0.5 at hold 1", "1.0 durations held out and rubble 0.5"),
    ]
    controls = look.raw["controls"]
    binaries = look.raw["binaries"]
    label = f"[{LONG[0]}, {LONG[1]})"
    rows = []
    for key, name in variants:
        back = [x for x in look.lost if look.outcome(x, key) == "pass"]
        kept = sum(look.outcome(x, key) == "pass" for x in look.passed)
        ctl = sum(look.outcome(c, key) == "pass" for c in controls)
        caught = []
        for ratio in EB_RATIOS:
            eb = [b for b in binaries if b["ratio"] == ratio]
            caught.append(sum(look.outcome(b, key) != "pass" for b in eb))
        rows.append(
            [
                name,
                len(back),
                sum(x["bin"] == label for x in back),
                f"{kept}/{len(look.passed)}",
                f"{ctl}/{len(controls)}",
            ]
            + [f"{c}/{len(binaries) // len(EB_RATIOS)}" for c in caught]
        )
    shares = []
    for lo, hi in PERIOD_BINS:
        xs = [x for x in look.items if x["bin"] == f"[{lo}, {hi})"]
        shares.append(
            [f"[{lo}, {hi})", len(xs)]
            + [
                fmt(float(np.mean([look.outcome(x, k) == "pass" for x in xs])), 3)
                for k, _ in variants
            ]
        )
    eb_names = [f"binaries {r:g} not passed" for r in EB_RATIOS]
    base, narrow = rubble_cleared(look, "base", 0.5), rubble_cleared(look, "hold 1", 0.5)
    return [
        "## The values measured",
        "",
        f"Each variant on the {len(look.lost)} lost injections (how many pass, and how many of them "
        f"from {LONG[0]} to {LONG[1]} d), the {len(look.passed)} passed, the {len(controls)} "
        "controls the production search recovered, and the eclipsing binaries planted on the first "
        f"{EB_STARS} injections' stars with even eclipses {' and '.join(f'{r:g}' for r in EB_RATIOS)} "
        "times as deep as the odd ones, judged at the injected ephemeris. The held-out widths were "
        "judged by LEO-Vetter; rubble 0.5 redoes `recompute_MES`'s drops from each transit's flags "
        "and depth sums, which no other metric reads.",
        "",
        *table(
            ["variant", "lost now passing", label, "passed still passing", "controls passing"]
            + eb_names,
            rows,
        ),
        "",
        f"At rubble 0.5 invalid_transits, a false-alarm test, passes {base[0]} of the {base[1]} "
        f"injections it fails at {look.rubble:g}, of which LEO-Vetter passes {base[2]}; with 1.0 "
        f"durations held out, {narrow[0]} of {narrow[1]}, of which it passes {narrow[2]}.",
        "",
        "The share LEO-Vetter passes by injected period under each (triage completeness's `leo_pc`):",
        "",
        *table(["period (d)", "judged"] + [name for _, name in variants], shares),
        "",
    ]


def _changes(look: Look) -> list[str]:
    """What the judged held-out widths leave failing among the lost, and which passed injections
    they lose."""
    keys = [("base", "2.0"), ("hold 1", "1.0"), ("hold 1.5", "1.5")]
    counts = {
        key: Counter(t for x in look.lost if x[key]["outcome"] != "pass" for t in tests_of(x[key]))
        for key, _ in keys
    }
    tests = sorted(set().union(*counts.values()), key=lambda t: (-counts["base"][t], t))
    lost = []
    for key, name in keys[1:]:
        for x in look.passed:
            if x[key]["outcome"] != "pass":
                failed = ", ".join(tests_of(x[key])) or "no test named"
                lost.append(
                    f"- {name} durations: TIC {x['tic']} injection {x['injection']}, "
                    f"{fmt(float(x['row']['inj_period']))} d, SNR "
                    f"{fmt(float(x['row']['expected_snr']), 0)} ({failed})"
                )
    return [
        "The tests the lost injections still fail or leave unjudged at each held-out width (in "
        "durations):",
        "",
        *table(
            ["test"] + [name for _, name in keys],
            [[t] + [counts[key][t] for key, _ in keys] for t in tests],
        ),
        "",
        "The passed injections a narrower width does not pass:",
        "",
        *(lost or ["- none"]),
        "",
    ]


def _controls(look: Look) -> list[str]:
    rows = []
    for c in sorted(look.raw["controls"], key=lambda c: c["toi"]):
        cell = []
        for key in ("base", "hold 1", "hold 1.5", f"hold {DIAGNOSTIC:g}", "truth"):
            j = c[key]
            tests = ", ".join(tests_of(j))
            cell.append(j["outcome"] + (f" ({tests})" if tests else ""))
        rows.append([c["toi"], c["tic"], fmt(float(c["period"]), 3)] + cell)
    return [
        "## The controls",
        "",
        "The known planets the production search recovered, judged on the signal it matched to each, "
        "with the host's other catalogued objects left out, at each held-out width and at the "
        "catalog ephemeris:",
        "",
        *table(
            ["TOI", "TIC", "P (d)", "2.0", "1.0", "1.5", f"{DIAGNOSTIC:.1f}", "catalog eph"], rows
        ),
        "",
    ]


def _binaries(look: Look) -> list[str]:
    rows = []
    for ratio in EB_RATIOS:
        eb = [b for b in look.raw["binaries"] if b["ratio"] == ratio]
        for hold in (look.hold, *HOLD_OUTS):
            key = "base" if hold == look.hold else f"hold {hold:g}"
            rows.append(
                [
                    f"{ratio:g}",
                    f"{hold:.1f}",
                    len(eb),
                    sum("odd_even" in b[key]["fp_failed"] for b in eb),
                    sum("odd_even" in b[key]["unknown"] for b in eb),
                    sum(b[key]["outcome"] != "pass" for b in eb),
                ]
            )
    return [
        "## The eclipsing-binary control",
        "",
        "How many planted binaries odd_even fails or leaves unjudged, and how many LEO-Vetter does not "
        "pass, by depth ratio and held-out width:",
        "",
        *table(
            [
                "even/odd depth",
                "held out",
                "planted",
                "odd_even fails",
                "odd_even unjudged",
                "not passed",
            ],
            rows,
        ),
        "",
    ]


def same(a: float, b: float, rtol: float) -> bool:
    return bool(np.isclose(a, b, rtol=rtol, atol=0.0) or (np.isnan(a) and np.isnan(b)))


def check_records(raw: dict, thresholds: dict, rubble: float) -> None:
    """Stops unless every judgement's transit sums give LEO-Vetter's own box sig_dep, and the
    rubble recount at triage-v1's rubble its new_N_transit, new_MES and verdict, which the
    offline rubble variants and the box analyses rest on."""
    for group in ("injections", "controls", "binaries"):
        for x in raw[group]:
            for key, judged in x.items():
                if not isinstance(judged, dict) or "metrics" not in judged:
                    continue
                name = f"{group} TIC {x['tic']} {key}"
                m = judged["metrics"]
                if not same(box_sig_dep(judged), m["sig_dep"], 1e-6):
                    raise SystemExit(f"{name}: the transit sums do not give LEO-Vetter's sig_dep")
                n, mes = recounted(m, judged["transits"], rubble)
                if n != m["new_N_transit"] or not same(mes, m["new_MES"], 1e-9):
                    raise SystemExit(f"{name}: the rubble recount differs from LEO-Vetter's")
                if recomputed(judged, thresholds, rubble) != judged["outcome"]:
                    raise SystemExit(f"{name}: the rubble recount gives another verdict")


# Markdown that starts a block when a wrapped line begins with it.
BLOCK_START = re.compile(r"(- |\* |\+ |> |#|\||\d+[.)] )")


def wrapped(lines: list[str], width: int = 120) -> list[str]:
    """Prose and list items wrapped at `width`; tables, headings and code blocks as they are."""
    out, code = [], False
    for line in lines:
        if line.startswith("```"):
            code = not code
        if code or len(line) <= width or line.startswith(("|", "#", "```")):
            out.append(line)
            continue
        item = line.startswith("- ")
        parts = textwrap.wrap(
            line,
            width,
            subsequent_indent="  " if item else "",
            break_long_words=False,
            break_on_hyphens=False,
        )
        if any(BLOCK_START.match(part.lstrip()) for part in parts[1:]):
            raise SystemExit(f"wrapping would start a markdown block: {line[:60]}")
        out += parts
    return out


def report(raw: dict) -> str:
    # The output quotes the installed package's lines under LEO_VETTER's name.
    if metadata.version("leo-vetter") != LEO_VETTER:
        raise SystemExit(
            f"LEO-Vetter {metadata.version('leo-vetter')} is installed, not {LEO_VETTER}"
        )
    look = Look(raw)
    check_records(raw, look.thresholds, look.rubble)
    lines = _header(look) + _cause(look) + _tests(look) + _odd_even(look) + _secondary(look)
    lines += _long(look)
    lines += _variants_table(look) + _changes(look) + _controls(look) + _binaries(look)
    lines += _lost_table(look)
    lines += ["## LEO-Vetter's code", ""] + code_lines()
    return "\n".join(wrapped(lines)).rstrip("\n") + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
