"""Slice B's search stage (decision 0044): the single dips of every star, the artefact rule over the
whole sample, then each star's sets of three or more dips from 40 days up (dips.search_dips)."""

import hashlib
import json
import math
import sys
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import poisson
from tess_stars2px import tess_stars2px_function_entry

from tess_hunt.catalogs import known_ephemerides, load_known, snapshot_inputs
from tess_hunt.config import lc_dir, load_criteria
from tess_hunt.detrend import detrend, known_mask
from tess_hunt.dips import Dip, Group, find_dips, search_dips, trial_durations
from tess_hunt.ephemeris import Ephemeris
from tess_hunt.lightcurve import LightCurve
from tess_hunt.pool import run_jobs
from tess_hunt.provenance import repo_root, sha256_file, start_run
from tess_hunt.scramble import scramble
from tess_hunt.search import (
    Signal,
    # The same argument rules as `search`; search.py is frozen, so they keep their private name.
    _check_arguments,
    bin_lightcurve,
    evaluate_controls,
    read_threshold,
    star_params,
    stellar_density,
)
from tess_hunt.targets import covered_sources

ENGINE = "dips-v1"
# The stage's own modules and the slice A modules it runs. A threshold holds only for searches that
# ran the same code, so this hash travels with the null and the production run (design 4.5).
LONGSEARCH_CODE = (
    "longsearch.py",
    "dips.py",
    "search.py",
    "detrend.py",
    "scramble.py",
    "lightcurve.py",
    "ephemeris.py",
    "recovery.py",
    "targets.py",
)
# A sector tess-point doesn't place the star in; its dips share this camera's bins.
UNPLACED = 0
# The artefact bins' two grids, the second offset by half a window: a cluster of box centres that
# straddles one grid's bin edge falls whole in a bin of the other.
GRIDS = (0, 1)
DIP_COLUMNS = [
    "tic",
    "control",
    "t",
    "t_real",
    "duration",
    "depth",
    "err",
    "snr",
    "sector",
    "camera",
    "coverage",
]
ARTEFACT_COLUMNS = ["grid", "sector", "camera", "t_bin", "n_stars", "expected", "p"]
SIGNAL_COLUMNS = [
    *Signal.__dataclass_fields__,
    "engine",
    "control",
    "dip_t",
    "dip_sectors",
    "aliases",
]
PAIR_COLUMNS = [
    "tic",
    "control",
    "t1",
    "t2",
    "depth1",
    "depth2",
    "duration",
    "aliases",
    "statistic",
]


def code_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for name in LONGSEARCH_CODE:
        digest.update(name.encode())
        digest.update((root / "src" / "tess_hunt" / name).read_bytes())
    return digest.hexdigest()


def cameras(stars: list[Mapping]) -> dict[int, dict[int, int]]:
    """Each star's camera in each sector tess-point places it in, as pixels.py looks a star up."""
    coords = pd.DataFrame(stars, columns=["tic", "ra", "dec"]).drop_duplicates("tic")
    # A missing position becomes NaN, which tess-point places nowhere.
    coords = coords.apply(pd.to_numeric, errors="coerce")
    out: dict[int, dict[int, int]] = {int(t): {} for t in coords["tic"]}
    if coords.empty:
        return out
    found = tess_stars2px_function_entry(
        coords["tic"].to_numpy(int), coords["ra"].to_numpy(float), coords["dec"].to_numpy(float)
    )
    for tic, sector, camera in zip(found[0], found[3], found[4], strict=True):
        # When it places no star at all, tess-point answers with one row of -1s.
        if sector > 0:
            out[int(tic)][int(sector)] = int(camera)
    return out


def search_input(
    lc: LightCurve, known: list[Ephemeris], crit: Mapping, seed: int | None
) -> tuple[LightCurve, np.ndarray, np.ndarray | None]:
    """search.search_input's light curve and mask, and the scramble's order (None without a seed):
    threshold.py replays a null's signals on search.search_input's light curve, so this is the same."""
    exclude = known_mask(lc.time, known, crit["detrend"]["known_mask_width"])
    if seed is None:
        return lc, exclude, None
    scrambled, order = scramble(
        lc, crit["null"]["segment_gap_days"], crit["null"]["placement_gap_days"], seed
    )
    return scrambled, exclude[order], order


def real_time(
    observed: LightCurve, searched: LightCurve, order: np.ndarray | None
) -> Callable[[float, int], float]:
    """The observed time of a time on the searched light curve in a sector: in a null, moved back by
    the shift of the segment that holds the sector's nearest cadence (Review Focus 3); unchanged
    otherwise."""
    if order is None:
        return lambda t, sector: t
    shift = searched.time - observed.time[order]

    def real(t: float, sector: int) -> float:
        m = np.flatnonzero(searched.sector == sector)
        return float(t - shift[m[np.argmin(np.abs(searched.time[m] - t))]])

    return real


def _offset(grid: int, window: float) -> float:
    return 0.5 * grid * window


def artefact_bins(dips: pd.DataFrame, cfg: Mapping) -> pd.DataFrame:
    """The bins of artefact_window_days on the real time, on each grid and per sector and camera,
    where the count of stars with a dip has a Poisson probability below artefact_p. The expected
    count is the sector and camera's dips, one per star and bin, over the bins from its first dip's
    to its last's. `t_bin` is the bin's start."""
    window = cfg["artefact_window_days"]
    rows = []
    for grid in GRIDS:
        offset = _offset(grid, window)
        cells = dips.assign(bin=np.floor((dips["t_real"] - offset) / window).astype(int))
        cells = cells[["sector", "camera", "bin", "tic"]].drop_duplicates()
        for (sector, camera), cell in cells.groupby(["sector", "camera"]):
            counts = cell.groupby("bin").size()
            expected = len(cell) / (counts.index.max() - counts.index.min() + 1)
            p = poisson.sf(counts.to_numpy() - 1, expected)
            rows += [
                {
                    "grid": grid,
                    "sector": int(sector),
                    "camera": int(camera),
                    "t_bin": float(b * window + offset),
                    "n_stars": int(n),
                    "expected": float(expected),
                    "p": float(q),
                }
                for b, n, q in zip(counts.index, counts, p, strict=True)
                if q < cfg["artefact_p"]
            ]
    return pd.DataFrame(rows, columns=ARTEFACT_COLUMNS)


def flagged_bins(artefacts: pd.DataFrame, window: float) -> dict[tuple[int, int, int], set[int]]:
    """The flagged bins' indices by grid, sector and camera."""
    out: dict[tuple[int, int, int], set[int]] = {}
    for r in artefacts.itertuples():
        index = round((r.t_bin - _offset(r.grid, window)) / window)
        out.setdefault((int(r.grid), int(r.sector), int(r.camera)), set()).add(index)
    return out


def artefact_rule(
    flagged: Mapping[tuple[int, int, int], set[int]],
    star_cameras: Mapping[int, int],
    window: float,
    real: Callable[[float, int], float],
) -> Callable[[Dip], bool]:
    """search_dips' `dropped`: a dip whose real time falls in a flagged bin of its sector and camera
    on either grid."""

    def dropped(dip: Dip) -> bool:
        camera = star_cameras.get(dip.sector, UNPLACED)
        t = real(dip.t, dip.sector)
        return any(
            math.floor((t - _offset(grid, window)) / window)
            in flagged.get((grid, dip.sector, camera), ())
            for grid in GRIDS
        )

    return dropped


def read_artefacts(run: Path, cfg: Mapping) -> pd.DataFrame:
    """Another finished longsearch run's artefact bins, made under the same artefact rule."""
    provenance = json.loads((run / "provenance.json").read_text())
    if provenance.get("stage") != "longsearch" or provenance.get("ended_at") is None:
        raise SystemExit(f"--artefacts-from {run.name} is not a finished longsearch run")
    made = provenance.get("artefacts") or {}
    rule = ("artefact_window_days", "artefact_p")
    if any(made.get(k) != cfg[k] for k in rule):
        raise SystemExit(
            f"--artefacts-from {run.name} binned its artefacts under another rule "
            f"({', '.join(f'{k} {made.get(k)}' for k in rule)})"
        )
    return pd.read_parquet(run / "artefacts.parquet")


def baseline_light_curves(run: Path) -> dict[int, str]:
    """Each sample star's light-curve sha256 in slice A's finished search run."""
    provenance = json.loads((run / "provenance.json").read_text())
    if provenance.get("stage") != "search" or provenance.get("ended_at") is None:
        raise SystemExit(f"--baseline-search {run.name} is not a finished slice A search")
    stars = pd.read_parquet(run / "stars.parquet")
    sample = stars[~stars["control"].astype(bool)]
    # A star it searched no light curve of is left out, as one it never had.
    return {
        int(t): sha
        for t, sha in zip(sample["tic"], sample["lc_sha256"], strict=True)
        if isinstance(sha, str)
    }


@dataclass
class Prepared:
    """A star's detrended, binned light curve as the dips engine reads it."""

    binned: LightCurve
    rho: float
    real: Callable[[float, int], float]


def prepare(job: dict) -> tuple[dict, Prepared | None]:
    """A star's status row and, when it is searchable, its light curve; as search._search_job reads
    a star, plus the refusal of a light curve that differs from the one slice A searched."""
    star, crit, cfg = job["star"], job["criteria"], job["search"]
    row = {"tic": int(star["tic"]), "control": job["control"]}
    path = lc_dir() / f"{row['tic']}.npz"
    if not path.exists():
        return {**row, "status": "no_light_curve"}, None
    row["lc_sha256"] = sha256_file(path)
    if job["check_baseline"] and job["baseline_sha256"] != row["lc_sha256"]:
        # None when the baseline searched no light curve of the star: nothing to compare is no pass.
        return {**row, "status": "lc_changed", "baseline_lc_sha256": job["baseline_sha256"]}, None
    rstar, mstar, assumed = star_params(star)
    rho = stellar_density(star, rstar, mstar)
    observed = LightCurve.load(path)
    # Controls are the known set, chosen on their own rule; only sample stars must stay covered.
    if not job["control"] and not covered_sources(observed.sources, crit["sample"]):
        return {
            **row,
            "status": "not_covered_after_fetch",
            "n_sectors": len(observed.sources),
        }, None
    searched, exclude, order = search_input(observed, job["known"], crit, job["scramble"])
    flat = detrend(searched, crit["detrend"], exclude=exclude)
    binned = bin_lightcurve(flat, cfg["bin_minutes"])
    row |= {
        "n_points": len(flat.time),
        "n_sectors": int(len(np.unique(flat.sector))),
        "timing_suspect_sectors": sum(
            bool(info.get("timing_suspect")) for info in observed.sources.values()
        ),
        "assumed_solar": assumed,
        "rho": rho,
        "n_bins": len(binned.time),
    }
    if len(binned.time) < cfg["min_points"]:
        return {**row, "status": "too_few_points"}, None
    return {**row, "status": "ok"}, Prepared(binned, rho, real_time(observed, searched, order))


def _error(job: dict, exc: Exception) -> dict:
    # One bad star must not stop the run; it is recorded, not hidden.
    return {
        "tic": int(job["star"]["tic"]),
        "control": job["control"],
        "status": "error",
        "error": f"{type(exc).__name__}: {exc}",
    }


def _dips_job(job: dict) -> tuple[dict, list[dict]]:
    """Pass 1: a star's single dips, each with its real time and camera."""
    try:
        row, prepared = prepare(job)
        if prepared is None:
            return row, []
        found = find_dips(prepared.binned, trial_durations(job["search"]), job["search"])
        dips = [
            {
                **asdict(d),
                "tic": row["tic"],
                "control": row["control"],
                "t_real": prepared.real(d.t, d.sector),
                "camera": job["cameras"].get(d.sector, UNPLACED),
            }
            for d in found
        ]
    except Exception as exc:
        return _error(job, exc), []
    return {**row, "n_dips": len(found)}, dips


def _search_job(job: dict) -> tuple[dict, list[dict], list[dict]]:
    """Pass 3: a star's groups and pairs, its dips in flagged bins dropped."""
    try:
        row, prepared = prepare(job)
        if prepared is None:
            return row, [], []
        dropped = artefact_rule(job["flagged"], job["cameras"], job["window"], prepared.real)
        result = search_dips(prepared.binned, prepared.rho, job["search"], dropped)
    except Exception as exc:
        return _error(job, exc), [], []
    base = {"tic": row["tic"], "control": row["control"]}
    signals = [
        {
            **asdict(s),
            "engine": ENGINE,
            "control": row["control"],
            "dip_t": [d.t for d in g.dips],
            "dip_sectors": [d.sector for d in g.dips],
            "aliases": list(g.aliases),
        }
        for s, g in zip(result.signals, result.groups, strict=True)
    ]
    pairs = [
        {
            **base,
            "t1": p.dips[0].t,
            "t2": p.dips[1].t,
            "depth1": p.dips[0].depth,
            "depth2": p.dips[1].depth,
            "duration": p.duration,
            "aliases": list(p.aliases),
            "statistic": p.statistic,
        }
        for p in result.pairs
    ]
    return {**row, **result.diagnostics}, signals, pairs


def _search_stars(
    jobs: list[dict],
    rows: list[dict],
    flagged: Mapping[tuple[int, int, int], set[int]],
    window: float,
    workers: int,
) -> tuple[list[dict], pd.DataFrame, pd.DataFrame]:
    """Pass 3 on every star pass 1 left ok: the star rows, those searched now with the search's
    diagnostics, and the signals and pairs."""
    ok = [i for i, row in enumerate(rows) if row["status"] == "ok"]
    found = run_jobs(
        _search_job, [{**jobs[i], "flagged": flagged, "window": window} for i in ok], workers
    )
    rows = list(rows)
    for i, (row, _, _) in zip(ok, found, strict=True):
        rows[i] = row
    signals = pd.DataFrame([s for r in found for s in r[1]], columns=SIGNAL_COLUMNS)
    pairs = pd.DataFrame([p for r in found for p in r[2]], columns=PAIR_COLUMNS)
    return rows, signals, pairs


def covered_transits(lc: LightCurve, cfg: Mapping) -> Callable[[Ephemeris], int]:
    """How many of an ephemeris's transits have at least min_coverage of their box, at its duration,
    on the light curve binned as the search bins it: the rule find_dips holds a dip to."""
    times = np.sort(bin_lightcurve(lc, cfg["bin_minutes"]).time)
    bin_days = cfg["bin_minutes"] / 1440.0

    def count(eph: Ephemeris) -> int:
        if len(times) == 0:
            return 0
        half = 0.5 * eph.duration
        epochs = np.arange(
            math.ceil((times[0] - eph.t0 - half) / eph.period),
            math.floor((times[-1] - eph.t0 + half) / eph.period) + 1,
        )
        centres = eph.t0 + epochs * eph.period
        n = np.searchsorted(times, centres + half) - np.searchsorted(times, centres - half)
        return int((np.minimum(1.0, n * bin_days / eph.duration) >= cfg["min_coverage"]).sum())

    return count


def search_flat(
    flat: LightCurve, rho: float, cfg: Mapping, artefacts: Mapping
) -> tuple[str, list[Signal], dict, list[Group]]:
    """The dips engine on a detrended light curve with nothing scrambled, as an injection benchmark
    and a null's trace-back run it: the status, the signals, the diagnostics and the signals'
    groups, whose aliases an injection's recovery reads. `artefacts` holds the flagged bins, the
    star's cameras and the window."""
    binned = bin_lightcurve(flat, cfg["bin_minutes"])
    if len(binned.time) < cfg["min_points"]:
        return "too_few_points", [], {"n_bins": len(binned.time)}, []
    dropped = artefact_rule(
        artefacts["flagged"], artefacts["cameras"], artefacts["window"], lambda t, sector: t
    )
    result = search_dips(binned, rho, cfg, dropped)
    return "ok", result.signals, {"n_bins": len(binned.time), **result.diagnostics}, result.groups


def add_parser(sub) -> None:
    p = sub.add_parser(
        "longsearch", help="slice B: search fetched light curves for three or more transits"
    )
    p.add_argument("--targets", type=Path, required=True)
    p.add_argument(
        "--catalogs", type=Path, required=True, help="snapshot dir for masking known planets"
    )
    p.add_argument("--criteria", type=Path, default=Path("criteria/search-b1.toml"))
    p.add_argument(
        "--scramble", type=int, help="null run: scramble each light curve with this seed"
    )
    p.add_argument("--threshold", type=Path, help="threshold.json from `triage threshold`")
    p.add_argument("--controls", type=Path, help="known planets searched with masks off")
    p.add_argument("--control-targets", type=Path, help="targets table for the control hosts")
    p.add_argument(
        "--baseline-search",
        type=Path,
        help="slice A's search run: a star whose light curve differs from the one it searched is "
        "refused",
    )
    p.add_argument(
        "--artefacts-from",
        type=Path,
        help="a longsearch run whose artefact bins to use instead of making them (not in production)",
    )
    p.add_argument(
        "--dips-only", action="store_true", help="find the dips and the artefact bins only"
    )
    p.add_argument("--sample", type=int, default=0, help="search this many stars drawn at random")
    p.add_argument("--seed", type=int, default=7, help="the seed of the --sample draw")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--production", action="store_true")
    p.set_defaults(func=cmd)


def check_arguments(args) -> None:
    _check_arguments(args)
    if args.production and args.baseline_search is None:
        # Review Focus 1: slice B searches the light curves slice A searched, or refuses the star.
        raise SystemExit("a production longsearch needs --baseline-search")
    if args.production and (args.dips_only or args.sample):
        raise SystemExit("--dips-only and --sample are for calibration, never a production run")
    if args.production and args.artefacts_from:
        raise SystemExit(
            "a production longsearch makes its own artefact bins; --artefacts-from is not for it"
        )
    if args.dips_only and args.artefacts_from:
        raise SystemExit("--dips-only makes the artefact bins that --artefacts-from would replace")


def cmd(args) -> int:
    check_arguments(args)
    criteria = load_criteria(args.criteria)
    cfg = dict(criteria["search"])
    if cfg["engine"] != "dips":
        raise SystemExit(f"{args.criteria} sets [search] engine {cfg['engine']!r}, not 'dips'")
    code_hash = code_sha256(repo_root())
    threshold = None
    if args.threshold:
        threshold = read_threshold(args.threshold)
        if threshold["search_criteria_sha256"] != criteria.sha256:
            raise SystemExit(f"{args.threshold} came from other search criteria; rerun the null")
        if threshold["search_code_sha256"] != code_hash:
            raise SystemExit(f"{args.threshold} came from other search code; rerun the null")
        cfg["continue_sde"] = float(threshold["threshold"])
    planets = hosts = None
    if args.controls:
        planets = pd.read_csv(args.controls, dtype={"toi": str})
        hosts = pd.read_parquet(args.control_targets).set_index("tic")
        missing = sorted(int(t) for t in set(planets["tic"]) - set(hosts.index))
        if missing:
            raise SystemExit(f"{args.control_targets} has no row for control hosts {missing}")
    baseline = baseline_light_curves(args.baseline_search) if args.baseline_search else None
    rule = criteria["artefacts"]
    artefacts = read_artefacts(args.artefacts_from, rule) if args.artefacts_from else None
    stars = pd.read_parquet(args.targets).to_dict("records")
    if args.sample and len(stars) > args.sample:
        picks = np.random.default_rng(args.seed).choice(len(stars), size=args.sample, replace=False)
        stars = [stars[i] for i in sorted(picks)]
    run = start_run("longsearch", [criteria], args.production, sys.argv)
    run.record("search_code_sha256", code_hash)
    run.record("scramble", args.scramble)
    if threshold is None:
        run.record("threshold", None)
    else:
        run.record_input("threshold", args.threshold)
        run.record(
            "threshold",
            {
                "value": cfg["continue_sde"],
                "file": args.threshold.name,
                # threshold.json sits in the run directory that computed it.
                "run_id": args.threshold.resolve().parent.name,
            },
        )
    run.record_input("targets", args.targets)
    for name, path in snapshot_inputs(args.catalogs).items():
        run.record_input(name, path)
    run.record("sample", {"n": args.sample, "seed": args.seed} if args.sample else None)
    if baseline is None:
        run.record("baseline_search", None)
    else:
        run.record("baseline_search", args.baseline_search.resolve().name)
        run.record_input("baseline_stars", args.baseline_search / "stars.parquet")
    source = run.provenance["run_id"]
    if artefacts is not None:
        source = args.artefacts_from.resolve().name
        run.record_input("artefacts", args.artefacts_from / "artefacts.parquet")
    run.record("artefacts", {**rule, "run_id": source})
    known = load_known(args.catalogs)
    mask_sources = tuple(criteria["detrend"]["mask_sources"])
    fallback = criteria["detrend"]["fallback_duration_days"]
    controls = []
    if planets is not None:
        run.record_input("controls", args.controls)
        run.record_input("control_targets", args.control_targets)
        controls = [{**hosts.loc[t].to_dict(), "tic": int(t)} for t in sorted(set(planets["tic"]))]
    placed = cameras([*stars, *controls])

    def job(star, control):
        tic = int(star["tic"])
        return {
            "star": star,
            "control": control,
            "known": [] if control else known_ephemerides(known, tic, fallback, mask_sources),
            "criteria": criteria.values,
            "search": cfg,
            "scramble": args.scramble,
            "check_baseline": baseline is not None and not control,
            "baseline_sha256": None if baseline is None else baseline.get(tic),
            "cameras": placed.get(tic, {}),
        }

    jobs = [*(job(s, False) for s in stars), *(job(s, True) for s in controls)]
    first = run_jobs(_dips_job, jobs, args.workers)
    star_rows = [r[0] for r in first]
    dips = pd.DataFrame([d for r in first for d in r[1]], columns=DIP_COLUMNS)
    dips.to_parquet(run.path / "dips.parquet")
    # The artefact rule measures the sample; control hosts are searched again on purpose.
    sample_dips = dips[~dips["control"].astype(bool)]
    if artefacts is None:
        artefacts = artefact_bins(sample_dips, rule)
    artefacts.to_parquet(run.path / "artefacts.parquet")
    signals = pairs = None
    if not args.dips_only:
        window = rule["artefact_window_days"]
        star_rows, signals, pairs = _search_stars(
            jobs, star_rows, flagged_bins(artefacts, window), window, args.workers
        )
        signals.to_parquet(run.path / "signals.parquet")
        pairs.to_parquet(run.path / "pairs.parquet")
    pd.DataFrame(star_rows).to_parquet(run.path / "stars.parquet")
    # The sample's counts; control hosts are searched again on purpose and counted apart.
    sample = [r for r in star_rows if not r["control"]]
    counts = pd.Series([r["status"] for r in sample]).value_counts().to_dict()
    summary = {
        "stars": len(sample),
        **{f"status_{k}": int(v) for k, v in counts.items()},
        "control_rows": len(star_rows) - len(sample),
        "dips": len(sample_dips),
        "artefact_bins": len(artefacts),
    }
    if signals is not None:
        # With no rows at all the column is empty object dtype, which pandas would read as a
        # column list, not a mask.
        control = signals["control"].astype(bool)
        summary |= {
            "dips_dropped": int(sum(r.get("n_dropped", 0) for r in sample)),
            "signals": int((~control).sum()),
            "control_signals": int(control.sum()),
            "pairs": int((~pairs["control"].astype(bool)).sum()),
        }
    code = 0
    if baseline is not None:
        summary["lc_changed_not_in_baseline"] = sum(
            r["status"] == "lc_changed" and r["baseline_lc_sha256"] is None for r in sample
        )
    if planets is not None and signals is not None:
        level = cfg["continue_sde"] if threshold else criteria["benchmark"]["provisional_sde"]
        found = signals[signals["control"].astype(bool)]
        table = evaluate_controls(planets, found, criteria["match"], level)
        table.to_csv(run.path / "controls.csv", index=False)
        required_missed = sorted(table.loc[table["required"] & ~table["recovered"], "toi"])
        summary |= {
            "controls_valid": not required_missed,
            "controls_required_missed": required_missed,
            "controls_missed": sorted(table.loc[~table["required"] & ~table["recovered"], "toi"]),
        }
        # Spec 5.6: a run that misses a required control is invalid, and triage refuses it.
        code = 1 if required_missed else 0
    run.finish(**summary)
    missing = summary.get("lc_changed_not_in_baseline")
    unsearched = "" if missing is None else f" ({missing} lc_changed the baseline never searched)"
    print(f"longsearch: {counts}{unsearched}, {summary.get('signals', 0)} signals -> {run.path}")
    return code
