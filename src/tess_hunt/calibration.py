"""Slice B's calibration mode (decision 0045): recovered injections and controls judged by novelty and
LEO-Vetter's flux tests under a named triage criteria file, with no triage run. An inject run's
recovered injections are replayed as triage completeness replays them; a longsearch run's recovered
controls are judged on the signals it found. Never production."""

import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from tess_hunt.benchmark import md_table
from tess_hunt.catalogs import known_ephemerides, load_known, snapshot_inputs
from tess_hunt.completeness import (
    KEYS,
    LEO_LISTS,
    REPLAY_COLUMNS,
    _artefact_bins,
    _as_search_run,
    _finished,
    _injection_lines,
    _judge_novelty,
    _measure,
    _period_edges,
    _recovered,
    _replay_counts,
    _replays,
    judged_tables,
    summarise,
)
from tess_hunt.config import Criteria, lc_dir, load_criteria, runs_dir
from tess_hunt.ephemeris import Ephemeris, ephemeris_match
from tess_hunt.leo_artefacts import bins_by_star, excludes_artefacts
from tess_hunt.lightcurve import LightCurve
from tess_hunt.pool import run_jobs
from tess_hunt.provenance import repo_root, scrub, sha256_file, start_run
from tess_hunt.threshold import (
    artefact_file,
    check_light_curves,
    check_mask_snapshot,
    check_reproducible,
    load_v2_catalog,
)
from tess_hunt.triage import _eph, _star, judge_flux

# The lead, left out of every calibration set (design 4.4).
LEAD = 410399327
# An inject row's columns that describe the star's own search, not the injection: on a sample star
# they are its natural groups, which the calibration never reads (design 4.4).
STAR_SEARCH_COLUMNS = ("top_statistic", "n_groups_tried", "n_vetoed", "n_shorter")
# classify's columns that name the star's top signal when nothing matched (rank 0).
UNMATCHED_COLUMNS = ("found_period", "sde")
EPHEMERIS = ("period", "t0", "duration", "depth")
# What the mode records of each recovered control it judges; the judged signal's period is the
# controls table's found_period.
CONTROL_COLUMNS = [
    "toi",
    "tic",
    "masked_periods",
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


def refuse_lead(tics, name: str) -> None:
    if LEAD in {int(t) for t in tics}:
        raise SystemExit(f"{name} holds TIC {LEAD}, which every calibration set leaves out")


def without_star_search(rows: pd.DataFrame) -> pd.DataFrame:
    """`rows` without what they say of a star's own groups: the search's counts and top statistic,
    and the top signal classify names when nothing matched."""
    rows = rows.drop(columns=[c for c in STAR_SEARCH_COLUMNS if c in rows])
    rows.loc[rows["rank"].eq(0), list(UNMATCHED_COLUMNS)] = np.nan
    return rows


def neighbours(
    known: pd.DataFrame, tic: int, period: float, crit_search: Criteria
) -> list[Ephemeris]:
    """The host's catalogued objects that triage would exclude from LEO-Vetter's input, less the
    control's own entries: every entry at its catalog period, whatever its epoch, since one planet
    can have entries in two catalogs (HD 28109 d has two)."""
    detrend_cfg = crit_search["detrend"]
    found = known_ephemerides(
        known, tic, detrend_cfg["fallback_duration_days"], tuple(detrend_cfg["mask_sources"])
    )
    own = Ephemeris(period, float("nan"), 0.0)
    sigma_p = crit_search["match"]["sigma_p"]
    return [e for e in found if ephemeris_match(e, own, (1.0,), sigma_p) is None]


def control_job(job: dict) -> dict:
    """One recovered control's matched signal judged by LEO-Vetter's flux tests as triage judges a
    signal: its host's other catalogued objects excluded, and the host's other signals at or above
    the level dropped."""
    signal = job["signal"]
    base = {"toi": job["toi"], "tic": job["tic"], **{k: signal[k] for k in EPHEMERIS}}
    # A catalog that lists the control at another period would mask its own transits; this shows it.
    base["masked_periods"] = ", ".join(f"{p:g}" for p in sorted(e.period for e in job["known"]))
    try:
        lc = LightCurve.load(lc_dir() / f"{job['tic']}.npz")
        others = [_eph(o) for o in job["others"]]
        flux, outcome, _ = judge_flux(
            lc,
            job["star"],
            _eph(signal),
            others,
            job["known"],
            job["detrend"],
            job["triage"],
            job.get("leo_artefacts"),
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


@dataclass
class Injections:
    """An inject run's recovered injections, replayed as triage completeness replays them."""

    args: object
    crit: Criteria
    level: float
    continue_sde: float
    # The bins a dips run dropped dips in, and the run that made them; None for a slice A run.
    artefacts: pd.DataFrame | None
    artefacts_run: str | None
    searched: pd.DataFrame
    recovered: pd.DataFrame
    stars: pd.DataFrame | None = None
    results: list = field(default_factory=list)

    @classmethod
    def open(cls, args) -> "Injections":
        """Stops on any reason the replay would not plant and search as the inject run did."""
        name = args.inject_run.name
        inject = _finished(args.inject_run, "benchmark-inject")
        if args.targets is None or args.mask_catalogs is None:
            raise SystemExit("--inject-run needs --targets and --mask-catalogs")
        refuse_lead(pd.read_csv(args.inject_run / "injections.csv", usecols=["tic"])["tic"], name)
        code = inject.get("search_code_sha256")
        if code is None:
            raise SystemExit(
                f"{name} records no search code hash, so its search cannot be checked before it is "
                "replayed; only a dips inject run records one"
            )
        crit = check_reproducible(_as_search_run(inject, code), args.targets, "inject run")
        if sha256_file(repo_root() / "uv.lock") != inject["uv_lock_sha256"]:
            raise SystemExit(
                f"uv.lock differs from the one {name} ran, so its search could find other signals"
            )
        check_mask_snapshot(inject, args.mask_catalogs, "inject run")
        ran = inject.get("threshold")
        # As cmd_inject: without a threshold the search keeps its own continue_sde, and an injection
        # is recovered at provisional_sde.
        level = float(ran["value"]) if ran else float(crit["benchmark"]["provisional_sde"])
        continue_sde = float(ran["value"]) if ran else float(crit["search"]["continue_sde"])
        artefacts = _artefact_bins(args.inject_run, inject, crit)
        source = None if artefacts is None else inject["artefacts"]["run_id"]
        searched, recovered = _recovered(args.inject_run, args.workers)
        return cls(args, crit, level, continue_sde, artefacts, source, searched, recovered)

    def record(self, run) -> None:
        args = self.args
        run.record("inject_run", args.inject_run.resolve().name)
        run.record_input("injections", args.inject_run / "injections.csv")
        run.record_input("targets", args.targets)
        for name, path in snapshot_inputs(args.mask_catalogs).items():
            run.record_input(f"mask_{name}", path)
        if self.artefacts_run is not None:
            run.record_input("artefacts", runs_dir() / self.artefacts_run / "artefacts.parquet")

    def judge(self, crit_triage: Criteria) -> None:
        args = self.args
        self.stars = pd.read_parquet(args.targets).set_index("tic")
        self.results = _replays(
            self.recovered,
            self.stars,
            args.mask_catalogs,
            self.crit,
            crit_triage,
            self.level,
            self.continue_sde,
            self.artefacts,
            args.workers,
        )

    def write(self, run, catalog: pd.DataFrame, crit_triage: Criteria) -> tuple[list[str], dict]:
        _judge_novelty(self.results, "replay", self.stars, catalog, crit_triage, self.crit)
        replayed = pd.DataFrame(self.results, columns=[*KEYS, *REPLAY_COLUMNS])
        rows = without_star_search(self.searched.merge(replayed, on=KEYS, how="left"))
        rows.to_csv(run.path / "rows.csv", index=False)
        dips = self.crit["search"]["engine"] == "dips"
        tables = summarise(rows, _period_edges(self.crit), outside=dips)
        for name, part in tables.items():
            part.to_csv(run.path / f"{name}.csv", index=False)
        counts = _replay_counts(rows)
        measure, statistic = _measure(self.crit, self.level)
        lines = [
            "## Injections",
            "",
            f"Inject run `{self.args.inject_run.resolve().name}`: {len(rows)} injections searched, "
            f"{len(self.recovered)} recovered at {measure} or above. Each recovered injection was "
            "planted and searched again as the inject run did it, then judged on the signal the "
            "search matched to the injection, with the star's other signals at or above that "
            "level dropped. rows.csv leaves out what a row says of the star's own groups.",
            "",
            *_injection_lines(tables, counts, statistic),
        ]
        steps = tables["outcomes"].set_index("step")
        summary = {
            "searched": len(rows),
            "recovered": len(self.recovered),
            "judged": counts["ok"],
            "not_reproduced": counts["not_reproduced"],
            "error": counts["error"],
            **{step: steps.loc[step].to_dict() for step in steps.index},
        }
        return lines, summary


@dataclass
class Controls:
    """A longsearch run's recovered controls, judged on the signals it found."""

    args: object
    crit: Criteria
    level: float
    table: pd.DataFrame
    jobs: list[dict]
    stars: pd.DataFrame
    # The file of the bins the run dropped dips in, when the triage criteria leave them out.
    artefacts: Path | None = None
    results: list = field(default_factory=list)

    @classmethod
    def open(cls, args, crit_triage: Criteria) -> "Controls":
        """Stops on any reason the run's controls cannot be judged as triage judges a signal."""
        run_dir, name = args.controls_run, args.controls_run.name
        controls = _finished(run_dir, "longsearch")
        if controls.get("scramble") is not None:
            raise SystemExit(
                f"{name} is a null (scrambled) run, so its controls were scrambled too"
            )
        if "controls" not in controls["inputs"]:
            raise SystemExit(f"{name} searched no controls")
        if args.control_targets is None or args.mask_catalogs is None:
            raise SystemExit("--controls-run needs --control-targets and --mask-catalogs")
        if sha256_file(args.control_targets) != controls["inputs"]["control_targets"]["sha256"]:
            raise SystemExit(f"--control-targets differs from the control targets {name} read")
        # The snapshot triage would exclude the hosts' catalogued objects with.
        check_mask_snapshot(controls, args.mask_catalogs, "controls run")
        entry = controls["criteria"][0]
        path = Path(entry["file"])
        crit = load_criteria(path) if path.is_file() else None
        if crit is None or crit.sha256 != entry["sha256"]:
            raise SystemExit(f"the search criteria file changed since {name} ran")
        artefacts = None
        if excludes_artefacts(crit_triage):
            artefacts = artefact_file(run_dir, controls, args.criteria_triage)
        ran = controls.get("threshold")
        # As longsearch held its controls: to the threshold it ran at, or provisional_sde without one.
        level = float(ran["value"]) if ran else float(crit["benchmark"]["provisional_sde"])
        table = pd.read_csv(
            run_dir / "controls.csv", dtype={"toi": str}, float_precision="round_trip"
        )
        refuse_lead(table["tic"], name)
        # Only the controls' rows: the run may also hold sample stars' groups, which the
        # calibration never reads (design 4.4).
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
        known = load_known(args.mask_catalogs)
        bins = {}
        if artefacts is not None:
            window = crit["artefacts"]["artefact_window_days"]
            hosts_judged = sorted({int(t) for t in recovered["tic"]})
            bins = bins_by_star(
                pd.read_parquet(artefacts), window, [_star(stars, t) for t in hosts_judged]
            )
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
                    "known": neighbours(known, tic, float(r["period"]), crit),
                    "star": _star(stars, tic),
                    "detrend": crit["detrend"],
                    "triage": crit_triage.values,
                    "leo_artefacts": bins.get(tic),
                }
            )
        return cls(args, crit, level, table, jobs, stars, artefacts)

    def record(self, run) -> None:
        args = self.args
        run.record("controls_run", args.controls_run.resolve().name)
        for name, ext in (("controls", "csv"), ("signals", "parquet"), ("stars", "parquet")):
            run.record_input(f"controls_run_{name}", args.controls_run / f"{name}.{ext}")
        run.record_input("control_targets", args.control_targets)
        for name, path in snapshot_inputs(args.mask_catalogs).items():
            run.record_input(f"mask_{name}", path)
        if self.artefacts is not None:
            run.record_input("controls_run_artefacts", self.artefacts)

    def judge(self, crit_triage: Criteria) -> None:
        self.results = run_jobs(control_job, self.jobs, self.args.workers)

    def write(self, run, catalog: pd.DataFrame, crit_triage: Criteria) -> tuple[list[str], dict]:
        _judge_novelty(self.results, "judged", self.stars, catalog, crit_triage, self.crit)
        judged_rows = pd.DataFrame(self.results, columns=CONTROL_COLUMNS)
        rows = without_star_search(self.table.merge(judged_rows, on=["toi", "tic"], how="left"))
        rows.to_csv(run.path / "controls.csv", index=False)
        judged = rows[rows["judged"].eq("ok")]
        tables = judged_tables(judged, "controls")
        for name, part in tables.items():
            part.to_csv(run.path / f"controls_{name}.csv", index=False)
        measure, _ = _measure(self.crit, self.level)
        shown = ["toi", "tic", "required", "found_period", "sde", "rank", "leo_flux"]
        shown += ["leo_disposition", "novelty", "novelty_category", *LEO_LISTS, "masked_periods"]
        recovered = int(rows["recovered"].astype(bool).sum())
        lines = [
            "## Controls",
            "",
            f"Controls run `{self.args.controls_run.resolve().name}`: {len(rows)} controls, "
            f"{recovered} recovered at {measure} or above, {len(judged)} judged. Each recovered "
            "control's matched signal was judged on its host's light curve with the host's other "
            "catalogued objects excluded, as triage excludes them, its own catalog entries kept, "
            "and the host's other signals at or above that level dropped. Novelty judges a control "
            "as it would a new signal, so a catalogued planet does not pass it.",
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
        summary = {
            "controls": len(rows),
            "recovered": recovered,
            "judged": len(judged),
            **{step: steps.loc[step].to_dict() for step in steps.index},
        }
        return lines, summary


def cmd_triage_calibration(args) -> int:
    if args.production:
        raise SystemExit(
            "triage calibration judges under a criteria file no triage run used, so it is never "
            "a production run"
        )
    if args.inject_run is None and args.controls_run is None:
        raise SystemExit("give --inject-run, --controls-run or both")
    crit_triage = load_criteria(args.criteria_triage)
    parts = {}
    if args.inject_run:
        parts["injections"] = Injections.open(args)
    if args.controls_run:
        parts["controls"] = Controls.open(args, crit_triage)
    if len({part.crit.sha256 for part in parts.values()}) > 1:
        raise SystemExit(
            f"{args.inject_run.name} and {args.controls_run.name} ran other search criteria: one "
            "calibration trial judges one setting"
        )
    crit_search = next(iter(parts.values())).crit
    run = start_run("benchmark-triage-calibration", [crit_search, crit_triage], False, sys.argv)
    for name, path in snapshot_inputs(args.catalogs).items():
        run.record_input(name, path)
    for part in parts.values():
        part.record(run)
        part.judge(crit_triage)
    # Loaded only now, after the workers: near a gigabyte at its peak.
    catalog = load_v2_catalog(args.catalogs)
    lines = [
        f"# Triage calibration ({run.provenance['run_id']})",
        "",
        f"Not a production run. Novelty and LEO-Vetter's flux tests judged under "
        f"`{args.criteria_triage.name}` (sha256 in provenance.json), with no triage run: its "
        "`[novelty]`, `[leo]` and `[leo_metrics]` are the ones measured.",
        "",
    ]
    summary = {}
    for name, part in parts.items():
        part_lines, summary[name] = part.write(run, catalog, crit_triage)
        lines += part_lines
    (run.path / "summary.md").write_text("\n".join(lines))
    run.finish(**summary)
    print("\n".join(lines))
    return 0
