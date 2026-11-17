"""What triage passes: the injections the search recovered, replayed through novelty and LEO-Vetter's flux
tests as triage judged real signals, and the pixel check on the known planets at their catalog ephemerides.
The calibration mode judges recovered injections and controls the same way under a named triage criteria
file, with no triage run, for slice B's calibration (decision 0045)."""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from tess_hunt import longsearch
from tess_hunt.benchmark import (
    DIPS_PERIOD_EDGES,
    ENGINES,
    PERIOD_EDGES,
    RADIUS_EDGES,
    SNR_EDGES,
    _replayed,
    completeness,
    md_table,
    plant,
)
from tess_hunt.catalogs import known_ephemerides, load_known, snapshot_inputs
from tess_hunt.config import Criteria, data_dir, lc_dir, load_criteria, runs_dir
from tess_hunt.lightcurve import LightCurve
from tess_hunt.pool import run_jobs
from tess_hunt.provenance import repo_root, scrub, sha256_file, start_run
from tess_hunt.recovery import classify
from tess_hunt.search import read_threshold, search_star, star_params, stellar_density
from tess_hunt.threshold import (
    check_leo_code,
    check_light_curves,
    check_mask_snapshot,
    check_reproducible,
    load_v2_catalog,
)
from tess_hunt.triage import (
    OUTCOMES,
    _eph,
    _pixel_job,
    _star,
    check_triage_criteria,
    judge_flux,
    judge_novelty,
)

KEYS = ["tic", "injection", "engine"]
# The judged signal's ephemeris keeps the names triage's signals table gives it.
REPLAY_COLUMNS = [
    "replay",
    "replay_reason",
    "period",
    "t0",
    "duration",
    "depth",
    "novelty",
    "novelty_category",
    "novelty_reason",
    "leo_flux",
    "leo_disposition",
    "leo_reason",
    "fa_failed",
    "fp_failed",
    "unknown",
]
LEO_LISTS = ("fa_failed", "fp_failed", "unknown")
EPHEMERIS = ("period", "t0", "duration", "depth")
# What the calibration mode records of each recovered control it judges; the judged signal's period
# is the controls table's found_period.
CONTROL_COLUMNS = [
    "toi",
    "tic",
    "judged",
    "judged_reason",
    "t0",
    "duration",
    "depth",
    "novelty",
    "novelty_category",
    "novelty_reason",
    "leo_flux",
    "leo_disposition",
    "leo_reason",
    *LEO_LISTS,
]
# The same search of the same light curve repeats to rounding; a larger difference is another search.
SAME_SEARCH_RTOL = 1e-9


def _tables(period_edges: list[float]) -> dict[str, tuple[str, list[float]]]:
    return {
        "by_snr": ("expected_snr", SNR_EDGES),
        "by_period": ("inj_period", period_edges),
        "by_radius": ("inj_rp_rearth", RADIUS_EDGES),
    }


def _period_edges(crit_search: Criteria) -> list[float]:
    # Every engine of an inject run runs its criteria's search, so the criteria pick the slice.
    return DIPS_PERIOD_EDGES if crit_search["search"]["engine"] == "dips" else PERIOD_EDGES


def _difference(found: dict, row: dict) -> str:
    """Why the replay's match is not the one the inject run recorded; empty when it is."""
    same = (
        found["recovered"]
        and found["rank"] == int(row["rank"])
        and np.isclose(found["found_period"], row["found_period"], rtol=SAME_SEARCH_RTOL, atol=0)
        and np.isclose(found["sde"], row["sde"], rtol=SAME_SEARCH_RTOL, atol=0)
    )
    if same:
        return ""
    return (
        f"the search matched rank {found['rank']} at {found['found_period']:.6f} d, SDE "
        f"{found['sde']:.3f}, recovered {found['recovered']}; the inject run recorded rank "
        f"{int(row['rank'])} at {row['found_period']:.6f} d, SDE {row['sde']:.3f}"
    )


def replay_job(job: dict) -> dict:
    """One recovered injection planted and searched again as the inject run did it, then judged by
    LEO-Vetter's flux tests as triage judges a signal: on the signal the search matched to the injection,
    with the star's other signals at or above the threshold dropped. A search that does not match the
    injection at the rank, period and SDE the inject run recorded is not judged. Novelty reads the whole
    v2 catalog, too big to hand every worker, so cmd_triage_completeness judges it."""
    row, star, crit, level = job["row"], job["star"], job["criteria"], job["level"]
    base = {k: row[k] for k in KEYS}
    try:
        rstar, mstar, _ = star_params(star)
        inj = _replayed(row)
        lc = LightCurve.load(lc_dir() / f"{int(row['tic'])}.npz")
        planted, flat = plant(lc, inj, crit, job["known"])
        search = {**crit["search"], **ENGINES[row["engine"]]}
        rho = stellar_density(star, rstar, mstar)
        if search["engine"] == "dips":
            # With the artefact bins the inject run dropped dips in.
            signals = longsearch.search_flat(flat, rho, search, job["artefacts"])[1]
        else:
            signals = search_star(flat, rstar, mstar, search, rho).signals
        found = classify(inj.ephemeris(), signals, crit["match"], level)
        why = _difference(found, row)
        if why:
            return {**base, "replay": "not_reproduced", "replay_reason": why}
        signal = next(s for s in signals if s.rank == found["rank"])
        others = [s.ephemeris() for s in signals if s.rank != signal.rank and s.sde >= level]
        # LEO-Vetter detrends for itself, so it gets the planted light curve before detrending, as
        # triage hands it the fetched one.
        flux, outcome, _ = judge_flux(
            planted, star, signal.ephemeris(), others, job["known"], crit["detrend"], job["triage"]
        )
    except Exception as exc:  # one bad injection must not stop the run; it is recorded
        return {**base, "replay": "error", "replay_reason": scrub(f"{type(exc).__name__}: {exc}")}
    return {
        **base,
        "replay": "ok",
        "replay_reason": "",
        "period": signal.period,
        "t0": signal.t0,
        "duration": signal.duration,
        "depth": signal.depth,
        "leo_flux": str(flux.outcome),
        "leo_disposition": flux.evidence.get("disposition"),
        "leo_reason": scrub(flux.reason),
        **{k: ", ".join(getattr(outcome, k)) if outcome else "" for k in LEO_LISTS},
    }


def _aligned(table: pd.DataFrame, part: pd.DataFrame, column: str, missing) -> list:
    """`part`'s `column` at each of `table`'s engine and bin, `missing` where `part` has none. A merge
    would do it, but an empty `part` has untyped columns that pandas warns about casting."""
    values = dict(zip(zip(part["engine"], part["bin"], strict=True), part[column], strict=True))
    return [values.get(key, missing) for key in zip(table["engine"], table["bin"], strict=True)]


def summarise(
    rows: pd.DataFrame, period_edges: list[float] = PERIOD_EDGES
) -> dict[str, pd.DataFrame]:
    """Per bin of expected SNR, injected period (on `period_edges`) and radius: the inject run's search
    completeness over the injections it searched (`search`); over the judged injections, the share
    LEO-Vetter called a planet candidate, the share novelty passed and the share that passed both
    (`triage_pass`); and `product`, search times triage_pass. Then how many judged injections failed,
    or left unjudged, each LEO-Vetter test, and each step's outcomes."""
    judged = rows[rows["replay"].eq("ok")]
    leo, novelty = judged["leo_flux"].eq("pass"), judged["novelty"].eq("pass")
    shares = {"leo_pc": leo, "novelty_pass": novelty, "triage_pass": leo & novelty}
    out = {}
    for name, (column, edges) in _tables(period_edges).items():
        # completeness() bins as the inject run's own tables do; each share stands in for `recovered`.
        table = completeness(rows, column, edges).rename(
            columns={"count": "searched", "fraction": "search"}
        )
        table["judged"] = _aligned(table, completeness(judged, column, edges), "count", 0)
        for share, passed in shares.items():
            part = completeness(judged.assign(recovered=passed), column, edges)
            table[share] = _aligned(table, part, "fraction", np.nan)
        table["product"] = table["search"] * table["triage_pass"]
        out[name] = table
    return out | judged_tables(judged)


def judged_tables(judged: pd.DataFrame, noun: str = "injections") -> dict[str, pd.DataFrame]:
    """How many judged rows (`noun`) failed, or left unjudged, each LEO-Vetter test
    (`failed_tests`), and each step's outcomes (`outcomes`)."""
    out = {}
    tests = Counter(
        (kind, test.split(":")[0])
        for kind in LEO_LISTS
        for listed in judged[kind].fillna("")
        for test in str(listed).split(", ")
        if test
    )
    out["failed_tests"] = pd.DataFrame(
        [{"kind": k, "test": t, noun: n} for (k, t), n in sorted(tests.items())],
        columns=["kind", "test", noun],
    )
    out["outcomes"] = pd.DataFrame(
        [
            {"step": step, **{o: int(judged[step].eq(o).sum()) for o in OUTCOMES}}
            for step in ("novelty", "leo_flux")
        ],
        columns=["step", *OUTCOMES],
    )
    return out


def _finished(path: Path, stage: str) -> dict:
    provenance = json.loads((path / "provenance.json").read_text())
    if provenance.get("stage") != stage:
        raise SystemExit(f"{path.name} is not a {stage} run")
    if provenance.get("ended_at") is None:
        raise SystemExit(f"{path.name} has not finished; only finished runs are evidence")
    return provenance


def _as_search_run(inject: dict, code: str) -> dict:
    """The inject run's provenance as check_reproducible reads a search run's, with `code` as its
    search code hash. check_reproducible picks the code by the run's stage, so an inject run that
    read artefact bins, which only the dips engine does (cmd_inject refuses them otherwise), reads
    as a longsearch run."""
    stage = "longsearch" if inject.get("artefacts") else inject["stage"]
    return {**inject, "stage": stage, "search_code_sha256": code}


def _artefact_bins(inject_dir: Path, inject: dict, crit_search: Criteria) -> pd.DataFrame | None:
    """The artefact bins a dips inject run dropped dips in, refused unless they are the file it
    read; None for a slice A run."""
    made = inject.get("artefacts")
    if not made:
        return None
    source = runs_dir() / made["run_id"]
    path = source / "artefacts.parquet"
    if not path.is_file() or sha256_file(path) != inject["inputs"]["artefacts"]["sha256"]:
        raise SystemExit(
            f"{made['run_id']}/artefacts.parquet is not the artefact file {inject_dir.name} read"
        )
    return longsearch.read_artefacts(source, crit_search["artefacts"])


def _recovered(inject_dir: Path, workers: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The inject run's searched injections and the recovered ones among them, refused when a
    recovered injection's light curve changed since."""
    # The default parser is not correctly rounded; it would move the planets by a few ULP.
    injections = pd.read_csv(inject_dir / "injections.csv", float_precision="round_trip")
    searched = injections[injections["status"] == "ok"]
    recovered = searched[searched["recovered"].astype(bool)]
    # A refetch since the inject run would plant its planets in other data.
    curves = recovered.drop_duplicates("tic").assign(control=False)
    check_light_curves(curves, sorted(int(t) for t in curves["tic"]), workers, "inject run")
    return searched, recovered


def _replays(
    recovered: pd.DataFrame,
    stars: pd.DataFrame,
    mask_catalogs: Path,
    crit_search: Criteria,
    crit_triage: Criteria,
    level: float,
    continue_sde: float,
    artefacts: pd.DataFrame | None,
    workers: int,
) -> list[dict]:
    """replay_job on each recovered injection. `continue_sde` and `level` are the inject run's: its
    search's and the one it recovered at."""
    masks = load_known(mask_catalogs)
    detrend_cfg = crit_search["detrend"]
    mask_sources = tuple(detrend_cfg["mask_sources"])
    fallback = detrend_cfg["fallback_duration_days"]
    crit = {
        **crit_search.values,
        "search": {**crit_search["search"], "continue_sde": continue_sde},
    }
    rows = recovered.to_dict("records")
    extra: list[dict] = [{} for _ in rows]
    if artefacts is not None:
        window = crit_search["artefacts"]["artefact_window_days"]
        flagged = longsearch.flagged_bins(artefacts, window)
        placed = longsearch.cameras([_star(stars, int(r["tic"])) for r in rows])
        extra = [
            {
                "artefacts": {
                    "flagged": flagged,
                    "cameras": placed.get(int(r["tic"]), {}),
                    "window": window,
                }
            }
            for r in rows
        ]
    jobs = [
        {
            "row": row,
            "star": _star(stars, int(row["tic"])),
            # What the inject run masked in its search and triage excluded from LEO-Vetter's input.
            "known": known_ephemerides(masks, int(row["tic"]), fallback, mask_sources),
            "criteria": crit,
            "triage": crit_triage.values,
            "level": level,
            **more,
        }
        for row, more in zip(rows, extra, strict=True)
    ]
    return run_jobs(replay_job, jobs, workers)


def _judge_novelty(
    results: list[dict],
    ok: str,
    stars: pd.DataFrame,
    catalog: pd.DataFrame,
    crit_triage: Criteria,
    crit_search: Criteria,
) -> None:
    """Novelty, as triage judges it, on each result whose `ok` column says "ok", in place."""
    for r in results:
        if r.get(ok) == "ok":
            result = judge_novelty(
                _star(stars, int(r["tic"])),
                _eph(r),
                catalog,
                crit_triage["novelty"],
                crit_search["match"],
            )
            r |= {
                "novelty": str(result.outcome),
                "novelty_category": result.evidence.get("category", ""),
                "novelty_reason": scrub(result.reason),
            }


def _injection_lines(tables: dict, counts: dict, statistic: str) -> list[str]:
    """The summary's account of the judged injections, after its opening paragraph."""
    return [
        f"Judged: {counts['ok']}. Not reproduced: {counts['not_reproduced']} (the search did not "
        f"match the injection at the rank, period and {statistic} the inject run recorded). Errors: "
        f"{counts['error']}. Only judged injections enter the shares below.",
        "",
        md_table(tables["outcomes"]),
        "",
        "`search` is the inject run's search completeness over the injections it searched. "
        "`leo_pc`, `novelty_pass` and `triage_pass` (both passed) are shares of the judged "
        "injections; `product` is `search` times `triage_pass`. Pixels are not replayed: an "
        "injected transit is not in the pixels, so `benchmark pixel-completeness` measures that "
        "step on the known planets.",
        "",
        "## By expected SNR",
        "",
        md_table(tables["by_snr"]),
        "",
        "## By injected period (days)",
        "",
        md_table(tables["by_period"]),
        "",
        "## By injected radius (Earth radii)",
        "",
        md_table(tables["by_radius"]),
        "",
        "## LEO-Vetter tests failed or not judged",
        "",
        md_table(tables["failed_tests"]),
        "",
    ]


def _replay_counts(rows: pd.DataFrame) -> dict[str, int]:
    statuses = rows["replay"].value_counts()
    return {s: int(statuses.get(s, 0)) for s in ("ok", "not_reproduced", "error")}


def _measure(crit_search: Criteria, level: float) -> tuple[str, str]:
    """The search's statistic at `level`, as the summary words it, and the statistic's name."""
    if crit_search["search"]["engine"] == "dips":
        return (
            f"a statistic (its group's combined depth over the red-noise error) of {level:.2f}",
            ("statistic"),
        )
    return f"SDE {level:.2f}", "SDE"


def _refuse(args, inject: dict, triaged: dict, crit_triage: Criteria) -> tuple[Criteria, float]:
    """Stops on any reason the replay would not plant and search as the inject run did or judge as the
    triage run did; otherwise returns the search criteria and the threshold."""
    injected, judged = args.inject_run.name, args.triage_run.name
    if args.production and not (inject.get("production") and triaged.get("production")):
        raise SystemExit(
            "production triage completeness needs a production inject run and triage run"
        )
    if inject.get("threshold") is None:
        raise SystemExit(f"{injected} ran without a threshold, so it did not recover at triage's")
    read = inject["inputs"]["threshold"]["sha256"]
    if triaged["inputs"]["threshold"]["sha256"] != read:
        raise SystemExit(f"{injected} and {judged} read different threshold files")
    threshold_file = runs_dir() / inject["threshold"]["run_id"] / "threshold.json"
    if not threshold_file.is_file() or sha256_file(threshold_file) != read:
        raise SystemExit(
            f"{threshold_file.parent.name}/threshold.json is not the threshold file {injected} read"
        )
    threshold = read_threshold(threshold_file)
    # The inject run refused a threshold made with other search code, so the threshold names its code.
    crit_search = check_reproducible(
        _as_search_run(inject, threshold["search_code_sha256"]), args.targets, "inject run"
    )
    if triaged["criteria"][0]["sha256"] != crit_search.sha256:
        raise SystemExit(f"{judged} ran other search criteria than {injected}")
    if triaged["inputs"].get("targets", {}).get("sha256") != sha256_file(args.targets):
        raise SystemExit(f"--targets differs from the targets {judged} judged")
    if sha256_file(repo_root() / "uv.lock") != inject["uv_lock_sha256"]:
        raise SystemExit(
            f"uv.lock differs from the one {injected} ran, so its search could find other signals"
        )
    check_mask_snapshot(inject, args.mask_catalogs, "inject run")
    # Triage records its mask snapshot's files under a mask_ prefix.
    masks = {
        k.removeprefix("mask_"): v for k, v in triaged["inputs"].items() if k.startswith("mask_")
    }
    check_mask_snapshot({"inputs": masks}, args.mask_catalogs, "triage run")
    for name, path in snapshot_inputs(args.catalogs).items():
        if triaged["inputs"].get(name, {}).get("sha256") != sha256_file(path):
            raise SystemExit(
                f"--catalogs differs from the snapshot {judged} judged novelty with ({name})"
            )
    check_triage_criteria(
        triaged["criteria"][1], crit_triage, ("leo", "leo_metrics", "novelty"), judged
    )
    problems = check_leo_code(triaged, repo_root())
    if problems:
        raise SystemExit(f"LEO-Vetter would not judge as in {judged}: " + "; ".join(problems))
    return crit_search, float(threshold["threshold"])


def cmd_triage_completeness(args) -> int:
    inject = _finished(args.inject_run, "benchmark-inject")
    triaged = _finished(args.triage_run, "triage")
    crit_triage = load_criteria(args.criteria_triage)
    crit_search, level = _refuse(args, inject, triaged, crit_triage)
    artefacts = _artefact_bins(args.inject_run, inject, crit_search)
    searched, recovered = _recovered(args.inject_run, args.workers)
    run = start_run(
        "benchmark-triage-completeness", [crit_search, crit_triage], args.production, sys.argv
    )
    run.record("inject_run", args.inject_run.resolve().name)
    run.record("triage_run", args.triage_run.resolve().name)
    threshold_run = inject["threshold"]["run_id"]
    run.record("threshold", {"value": level, "file": "threshold.json", "run_id": threshold_run})
    run.record_input("injections", args.inject_run / "injections.csv")
    run.record_input("targets", args.targets)
    for name, path in snapshot_inputs(args.catalogs).items():
        run.record_input(name, path)
    for name, path in snapshot_inputs(args.mask_catalogs).items():
        run.record_input(f"mask_{name}", path)
    if artefacts is not None:
        run.record_input(
            "artefacts", runs_dir() / inject["artefacts"]["run_id"] / "artefacts.parquet"
        )
    stars = pd.read_parquet(args.targets).set_index("tic")
    replays = _replays(
        recovered,
        stars,
        args.mask_catalogs,
        crit_search,
        crit_triage,
        level,
        level,
        artefacts,
        args.workers,
    )
    # Loaded only now: near a gigabyte at its peak, it would crowd the workers under a memory cap, and
    # its files are the ones triage loaded (checked above).
    catalog = load_v2_catalog(args.catalogs)
    _judge_novelty(replays, "replay", stars, catalog, crit_triage, crit_search)
    replayed = pd.DataFrame(replays, columns=[*KEYS, *REPLAY_COLUMNS])
    rows = searched.merge(replayed, on=KEYS, how="left")
    rows.to_csv(run.path / "rows.csv", index=False)
    tables = summarise(rows, _period_edges(crit_search))
    for name, table in tables.items():
        table.to_csv(run.path / f"{name}.csv", index=False)
    counts = _replay_counts(rows)
    steps = tables["outcomes"].set_index("step")
    measure, statistic = _measure(crit_search, level)
    lines = [
        f"# Triage completeness ({run.provenance['run_id']})",
        "",
        f"Inject run `{args.inject_run.resolve().name}`: {len(rows)} injections searched, "
        f"{len(recovered)} recovered at {measure} or above (the threshold from "
        f"`{threshold_run}`). Each recovered injection was planted and searched again as the inject "
        "run did it, then judged by novelty and LEO-Vetter's flux tests as triage run "
        f"`{args.triage_run.resolve().name}` judged its signals, on the signal the search matched to "
        "the injection, with the star's other signals at or above the threshold dropped.",
        "",
        *_injection_lines(tables, counts, statistic),
    ]
    (run.path / "summary.md").write_text("\n".join(lines))
    run.finish(
        searched=len(rows),
        recovered=len(recovered),
        judged=counts["ok"],
        not_reproduced=counts["not_reproduced"],
        error=counts["error"],
        **{step: steps.loc[step].to_dict() for step in steps.index},
    )
    print("\n".join(lines))
    return 0


def control_job(job: dict) -> dict:
    """One recovered control's matched signal judged by LEO-Vetter's flux tests as triage judges a
    signal: on its host's light curve with no known object excluded, as the controls run searched
    it with masks off, and with the host's other signals at or above the level dropped."""
    signal = job["signal"]
    base = {"toi": job["toi"], "tic": job["tic"], **{k: signal[k] for k in EPHEMERIS}}
    try:
        lc = LightCurve.load(lc_dir() / f"{job['tic']}.npz")
        others = [_eph(o) for o in job["others"]]
        flux, outcome, _ = judge_flux(
            lc, job["star"], _eph(signal), others, [], job["detrend"], job["triage"]
        )
    except Exception as exc:  # one bad control must not stop the run; it is recorded
        return {**base, "judged": "error", "judged_reason": scrub(f"{type(exc).__name__}: {exc}")}
    return {
        **base,
        "judged": "ok",
        "judged_reason": "",
        "leo_flux": str(flux.outcome),
        "leo_disposition": flux.evidence.get("disposition"),
        "leo_reason": scrub(flux.reason),
        **{k: ", ".join(getattr(outcome, k)) if outcome else "" for k in LEO_LISTS},
    }


def _calibration_inject(args, inject: dict) -> tuple[Criteria, float, float]:
    """Stops on any reason the replay would not plant and search as the inject run did; otherwise
    returns its search criteria, the level it recovered at and its search's continue_sde."""
    name = args.inject_run.name
    if args.targets is None or args.mask_catalogs is None:
        raise SystemExit("--inject-run needs --targets and --mask-catalogs")
    code = inject.get("search_code_sha256")
    if code is None:
        raise SystemExit(
            f"{name} records no search code hash, so its search cannot be checked before it is "
            "replayed; only a dips inject run records one"
        )
    crit_search = check_reproducible(_as_search_run(inject, code), args.targets, "inject run")
    if sha256_file(repo_root() / "uv.lock") != inject["uv_lock_sha256"]:
        raise SystemExit(
            f"uv.lock differs from the one {name} ran, so its search could find other signals"
        )
    check_mask_snapshot(inject, args.mask_catalogs, "inject run")
    ran = inject.get("threshold")
    if ran is not None:
        return crit_search, float(ran["value"]), float(ran["value"])
    # As cmd_inject: without a threshold the search keeps its own continue_sde, and an injection is
    # recovered at provisional_sde.
    return (
        crit_search,
        float(crit_search["benchmark"]["provisional_sde"]),
        float(crit_search["search"]["continue_sde"]),
    )


def _calibration_controls(args, controls: dict) -> tuple[Criteria, float]:
    """Stops on any reason the controls run's controls cannot be judged as it searched them;
    otherwise returns its search criteria and the level it held them to."""
    name = args.controls_run.name
    if controls.get("scramble") is not None:
        raise SystemExit(f"{name} is a null (scrambled) run, so its controls were scrambled too")
    if "controls" not in controls["inputs"]:
        raise SystemExit(f"{name} searched no controls")
    if args.control_targets is None:
        raise SystemExit("--controls-run needs --control-targets")
    if sha256_file(args.control_targets) != controls["inputs"]["control_targets"]["sha256"]:
        raise SystemExit(f"--control-targets differs from the control targets {name} read")
    entry = controls["criteria"][0]
    path = Path(entry["file"])
    crit_search = load_criteria(path) if path.is_file() else None
    if crit_search is None or crit_search.sha256 != entry["sha256"]:
        raise SystemExit(f"the search criteria file changed since {name} ran")
    ran = controls.get("threshold")
    # As longsearch held its controls: to the threshold it ran at, or provisional_sde without one.
    level = float(ran["value"]) if ran else float(crit_search["benchmark"]["provisional_sde"])
    return crit_search, level


def _control_jobs(
    run_dir: Path, crit_search: Criteria, crit_triage: Criteria, level: float, args
) -> tuple[pd.DataFrame, list[dict], pd.DataFrame]:
    """control_job's jobs, one per control the run recovered, refused when a host's light curve
    changed since; with the run's controls table and the control hosts' targets."""
    table = pd.read_csv(run_dir / "controls.csv", dtype={"toi": str}, float_precision="round_trip")
    # Only the controls' rows: the run may also hold sample stars' groups, which the calibration
    # never reads (design 4.4).
    control = [("control", "==", True)]
    signals = pd.read_parquet(run_dir / "signals.parquet", filters=control)
    hosts = pd.read_parquet(run_dir / "stars.parquet", filters=control)
    recovered = table[table["recovered"].astype(bool)]
    # A refetch since the run would judge other data than it searched.
    check_light_curves(
        hosts.assign(control=False),
        sorted({int(t) for t in recovered["tic"]}),
        args.workers,
        "controls run",
    )
    stars = pd.read_parquet(args.control_targets).set_index("tic")
    jobs = []
    for r in recovered.to_dict("records"):
        tic, rank = int(r["tic"]), int(r["rank"])
        own = signals[signals["tic"] == tic]
        jobs.append(
            {
                "toi": r["toi"],
                "tic": tic,
                "signal": own[own["rank"] == rank].iloc[0].to_dict(),
                "others": own[(own["rank"] != rank) & (own["sde"] >= level)].to_dict("records"),
                "star": _star(stars, tic),
                "detrend": crit_search["detrend"],
                "triage": crit_triage.values,
            }
        )
    return table, jobs, stars


def cmd_triage_calibration(args) -> int:
    """Slice B's calibration (decision 0045): an inject run's recovered injections, replayed as
    triage completeness replays them, and a longsearch run's recovered controls, judged by novelty
    and LEO-Vetter's flux tests under `--criteria-triage`, with no triage run or threshold run to
    hold them to. Never production."""
    if args.production:
        raise SystemExit(
            "triage calibration judges under a criteria file no triage run used, so it is never "
            "a production run"
        )
    if args.inject_run is None and args.controls_run is None:
        raise SystemExit("give --inject-run, --controls-run or both")
    crit_triage = load_criteria(args.criteria_triage)
    searches = []
    if args.inject_run:
        inject = _finished(args.inject_run, "benchmark-inject")
        crit_search, level, continue_sde = _calibration_inject(args, inject)
        artefacts = _artefact_bins(args.inject_run, inject, crit_search)
        searched, recovered = _recovered(args.inject_run, args.workers)
        searches.append(crit_search)
    if args.controls_run:
        controls = _finished(args.controls_run, "longsearch")
        crit_controls, control_level = _calibration_controls(args, controls)
        table, control_jobs, hosts = _control_jobs(
            args.controls_run, crit_controls, crit_triage, control_level, args
        )
        searches.append(crit_controls)
    if len({c.sha256 for c in searches}) > 1:
        raise SystemExit(
            f"{args.inject_run.name} and {args.controls_run.name} ran other search criteria: one "
            "calibration trial judges one setting"
        )
    run = start_run("benchmark-triage-calibration", [searches[0], crit_triage], False, sys.argv)
    for name, path in snapshot_inputs(args.catalogs).items():
        run.record_input(name, path)
    lines = [
        f"# Triage calibration ({run.provenance['run_id']})",
        "",
        f"Not a production run. Novelty and LEO-Vetter's flux tests judged under "
        f"`{args.criteria_triage.name}` (sha256 in provenance.json), with no triage run: its "
        "`[novelty]`, `[leo]` and `[leo_metrics]` are the ones measured.",
        "",
    ]
    summary: dict = {}
    replays, results = [], []
    if args.inject_run:
        run.record("inject_run", args.inject_run.resolve().name)
        run.record_input("injections", args.inject_run / "injections.csv")
        run.record_input("targets", args.targets)
        for name, path in snapshot_inputs(args.mask_catalogs).items():
            run.record_input(f"mask_{name}", path)
        if artefacts is not None:
            run.record_input(
                "artefacts", runs_dir() / inject["artefacts"]["run_id"] / "artefacts.parquet"
            )
        stars = pd.read_parquet(args.targets).set_index("tic")
        replays = _replays(
            recovered,
            stars,
            args.mask_catalogs,
            crit_search,
            crit_triage,
            level,
            continue_sde,
            artefacts,
            args.workers,
        )
    if args.controls_run:
        run.record("controls_run", args.controls_run.resolve().name)
        for name in ("controls", "signals", "stars"):
            ext = "csv" if name == "controls" else "parquet"
            run.record_input(f"controls_run_{name}", args.controls_run / f"{name}.{ext}")
        run.record_input("control_targets", args.control_targets)
        results = run_jobs(control_job, control_jobs, args.workers)
    # Loaded only now, after the workers: near a gigabyte at its peak.
    catalog = load_v2_catalog(args.catalogs)
    if args.inject_run:
        _judge_novelty(replays, "replay", stars, catalog, crit_triage, crit_search)
        replayed = pd.DataFrame(replays, columns=[*KEYS, *REPLAY_COLUMNS])
        rows = searched.merge(replayed, on=KEYS, how="left")
        rows.to_csv(run.path / "rows.csv", index=False)
        tables = summarise(rows, _period_edges(crit_search))
        for name, part in tables.items():
            part.to_csv(run.path / f"{name}.csv", index=False)
        counts = _replay_counts(rows)
        measure, statistic = _measure(crit_search, level)
        lines += [
            "## Injections",
            "",
            f"Inject run `{args.inject_run.resolve().name}`: {len(rows)} injections searched, "
            f"{len(recovered)} recovered at {measure} or above. Each recovered injection was "
            "planted and searched again as the inject run did it, then judged on the signal the "
            "search matched to the injection, with the star's other signals at or above that "
            "level dropped.",
            "",
            *_injection_lines(tables, counts, statistic),
        ]
        steps = tables["outcomes"].set_index("step")
        summary["injections"] = {
            "searched": len(rows),
            "recovered": len(recovered),
            "judged": counts["ok"],
            "not_reproduced": counts["not_reproduced"],
            "error": counts["error"],
            **{step: steps.loc[step].to_dict() for step in steps.index},
        }
    if args.controls_run:
        _judge_novelty(results, "judged", hosts, catalog, crit_triage, crit_controls)
        rows = table.merge(
            pd.DataFrame(results, columns=CONTROL_COLUMNS), on=["toi", "tic"], how="left"
        )
        rows.to_csv(run.path / "controls.csv", index=False)
        judged = rows[rows["judged"].eq("ok")]
        tables = judged_tables(judged, "controls")
        for name, part in tables.items():
            part.to_csv(run.path / f"controls_{name}.csv", index=False)
        measure, _ = _measure(crit_controls, control_level)
        shown = ["toi", "tic", "required", "found_period", "sde", "rank", "leo_flux"]
        shown += ["leo_disposition", "novelty", "novelty_category", *LEO_LISTS]
        lines += [
            "## Controls",
            "",
            f"Controls run `{args.controls_run.resolve().name}`: {len(rows)} controls, "
            f"{int(rows['recovered'].astype(bool).sum())} recovered at {measure} or above, "
            f"{len(judged)} judged. Each recovered control's matched signal was judged on its "
            "host's light curve with masks off, as the run searched it, with the host's other "
            "signals at or above that level dropped. Novelty judges a control as it would a new "
            "signal, so a catalogued planet does not pass it.",
            "",
            md_table(tables["outcomes"]),
            "",
            md_table(judged.reindex(columns=shown)),
            "",
            "### LEO-Vetter tests failed or not judged, on the controls",
            "",
            md_table(tables["failed_tests"]),
            "",
        ]
        steps = tables["outcomes"].set_index("step")
        summary["controls"] = {
            "controls": len(rows),
            "recovered": int(rows["recovered"].astype(bool).sum()),
            "judged": len(judged),
            **{step: steps.loc[step].to_dict() for step in steps.index},
        }
    (run.path / "summary.md").write_text("\n".join(lines))
    run.finish(**summary)
    print("\n".join(lines))
    return 0


def cmd_pixel_completeness(args) -> int:
    crit_triage = load_criteria(args.criteria_triage)
    planets = pd.read_csv(args.known, dtype={"toi": str}, float_precision="round_trip")
    stars = pd.read_parquet(args.targets).set_index("tic")
    missing = sorted(int(t) for t in set(planets["tic"]) - set(stars.index))
    if missing:
        raise SystemExit(f"--targets {args.targets.name} has no row for hosts {missing}")
    run = start_run("benchmark-pixel-completeness", [crit_triage], args.production, sys.argv)
    run.record_input("known", args.known)
    run.record_input("targets", args.targets)
    # transit-diffImage names its files by TIC, planet number and sector, so every planet gets a
    # directory of its own, and planet number 1 never meets another planet's images.
    tdi = data_dir() / "tdi" / run.provenance["run_id"]
    rows, jobs = [], []
    for p in planets.to_dict("records"):
        tic = int(p["tic"])
        path = lc_dir() / f"{tic}.npz"
        rows.append(
            {
                **{k: p[k] for k in ("toi", "tic", "period", "t0", "duration")},
                "lc_sha256": sha256_file(path) if path.exists() else None,
            }
        )
        jobs.append(
            {
                # The catalog ephemeris where triage hands over LEO-Vetter's fit.
                "metrics": {
                    "tic": tic,
                    "planetno": 1,
                    "per": p["period"],
                    "epo": p["t0"],
                    "dur": p["duration"],
                },
                "star": _star(stars, tic),
                # As triage: every sector the light curve holds, none without one.
                "sectors": sorted(int(s) for s in LightCurve.load(path).sources)
                if path.exists()
                else [],
                "cfg": crit_triage["pixels"],
                "tdi": tdi / f"{tic}-{p['toi']}",
            }
        )
    # TESScut allows 5 requests a second; as in triage, four planets at a time stays well inside it.
    results = run_jobs(_pixel_job, jobs, min(4, args.workers))
    (run.path / "evidence").mkdir()
    for row, result in zip(rows, results, strict=True):
        run.write_json(f"evidence/{row['tic']}-{row['toi']}.json", result)
        row |= {
            "pixels": result["outcome"],
            "pixels_reason": scrub(result["reason"]),
            "offset_qual_arcsec": result["evidence"].get("offset_qual_arcsec", np.nan),
            "good_sectors": len(result["evidence"].get("sectors", [])),
        }
    table = pd.DataFrame(rows)
    table.to_csv(run.path / "pixels.csv", index=False)
    counts = {o: int(table["pixels"].eq(o).sum()) for o in OUTCOMES}
    lines = [
        f"# Pixel completeness ({run.provenance['run_id']})",
        "",
        f"The pixel check, with `{args.criteria_triage.name}`'s `[pixels]`, on {len(table)} known "
        f"planets from `{args.known.name}` at their catalog ephemerides: pass {counts['pass']}, "
        f"fail {counts['fail']}, inconclusive {counts['inconclusive']}. `offset_qual_arcsec` is the "
        "best-quality sector's offset.",
        "",
        md_table(
            table[
                [
                    "toi",
                    "tic",
                    "period",
                    "pixels",
                    "offset_qual_arcsec",
                    "good_sectors",
                    "pixels_reason",
                ]
            ]
        ),
        "",
    ]
    (run.path / "summary.md").write_text("\n".join(lines))
    run.finish(planets=len(table), **counts)
    print("\n".join(lines))
    return 0
