"""One calibration trial's tables for slice B's search values (task 5, decision 0045).

Given a trial's run directories, it writes CSV tables and a short summary.md to --out:

- injection recovery by injected period (slice B's edges) and radius, with the ways a dips search
  recovers a planet kept apart (benchmark.classify_dips): at the injected period, at an alias of the
  group, only at a harmonic; rows for injections outside the edges; and the injections the draw
  refused (--inject);
- each control's recovery, statistic and rank, and whether every required control was recovered at
  its period (--controls-run with --controls);
- the false groups in a scrambled run: their count, top statistic and quantiles, with the stars
  searched and the dips the artefact rule dropped (--scrambled);
- dips found and dropped as artefacts per star, the flagged bins per sector, camera and grid, and
  the camera spread of every star the run searched (--pass1, with its targets in --targets);
- seconds per star from each run's own start and end, and the peak RSS in a /usr/bin/time -v log
  (--time-log);
- the red-noise factors per box width on a sample of the scrambled run's stars, on the light curve
  its search grouped dips on: scrambled with the run's seed, the artefact rule's boxes taken out
  (--sample-stars, with its targets in --targets and --catalogs).

Slice B's values are chosen on injections, the positive controls and scrambled light curves, never on
the unscrambled sample's groups or pairs, and never on TIC 410399327 (design 4.4). So the script
refuses an unscrambled longsearch run that grouped its dips unless it is the controls run, of which it
reads only the controls' rows, and refuses a calibration set that holds TIC 410399327. A pass-1 run
over the whole sample holds single dips only, which the calibration may read.

Not a production tool. From the repository root:
    uv run python benchmarks/longsearch_calibration.py --inject RUN --scrambled RUN --pass1 RUN \
        --controls-run RUN --controls benchmarks/known_long_planets.csv --targets FILE --out DIR
A RUN is a run directory or a run id under $TESS_HUNT_DATA/runs.
"""

import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from tess_hunt import longsearch
from tess_hunt.benchmark import (
    DIPS_PERIOD_EDGES,
    RADIUS_EDGES,
    RECOVERED_AS,
    classify_dips,
    md_table,
)
from tess_hunt.calibration import refuse_lead, without_star_search
from tess_hunt.catalogs import known_ephemerides, load_known, snapshot_inputs
from tess_hunt.config import Criteria, load_criteria, runs_dir
from tess_hunt.dips import Dip, find_dips, red_noise_factors, trial_durations
from tess_hunt.ephemeris import Ephemeris
from tess_hunt.lightcurve import LightCurve
from tess_hunt.pool import run_jobs
from tess_hunt.provenance import git_state, repo_root, scrub, sha256_file
from tess_hunt.search import Signal

QUANTILES = (0.5, 0.9, 0.99)
# argparse's default for --workers in longsearch and benchmark inject.
DEFAULT_WORKERS = 8
RED_NOISE_COLUMNS = ["tic", "status", "error", "dips_dropped", "sector", "width_hours", "factor"]


def grouped(provenance: dict) -> bool:
    # A longsearch run that ran pass 3 counts its signals in its summary.
    return "signals" in (provenance.get("summary") or {})


def open_run(value: str, role: str) -> tuple[Path, dict]:
    """A finished run of the stage `role` reads, held to the calibration rule."""
    path = Path(value) if Path(value).is_dir() else runs_dir() / value
    provenance = json.loads((path / "provenance.json").read_text())
    name = path.name
    if provenance.get("ended_at") is None:
        raise SystemExit(f"{name} has not finished; only finished runs are evidence")
    stage = "benchmark-inject" if role == "inject" else "longsearch"
    if provenance.get("stage") != stage:
        raise SystemExit(f"--{role} {name} is not a {stage} run")
    if stage == "benchmark-inject":
        return path, provenance
    scrambled = provenance.get("scramble") is not None
    if role == "scrambled" and not (scrambled and grouped(provenance)):
        raise SystemExit(f"--scrambled {name} is not a scrambled run that grouped its dips")
    if role == "controls-run" and (scrambled or "controls" not in provenance["inputs"]):
        raise SystemExit(f"--controls-run {name} is not an unscrambled run that searched controls")
    if role == "pass1" and grouped(provenance) and not scrambled:
        raise SystemExit(
            f"--pass1 {name} holds the unscrambled sample's groups, which the calibration never "
            "reads; give a --dips-only run"
        )
    return path, provenance


def criteria_of(provenance: dict, given: list[Path]) -> Criteria:
    """The search criteria file the run read: one of `given`, or the file it names, with the same
    sha256. A trial's file may have changed since, so it is never taken unchecked."""
    entry = provenance["criteria"][0]
    for path in [*given, Path(entry["file"])]:
        if path.is_file():
            crit = load_criteria(path)
            if crit.sha256 == entry["sha256"]:
                return crit
    raise SystemExit(
        f"{provenance['run_id']} read search criteria with sha256 {entry['sha256'][:12]}; give "
        "that file with --criteria"
    )


def targets_of(provenance: dict, given: list[Path], use: str) -> Path:
    """The one of `given` whose sha256 is the targets file the run read."""
    want = provenance["inputs"].get("targets", {}).get("sha256")
    for path in given:
        if path.is_file() and sha256_file(path) == want:
            return path
    raise SystemExit(
        f"{use} reads the targets {provenance['run_id']} read; give that file with --targets"
    )


def quantiles(values, prefix: str = "") -> dict:
    values = pd.Series(values, dtype=float).dropna()
    out = {f"{prefix}n": len(values)}
    for q in QUANTILES:
        out[f"{prefix}q{round(q * 100)}"] = float(values.quantile(q)) if len(values) else np.nan
    out[f"{prefix}max"] = float(values.max()) if len(values) else np.nan
    return out


def recovery_by(ok: pd.DataFrame, column: str, edges, run: str) -> pd.DataFrame:
    """Searched injections per bin of `column`, counted by how the search recovered them, with each
    way's share; the last two rows hold those below the first edge and at or past the last."""
    lo, hi = edges[0], edges[-1]
    inside = pd.cut(ok[column], edges, right=False).cat.rename_categories(str)
    outside = [f"< {lo:g}", f">= {hi:g}"]
    labels = np.where(
        ok[column] < lo, outside[0], np.where(ok[column] >= hi, outside[1], inside.astype(str))
    )
    bins = pd.Categorical(labels, categories=[*inside.cat.categories, *outside])
    ways = pd.Categorical(ok["recovered_as"], categories=RECOVERED_AS)
    counts = ok.groupby([bins, ways], observed=False).size().unstack(fill_value=0)
    table = counts.reindex(columns=list(RECOVERED_AS), fill_value=0).astype(int)
    table.insert(0, "searched", table.sum(axis=1))
    for way in RECOVERED_AS[:-1]:
        table[f"share_{way}"] = table[way] / table["searched"].where(table["searched"] > 0)
    table = table.rename_axis("bin").reset_index()
    table.insert(0, "run", run)
    return table


def injections(path: Path) -> tuple[dict[str, pd.DataFrame], list[str]]:
    run = path.name
    rows = pd.read_csv(path / "injections.csv", float_precision="round_trip")
    refuse_lead(rows["tic"], run)
    ok = rows[rows["status"] == "ok"]
    if len(ok) and "recovered_as" not in ok:
        raise SystemExit(f"{run} ran before a dips injection recorded how it was recovered")
    statuses = rows["status"].value_counts().rename_axis("status").reset_index(name="injections")
    statuses.insert(0, "run", run)
    tables = {
        "injection_statuses": statuses,
        "injections_by_period": recovery_by(ok, "inj_period", DIPS_PERIOD_EDGES, run),
        "injections_by_radius": recovery_by(ok, "inj_rp_rearth", RADIUS_EDGES, run),
    }
    ways = ok["recovered_as"].value_counts() if len(ok) else pd.Series(dtype=int)
    refused = int((rows["status"] == "no_draw").sum())
    lines = [
        f"## Injections (`{run}`)",
        "",
        f"{len(ok)} injections searched; the draw refused {refused} (no period put "
        f"`min_transits` transits on data). Recovered at the injected period: "
        f"{int(ways.get('period', 0))}; at an alias of the group only: "
        f"{int(ways.get('group_alias', 0))}; only at a harmonic: {int(ways.get('harmonic', 0))}; "
        f"missed: {int(ways.get('missed', 0))}. Each way holds the matched signal to the level the "
        "run recovered at. benchmark's completeness map counts only the first.",
        "",
        md_table(statuses.drop(columns="run")),
        "",
        "### By injected period (days)",
        "",
        md_table(tables["injections_by_period"].drop(columns="run")),
        "",
        "### By injected radius (Earth radii)",
        "",
        md_table(tables["injections_by_radius"].drop(columns="run")),
        "",
    ]
    return tables, lines


def controls(
    path: Path, provenance: dict, planets_file: Path, given: list[Path]
) -> tuple[dict[str, pd.DataFrame], list[str]]:
    run = path.name
    if sha256_file(planets_file) != provenance["inputs"]["controls"]["sha256"]:
        raise SystemExit(f"--controls {planets_file.name} is not the controls file {run} searched")
    planets = pd.read_csv(planets_file, dtype={"toi": str}, float_precision="round_trip")
    if planets.empty:
        raise SystemExit(f"--controls {planets_file.name} lists no controls")
    refuse_lead(planets["tic"], run)
    crit = criteria_of(provenance, given)
    ran = provenance.get("threshold")
    # As longsearch held its controls: to the threshold it ran at, or provisional_sde without one.
    level = float(ran["value"]) if ran else float(crit["benchmark"]["provisional_sde"])
    # Only the controls' rows: the run may hold the sample's groups too.
    signals = pd.read_parquet(path / "signals.parquet", filters=[("control", "==", True)])
    rows = []
    for p in planets.to_dict("records"):
        own = signals[signals["tic"] == int(p["tic"])].sort_values("rank")
        found = [
            Signal(**{k: r[k] for k in Signal.__dataclass_fields__}) for r in own.to_dict("records")
        ]
        truth = Ephemeris(float(p["period"]), float(p["t0"]), float(p["duration"]))
        verdict = classify_dips(
            truth, found, [tuple(a) for a in own["aliases"]], crit["match"], level
        )
        rows.append(
            {
                "run": run,
                "toi": p["toi"],
                "tic": int(p["tic"]),
                "period": float(p["period"]),
                "required": bool(p["required"]),
                **{k: verdict[k] for k in ("recovered_as", "found_period", "sde", "rank")},
                "group_alias_period": verdict["group_alias_period"],
            }
        )
    table = without_star_search(pd.DataFrame(rows))
    required = table[table["required"]]
    missed = required[required["recovered_as"] != "period"]
    answer = (
        "yes"
        if missed.empty
        else "no: " + ", ".join(f"{r.toi} ({r.recovered_as})" for r in missed.itertuples())
    )
    lines = [
        f"## Controls (`{run}`)",
        "",
        f"{len(table)} controls, {len(required)} required, held to a statistic of {level:g}. "
        f"Every required control recovered at its period: {answer}. `sde` is the matched "
        "signal's statistic and `rank` its rank on the star (0: no signal matched, and nothing "
        "of the star's own groups is shown).",
        "",
        md_table(table.drop(columns="run")),
        "",
    ]
    return {"controls": table}, lines


def dropped_dips(dips: pd.DataFrame, artefacts: pd.DataFrame, window: float) -> np.ndarray:
    """Whether the artefact rule drops each dip, as the search's pass 3 does, on its real time."""
    flagged = longsearch.flagged_bins(artefacts, window)
    out = np.zeros(len(dips), dtype=bool)
    for i, r in enumerate(dips.itertuples()):
        dip = Dip(r.t_real, r.duration, r.depth, r.err, r.snr, int(r.sector), r.coverage)
        rule = longsearch.artefact_rule(
            flagged, {int(r.sector): int(r.camera)}, window, lambda t, sector: t
        )
        out[i] = rule(dip)
    return out


def sample_stars(path: Path) -> pd.DataFrame:
    stars = pd.read_parquet(path / "stars.parquet")
    return stars[~stars["control"].astype(bool)]


def camera_spread(tics: list[int], targets: Path, run: str) -> pd.DataFrame:
    """Stars per sector and camera, over the sectors MAST listed for each star when the sample was
    drawn (targets' `sectors`), each placed by tess-point as the run placed it: camera 0 where it
    places the star in none."""
    rows = pd.read_parquet(targets).set_index("tic").loc[tics].reset_index()
    placed = longsearch.cameras(rows.to_dict("records"))
    spread = Counter(
        (int(s), placed.get(int(r.tic), {}).get(int(s), longsearch.UNPLACED))
        for r in rows.itertuples()
        for s in str(r.sectors).split(",")
        if s.strip()
    )
    table = pd.DataFrame(
        [{"sector": s, "camera": c, "stars": n} for (s, c), n in sorted(spread.items())],
        columns=["sector", "camera", "stars"],
    )
    table.insert(0, "run", run)
    return table


def pass1(path: Path, provenance: dict, given: list[Path]) -> tuple[dict, list[str]]:
    run = path.name
    targets = targets_of(provenance, given, "--pass1's camera spread")
    window = provenance["artefacts"]["artefact_window_days"]
    dips = pd.read_parquet(path / "dips.parquet")
    dips = dips[~dips["control"].astype(bool)].reset_index(drop=True)
    artefacts = pd.read_parquet(path / "artefacts.parquet")
    dips["dropped"] = dropped_dips(dips, artefacts, window)
    ok = sample_stars(path)
    ok = ok[ok["status"] == "ok"]
    tics = [int(t) for t in ok["tic"]]
    found = dips.groupby("tic").size().reindex(tics, fill_value=0)
    gone = dips.groupby("tic")["dropped"].sum().reindex(tics, fill_value=0)
    per_star = pd.DataFrame(
        [
            {"run": run, "per_star": "dips", "total": int(found.sum()), **quantiles(found)},
            {"run": run, "per_star": "dropped", "total": int(gone.sum()), **quantiles(gone)},
        ]
    )
    bins = artefacts.groupby(["grid", "sector", "camera"]).size().rename("bins").reset_index()
    bins.insert(0, "run", run)
    spread = camera_spread(tics, targets, run)
    by_camera = spread.groupby("camera")["stars"].sum().rename("star_sectors").reset_index()
    source = provenance["artefacts"].get("run_id", run)
    lines = [
        f"## Dips and artefacts (`{run}`)",
        "",
        f"{len(ok)} sample stars searched for dips; {len(dips)} dips, of which the artefact rule "
        f"drops {int(dips['dropped'].sum())} on the bins of `{source}` "
        f"({len(artefacts)} bins of {window:g} d on two grids). Per star, over the stars searched:",
        "",
        md_table(per_star.drop(columns="run")),
        "",
        "Flagged bins per grid (each sector and camera's in artefact_bins.csv): "
        + ", ".join(f"grid {g}: {n}" for g, n in bins.groupby("grid")["bins"].sum().items())
        + ".",
        "",
        "Star-sectors per camera, over every star searched and each sector MAST listed for it "
        "(camera 0: tess-point places the star in no camera that sector; each sector's in "
        "camera_spread.csv):",
        "",
        md_table(by_camera),
        "",
    ]
    return {"dips_per_star": per_star, "artefact_bins": bins, "camera_spread": spread}, lines


def scrambled(path: Path, provenance: dict) -> tuple[dict[str, pd.DataFrame], list[str]]:
    run = path.name
    stars = sample_stars(path)
    refuse_lead(stars["tic"], run)
    signals = pd.read_parquet(path / "signals.parquet")
    groups = signals[~signals["control"].astype(bool)]
    ok = stars[stars["status"] == "ok"]
    table = pd.DataFrame(
        [
            {
                "run": run,
                "scramble": provenance["scramble"],
                "stars_searched": len(ok),
                "groups": len(groups),
                "stars_with_groups": groups["tic"].nunique(),
                **quantiles(groups["sde"], "statistic_"),
                "dips": int(ok["n_dips"].sum()),
                "dips_dropped": int(ok["n_dropped"].sum()),
            }
        ]
    )
    top = table["statistic_max"].iloc[0]
    lines = [
        f"## False groups (`{run}`, scramble seed {provenance['scramble']})",
        "",
        f"{len(groups)} groups on {len(ok)} scrambled stars searched; top statistic {top:.3g}. "
        "Counted before the threshold's exclusions of known objects and their hosts.",
        "",
        md_table(table.drop(columns="run")),
        "",
    ]
    return {"false_groups": table}, lines


def workers(provenance: dict) -> int:
    argv = provenance.get("argv", [])
    for i, arg in enumerate(argv):
        if arg == "--workers" and i + 1 < len(argv):
            return int(argv[i + 1])
        if arg.startswith("--workers="):
            return int(arg.split("=", 1)[1])
    return DEFAULT_WORKERS


def timing(runs: list[tuple[str, Path, dict]]) -> tuple[dict[str, pd.DataFrame], list[str]]:
    """Seconds per star from each run's own start and end. No stage records a star's own time, so
    `worker_s_per_star` is the wall time times the workers over the stars: what a star costs with
    the pool's idle tail spread over every star."""
    rows = []
    for role, path, provenance in runs:
        if role == "inject":
            stars = (provenance.get("summary") or {}).get("stars")
            passes = "inject"
        else:
            # Every star the run searched, control hosts too.
            stars = len(pd.read_parquet(path / "stars.parquet", columns=["tic"]))
            passes = "1 and 3" if grouped(provenance) else "1"
        row = {"run": path.name, "role": role, "passes": passes, "stars": stars}
        start, end = provenance.get("started_at"), provenance.get("ended_at")
        if start is None or end is None or not stars:
            rows.append({**row, "timing": "missing"})
            continue
        wall = (dt.datetime.fromisoformat(end) - dt.datetime.fromisoformat(start)).total_seconds()
        n = workers(provenance)
        row |= {"timing": "recorded", "wall_s": wall, "workers": n}
        row |= {"wall_s_per_star": wall / stars, "worker_s_per_star": wall * n / stars}
        if role == "inject":
            ok = pd.read_csv(path / "injections.csv").query("status == 'ok'")
            # One search of one planted star, on one worker: the per-star cost with no pool.
            row |= quantiles(ok["runtime_s"], "search_s_")
        rows.append(row)
    table = pd.DataFrame(rows)
    lines = [
        "## Seconds per star (P1)",
        "",
        "From each run's started_at and ended_at; no stage records a star's own time. "
        "`worker_s_per_star` is the wall time times the workers over the stars. An inject run's "
        "`search_s_` columns are each injection's own search time, on one worker.",
        "",
        md_table(table),
        "",
    ]
    return {"seconds_per_star": table}, lines


def peak_rss(log: Path) -> tuple[dict[str, pd.DataFrame], list[str]]:
    text = log.read_text()
    found = re.search(r"Maximum resident set size \(kbytes\): (\d+)", text)
    command = re.search(r'Command being timed: "(.*)"', text)
    gib = int(found.group(1)) / 1024**2 if found else np.nan
    table = pd.DataFrame(
        [
            {
                "log": log.name,
                "command": scrub(command.group(1)) if command else "",
                "peak_rss_gib": gib,
            }
        ]
    )
    stated = f"{gib:.2f} GiB" if found else "missing from the log"
    lines = [
        "## Memory",
        "",
        f"Peak RSS in `{log.name}`: {stated}. /usr/bin/time reports the largest single process, "
        "not the sum over a pool's workers.",
        "",
    ]
    return {"memory": table}, lines


def grouping_light_curve(prepared, cfg: dict, artefacts: dict) -> tuple[LightCurve, int]:
    """The light curve dips.search_dips groups dips on, and how many dips the artefact rule
    dropped: the prepared one with the dropped dips' boxes taken out, sorted by time as its boxes
    sort it, as search_dips does before its first pass."""
    binned = prepared.binned
    rule = longsearch.artefact_rule(
        artefacts["flagged"], artefacts["cameras"], artefacts["window"], prepared.real
    )
    gone = np.zeros(len(binned.time), dtype=bool)
    dropped = 0
    for dip in find_dips(binned, trial_durations(cfg), cfg):
        if rule(dip):
            dropped += 1
            gone |= np.abs(binned.time - dip.t) < 0.5 * dip.duration
    kept = binned.select(~gone)
    return kept.select(np.argsort(kept.time, kind="stable")), dropped


def red_noise_job(job: dict) -> list[dict]:
    """A sample star prepared as its scrambled run searched it, and each sector's red-noise factor
    at each box width on the light curve the search grouped dips on."""
    tic = int(job["star"]["tic"])
    try:
        row, prepared = longsearch.prepare(job)
        if prepared is None:
            return [{"tic": tic, "status": row["status"]}]
        cfg = job["search"]
        lc, dropped = grouping_light_curve(prepared, cfg, job["artefacts"])
        widths = trial_durations(cfg)
        factors = red_noise_factors(lc, widths, cfg["red_noise_clip_sigma"])
    except Exception as exc:  # one bad star must not stop the table; it is recorded
        return [{"tic": tic, "status": "error", "error": scrub(f"{type(exc).__name__}: {exc}")}]
    return [
        {
            "tic": tic,
            "status": "ok",
            "dips_dropped": dropped,
            "sector": sector,
            "width_hours": float(w * 24.0),
            "factor": float(f),
        }
        for sector, values in factors.items()
        for w, f in zip(widths, values, strict=True)
    ]


def red_noise(
    path: Path, provenance: dict, args, given: list[Path]
) -> tuple[dict[str, pd.DataFrame], list[str]]:
    """Each box width's red-noise factors on --sample-stars of the scrambled run's searched stars,
    drawn with --seed, each scrambled with the run's own seed and with the run's artefact bins
    applied, so the factors are the ones its search used (Task 3's ruling on concern 2)."""
    run = path.name
    targets_file = targets_of(provenance, args.targets, "--sample-stars")
    for name, file in snapshot_inputs(args.catalogs).items():
        if provenance["inputs"].get(name, {}).get("sha256") != sha256_file(file):
            raise SystemExit(f"--catalogs is not the snapshot {run} masked with ({name})")
    crit = criteria_of(provenance, given)
    ok = sample_stars(path)
    ok = ok[ok["status"] == "ok"].sort_values("tic")
    n = min(args.sample_stars, len(ok))
    picks = ok.iloc[np.sort(np.random.default_rng(args.seed).choice(len(ok), n, replace=False))]
    targets = pd.read_parquet(targets_file).set_index("tic")
    stars = [{**targets.loc[int(r.tic)].to_dict(), "tic": int(r.tic)} for r in picks.itertuples()]
    placed = longsearch.cameras(stars)
    window = provenance["artefacts"]["artefact_window_days"]
    flagged = longsearch.flagged_bins(pd.read_parquet(path / "artefacts.parquet"), window)
    known = load_known(args.catalogs)
    detrend_cfg = crit["detrend"]
    jobs = [
        {
            "star": star,
            "control": False,
            "known": known_ephemerides(
                known,
                star["tic"],
                detrend_cfg["fallback_duration_days"],
                tuple(detrend_cfg["mask_sources"]),
            ),
            "criteria": crit.values,
            "search": crit["search"],
            "scramble": provenance["scramble"],
            # A light curve refetched since the run is refused, not read in its place.
            "check_baseline": True,
            "baseline_sha256": r.lc_sha256,
            "artefacts": {
                "flagged": flagged,
                "cameras": placed.get(star["tic"], {}),
                "window": window,
            },
        }
        for star, r in zip(stars, picks.itertuples(), strict=True)
    ]
    batches = run_jobs(red_noise_job, jobs, args.workers)
    rows = pd.DataFrame([row for batch in batches for row in batch], columns=RED_NOISE_COLUMNS)
    factors = rows[rows["status"] == "ok"].drop(columns="error")
    dips = pd.read_parquet(path / "dips.parquet", columns=["tic", "sector"])
    per_sector = dips.groupby(["tic", "sector"]).size().rename("n_dips").reset_index()
    factors = factors.astype({"tic": int, "sector": int, "dips_dropped": int}).merge(
        per_sector, on=["tic", "sector"], how="left"
    )
    factors["n_dips"] = factors["n_dips"].fillna(0).astype(int)
    factors.insert(0, "run", run)
    table = pd.DataFrame(
        [
            {"run": run, "width_hours": w, **quantiles(g["factor"])}
            for w, g in factors.groupby("width_hours")
        ],
        columns=["run", "width_hours", *quantiles([])],
    )
    read = int(factors["tic"].nunique())
    skipped = rows.loc[rows["status"] != "ok", "status"].value_counts().to_dict()
    lines = [
        f"## Red-noise factors (`{run}`)",
        "",
        f"{read} of {n} sampled stars read (seed {args.seed}), each scrambled with the run's seed "
        f"{provenance['scramble']} and prepared as it searched them, the boxes of the dips the "
        "artefact rule drops taken out as its search takes them out; not read: "
        f"{', '.join(f'{k} {v}' for k, v in skipped.items()) or 'none'}. One row per box width over "
        "every star-sector; red_noise_factors.csv has each with the dips the run found there.",
        "",
        md_table(table.drop(columns="run")) if len(table) else "No factors.",
        "",
    ]
    return {"red_noise_by_width": table, "red_noise_factors": factors}, lines


def parse(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--inject", help="a dips benchmark inject run")
    p.add_argument("--scrambled", help="a scrambled longsearch run")
    p.add_argument("--pass1", help="a --dips-only longsearch run")
    p.add_argument("--controls-run", help="an unscrambled longsearch run that searched controls")
    p.add_argument("--controls", type=Path, help="the controls file the controls run searched")
    p.add_argument(
        "--criteria",
        type=Path,
        action="append",
        default=[],
        help="a search criteria file a run read, when the one it names has changed; repeatable",
    )
    p.add_argument(
        "--targets",
        type=Path,
        action="append",
        default=[],
        help="a targets file the pass-1 or scrambled run read; repeatable",
    )
    p.add_argument("--time-log", type=Path, help="a /usr/bin/time -v log of one of the runs")
    p.add_argument("--sample-stars", type=int, default=0, help="stars for the red-noise factors")
    p.add_argument("--seed", type=int, default=7, help="the seed of the red-noise sample")
    p.add_argument("--catalogs", type=Path, help="the snapshot the scrambled run masked with")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    if args.controls_run and args.controls is None:
        p.error("--controls-run needs --controls")
    if args.sample_stars and not (args.scrambled and args.catalogs):
        p.error("--sample-stars reads the --scrambled run's stars, masked with --catalogs")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    if args.out.exists() and any(args.out.iterdir()):
        raise SystemExit(
            f"{args.out} is not empty; one trial's tables go in a directory of their own"
        )
    roles = (
        ("inject", args.inject),
        ("scrambled", args.scrambled),
        ("pass1", args.pass1),
        ("controls-run", args.controls_run),
    )
    # Every run is opened, and refused if it must be, before any table is made.
    runs = [(role, *open_run(value, role)) for role, value in roles if value]
    if not runs:
        raise SystemExit("give at least one run")
    opened = {role: (path, provenance) for role, path, provenance in runs}
    tables: dict[str, pd.DataFrame] = {}
    state = git_state(repo_root())
    dirty = ", ".join(state["dirty_paths"]) or "none"
    lines = [
        "# Longsearch calibration trial",
        "",
        f"Not a production run. Written by benchmarks/longsearch_calibration.py at commit "
        f"{state['commit'][:7]} (uncommitted: {dirty}). Runs read: "
        + "; ".join(f"{role} `{path.name}`" for role, path, _ in runs)
        + ".",
        "",
    ]
    parts = []
    if "inject" in opened:
        parts.append(injections(opened["inject"][0]))
    if "controls-run" in opened:
        parts.append(controls(*opened["controls-run"], args.controls, args.criteria))
    if "scrambled" in opened:
        parts.append(scrambled(*opened["scrambled"]))
    if "pass1" in opened:
        parts.append(pass1(*opened["pass1"], args.targets))
    parts.append(timing(runs))
    if args.time_log:
        parts.append(peak_rss(args.time_log))
    if args.sample_stars:
        parts.append(red_noise(*opened["scrambled"], args, args.criteria))
    for part, part_lines in parts:
        tables |= part
        lines += part_lines
    args.out.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(args.out / f"{name}.csv", index=False)
    (args.out / "summary.md").write_text("\n".join(lines))
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
