"""The null threshold (decision 0019): the highest SDE among scrambled signals that pass LEO-Vetter's
false-alarm tests, and the guards that tie a production search to it."""

import json
import math
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

import numpy as np
import pandas as pd

from tess_hunt import longsearch
from tess_hunt.catalogs import known_ephemerides, load_known, snapshot_inputs
from tess_hunt.config import Criteria, lc_dir, load_criteria, runs_dir
from tess_hunt.detrend import detrend
from tess_hunt.ephemeris import Ephemeris, ephemeris_match, in_transit
from tess_hunt.leo import leo_flux
from tess_hunt.leo_artefacts import bins_by_star, excludes_artefacts, leo_exclude
from tess_hunt.lightcurve import LightCurve
from tess_hunt.pool import run_jobs
from tess_hunt.provenance import repo_root, scrub, sha256_file, start_run
from tess_hunt.search import (
    search_code_sha256,
    search_input,
    search_star,
    star_params,
    stellar_density,
)

# The share of a null signal's in-transit cadences that must lie in one real signal's transits for the
# trace-back to call it made of them. The trace-back is evidence for the maintainer's review and decides
# nothing, so this is not a criterion.
OWN_TRANSITS_SHARE = 0.5

# LEO-Vetter's code is the leo-vetter that uv.lock pins, this wrapper and the mask of its input; its settings are
# criteria, and the detrend and light-curve code it calls is in the search code hash, both checked apart.
LEO_WRAPPER = "src/tess_hunt/leo.py"
LEO_ARTEFACTS = "src/tess_hunt/leo_artefacts.py"

# The trace-back's fields when it cannot say either way.
UNTRACED = {
    "built": None,
    "overlap": None,
    "period": None,
    "sde": None,
    "n_cadences": 0,
    "reason": "",
}


def exclude_known(
    signals: pd.DataFrame, known: pd.DataFrame, harmonics, sigma_p: float
) -> pd.Series:
    """For each null signal, the name of a known object on its own star that it matches on period, or ''.
    Real binaries and planets survive scrambling; they are not false alarms (Kunimoto et al. 2025, 5.5)."""
    by_tic = {int(t): g for t, g in known.groupby("tic")}
    names = []
    for s in signals.itertuples():
        found = ""
        for row in by_tic.get(int(s.tic), pd.DataFrame()).itertuples():
            if not (np.isfinite(row.period) and row.period > 0):
                continue
            ref = Ephemeris(float(row.period), float("nan"), 0.1)
            if (
                ephemeris_match(Ephemeris(s.period, s.t0, s.duration), ref, harmonics, sigma_p)
                is not None
            ):
                found = str(row.name)
                break
        names.append(found)
    return pd.Series(names, index=signals.index)


def compute_threshold(
    candidates: pd.DataFrame, evaluate: Callable[[list[dict]], list[dict]], batch: int
) -> tuple[float | None, pd.DataFrame]:
    rows = candidates.sort_values("sde", ascending=False).to_dict("records")
    evaluated: list[dict] = []
    for start in range(0, len(rows), batch):
        results = evaluate(rows[start : start + batch])
        evaluated += results
        # Every higher SDE has been judged by now, so the first batch with a pass holds the threshold. A
        # signal LEO-Vetter could not judge counts as a pass, so evaluation goes on until a batch holds a
        # judged one: the threshold as it would be if unjudged signals did not count.
        if any(r["passes_fa"] and r["judged"] for r in results):
            break
    passing = [r["sde"] for r in evaluated if r["passes_fa"]]
    return (max(passing) if passing else None), pd.DataFrame(evaluated)


def _finite_number(value) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def check_search(search_provenance: dict, threshold: dict, thresholds: list[dict]) -> list[str]:
    """Why triage must refuse a search; empty when it may go ahead."""
    problems = []
    criteria = search_provenance["criteria"][0]["sha256"]
    code = search_provenance.get("search_code_sha256")
    if criteria != threshold["search_criteria_sha256"]:
        problems.append("the search ran other criteria than the null behind its threshold")
    if code != threshold["search_code_sha256"]:
        problems.append("the search ran other code than the null behind its threshold")
    ran = search_provenance.get("threshold")
    if ran is None:
        problems.append("the search ran without a threshold")
        return problems
    # Provenance writes a NaN as null, so the value is checked before any comparison.
    value = ran.get("value")
    if not _finite_number(value):
        problems.append(f"the search's continue_sde {value!r} is not a finite number")
        return problems
    if not value >= threshold["threshold"]:
        problems.append(
            f"the search's continue_sde {value} is below its threshold {threshold['threshold']}"
        )
    same = [
        t["threshold"]
        for t in thresholds
        if t["search_criteria_sha256"] == criteria and t["search_code_sha256"] == code
    ]
    # Spec 5.4: the threshold is recomputed as the null grows, and a run below the current value fails.
    if same and not value >= max(same):
        problems.append(
            f"the search's continue_sde {value} is below the current null threshold {max(same)}"
        )
    return problems


def all_thresholds(runs: Path) -> list[dict]:
    out = []
    for path in sorted(runs.glob("*-threshold-*/threshold.json")):
        if json.loads((path.parent / "provenance.json").read_text())["ended_at"] is not None:
            out.append(json.loads(path.read_text()))
    return out


def _leo_job(job: dict) -> dict:
    row = job["row"]
    # A null signal counts toward the threshold unless a false-alarm test definitely rejects it: a signal
    # LEO-Vetter could not judge is not cleared as a false alarm, so it can raise the threshold, never lower it.
    out = {
        **row,
        "passes_fa": True,
        "judged": False,
        "why_unjudged": "",
        "disposition": None,
        "fa_failed": [],
        "unknown": [],
    }
    try:
        observed = LightCurve.load(lc_dir() / f"{int(row['tic'])}.npz")
        bins = job.get("leo_artefacts")
        if bins is None:
            lc, exclude = search_input(observed, job["known"], job["search"], job["seed"])
        else:
            lc, known, order = longsearch.search_input(
                observed, job["known"], job["search"], job["seed"]
            )
            exclude = leo_exclude(observed.time, observed.sector, known, bins, order)
        others = [Ephemeris(o["period"], o["t0"], o["duration"]) for o in job["others"]]
        eph = Ephemeris(row["period"], row["t0"], row["duration"], row["depth"])
        result, outcome, _ = leo_flux(
            lc,
            job["star"],
            eph,
            others,
            exclude,
            job["search"]["detrend"],
            job["triage"],
            fa_only=True,
        )
    except Exception as exc:  # a crash is no evidence that LEO-Vetter would reject the signal
        return {**out, "why_unjudged": scrub(f"{type(exc).__name__}: {exc}")}
    if outcome is None:
        # LEO-Vetter did not run: a stellar value is missing, nothing was left after detrending, or it raised.
        return {**out, "why_unjudged": scrub(result.reason)}
    judged = outcome.disposition == "PC" or bool(outcome.fa_failed)
    return {
        **out,
        "passes_fa": outcome.passes_fa,
        "judged": judged,
        "why_unjudged": "" if judged else scrub(result.reason),
        "disposition": outcome.disposition,
        "fa_failed": outcome.fa_failed,
        "unknown": outcome.unknown,
    }


def own_transits(
    lc: LightCurve,
    star: Mapping,
    known: list[Ephemeris],
    crit: Mapping,
    seed: int,
    eph: Ephemeris,
    artefacts: Mapping | None = None,
) -> dict:
    """Whether a null signal is made of a real signal's own transits. The scramble can leave three or four
    of a planet's or binary's transits evenly spaced by chance, at a period that is no harmonic of the real
    one; the events agree with each other, so LEO-Vetter's false-alarm tests cannot reject the peak. The
    star is searched unscrambled as the production search searches it, and the null signal's in-transit
    cadences are traced back through the scramble: built when at least OWN_TRANSITS_SHARE of them fall
    inside the transits of one signal found there. Evidence for the maintainer's review; it changes no rule.

    A slice B null's star is searched by the dips engine with `artefacts`' bins dropped
    (longsearch.search_flat): the null's own bins, which are in real time, so they hold unscrambled.

    The cadences are every unmasked one inside the null signal's transits on the scrambled light curve. For
    a signal of rank 2 or lower they include cadences the null search had already masked for the star's
    higher-ranked signals, which that search never saw."""
    rstar, mstar, _ = star_params(star)
    rho = stellar_density(star, rstar, mstar)
    plain, exclude = search_input(lc, known, crit, None)
    flat = detrend(plain, crit["detrend"], exclude=exclude)
    if crit["search"]["engine"] == "dips":
        found = longsearch.search_flat(flat, rho, crit["search"], artefacts)[1]
    else:
        found = search_star(flat, rstar, mstar, crit["search"], rho).signals
    # longsearch.search_input scrambles as search.search_input does and keeps the scramble's order.
    scrambled, dropped, order = longsearch.search_input(lc, known, crit, seed)
    cadences = order[in_transit(scrambled.time, eph) & ~dropped]
    out = {**UNTRACED, "n_cadences": len(cadences)}
    if len(cadences) == 0:
        return {**out, "reason": "no cadence of the null signal is in transit"}
    if not found:
        return {
            **out,
            "built": False,
            "overlap": 0.0,
            "reason": "the unscrambled search found no signal",
        }
    overlaps = [float(in_transit(lc.time[cadences], s.ephemeris()).mean()) for s in found]
    best = int(np.argmax(overlaps))
    return {
        **out,
        "built": overlaps[best] >= OWN_TRANSITS_SHARE,
        "overlap": overlaps[best],
        "period": found[best].period,
        "sde": found[best].sde,
    }


def _own_transits_job(job: dict) -> dict:
    row = job["row"]
    try:
        lc = LightCurve.load(lc_dir() / f"{int(row['tic'])}.npz")
        eph = Ephemeris(row["period"], row["t0"], row["duration"])
        return own_transits(
            lc, job["star"], job["known"], job["search"], job["seed"], eph, job.get("artefacts")
        )
    except Exception as exc:  # a failed trace-back says nothing either way
        return {**UNTRACED, "reason": scrub(f"{type(exc).__name__}: {exc}")}


def _lc_sha256(tic: int) -> str | None:
    path = lc_dir() / f"{tic}.npz"
    return sha256_file(path) if path.exists() else None


def check_mask_snapshot(provenance: dict, snapshot: Path, masked_by: str) -> None:
    """Refuse a --mask-catalogs other than the snapshot the run behind `provenance` masked with: LEO-Vetter
    must see the light curve with the same known objects masked."""
    for name, path in snapshot_inputs(snapshot).items():
        if provenance["inputs"].get(name, {}).get("sha256") != sha256_file(path):
            raise SystemExit(
                f"--mask-catalogs differs from the snapshot the {masked_by} masked with ({name})"
            )


def search_code_now(provenance: dict) -> str:
    """This checkout's hash of the code the run behind `provenance` searched with: slice B's for a
    longsearch run, slice A's otherwise."""
    if provenance.get("stage") == "longsearch":
        return longsearch.code_sha256(repo_root())
    return search_code_sha256(repo_root())


def check_reproducible(provenance: dict, targets: Path, ran: str) -> Criteria:
    """Refuse a --targets, search criteria file or search code other than the ones the run behind
    `provenance` used, and return its search criteria. Search code runs again on that run's light curves
    (the null's scramble, the detrend LEO-Vetter sees), so it must be the code the run ran."""
    if not targets.is_file():
        raise SystemExit(f"--targets {targets.name} does not exist")
    if provenance["inputs"].get("targets", {}).get("sha256") != sha256_file(targets):
        raise SystemExit(f"--targets differs from the targets the {ran} searched")
    crit_search = load_criteria(Path(provenance["criteria"][0]["file"]))
    if crit_search.sha256 != provenance["criteria"][0]["sha256"]:
        raise SystemExit(f"the search criteria file changed since the {ran} ran")
    if search_code_now(provenance) != provenance.get("search_code_sha256"):
        raise SystemExit(f"the search code changed since the {ran} ran")
    return crit_search


def check_leo_code(provenance: dict, root: Path, *wrappers: str) -> list[str]:
    """Why LEO-Vetter in the checkout at `root` may not judge as it did in the run behind `provenance`;
    empty when it judges the same. A threshold counts the null signals LEO-Vetter passed, so a stage that
    judges signals against it must run the same LEO-Vetter. `wrappers` are our code around the part of
    LEO-Vetter in question: the flux tests' wrapper by default, leo_wrappers' where a stage judges
    against a threshold or a triage run, `pixels.py` for the pixel check."""
    problems = []
    if sha256_file(root / "uv.lock") != provenance["uv_lock_sha256"]:
        problems.append("uv.lock differs from the one the run used")
    commit = provenance["git"]["commit"]
    for wrapper in wrappers or (LEO_WRAPPER,):
        # The commit's wrapper is the run's only when the run's tree had not changed it.
        if wrapper in provenance["git"]["dirty_paths"]:
            problems.append(f"{wrapper} had uncommitted changes when the run ran")
        ran = subprocess.run(["git", "show", f"{commit}:{wrapper}"], cwd=root, capture_output=True)
        if ran.returncode != 0:
            problems.append(f"{wrapper} at {commit[:7]} cannot be read from this checkout")
        elif ran.stdout != (root / wrapper).read_bytes():
            problems.append(f"{wrapper} differs from the one at {commit[:7]}")
    return problems


def leo_wrappers(provenance: dict, root: Path, crit_triage: Criteria) -> tuple[str, ...]:
    """The wrappers check_leo_code compares for a stage judging under `crit_triage` against the run
    behind `provenance`: leo.py, and the mask of LEO-Vetter's input when the criteria turn the mask
    on or the run's commit has it. A run from before the mask never masked, and with the switch off
    this checkout masks nothing either, so leo.py alone decides. Asking the commit as well keeps every
    later run checked, whatever excludes_artefacts comes to read."""
    commit = provenance["git"]["commit"]
    had = subprocess.run(
        ["git", "cat-file", "-e", f"{commit}:{LEO_ARTEFACTS}"], cwd=root, capture_output=True
    )
    if excludes_artefacts(crit_triage) or had.returncode == 0:
        return LEO_WRAPPER, LEO_ARTEFACTS
    return (LEO_WRAPPER,)


def artefacts_read(run: Path, provenance: dict) -> Path:
    """The artefact file a longsearch or inject run read from another run, refused unless it is
    still the file the run read."""
    source = provenance["artefacts"]["run_id"]
    path = runs_dir() / source / "artefacts.parquet"
    read = provenance["inputs"].get("artefacts", {}).get("sha256")
    if not path.is_file() or sha256_file(path) != read:
        raise SystemExit(f"{source}/artefacts.parquet is not the artefact file {run.name} read")
    return path


def artefact_file(run: Path, provenance: dict, criteria: Path) -> Path:
    """The file of the artefact bins a longsearch run dropped dips in, for `criteria`'s [leo_metrics]
    exclude_artefacts to leave out of LEO-Vetter's input: the run's own, or the file it read from
    another run, refused unless it is that file. A run with no artefact bins, as slice A's, is
    refused: the switch would leave nothing out, and the criteria would say it had."""
    made = provenance.get("artefacts")
    if not made:
        raise SystemExit(
            f"{criteria.name} sets [leo_metrics] exclude_artefacts, but {run.name} has no "
            "artefact bins to leave out"
        )
    if made["run_id"] == provenance.get("run_id"):
        # Bins the run made are its own file, which a finished run keeps read-only.
        path = run / "artefacts.parquet"
        if not path.is_file():
            raise SystemExit(f"{run.name} has no artefacts.parquet, the bins it dropped dips in")
        return path
    return artefacts_read(run, provenance)


def _searched(stars: pd.DataFrame) -> dict[int, str]:
    """Each sample star's light-curve sha256 in a search's stars table."""
    sample = stars[~stars["control"].astype(bool)]
    return dict(zip(sample["tic"].astype(int), sample["lc_sha256"], strict=True))


def check_light_curves(
    stars: pd.DataFrame, tics: list[int], workers: int, searched_by: str
) -> None:
    """Refuse when the light curve of any of `tics` is gone or differs from the one the run whose stars
    table is `stars` searched: a refetch changes the times and fluxes LEO-Vetter would judge."""
    searched = _searched(stars)
    now = run_jobs(_lc_sha256, tics, workers)
    changed = [t for t, sha in zip(tics, now, strict=True) if sha is None or sha != searched.get(t)]
    if changed:
        noun = "star" if len(changed) == 1 else "stars"
        raise SystemExit(
            f"the light curves of {len(changed)} {searched_by} {noun} differ from the ones the "
            f"{searched_by} searched: {changed[:10]}"
        )


def check_null_light_curves(
    null_stars: pd.DataFrame, search_stars: pd.DataFrame, tics: list[int]
) -> list[int]:
    """The `tics` whose light curve differs between a null's stars table and a search's, or that the null
    did not search: the threshold measured false alarms on the null's light curves."""
    null, search = _searched(null_stars), _searched(search_stars)
    return [t for t in tics if not isinstance(null.get(t), str) or null[t] != search.get(t)]


def load_v2_catalog(snapshot: Path) -> pd.DataFrame:
    # A v1 snapshot holds only TOIs, CTOIs and archive planets: triage's novelty would pass a signal SPOC
    # or a binary catalog already has as new, and the threshold would keep catalogued binaries' null
    # signals.
    if not (snapshot / "known.parquet").exists():
        raise SystemExit(f"--catalogs {snapshot.name} is not a v2 snapshot (no known.parquet)")
    known = load_known(snapshot)
    missing = sorted({"tce", "eb"} - set(known["kind"]))
    if missing:
        raise SystemExit(f"--catalogs {snapshot.name} has no rows of kind {', '.join(missing)}")
    return known


def check_production_null(null: Path, provenance: dict) -> None:
    """Refuse, for a production threshold, a null that was not a production run, searched only a
    --sample of the targets, or took its artefact bins from another run: a production threshold
    counts the false alarms of every target, searched as the production search searches them."""
    if provenance.get("production") is not True:
        raise SystemExit(f"{null.name} is not a production null; a production threshold needs one")
    if provenance.get("sample") is not None:
        raise SystemExit(
            f"{null.name} searched only a --sample of the targets; a production threshold needs "
            "a null of every target"
        )
    source = (provenance.get("artefacts") or {}).get("run_id")
    if source is not None and source != provenance.get("run_id"):
        raise SystemExit(
            f"{null.name} took its artefact bins from {source}; a production null makes its own"
        )


def cmd_threshold(args) -> int:
    null_prov = json.loads((args.null / "provenance.json").read_text())
    if null_prov["ended_at"] is None or null_prov.get("scramble") is None:
        raise SystemExit(f"{args.null.name} is not a finished null (scrambled) search")
    if args.production:
        check_production_null(args.null, null_prov)
    check_mask_snapshot(null_prov, args.mask_catalogs, "null")
    crit_search = check_reproducible(null_prov, args.targets, "null")
    crit_triage = load_criteria(args.criteria_triage)
    cfg = crit_triage["threshold"]
    signals = pd.read_parquet(args.null / "signals.parquet")
    # With no signals at all the column is empty object dtype, which `~` cannot negate.
    signals = signals[~signals["control"].astype(bool)].reset_index(drop=True)
    known = load_v2_catalog(args.catalogs)
    signals["excluded_by"] = exclude_known(
        signals, known, tuple(cfg["exclude_harmonics"]), crit_search["match"]["sigma_p"]
    )
    # The scramble can leave a real object's transits evenly spaced by chance at a period no harmonic
    # matches, so every null signal on a star that hosts a catalogued object of these kinds is dropped. A
    # signal both rules drop counts under the harmonic exclusion, which is recorded first, so `excluded`
    # keeps its meaning and the host counts give what the host rule adds.
    hosts = (
        known[known["kind"].isin(cfg["exclude_host_kinds"])]
        .groupby("tic")["kind"]
        .agg(lambda kinds: ", ".join(sorted(set(kinds))))
    )
    harmonic = signals["excluded_by"] != ""
    on_host = ~harmonic & signals["tic"].isin(hosts.index)
    dropped = signals.loc[harmonic | on_host, ["tic", "rank", "period", "sde"]].assign(
        reason=harmonic.map({True: "harmonic", False: "host"}),
        detail=signals["excluded_by"].where(harmonic, signals["tic"].map(hosts)),
    )
    candidates = signals[~(harmonic | on_host)]
    if candidates.empty:
        raise SystemExit(f"{args.null.name} leaves no null signal to judge")
    # A refetch since the null also changes the scramble's order.
    null_stars = pd.read_parquet(args.null / "stars.parquet")
    sample = null_stars[~null_stars["control"].astype(bool)]
    check_light_curves(
        null_stars, sorted({int(t) for t in candidates["tic"]}), args.workers, "null"
    )
    stars = pd.read_parquet(args.targets).set_index("tic")
    slice_b = crit_search["search"]["engine"] == "dips"
    leave_out = excludes_artefacts(crit_triage)
    if leave_out:
        artefacts_file = artefact_file(args.null, null_prov, args.criteria_triage)
    else:
        artefacts_file = args.null / "artefacts.parquet" if slice_b else None
    artefacts = None if artefacts_file is None else pd.read_parquet(artefacts_file)
    run = start_run("threshold", [crit_search, crit_triage], args.production, sys.argv)
    run.record_input("null_signals", args.null / "signals.parquet")
    run.record_input("null_stars", args.null / "stars.parquet")
    if artefacts_file is not None:
        run.record_input("null_artefacts", artefacts_file)
    run.record_input("targets", args.targets)
    for name, path in snapshot_inputs(args.catalogs).items():
        run.record_input(name, path)
    for name, path in snapshot_inputs(args.mask_catalogs).items():
        run.record_input(f"mask_{name}", path)
    # CSV, so `benchmark publish` copies it beside threshold.json.
    dropped.to_csv(run.path / "null_dropped.csv", index=False)
    masks = load_known(args.mask_catalogs)
    mask_sources = tuple(crit_search["detrend"]["mask_sources"])
    fallback = crit_search["detrend"]["fallback_duration_days"]

    def job(row: dict) -> dict:
        tic = int(row["tic"])
        return {
            "row": row,
            "star": {**stars.loc[tic].to_dict(), "tic": tic},
            "known": known_ephemerides(masks, tic, fallback, mask_sources),
            "seed": null_prov["scramble"],
            "search": crit_search.values,
        }

    def evaluate(rows: list[dict]) -> list[dict]:
        jobs = [
            {
                **job(row),
                "others": signals[
                    (signals["tic"] == row["tic"]) & (signals["rank"] != row["rank"])
                ].to_dict("records"),
                "triage": crit_triage.values,
            }
            for row in rows
        ]
        if leave_out:
            window = crit_search["artefacts"]["artefact_window_days"]
            bins = bins_by_star(artefacts, window, [j["star"] for j in jobs])
            jobs = [{**j, "leo_artefacts": bins[j["star"]["tic"]]} for j in jobs]
        return run_jobs(_leo_job, jobs, args.workers)

    value, evaluated = compute_threshold(candidates, evaluate, cfg["batch"])
    evaluated.to_parquet(run.path / "null_leo.parquet")
    passing = evaluated[evaluated["passes_fa"]]
    # The highest surviving null signal; it sets the threshold unless the floor is higher.
    threshold_row = passing.loc[passing["sde"].idxmax()].to_dict() if len(passing) else None
    top = evaluated.head(cfg["report_top"]).to_dict("records")
    traced = {
        (int(r["tic"]), int(r["rank"])): r
        for r in [*top, *([threshold_row] if threshold_row else [])]
    }
    trace_jobs = [job(r) for r in traced.values()]
    if slice_b:
        # The unscrambled star is searched as the production search would search it, with the null's
        # own artefact bins dropped: they are in real time, so they hold unscrambled.
        window = crit_search["artefacts"]["artefact_window_days"]
        flagged = longsearch.flagged_bins(artefacts, window)
        placed = longsearch.cameras([j["star"] for j in trace_jobs])
        trace_jobs = [
            {
                **j,
                "artefacts": {
                    "flagged": flagged,
                    "cameras": placed.get(j["star"]["tic"], {}),
                    "window": window,
                },
            }
            for j in trace_jobs
        ]
    own = dict(
        zip(
            traced,
            run_jobs(_own_transits_job, trace_jobs, args.workers),
            strict=True,
        )
    )

    def with_trace(row: dict) -> dict:
        return {**row, "own_transits": own[(int(row["tic"]), int(row["rank"]))]}

    top = [with_trace(r) for r in top]
    threshold_row = with_trace(threshold_row) if threshold_row else None
    unjudged = ~evaluated["judged"].astype(bool)
    judged_passes = evaluated.loc[evaluated["passes_fa"] & ~unjudged, "sde"]
    highest_judged = float(judged_passes.max()) if len(judged_passes) else None
    above = evaluated["sde"] > (highest_judged if highest_judged is not None else -math.inf)
    floor = crit_search["search"]["continue_sde"]
    ok = sample.loc[sample["status"] == "ok", "tic"].astype(int)
    host_stars = int(ok.isin(hosts.index).sum())
    n_null = len(ok) - host_stars
    n_sample = len(stars)
    result = {
        "threshold": float(max(value, floor)) if value is not None else float(floor),
        "rule": cfg["rule"],
        "floor_used": value is None or value < floor,
        "null_run": args.null.name,
        "n_null_stars": n_null,
        "n_sample": n_sample,
        "expected_false_alarms": n_sample / n_null if n_null else None,
        "excluded": int(harmonic.sum()),
        "excluded_host_stars": host_stars,
        "excluded_host_signals": int(on_host.sum()),
        "evaluated": len(evaluated),
        "top": top,
        "threshold_row": threshold_row,
        "threshold_row_unjudged": None if threshold_row is None else not threshold_row["judged"],
        "threshold_row_own_transits": None
        if threshold_row is None
        else threshold_row["own_transits"]["built"],
        "unjudged": int(unjudged.sum()),
        # The threshold as it would be if unjudged signals did not count, and how many sit above it.
        "highest_judged_pass_sde": highest_judged,
        "why_no_judged_pass": ""
        if highest_judged is not None
        else f"no judged pass among {len(evaluated)} evaluated",
        "unjudged_above_judged_pass": int((unjudged & above).sum()),
        "search_criteria_sha256": null_prov["criteria"][0]["sha256"],
        "search_code_sha256": null_prov["search_code_sha256"],
        "snapshot": args.catalogs.name,
    }
    run.write_json("threshold.json", result)
    run.finish(
        **{
            k: result[k]
            for k in (
                "threshold",
                "floor_used",
                "n_null_stars",
                "expected_false_alarms",
                "excluded",
                "excluded_host_stars",
                "excluded_host_signals",
                "evaluated",
            )
        }
    )
    print(
        f"threshold {result['threshold']:.2f} from {result['evaluated']} null signals -> {run.path}"
    )
    if threshold_row is not None:
        # Under the floor that signal does not set the threshold.
        label = "the highest surviving null signal" if result["floor_used"] else "the threshold row"
        where = f"{label} (TIC {int(threshold_row['tic'])} rank {int(threshold_row['rank'])})"
        if result["threshold_row_unjudged"]:
            print(f"{where} was not judged: {threshold_row['why_unjudged']}")
        if result["threshold_row_own_transits"]:
            period = threshold_row["own_transits"]["period"]
            print(f"{where} is made of the star's own {period:.4f} d transits")
    return 0
