"""Triage: a valid production search's signals through the threshold, novelty, LEO-Vetter, pixels and a
literature search, down to a shortlist (docs/design.md, section 4.1)."""

import json
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from leo_vetter.main import TCELightCurve

from tess_hunt import literature
from tess_hunt.catalogs import known_ephemerides, load_known, snapshot_inputs
from tess_hunt.checks import CheckResult, inconclusive
from tess_hunt.config import Criteria, data_dir, lc_dir, load_criteria, runs_dir
from tess_hunt.detrend import known_mask
from tess_hunt.ephemeris import Ephemeris, transit_times_in_data
from tess_hunt.leo import LeoOutcome, leo_flux
from tess_hunt.leo_artefacts import bins_by_star, excludes_artefacts, leo_exclude
from tess_hunt.lightcurve import LightCurve
from tess_hunt.novelty import check_novelty
from tess_hunt.pixels import pixel_check
from tess_hunt.pool import run_jobs
from tess_hunt.predict import btjd, load_sectors, upcoming_sectors
from tess_hunt.provenance import publish_run, repo_root, scrub, sha256_file, start_run
from tess_hunt.search import read_threshold
from tess_hunt.threshold import (
    all_thresholds,
    artefact_file,
    check_leo_code,
    check_light_curves,
    check_mask_snapshot,
    check_null_light_curves,
    check_reproducible,
    check_search,
    cmd_threshold,
    leo_wrappers,
    load_v2_catalog,
)

STEPS = ("novelty", "leo_flux", "pixels")
OUTCOMES = ("pass", "fail", "inconclusive")
RESULT_COLUMNS = [
    "novelty",
    "novelty_category",
    "novelty_reason",
    "leo_flux",
    "leo_disposition",
    "leo_reason",
    "leo_unknown",
    "pixels",
    "pixels_reason",
    "timing_suspect_transits",
    "ruwe",
    "shortlisted",
]
# Copied by `triage publish` beside the threshold run's threshold.json.
PUBLISHED = ("summary.md", "shortlist.csv", "known_to_spoc.csv", "signals.csv", "provenance.json")
# And for a slice B (longsearch) search, its pairs too.
PUBLISHED_LONGSEARCH = ("two_transit.csv", "two_transit_many_dips.csv")
# A longsearch signal's list columns, written to the CSVs as `;`-joined cells.
DIP_LISTS = ("dip_t", "dip_sectors", "aliases")
TWO_TRANSIT_COLUMNS = [
    "tic",
    "t1",
    "t2",
    "depth1",
    "depth2",
    "duration",
    "aliases",
    "novelty",
    "next_sectors",
    "windows",
]
MANY_DIPS_COLUMNS = ["tic", "n_dips", "n_pairs", "top_statistic"]
# The maintainer's judgment on the production run's pairs (2026-12-15), not a calibrated value.
MAX_PAIR_DIPS = 5
# Its [predict] places the two-transit list's sectors as vetting places a signal's: the first
# upcoming sector and the file of sector dates.
PREDICT_CRITERIA = "criteria/vet-v3.toml"


class _Metrics:
    """What pixel_vetting reads from a TCELightCurve: its metrics."""

    def __init__(self, metrics: dict):
        self.metrics = dict(metrics)


def _number(value) -> float:
    # Targets rows carry pd.NA for a missing value, which float() refuses.
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def _eph(row: dict) -> Ephemeris:
    return Ephemeris(
        float(row["period"]), float(row["t0"]), float(row["duration"]), float(row["depth"])
    )


def _star(stars: pd.DataFrame, tic: int) -> dict:
    return {**stars.loc[tic].to_dict(), "tic": int(tic)}


def signal_name(tic: int, rank: int, slice_b: bool) -> str:
    # Slice B's names never collide with slice A's (decision 0044).
    return f"{tic}-b{rank}" if slice_b else f"{tic}-{rank}"


def _joined(values) -> str:
    return ";".join(str(v) for v in np.asarray(values).tolist())


def judge_novelty(
    star: dict, eph: Ephemeris, known: pd.DataFrame, novelty_cfg: dict, match: dict
) -> CheckResult:
    """Novelty as triage judges a signal: the star's position from the targets table, the triage
    criteria's radius, harmonics and soft kinds, and the search criteria's match tolerances."""
    return check_novelty(
        int(star["tic"]),
        _number(star.get("ra")),
        _number(star.get("dec")),
        eph,
        known,
        novelty_cfg["neighbour_arcmin"],
        tuple(novelty_cfg["harmonics"]),
        match["sigma_p"],
        match["sigma_t"],
        inconclusive_kinds=tuple(novelty_cfg["inconclusive_kinds"]),
    )


def judge_flux(
    lc: LightCurve,
    star: dict,
    eph: Ephemeris,
    others: list[Ephemeris],
    known: list[Ephemeris],
    crit_detrend: dict,
    crit_triage: dict,
    artefacts: Mapping | None = None,
) -> tuple[CheckResult, LeoOutcome | None, TCELightCurve | None]:
    """LEO-Vetter's flux tests on one signal as triage runs them: the known objects' transits excluded,
    and with `artefacts` (the star's flagged bins, cameras and window) the cadences in the search's
    artefact bins too, the star's other signals dropped, and anything raised counted as inconclusive."""
    known_exclude = known_mask(lc.time, known, crit_detrend["known_mask_width"])
    exclude = leo_exclude(lc.time, lc.sector, known_exclude, artefacts)
    try:
        return leo_flux(lc, star, eph, others, exclude, crit_detrend, crit_triage)
    except Exception as exc:
        # leo_flux catches LEO-Vetter's errors; anything else raised here is no pass either.
        return inconclusive("leo_flux", f"raised {type(exc).__name__}: {exc}"), None, None


def _leo_star_job(job: dict) -> list[dict]:
    """Every above-threshold signal on one star, each with the star's other signals dropped."""
    star, rows = job["star"], job["rows"]
    lc = LightCurve.load(lc_dir() / f"{int(star['tic'])}.npz")
    suspect_sectors = [int(s) for s, info in lc.sources.items() if info.get("timing_suspect")]
    suspect = np.isin(lc.sector, suspect_sectors)
    out = []
    for row in rows:
        eph = _eph(row)
        others = [_eph(o) for o in rows if o["rank"] != row["rank"]]
        result, outcome, tlc = judge_flux(
            lc,
            star,
            eph,
            others,
            job["known"],
            job["detrend"],
            job["triage"],
            job.get("leo_artefacts"),
        )
        out.append(
            {
                "tic": int(row["tic"]),
                "rank": int(row["rank"]),
                "leo": result.to_dict(),
                "unknown": list(outcome.unknown) if outcome is not None else [],
                "metrics": dict(tlc.metrics) if tlc is not None else None,
                "timing_suspect_transits": int(len(transit_times_in_data(lc.time[suspect], eph))),
                "sectors": sorted(int(s) for s in lc.sources),
            }
        )
        if job.get("slice_b"):
            # vet-v3 leaves timing-suspect sectors out, so only the dips outside them reach its
            # checks.
            out[-1]["n_transits_trusted"] = sum(
                int(s) not in suspect_sectors for s in row["dip_sectors"]
            )
    return out


def _pixel_job(job: dict) -> dict:
    # TESScut waits dominate (minutes per sector), so a few signals run at once.
    try:
        return pixel_check(
            _Metrics(job["metrics"]), job["star"], job["sectors"], job["cfg"], job["tdi"]
        ).to_dict()
    except Exception as exc:
        # pixel_check counts its own failures to look; anything else raised here is no pass either.
        return inconclusive("pixels", f"raised {type(exc).__name__}: {exc}").to_dict()


def _sample_signals(search: Path, value: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """A search's sample signals, and those at or above the threshold, which triage judges."""
    signals = pd.read_parquet(search / "signals.parquet")
    # With no signals at all the column is empty object dtype, which `~` cannot negate.
    sample = signals[~signals["control"].astype(bool)]
    return sample, sample[sample["sde"] >= value].reset_index(drop=True)


def split_pairs(pairs: pd.DataFrame, value: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    """A longsearch run's sample pairs at or above `value`: those of the stars whose pairs there use
    at most MAX_PAIR_DIPS dips, and one row for each other star."""
    above = pairs[~pairs["control"].astype(bool) & (pairs["statistic"] >= value)]
    listed, many = [], []
    for tic, group in above.groupby("tic"):
        # Every pair a dip is in carries the same time for it.
        n_dips = len(set(group["t1"]) | set(group["t2"]))
        if n_dips <= MAX_PAIR_DIPS:
            listed.append(group)
        else:
            many.append(
                {
                    "tic": int(tic),
                    "n_dips": n_dips,
                    "n_pairs": len(group),
                    "top_statistic": float(group["statistic"].max()),
                }
            )
    kept = pd.concat(listed) if listed else above.iloc[:0]
    return kept.sort_values(["tic", "t1", "t2"]), pd.DataFrame(many, columns=MANY_DIPS_COLUMNS)


def _novelty_cell(result: CheckResult) -> str:
    if result.outcome == "fail":
        return f"fail:{result.evidence['matches'][0]['name']}"
    if result.outcome == "inconclusive":
        return f"inconclusive:{result.evidence['category']}"
    return "pass"


def _alias_windows(
    t: float, period: float, upcoming: list[int], dated: Mapping[int, tuple[float, float]]
) -> str:
    found = []
    for sector in upcoming:
        if sector not in dated:
            continue
        start, end = dated[sector]
        epochs = np.arange(np.ceil((start - t) / period), np.ceil((end - t) / period))
        found += [f"S{sector}:{t + n * period:.3f}" for n in epochs]
    return " ".join(found) or "-"


def two_transit_list(
    listed: pd.DataFrame,
    stars: pd.DataFrame,
    known: pd.DataFrame,
    novelty_cfg: dict,
    match: dict,
    predict: dict,
) -> pd.DataFrame:
    """A row for each listed pair. `aliases`, `novelty` and `windows` hold one entry per alias,
    `;`-joined in the search's order: novelty as "pass", "fail:<the object matched>" or
    "inconclusive:<novelty's category>", at the alias from the first dip; the windows as each
    predicted transit's "S<sector>:<mid-time, BTJD>", space-joined, or "-" for none.
    `next_sectors` holds the sectors from `predict`'s first_sector on that tess-point places the
    star in, as vetting places a signal's; only those `predict`'s sectors_file dates get windows."""
    table = load_sectors(predict["sectors_file"]).dropna(subset=["start_utc", "end_utc"])
    dated = {int(r.sector): (btjd(r.start_utc), btjd(r.end_utc)) for r in table.itertuples()}
    upcoming: dict[int, list[int]] = {}
    rows = []
    for p in listed.to_dict("records"):
        tic = int(p["tic"])
        star = _star(stars, tic)
        if tic not in upcoming:
            ra, dec = _number(star.get("ra")), _number(star.get("dec"))
            upcoming[tic] = upcoming_sectors(tic, ra, dec, predict["first_sector"])
        aliases = np.asarray(p["aliases"], dtype=float).tolist()
        t1, t2, duration = float(p["t1"]), float(p["t2"]), float(p["duration"])
        novelty = [
            judge_novelty(star, Ephemeris(a, t1, duration), known, novelty_cfg, match)
            for a in aliases
        ]
        rows.append(
            {
                "tic": tic,
                "t1": t1,
                "t2": t2,
                "depth1": float(p["depth1"]),
                "depth2": float(p["depth2"]),
                "duration": duration,
                "aliases": _joined(aliases),
                "novelty": ";".join(_novelty_cell(r) for r in novelty),
                "next_sectors": " ".join(str(s) for s in upcoming[tic]),
                "windows": ";".join(_alias_windows(t2, a, upcoming[tic], dated) for a in aliases),
            }
        )
    return pd.DataFrame(rows, columns=TWO_TRANSIT_COLUMNS)


def _pair_counts(listed: pd.DataFrame, many: pd.DataFrame, predict: dict) -> dict:
    return {
        "max_dips": MAX_PAIR_DIPS,
        "first_sector": predict["first_sector"],
        "sectors_file": predict["sectors_file"],
        "pairs": len(listed) + int(many["n_pairs"].sum()),
        "stars": int(listed["tic"].nunique()) + len(many),
        "listed_pairs": len(listed),
        "listed_stars": int(listed["tic"].nunique()),
        "many_dips_stars": len(many),
    }


def check_triage_criteria(
    used: dict, crit_triage: Criteria, sections: tuple[str, ...], run: str
) -> None:
    """Refuse a --criteria-triage that sets any of `sections` otherwise than the criteria file `used` (a
    provenance criteria entry) did when `run` ran; other sections may differ."""
    if used["sha256"] == crit_triage.sha256:
        return
    listed = [f"[{s}]" for s in sections]
    names = f"{', '.join(listed[:-1])} and {listed[-1]}" if len(listed) > 1 else listed[0]
    path = Path(used["file"])
    before = load_criteria(path) if path.exists() else None
    if before is None or before.sha256 != used["sha256"]:
        raise SystemExit(
            f"{used['file']} changed since {run} ran, so --criteria-triage's {names} cannot be "
            "checked against it"
        )
    if any(before[s] != crit_triage[s] for s in sections):
        raise SystemExit(f"--criteria-triage must set {names} as {used['file']} did when {run} ran")


def _refuse(args, search_prov: dict, threshold: dict, crit_triage: Criteria) -> Criteria:
    """Stops on any reason not to triage the search; otherwise returns its criteria."""
    if search_prov.get("ended_at") is None:
        raise SystemExit(f"{args.search.name} has not finished")
    if not (search_prov.get("summary") or {}).get("controls_valid"):
        # Spec 5.6: a run that misses its positive controls is invalid and its signals are not triaged.
        raise SystemExit(
            f"{args.search.name} is invalid: its positive controls failed or did not run"
        )
    if args.production and not search_prov.get("production"):
        raise SystemExit(
            f"{args.search.name} is not a production search; production triage needs one"
        )
    threshold_prov = json.loads((args.threshold / "provenance.json").read_text())
    if threshold_prov["ended_at"] is None:
        raise SystemExit(f"{args.threshold.name} has not finished; only finished runs are evidence")
    # Triage records the directory's name as the threshold's run id, and publishing looks it up by that.
    if threshold_prov["run_id"] != args.threshold.resolve().name:
        raise SystemExit(
            f"{args.threshold.name} is not the run its provenance names ({threshold_prov['run_id']})"
        )
    if args.production and not threshold_prov.get("production"):
        raise SystemExit(
            f"{args.threshold.name} is not a production threshold run; production triage needs one"
        )
    # The threshold counts null signals that pass LEO-Vetter's false-alarm tests, so triage must run
    # those tests as the threshold run did.
    check_triage_criteria(
        threshold_prov["criteria"][1], crit_triage, ("leo", "leo_metrics"), args.threshold.name
    )
    root = repo_root()
    problems = check_leo_code(
        threshold_prov, root, *leo_wrappers(threshold_prov, root, crit_triage)
    )
    if problems:
        raise SystemExit(
            f"LEO-Vetter would not judge as in {args.threshold.name}: " + "; ".join(problems)
        )
    crit_search = check_reproducible(search_prov, args.targets, "search")
    thresholds = all_thresholds(runs_dir())
    problems = check_search(search_prov, threshold, thresholds)
    if problems:
        raise SystemExit("; ".join(problems))
    hashes = (threshold["search_criteria_sha256"], threshold["search_code_sha256"])
    same = [
        t["threshold"]
        for t in thresholds
        if (t["search_criteria_sha256"], t["search_code_sha256"]) == hashes
    ]
    # check_search holds the search to the current threshold; the cut below must use it too.
    if same and threshold["threshold"] < max(same):
        raise SystemExit(
            f"{args.threshold.name} sets {threshold['threshold']}, below the current null "
            f"threshold {max(same)}"
        )
    check_mask_snapshot(search_prov, args.mask_catalogs, "search")
    # The threshold measured false alarms on the null's light curves; a refetch between the null and the
    # search would cut the search's signals at a rate measured on other data.
    null = threshold.get("null_run")
    null_stars = runs_dir() / str(null) / "stars.parquet"
    if not null_stars.is_file():
        raise SystemExit(f"{args.threshold.name} names a null run with no stars.parquet: {null}")
    _, triaged = _sample_signals(args.search, float(threshold["threshold"]))
    changed = check_null_light_curves(
        pd.read_parquet(null_stars),
        pd.read_parquet(args.search / "stars.parquet"),
        sorted({int(t) for t in triaged["tic"]}),
    )
    if changed:
        noun = "star" if len(changed) == 1 else "stars"
        raise SystemExit(
            f"the light curves of {len(changed)} triaged {noun} differ from the ones the null {null} "
            f"searched for {args.threshold.name}: {changed[:10]}"
        )
    return crit_search


def _counts(table: pd.DataFrame, leo_unknown: Counter) -> dict:
    reached = table["novelty"].eq("pass") & table["leo_flux"].eq("pass")

    def outcomes(column: pd.Series) -> dict:
        return {o: int(column.eq(o).sum()) for o in OUTCOMES}

    unsure = table.loc[table["novelty"].eq("inconclusive"), "novelty_category"]
    return {
        "signals": len(table),
        "novelty": outcomes(table["novelty"]),
        "novelty_inconclusive": {str(k): int(n) for k, n in unsure.value_counts().items()},
        "leo_flux": outcomes(table["leo_flux"]),
        # Per LEO-Vetter test, the signals it could not judge.
        "leo_unknown": dict(sorted(leo_unknown.items())),
        "pixels_ran": int(reached.sum()),
        "pixels": outcomes(table.loc[reached, "pixels"]),
        "known_to_spoc": int(table["novelty_category"].eq("known_to_spoc").sum()),
        "timing_suspect_signals": int((table["timing_suspect_transits"] > 0).sum()),
        "shortlisted": int(table["shortlisted"].astype(bool).sum()),
    }


def _listing(counts: dict) -> str:
    return ", ".join(f"{k} {n}" for k, n in counts.items()) or "none"


def _md_rows(frame: pd.DataFrame, cols: list[str]) -> list[str]:
    def cell(v) -> str:
        return f"{v:.6g}" if isinstance(v, float) else str(v)

    head = "| " + " | ".join(cols) + " |"
    rule = "|" + "|".join("---" for _ in cols) + "|"
    body = ["| " + " | ".join(cell(r[c]) for c in cols) + " |" for r in frame.to_dict("records")]
    return [head, rule, *body, ""]


def _pair_lines(pairs: dict, value: float) -> list[str]:
    most = pairs["max_dips"]
    return [
        "",
        "## Two-transit lists",
        "",
        f"Pairs of dips whose combined statistic is at or above the threshold ({value:.2f}), "
        f"control hosts left out: {pairs['pairs']} on {pairs['stars']} stars.",
        f"`two_transit.csv` lists the {pairs['listed_pairs']} pairs on the {pairs['listed_stars']} "
        f"stars whose pairs there use at most {most} distinct dips, with novelty at each period alias, "
        f"the sectors from {pairs['first_sector']} on that tess-point places the star in, as vetting "
        "places a signal's (vet-v3's `first_sector`), and each alias's predicted transit times (BTJD) "
        f"in those of them that `{pairs['sectors_file']}` dates.",
        f"`two_transit_many_dips.csv` has one row for each of the other {pairs['many_dips_stars']} "
        "stars, without its pairs: these stars have too many dips to read as two transits.",
        f"The limit of {most} dips is the maintainer's judgment on the production run's pairs "
        "(2026-12-15), not a calibrated value.",
        "",
        "No row of either list is vetted, a candidate or preregistered, and none has a call.",
    ]


def _summary(
    table: pd.DataFrame, counts: dict, provenance: dict, n_sample: int, incomplete: dict
) -> str:
    """The run's summary; a slice B run's `counts` hold its pairs under "two_transit"."""
    threshold = provenance["threshold"]
    pairs = counts.get("two_transit")
    lead, trusted = ([], []) if pairs is None else (["name"], ["n_transits_trusted"])
    # Slice B's statistic fills the `sde` column, so the threshold cuts it as it cuts BLS's SDE, but
    # it is another quantity.
    statistic = (
        "SDE"
        if pairs is None
        else "the group's statistic, its combined depth over its red-noise error, of"
    )
    ran = {
        "novelty": counts["signals"],
        "leo_flux": counts["signals"],
        "pixels": counts["pixels_ran"],
    }
    lines = [
        f"# Triage ({provenance['run_id']})",
        "",
        f"Search `{provenance['search_run']}`: {n_sample} sample signals. Threshold: {statistic} "
        f"{threshold['value']:.2f} from `{threshold['run_id']}`. Signals at or above it: "
        f"{counts['signals']}.",
        "",
        "| step | ran | pass | fail | inconclusive |",
        "|---|---|---|---|---|",
        *(
            f"| {step} | {ran[step]} | " + " | ".join(str(counts[step][o]) for o in OUTCOMES) + " |"
            for step in STEPS
        ),
        "",
        "Pixels ran on the signals that passed novelty and the flux tests.",
        f"Novelty inconclusive by category: {_listing(counts['novelty_inconclusive'])}.",
        f"LEO-Vetter tests left unknown, in signals: {_listing(counts['leo_unknown'])}.",
        f"Signals with transits in timing-suspect sectors: {counts['timing_suspect_signals']}.",
        f"Known to SPOC only: {counts['known_to_spoc']}. Shortlisted: {counts['shortlisted']}.",
        "",
    ]
    if pairs is not None:
        lines += [
            "Slice B's signals are named `<tic>-b<rank>`. `n_transits_trusted` counts a signal's dips "
            "outside timing-suspect sectors, which vet-v3 leaves out.",
            "",
        ]
    short = table[table["shortlisted"].astype(bool)]
    if len(short):
        cols = ["tic", "rank", "period", "t0", "duration", "depth", "sde"]
        down = "; ".join(f"TIC {tic} ({', '.join(names)})" for tic, names in incomplete.items())
        lines += ["## Shortlist", ""]
        lines += _md_rows(short, [*lead, *cols, "timing_suspect_transits", *trusted, "ruwe"])
        lines += [
            f"Literature searched for {len(set(short['tic']))} shortlisted stars (`literature/`); "
            f"incomplete for: {down or 'none'}.",
            "",
        ]
    held = table[
        table["novelty"].eq("pass") & table["leo_flux"].eq("pass") & table["pixels"].ne("pass")
    ]
    if len(held):
        lines += ["## Passed novelty and the flux tests, not pixels", ""]
        lines += _md_rows(held, [*lead, "tic", "rank", "sde", "ruwe", "pixels", "pixels_reason"])
    lines.append("Every row is a candidate signal, not a confirmed planet.")
    if pairs is not None:
        lines += _pair_lines(pairs, threshold["value"])
    return "\n".join(lines) + "\n"


def cmd_run(args) -> int:
    search_prov = json.loads((args.search / "provenance.json").read_text())
    threshold = read_threshold(args.threshold / "threshold.json")
    crit_triage = load_criteria(args.criteria_triage)
    crit_search = _refuse(args, search_prov, threshold, crit_triage)
    slice_b = search_prov.get("stage") == "longsearch"
    known = load_v2_catalog(args.catalogs)
    value = float(threshold["threshold"])
    sample, signals = _sample_signals(args.search, value)
    listed = many = predict = None
    if slice_b:
        # The threshold only limits the list's size; nothing calibrates pairs (design 4.7).
        listed, many = split_pairs(pd.read_parquet(args.search / "pairs.parquet"), value)
        predict = load_criteria(repo_root() / PREDICT_CRITERIA)["predict"]
    # LEO-Vetter and the transit counts must see the light curves the search found the signals in.
    tics = sorted({int(t) for t in signals["tic"]})
    check_light_curves(pd.read_parquet(args.search / "stars.parquet"), tics, args.workers, "search")
    artefacts = None
    if excludes_artefacts(crit_triage):
        artefacts = artefact_file(args.search, search_prov, args.criteria_triage)
    run = start_run("triage", [crit_search, crit_triage], args.production, sys.argv)
    run.record("search_run", args.search.resolve().name)
    run.record(
        "threshold",
        {"value": value, "file": "threshold.json", "run_id": args.threshold.resolve().name},
    )
    for name in ("signals", "stars"):
        run.record_input(f"search_{name}", args.search / f"{name}.parquet")
    run.record_input("threshold", args.threshold / "threshold.json")
    run.record_input("targets", args.targets)
    for name, path in snapshot_inputs(args.catalogs).items():
        run.record_input(name, path)
    for name, path in snapshot_inputs(args.mask_catalogs).items():
        run.record_input(f"mask_{name}", path)
    if artefacts is not None:
        run.record_input("search_artefacts", artefacts)
    if slice_b:
        run.record("search_stage", "longsearch")
        run.record_input("search_pairs", args.search / "pairs.parquet")
        run.record_input("vet_criteria", repo_root() / PREDICT_CRITERIA)
        run.record_input("tess_sectors", repo_root() / predict["sectors_file"])
    stars = pd.read_parquet(args.targets).set_index("tic")
    novelty_cfg, match = crit_triage["novelty"], crit_search["match"]
    evidence: dict[tuple[int, int], dict] = {}
    rows = []
    for s in signals.to_dict("records"):
        key = (int(s["tic"]), int(s["rank"]))
        result = judge_novelty(_star(stars, key[0]), _eph(s), known, novelty_cfg, match)
        evidence[key] = {"signal": s, "novelty": result.to_dict()}
        rows.append(
            {
                **s,
                "novelty": str(result.outcome),
                "novelty_category": result.evidence.get("category", ""),
                "novelty_reason": scrub(result.reason),
            }
        )
    if slice_b:
        pair_rows = two_transit_list(listed, stars, known, novelty_cfg, match, predict)
        pair_rows.to_csv(run.path / "two_transit.csv", index=False)
        many.to_csv(run.path / "two_transit_many_dips.csv", index=False)
    masks = load_known(args.mask_catalogs)
    detrend_cfg = crit_search["detrend"]
    # As the search masked them: known planets and candidates, not the TCE or binary rows.
    mask_sources = tuple(detrend_cfg["mask_sources"])
    fallback = detrend_cfg["fallback_duration_days"]
    bins = {}
    if artefacts is not None:
        window = crit_search["artefacts"]["artefact_window_days"]
        bins = bins_by_star(pd.read_parquet(artefacts), window, [_star(stars, t) for t in tics])
    jobs = [
        {
            "star": _star(stars, int(tic)),
            "rows": group.to_dict("records"),
            "known": known_ephemerides(masks, int(tic), fallback, mask_sources),
            "detrend": detrend_cfg,
            "triage": crit_triage.values,
            "leo_artefacts": bins.get(int(tic)),
            "slice_b": slice_b,
        }
        for tic, group in signals.groupby("tic")
    ]
    leo = {
        (r["tic"], r["rank"]): r
        for batch in run_jobs(_leo_star_job, jobs, args.workers)
        for r in batch
    }
    ready = [
        (int(r["tic"]), int(r["rank"]))
        for r in rows
        if r["novelty"] == "pass"
        and leo[(int(r["tic"]), int(r["rank"]))]["leo"]["outcome"] == "pass"
    ]
    # transit-diffImage names its files by TIC, planet number and sector, so every signal of every run
    # gets a directory of its own.
    tdi = data_dir() / "tdi" / run.provenance["run_id"]
    pixel_jobs = [
        {
            "metrics": leo[key]["metrics"],
            "star": _star(stars, key[0]),
            "sectors": leo[key]["sectors"],
            "cfg": crit_triage["pixels"],
            "tdi": tdi / signal_name(*key, slice_b),
        }
        for key in ready
    ]
    # TESScut allows 5 requests a second; four signals at a time stays well inside it.
    pixels = dict(zip(ready, run_jobs(_pixel_job, pixel_jobs, min(4, args.workers)), strict=True))
    not_run = inconclusive("pixels", "not run: novelty or the flux tests did not pass").to_dict()
    out = []
    for row in rows:
        key = (int(row["tic"]), int(row["rank"]))
        flux, pix = leo[key], pixels.get(key, not_run)
        evidence[key] |= {
            "leo_flux": flux["leo"],
            "pixels": pix,
            "timing_suspect_transits": flux["timing_suspect_transits"],
        }
        out.append(
            {
                **row,
                "leo_flux": flux["leo"]["outcome"],
                "leo_disposition": flux["leo"]["evidence"].get("disposition"),
                "leo_reason": scrub(flux["leo"]["reason"]),
                "leo_unknown": scrub(", ".join(flux["unknown"])),
                "pixels": pix["outcome"],
                "pixels_reason": scrub(pix["reason"]),
                "timing_suspect_transits": flux["timing_suspect_transits"],
                "ruwe": _number(stars.loc[key[0]].get("ruwe")),
                # Rule 5.1: only explicit passes; a check that could not judge keeps the signal off.
                "shortlisted": row["novelty"] == "pass"
                and flux["leo"]["outcome"] == "pass"
                and pix["outcome"] == "pass",
            }
        )
        if slice_b:
            trusted = flux["n_transits_trusted"]
            evidence[key]["n_transits_trusted"] = trusted
            out[-1] |= {"name": signal_name(*key, True), "n_transits_trusted": trusted}
    columns = [*signals.columns, *RESULT_COLUMNS]
    if slice_b:
        i = columns.index("timing_suspect_transits") + 1
        columns = ["name", *columns[:i], "n_transits_trusted", *columns[i:]]
    table = pd.DataFrame(out, columns=columns)
    short = table["shortlisted"].astype(bool)
    (run.path / "evidence").mkdir()
    for (tic, rank), item in evidence.items():
        run.write_json(f"evidence/{signal_name(tic, rank, slice_b)}.json", item)
    (run.path / "literature").mkdir()
    session = requests.Session()
    incomplete = {}
    for tic in sorted({int(t) for t in table.loc[short, "tic"]}):
        found = literature.search(tic, session)
        run.write_json(f"literature/{tic}.json", found)
        down = [name for name, r in found.items() if r["status"] != "ok"]
        if down:
            incomplete[tic] = down
    table.to_parquet(run.path / "signals.parquet")
    written = table
    if slice_b:
        written = table.assign(**{c: table[c].map(_joined) for c in DIP_LISTS})
    written.to_csv(run.path / "signals.csv", index=False)
    written[short].to_csv(run.path / "shortlist.csv", index=False)
    written[table["novelty_category"].eq("known_to_spoc")].to_csv(
        run.path / "known_to_spoc.csv", index=False
    )
    counts = _counts(table, Counter(u.split(":")[0] for r in leo.values() for u in r["unknown"]))
    if slice_b:
        counts["two_transit"] = _pair_counts(listed, many, predict)
    summary = _summary(table, counts, run.provenance, len(sample), incomplete)
    (run.path / "summary.md").write_text(summary)
    run.finish(
        threshold=value,
        sample_signals=len(sample),
        **counts,
        literature_incomplete=sorted(incomplete),
    )
    print(f"triage: {counts['shortlisted']} shortlisted of {counts['signals']} -> {run.path}")
    return 0


def _published_files(source: Path) -> list[Path]:
    provenance = json.loads((source / "provenance.json").read_text())
    if provenance.get("stage") != "triage":
        raise SystemExit(f"run {source.name} is not a triage run")
    threshold = runs_dir() / provenance["threshold"]["run_id"] / "threshold.json"
    # The shortlist goes out with the threshold it was cut at, exactly as triage read it.
    if not threshold.is_file() or (
        sha256_file(threshold) != provenance["inputs"]["threshold"]["sha256"]
    ):
        raise SystemExit(
            f"{threshold.parent.name}/threshold.json is not the threshold file this triage read"
        )
    names = PUBLISHED
    if provenance.get("search_stage") == "longsearch":
        names = (*PUBLISHED, *PUBLISHED_LONGSEARCH)
    return [*(source / name for name in names), threshold]


def cmd_publish(args) -> int:
    publish_run(args.run, repo_root(), "triage", _published_files)
    return 0


def add_parser(sub) -> None:
    p = sub.add_parser(
        "triage", help="the null threshold, triage of a search's signals, and publishing"
    )
    modes = p.add_subparsers(dest="mode", required=True)
    t = modes.add_parser("threshold", help="the detection threshold from a null (scrambled) search")
    t.add_argument("--null", type=Path, required=True, help="the null search's run directory")
    t.add_argument("--targets", type=Path, required=True)
    t.add_argument("--catalogs", type=Path, required=True, help="a v2 snapshot (kinds, TCEs, EBs)")
    t.add_argument(
        "--mask-catalogs", type=Path, required=True, help="the snapshot the null masked with"
    )
    t.set_defaults(func=cmd_threshold)
    r = modes.add_parser("run", help="triage a production search's signals")
    r.add_argument("--search", type=Path, required=True, help="the search's run directory")
    r.add_argument("--threshold", type=Path, required=True, help="the threshold run's directory")
    r.add_argument("--catalogs", type=Path, required=True, help="a v2 snapshot (kinds, TCEs, EBs)")
    r.add_argument(
        "--mask-catalogs", type=Path, required=True, help="the snapshot the search masked with"
    )
    r.add_argument("--targets", type=Path, required=True)
    r.set_defaults(func=cmd_run)
    for mode in (t, r):
        mode.add_argument("--criteria-triage", type=Path, default=Path("criteria/triage-v1.toml"))
        mode.add_argument("--workers", type=int, default=8)
        mode.add_argument("--production", action="store_true")
    pub = modes.add_parser("publish", help="copy a triage run's results into results/triage/")
    pub.add_argument("--run", required=True)
    pub.set_defaults(func=cmd_publish)
