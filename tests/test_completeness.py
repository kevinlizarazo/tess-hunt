import json
import shutil
import subprocess
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from synthetic import FAR_ARCHIVE, FAR_TOI, make_lc, relaxed_b1, write_catalog_snapshot
from test_triage import checkout_before_the_mask

from tess_hunt import completeness, longsearch, triage
from tess_hunt.benchmark import DIPS_PERIOD_EDGES, ENGINES, PERIOD_EDGES, injection_job
from tess_hunt.calibration import STAR_SEARCH_COLUMNS
from tess_hunt.catalogs import BJD_OFFSET, KNOWN_COLUMNS, snapshot_inputs
from tess_hunt.checks import failed, inconclusive, passed
from tess_hunt.cli import main
from tess_hunt.completeness import _replays, replay_job, summarise
from tess_hunt.config import load_criteria
from tess_hunt.detrend import detrend
from tess_hunt.ephemeris import Ephemeris, in_transit
from tess_hunt.inject import Injection, inject
from tess_hunt.leo import LeoOutcome
from tess_hunt.lightcurve import LightCurve
from tess_hunt.provenance import sha256_file
from tess_hunt.search import search_code_sha256, search_star, stellar_density
from tess_hunt.threshold import LEO_ARTEFACTS

ROOT = Path(__file__).resolve().parents[1]
CRITERIA = load_criteria(ROOT / "criteria" / "search-v2.toml")
TRIAGE = load_criteria(ROOT / "criteria" / "triage-v1.toml")
LEVEL = CRITERIA["benchmark"]["provisional_sde"]
# The inject run's sample rule wants four sectors, one of them recent; three early ones count here.
COVERED = {
    **CRITERIA.values,
    "sample": {
        **CRITERIA["sample"],
        "min_sectors": 3,
        "recent_sector_min": 1,
        "recent_sector_max": 3,
    },
}
STAR = {"tic": 1, "ra": 30.0, "dec": -40.0, "rad": 1.0, "mass": 1.0, "teff": 5800.0, "logg": 4.4}
# A planet the search recovers at LEVEL (test_benchmark's replay planet) and one far too small to find.
FOUND = {
    "tic": 1,
    "injection": 0,
    "inj_period": 4.3008701448475755,
    "inj_t0": 1325.9997328314087,
    "inj_rp_rearth": 9.0,
    "inj_b": 0.2,
    "inj_rp_rs": 0.0824,
    "inj_a_rs": 12.6,
    "inj_duration": 0.12,
}
MISSED = {**FOUND, "injection": 1, "inj_rp_rearth": 0.5, "inj_rp_rs": 0.0046}
THRESHOLD_RUN = "20261020T000000Z-threshold-abc-1"
INJECT_RUN = "20261021T000000Z-benchmark-inject-abc-2"
TRIAGE_RUN = "20261021T010000Z-triage-abc-3"
HEAD = subprocess.run(
    ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
).stdout.strip()


def injection(row: dict) -> Injection:
    return Injection(
        *(row[f"inj_{k}"] for k in ("period", "t0", "rp_rearth", "b", "rp_rs", "a_rs", "duration"))
    )


def job(row: dict, known=()) -> dict:
    return {
        "row": row,
        "star": STAR,
        "known": list(known),
        "criteria": {**CRITERIA.values, "search": {**CRITERIA["search"], "continue_sde": LEVEL}},
        "triage": TRIAGE.values,
        "level": LEVEL,
    }


def test_replay_job_runs_leo_on_the_found_signal_not_the_truth(tmp_path, monkeypatch):
    monkeypatch.setenv("TESS_HUNT_DATA", str(tmp_path))
    # The star has a signal of its own, which the search finds beside the injection.
    lc = make_lc(sectors=(1, 2, 3), noise_ppm=300.0, signals=[(6.7, 1327.3, 0.15, 0.003)], seed=3)
    path = tmp_path / "lc" / "1.npz"
    lc.save(path)
    known = [Ephemeris(9.9, 1326.4, 0.1)]
    [row] = injection_job((STAR, path, known, COVERED, ["bls30"], 1, 11, [FOUND], LEVEL))
    assert row["recovered"]
    seen = []

    def fake_leo(lc, star, eph, others, exclude, crit_detrend, crit_triage, fa_only=False):
        seen.append((lc, eph, others, lc.time[exclude]))
        return passed("leo_flux", "planet candidate", disposition="PC"), LeoOutcome("PC"), None

    monkeypatch.setattr(triage, "leo_flux", fake_leo)
    out = replay_job(job(row, known))
    # The oracle: the search of the planted light curve, and the signal it matched to the injection.
    bench = CRITERIA["benchmark"]
    loaded = LightCurve.load(path)
    planted = inject(loaded, injection(FOUND), (bench["inject_u1"], bench["inject_u2"]))
    flat = detrend(planted, CRITERIA["detrend"], known)
    search = {**CRITERIA["search"], "continue_sde": LEVEL, **ENGINES["bls30"]}
    signals = search_star(flat, 1.0, 1.0, search, stellar_density(STAR, 1.0, 1.0)).signals
    matched = signals[row["rank"] - 1]
    [(given, eph, others, excluded)] = seen
    assert eph == matched.ephemeris() and eph.period != FOUND["inj_period"]
    # The star's own signal is dropped as triage drops a star's other signals.
    assert [o.period for o in others] == [
        s.period for s in signals if s.rank != matched.rank and s.sde >= LEVEL
    ]
    assert len(others) == 1 and others[0].period == pytest.approx(6.7, rel=0.01)
    # LEO-Vetter re-detrends for itself, so it gets the planted light curve before detrending, with the
    # known object's transits excluded as triage excludes them.
    assert np.array_equal(given.time, loaded.time) and np.array_equal(given.flux, planted.flux)
    window = in_transit(loaded.time, known[0], CRITERIA["detrend"]["known_mask_width"])
    assert window.any() and np.array_equal(excluded, loaded.time[window])
    assert (out["tic"], out["injection"], out["engine"], out["replay"]) == (1, 0, "bls30", "ok")
    assert (out["period"], out["t0"], out["duration"], out["depth"]) == (
        eph.period,
        eph.t0,
        eph.duration,
        eph.depth,
    )
    assert (out["leo_flux"], out["leo_disposition"], out["fa_failed"]) == ("pass", "PC", "")


def test_replay_job_does_not_judge_a_search_that_differs_from_the_inject_run(tmp_path, monkeypatch):
    monkeypatch.setenv("TESS_HUNT_DATA", str(tmp_path))
    path = tmp_path / "lc" / "1.npz"
    make_lc(sectors=(1, 2, 3), noise_ppm=300.0, seed=3).save(path)
    [row] = injection_job((STAR, path, [], COVERED, ["bls30"], 1, 11, [FOUND], LEVEL))
    monkeypatch.setattr(triage, "leo_flux", lambda *a, **k: pytest.fail("judged"))
    out = replay_job(job({**row, "sde": row["sde"] + 0.5}))
    assert out["replay"] == "not_reproduced" and "SDE" in out["replay_reason"]


def write_run(path: Path, provenance: dict) -> Path:
    path.mkdir(parents=True)
    (path / "provenance.json").write_text(
        json.dumps({"ended_at": "2026-10-21T02:00:00+00:00", **provenance})
    )
    return path


def edit_json(path: Path, change) -> None:
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))


@pytest.fixture(scope="module")
def m2(tmp_path_factory):
    """A light curve and the inject run's rows for it: one planet recovered, one missed."""
    path = tmp_path_factory.mktemp("m2") / "1.npz"
    make_lc(sectors=(1, 2, 3), noise_ppm=300.0, seed=3).save(path)
    rows = injection_job((STAR, path, [], COVERED, ["bls30"], 1, 11, [FOUND, MISSED], LEVEL))
    assert [r["recovered"] for r in rows] == [True, False]
    return path, rows


def setup(tmp_path, monkeypatch, m2, production=False):
    path, rows = m2
    data = tmp_path / "data"
    monkeypatch.setenv("TESS_HUNT_DATA", str(data))
    (data / "lc").mkdir(parents=True)
    # Copied, not saved again: a new save writes other bytes, and so another sha256.
    shutil.copy(path, data / "lc" / "1.npz")
    targets = tmp_path / "targets.parquet"
    pd.DataFrame([STAR]).to_parquet(targets)
    masks = write_catalog_snapshot(tmp_path / "masks")
    snap = tmp_path / "snap"
    snap.mkdir()
    base = {"ra": 1.0, "dec": 80.0, "duration": 0.1, "depth_ppm": 1000.0}
    known = pd.DataFrame(
        [
            {**base, "source": s, "kind": k, "name": n, "tic": t, "period": p, "t0": t0}
            for s, k, n, t, p, t0 in [
                ("TOI", "candidate", "far", 999, 2.5, 100.0),
                ("CTOI", "candidate", "far2", 998, 3.5, 100.0),
                ("archive", "planet", "far3", 997, 4.5, 100.0),
                ("TESS-EB", "eb", "far EB", 996, 5.5, 100.0),
                # SPOC saw the injected planet's period on the star: novelty says so.
                ("SPOC-TCE", "tce", "TCE s0001 1", 1, FOUND["inj_period"], FOUND["inj_t0"]),
            ]
        ]
    )[KNOWN_COLUMNS]
    known.loc[known["tic"] == 1, ["ra", "dec"]] = (STAR["ra"], STAR["dec"])
    known.to_parquet(snap / "known.parquet")
    (snap / "manifest.json").write_text("{}")
    runs = data / "runs"
    thr = write_run(runs / THRESHOLD_RUN, {"run_id": THRESHOLD_RUN, "stage": "threshold"})
    (thr / "threshold.json").write_text(
        json.dumps(
            {
                "threshold": LEVEL,
                "search_criteria_sha256": CRITERIA.sha256,
                "search_code_sha256": search_code_sha256(ROOT),
            }
        )
    )

    def inputs(snapshot: Path, prefix: str = "") -> dict:
        return {
            prefix + name: {"file": p.name, "sha256": sha256_file(p)}
            for name, p in snapshot_inputs(snapshot).items()
        }

    shared = {
        "production": production,
        "threshold": {"value": LEVEL, "file": "threshold.json", "run_id": THRESHOLD_RUN},
        # Made at this checkout, so LEO-Vetter judges here as it did there.
        "git": {"commit": HEAD, "dirty_paths": []},
        "uv_lock_sha256": sha256_file(ROOT / "uv.lock"),
    }
    read = {
        "targets": {"file": targets.name, "sha256": sha256_file(targets)},
        "threshold": {"file": "threshold.json", "sha256": sha256_file(thr / "threshold.json")},
    }
    search_entry = {"file": "criteria/search-v2.toml", "sha256": CRITERIA.sha256}
    injected = write_run(
        runs / INJECT_RUN,
        {
            "run_id": INJECT_RUN,
            "stage": "benchmark-inject",
            "criteria": [search_entry],
            "inputs": {**inputs(masks), **read},
            **shared,
        },
    )
    pd.DataFrame(rows).to_csv(injected / "injections.csv", index=False)
    triaged = write_run(
        runs / TRIAGE_RUN,
        {
            "run_id": TRIAGE_RUN,
            "stage": "triage",
            "criteria": [
                search_entry,
                {"file": "criteria/triage-v1.toml", "sha256": TRIAGE.sha256},
            ],
            "inputs": {**inputs(snap), **inputs(masks, "mask_"), **read},
            **shared,
        },
    )
    calls = []

    def fake_leo(lc, star, eph, others, exclude, crit_detrend, crit_triage, fa_only=False):
        calls.append(eph)
        return (
            passed("leo_flux", "planet candidate", disposition="PC"),
            LeoOutcome("PC", unknown=["asymmetric"]),
            None,
        )

    monkeypatch.setattr(triage, "leo_flux", fake_leo)
    monkeypatch.chdir(ROOT)
    argv = [
        "benchmark",
        "triage-completeness",
        "--inject-run",
        str(injected),
        "--triage-run",
        str(triaged),
        "--catalogs",
        str(snap),
        "--mask-catalogs",
        str(masks),
        "--targets",
        str(targets),
        "--workers",
        "1",
    ]
    return argv, calls


def completeness_runs(tmp_path) -> list[Path]:
    return sorted((tmp_path / "data" / "runs").glob("*-benchmark-triage-completeness-*"))


def test_triage_completeness_judges_only_the_recovered_injections(tmp_path, monkeypatch, m2):
    argv, calls = setup(tmp_path, monkeypatch, m2)
    assert main(argv) == 0
    [run] = completeness_runs(tmp_path)
    rows = pd.read_csv(run / "rows.csv", float_precision="round_trip").set_index("injection")
    assert len(calls) == 1 and calls[0].period == rows.loc[0, "period"]
    assert rows.loc[0, "replay"] == "ok" and pd.isna(rows.loc[1, "replay"])
    assert (rows.loc[0, "leo_flux"], rows.loc[0, "unknown"]) == ("pass", "asymmetric")
    # Novelty judged the found signal against the v2 catalog, as triage judges one.
    assert rows.loc[0, "novelty_category"] == "known_to_spoc"
    by_snr = pd.read_csv(run / "by_snr.csv")
    assert by_snr["searched"].sum() == 2 and by_snr["judged"].sum() == 1
    for name in ("by_period", "by_radius", "failed_tests", "outcomes"):
        assert (run / f"{name}.csv").exists()
    assert "## By expected SNR" in (run / "summary.md").read_text()
    provenance = json.loads((run / "provenance.json").read_text())
    assert (provenance["inject_run"], provenance["triage_run"]) == (INJECT_RUN, TRIAGE_RUN)
    assert provenance["threshold"]["run_id"] == THRESHOLD_RUN
    assert provenance["summary"]["judged"] == 1 and provenance["summary"]["recovered"] == 1


def test_triage_completeness_with_nothing_recovered_writes_empty_shares(tmp_path, monkeypatch, m2):
    argv, calls = setup(tmp_path, monkeypatch, m2)
    path = tmp_path / "data/runs" / INJECT_RUN / "injections.csv"
    pd.read_csv(path).assign(recovered=False).to_csv(path, index=False)
    # Empty tables are where pandas warns about casts and downcasts; none may reach the output.
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert main(argv) == 0
    [run] = completeness_runs(tmp_path)
    by_snr = pd.read_csv(run / "by_snr.csv")
    assert calls == [] and by_snr["judged"].sum() == 0 and by_snr["triage_pass"].isna().all()
    assert pd.read_csv(run / "failed_tests.csv").empty
    assert "Judged: 0." in (run / "summary.md").read_text()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda p: p.update(uv_lock_sha256="0" * 64), "uv.lock differs"),
        (
            lambda p: p["git"].update(dirty_paths=["src/tess_hunt/leo.py"]),
            "leo.py had uncommitted changes",
        ),
        # The mask of LEO-Vetter's input is checked as the wrapper is.
        (
            lambda p: p["git"].update(dirty_paths=["src/tess_hunt/leo_artefacts.py"]),
            "leo_artefacts.py had uncommitted changes",
        ),
    ],
)
def test_triage_completeness_refuses_another_lock_or_wrapper(
    tmp_path, monkeypatch, m2, change, message
):
    argv, _ = setup(tmp_path, monkeypatch, m2)
    edit_json(tmp_path / "data/runs" / TRIAGE_RUN / "provenance.json", change)
    with pytest.raises(
        SystemExit, match=f"LEO-Vetter would not judge as in {TRIAGE_RUN}: .*{message}"
    ):
        main(argv)
    assert not completeness_runs(tmp_path)


@pytest.mark.parametrize(
    ("old", "new", "refused"),
    [
        ("\nMES = 6.2\n", "\nMES = 7.1\n", True),
        ("neighbour_arcmin = 2.5", "neighbour_arcmin = 3.0", True),
        ("max_offset_arcsec = 15.0", "max_offset_arcsec = 20.0", False),
    ],
)
def test_triage_completeness_refuses_other_triage_criteria(
    tmp_path, monkeypatch, m2, old, new, refused
):
    argv, _ = setup(tmp_path, monkeypatch, m2)
    text = (ROOT / "criteria" / "triage-v1.toml").read_text()
    assert old in text
    criteria = tmp_path / "triage.toml"
    criteria.write_text(text.replace(old, new))
    argv += ["--criteria-triage", str(criteria)]
    if refused:
        with pytest.raises(SystemExit, match=r"\[leo\], \[leo_metrics\] and \[novelty\]"):
            main(argv)
        assert not completeness_runs(tmp_path)
    else:
        assert main(argv) == 0


def switched_on(tmp: Path, text: str | None = None) -> Path:
    """`text` (triage-v1 by default) with exclude_artefacts on in [leo_metrics]."""
    text = text or (ROOT / "criteria" / "triage-v1.toml").read_text()
    assert "\n\n[pixels]\n" in text
    path = tmp / "triage-switched.toml"
    path.write_text(text.replace("\n\n[pixels]\n", "\nexclude_artefacts = true\n\n[pixels]\n"))
    return path


def judged_under(tmp: Path, run: str, criteria: Path) -> None:
    """The triage run `run` judged under `criteria`."""
    entry = {"file": str(criteria), "sha256": load_criteria(criteria).sha256}
    edit_json(
        tmp / "data/runs" / run / "provenance.json",
        lambda p: p.update(criteria=[p["criteria"][0], entry]),
    )


def test_triage_completeness_with_the_switch_on_refuses_an_inject_run_with_no_bins(
    tmp_path, monkeypatch, m2
):
    # Slice A's inject run dropped no dip in an artefact bin, so the switch would leave nothing out.
    argv, calls = setup(tmp_path, monkeypatch, m2)
    criteria = switched_on(tmp_path)
    judged_under(tmp_path, TRIAGE_RUN, criteria)
    message = f"triage-switched.toml sets .* but {INJECT_RUN} has no artefact bins to leave out"
    with pytest.raises(SystemExit, match=message):
        main([*argv, "--criteria-triage", str(criteria)])
    assert not completeness_runs(tmp_path) and not calls


@pytest.mark.parametrize("switch", [False, True])
def test_triage_completeness_checks_the_mask_code_of_a_run_from_before_it_only_with_the_switch_on(
    tmp_path, monkeypatch, m2, switch
):
    argv, calls = setup(tmp_path, monkeypatch, m2)
    root, before = checkout_before_the_mask(tmp_path)
    monkeypatch.setattr(completeness, "repo_root", lambda: root)
    path = tmp_path / "data/runs" / TRIAGE_RUN / "provenance.json"
    edit_json(path, lambda p: p["git"].update(commit=before))
    if not switch:
        # Slice A's triage run from before the mask: triage-v1 masks nothing, so leo.py decides.
        assert main(argv) == 0
        return
    criteria = switched_on(tmp_path)
    judged_under(tmp_path, TRIAGE_RUN, criteria)
    with pytest.raises(SystemExit, match=f"{LEO_ARTEFACTS} at {before[:7]} cannot be read"):
        main([*argv, "--criteria-triage", str(criteria)])
    assert not completeness_runs(tmp_path) and not calls


def test_replays_with_the_switch_on_refuse_an_inject_run_with_no_bins(tmp_path):
    # Every caller refuses such a run first; this keeps the switch from silently masking nothing
    # where the mask is chosen.
    crit_search = load_criteria(ROOT / "criteria" / "search-b1.toml")
    crit_triage = load_criteria(switched_on(tmp_path))
    message = r"set \[leo_metrics\] exclude_artefacts, but the inject run has no artefact bins"
    with pytest.raises(SystemExit, match=message):
        _replays(
            pd.DataFrame(), pd.DataFrame(), tmp_path, crit_search, crit_triage, 7.0, 7.0, None, 1
        )


def rewrite_threshold(tmp: Path) -> None:
    """The threshold file names other search code, and both runs read it."""
    path = tmp / "data/runs" / THRESHOLD_RUN / "threshold.json"
    edit_json(path, lambda t: t.update(search_code_sha256="0" * 64))
    for run in (INJECT_RUN, TRIAGE_RUN):
        edit_json(
            tmp / "data/runs" / run / "provenance.json",
            lambda p: p["inputs"]["threshold"].update(sha256=sha256_file(path)),
        )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            lambda tmp: edit_json(
                tmp / "data/runs" / INJECT_RUN / "provenance.json",
                lambda p: p.update(ended_at=None),
            ),
            f"{INJECT_RUN} has not finished",
        ),
        (
            lambda tmp: edit_json(
                tmp / "data/runs" / TRIAGE_RUN / "provenance.json",
                lambda p: p.update(ended_at=None),
            ),
            f"{TRIAGE_RUN} has not finished",
        ),
        (
            lambda tmp: edit_json(
                tmp / "data/runs" / TRIAGE_RUN / "provenance.json",
                lambda p: p.update(stage="search"),
            ),
            f"{TRIAGE_RUN} is not a triage run",
        ),
        (
            lambda tmp: edit_json(
                tmp / "data/runs" / INJECT_RUN / "provenance.json",
                lambda p: p.update(uv_lock_sha256="0" * 64),
            ),
            f"uv.lock differs from the one {INJECT_RUN} ran",
        ),
        (
            lambda tmp: edit_json(
                tmp / "data/runs" / TRIAGE_RUN / "provenance.json",
                lambda p: p["inputs"]["threshold"].update(sha256="0" * 64),
            ),
            f"{INJECT_RUN} and {TRIAGE_RUN} read different threshold files",
        ),
        (rewrite_threshold, "search code changed since the inject run ran"),
        (
            lambda tmp: make_lc(sectors=(1, 2, 3), noise_ppm=300.0, seed=4).save(
                tmp / "data/lc/1.npz"
            ),
            r"light curves of 1 inject run star differ .*\[1\]",
        ),
        (
            lambda tmp: (tmp / "masks" / "toi.csv").write_text("TIC ID\n1\n"),
            "--mask-catalogs differs from the snapshot the inject run masked with",
        ),
        (
            lambda tmp: (tmp / "snap" / "manifest.json").write_text('{"other": 1}'),
            f"--catalogs differs from the snapshot {TRIAGE_RUN} judged novelty with",
        ),
        (
            lambda tmp: pd.DataFrame([{**STAR, "rad": 1.1}]).to_parquet(tmp / "targets.parquet"),
            "--targets differs from the targets the inject run searched",
        ),
    ],
)
def test_triage_completeness_refuses_runs_it_cannot_replay(
    tmp_path, monkeypatch, m2, change, message
):
    argv, _ = setup(tmp_path, monkeypatch, m2)
    change(tmp_path)
    with pytest.raises(SystemExit, match=message):
        main(argv)
    assert not completeness_runs(tmp_path)


def test_production_triage_completeness_needs_production_runs(tmp_path, monkeypatch, m2):
    argv, _ = setup(tmp_path, monkeypatch, m2)
    with pytest.raises(SystemExit, match="needs a production inject run and triage run"):
        main([*argv, "--production"])
    assert not completeness_runs(tmp_path)


def test_summarise_bins_and_counts():
    def row(snr, period, radius, recovered, replay=None, **judged):
        return {
            "status": "ok",
            "engine": "bls30",
            "expected_snr": snr,
            "inj_period": period,
            "inj_rp_rearth": radius,
            "recovered": recovered,
            "replay": replay,
            **judged,
        }

    rows = pd.DataFrame(
        [
            row(6.0, 1.5, 0.7, False),
            row(6.0, 1.5, 0.7, True, "ok", novelty="pass", leo_flux="pass", fa_failed=""),
            row(
                12.0,
                3.0,
                3.0,
                True,
                "ok",
                novelty="pass",
                leo_flux="fail",
                fa_failed="non_unique, sinusoidal",
            ),
            row(
                12.0,
                3.0,
                3.0,
                True,
                "ok",
                novelty="inconclusive",
                leo_flux="fail",
                fp_failed="odd_even",
                unknown="asymmetric, chi: KeyError",
            ),
            # Not reproduced: searched and recovered, never judged.
            row(12.0, 3.0, 3.0, True, "not_reproduced"),
        ]
    )
    tables = summarise(rows)
    snr = tables["by_snr"].set_index("bin")
    low, mid = snr.loc["[5.0, 7.0)"], snr.loc["[10.0, 15.0)"]
    assert (low["searched"], low["search"], low["judged"]) == (2, 0.5, 1)
    assert (low["leo_pc"], low["novelty_pass"], low["triage_pass"], low["product"]) == (
        1,
        1,
        1,
        0.5,
    )
    assert (mid["searched"], mid["search"], mid["judged"]) == (3, 1.0, 2)
    assert (mid["leo_pc"], mid["novelty_pass"], mid["triage_pass"], mid["product"]) == (
        0,
        0.5,
        0,
        0,
    )
    assert snr.loc["[0.0, 5.0)", "judged"] == 0 and np.isnan(snr.loc["[0.0, 5.0)", "leo_pc"])
    period = tables["by_period"].set_index("bin")
    assert (period.loc["[1, 2)", "judged"], period.loc["[2, 4)", "novelty_pass"]) == (1, 0.5)
    radius = tables["by_radius"].set_index("bin")
    assert radius.loc["[2.0, 4.0)", "search"] == 1.0
    failed = {
        (r["kind"], r["test"]): r["injections"] for r in tables["failed_tests"].to_dict("records")
    }
    assert failed == {
        ("fa_failed", "non_unique"): 1,
        ("fa_failed", "sinusoidal"): 1,
        ("fp_failed", "odd_even"): 1,
        ("unknown", "asymmetric"): 1,
        ("unknown", "chi"): 1,
    }
    outcomes = tables["outcomes"].set_index("step")
    assert outcomes.loc["novelty"].to_dict() == {"pass": 2, "fail": 0, "inconclusive": 1}
    assert outcomes.loc["leo_flux"].to_dict() == {"pass": 1, "fail": 2, "inconclusive": 0}


def test_pixel_completeness_uses_the_catalog_ephemeris(tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setenv("TESS_HUNT_DATA", str(data))
    make_lc(sectors=(1, 2, 98), tic=5).save(data / "lc" / "5.npz")
    planets = [
        {"toi": "50.01", "tic": 5, "period": 3.1, "t0": 1326.2, "duration": 0.11},
        {"toi": "50.02", "tic": 5, "period": 7.7, "t0": 1327.9, "duration": 0.16},
        # Its host's light curve was never fetched.
        {"toi": "60.01", "tic": 6, "period": 2.2, "t0": 1325.4, "duration": 0.09},
    ]
    known = tmp_path / "known.csv"
    pd.DataFrame(planets).to_csv(known, index=False)
    targets = tmp_path / "targets.parquet"
    pd.DataFrame([{"tic": t, "ra": 30.0 + t, "dec": -40.0} for t in (5, 6)]).to_parquet(targets)
    seen = {}

    def check(tlc, star, sectors, cfg, tdi):
        seen[Path(tdi).name] = (dict(tlc.metrics), int(star["tic"]), sorted(sectors))
        if not sectors:
            return inconclusive("pixels", "no sector with data")
        return passed("pixels", "ok", offset_qual_arcsec=2.5)

    monkeypatch.setattr(triage, "pixel_check", check)
    monkeypatch.chdir(ROOT)
    argv = ["benchmark", "pixel-completeness", "--known", str(known), "--targets", str(targets)]
    assert main([*argv, "--workers", "1"]) == 0
    for p in planets:
        metrics, tic, sectors = seen[f"{p['tic']}-{p['toi']}"]
        assert (metrics["per"], metrics["epo"], metrics["dur"]) == (
            p["period"],
            p["t0"],
            p["duration"],
        )
        assert metrics["tic"] == tic == p["tic"]
    assert seen["5-50.01"][2] == [1, 2, 98] and seen["6-60.01"][2] == []
    [run] = sorted((data / "runs").glob("*-benchmark-pixel-completeness-*"))
    table = pd.read_csv(run / "pixels.csv", dtype={"toi": str}).set_index("toi")
    assert list(table["pixels"]) == ["pass", "pass", "inconclusive"]
    assert table.loc["50.02", "offset_qual_arcsec"] == 2.5
    assert np.isnan(table.loc["60.01", "offset_qual_arcsec"])
    summary = json.loads((run / "provenance.json").read_text())["summary"]
    assert summary == {"planets": 3, "pass": 2, "fail": 0, "inconclusive": 1}


# Slice B: a long star with a single dip at DIP_TIME, which one artefact bin on CAMERA flags.
DIP_TIME = 1342.05
CAMERA = 2
ARTEFACTS_RUN = "20261116T000000Z-longsearch-abc-4"
B1_INJECT_RUN = "20261117T000000Z-benchmark-inject-abc-5"
B1_THRESHOLD_RUN = "20261117T010000Z-threshold-abc-6"
B1_TRIAGE_RUN = "20261117T020000Z-triage-abc-7"
CONTROLS_RUN = "20261117T030000Z-longsearch-abc-8"
RULE = {"artefact_window_days": 0.3, "artefact_p": 1e-4}
# Slice B's period bins, then the injections below the first edge and at or past the last.
SLICE_B_PERIOD_BINS = [
    *(str(i) for i in pd.IntervalIndex.from_breaks(DIPS_PERIOD_EDGES, closed="left")),
    f"< {DIPS_PERIOD_EDGES[0]:g}",
    f">= {DIPS_PERIOD_EDGES[-1]:g}",
]
LEAD = 410399327


@pytest.fixture(scope="module")
def slice_b(tmp_path_factory):
    """The long star, its artefact bins and a dips inject run's rows for it: one planet the search
    recovers and one far too small to find."""
    tmp = tmp_path_factory.mktemp("slice-b")
    path = tmp / "1.npz"
    lc = make_lc(sectors=range(1, 9), noise_ppm=300.0, seed=3)
    lc.flux[np.abs(lc.time - DIP_TIME) < 0.125] -= 2000e-6
    lc.save(path)
    criteria = relaxed_b1(
        tmp,
        ("inject_rp_min_rearth = 0.5", "inject_rp_min_rearth = 8.0"),
        ("inject_rp_max_rearth = 16.0", "inject_rp_max_rearth = 10.0"),
    )
    crit = load_criteria(criteria).values
    row = {"grid": 0, "sector": 1, "camera": CAMERA, "t_bin": np.floor(DIP_TIME / 0.3) * 0.3}
    row |= {"n_stars": 12, "expected": 0.5, "p": 1e-9}
    artefacts = pd.DataFrame([row], columns=longsearch.ARTEFACT_COLUMNS)
    bins = {
        "flagged": longsearch.flagged_bins(artefacts, 0.3),
        "cameras": dict.fromkeys(range(1, 9), CAMERA),
        "window": 0.3,
    }
    level = crit["benchmark"]["provisional_sde"]
    (drawn,) = injection_job((STAR, path, [], crit, ["dips"], 1, 11, None, level, bins))
    tiny = {**drawn, "injection": 1, "inj_rp_rearth": 0.5, "inj_rp_rs": 0.0046}
    rows = injection_job((STAR, path, [], crit, ["dips"], 1, 11, [drawn, tiny], level, bins))
    assert [r["recovered"] for r in rows] == [True, False] and rows[0]["n_dropped"] == 1
    return path, criteria, artefacts, rows


def v2_snapshot(path: Path, star: dict, period: float, t0: float) -> Path:
    """A v2 snapshot whose one row on `star` is a SPOC TCE at `period`, so novelty says so."""
    path.mkdir()
    rows = [
        ("TOI", "candidate", "far", 999, 2.5, 100.0, 1.0, 80.0),
        ("CTOI", "candidate", "far2", 998, 3.5, 100.0, 1.0, 80.0),
        ("archive", "planet", "far3", 997, 4.5, 100.0, 1.0, 80.0),
        ("TESS-EB", "eb", "far EB", 996, 5.5, 100.0, 1.0, 80.0),
        ("SPOC-TCE", "tce", "TCE 1", star["tic"], period, t0, star["ra"], star["dec"]),
    ]
    known = pd.DataFrame(
        [
            {"source": s, "kind": k, "name": n, "tic": t, "period": p, "t0": e, "ra": ra}
            | {"dec": dec, "duration": 0.2, "depth_ppm": 1000.0}
            for s, k, n, t, p, e, ra, dec in rows
        ]
    )[KNOWN_COLUMNS]
    known.to_parquet(path / "known.parquet")
    (path / "manifest.json").write_text("{}")
    return path


def file_entry(path: Path) -> dict:
    return {"file": path.name, "sha256": sha256_file(path)}


def snapshot_entries(snapshot: Path, prefix: str = "") -> dict:
    return {prefix + n: file_entry(p) for n, p in snapshot_inputs(snapshot).items()}


def setup_b(tmp_path, monkeypatch, slice_b, mode: str, *extra) -> tuple[list[str], dict]:
    """The slice B inject run, with a threshold run and a triage run when `mode` is
    triage-completeness, and `mode`'s argv; then what LEO-Vetter and the dips search were given."""
    path, criteria, artefacts, rows = slice_b
    data = tmp_path / "data"
    monkeypatch.setenv("TESS_HUNT_DATA", str(data))
    (data / "lc").mkdir(parents=True)
    shutil.copy(path, data / "lc" / "1.npz")
    targets = tmp_path / "targets.parquet"
    pd.DataFrame([STAR]).to_parquet(targets)
    masks = write_catalog_snapshot(tmp_path / "masks")
    snap = v2_snapshot(tmp_path / "snap", STAR, rows[0]["inj_period"], rows[0]["inj_t0"])
    runs = data / "runs"
    source = write_run(runs / ARTEFACTS_RUN, {"stage": "longsearch", "artefacts": RULE})
    artefacts.to_parquet(source / "artefacts.parquet")
    b1 = load_criteria(criteria)
    search_entry = {"file": str(criteria), "sha256": b1.sha256}
    level = b1["benchmark"]["provisional_sde"]
    shared = {
        "production": False,
        "git": {"commit": HEAD, "dirty_paths": []},
        "uv_lock_sha256": sha256_file(ROOT / "uv.lock"),
    }
    read = {"targets": file_entry(targets)}
    threshold = None
    if mode == "triage-completeness":
        thr = write_run(runs / B1_THRESHOLD_RUN, {"run_id": B1_THRESHOLD_RUN, "stage": "threshold"})
        hashes = {
            "search_criteria_sha256": b1.sha256,
            "search_code_sha256": longsearch.code_sha256(ROOT),
        }
        (thr / "threshold.json").write_text(json.dumps({"threshold": level, **hashes}))
        read["threshold"] = file_entry(thr / "threshold.json")
        threshold = {"value": level, "file": "threshold.json", "run_id": B1_THRESHOLD_RUN}
    inject = write_run(
        runs / B1_INJECT_RUN,
        {
            "run_id": B1_INJECT_RUN,
            "stage": "benchmark-inject",
            "criteria": [search_entry],
            "inputs": {
                **snapshot_entries(masks),
                **read,
                "artefacts": file_entry(source / "artefacts.parquet"),
            },
            "artefacts": {**RULE, "run_id": ARTEFACTS_RUN},
            "search_code_sha256": longsearch.code_sha256(ROOT),
            "threshold": threshold,
            **shared,
        },
    )
    pd.DataFrame(rows).to_csv(inject / "injections.csv", index=False)
    seen = {"leo": [], "search": []}

    def fake_leo(lc, star, eph, others, exclude, crit_detrend, crit_triage, fa_only=False):
        seen["leo"].append({"eph": eph, "triage": crit_triage})
        return passed("leo_flux", "planet candidate", disposition="PC"), LeoOutcome("PC"), None

    search_flat = longsearch.search_flat

    def spy(flat, rho, cfg, artefacts):
        seen["search"].append(artefacts)
        return search_flat(flat, rho, cfg, artefacts)

    monkeypatch.setattr(triage, "leo_flux", fake_leo)
    monkeypatch.setattr(longsearch, "search_flat", spy)
    monkeypatch.setattr(
        longsearch,
        "cameras",
        lambda stars: {int(s["tic"]): dict.fromkeys(range(1, 9), CAMERA) for s in stars},
    )
    monkeypatch.chdir(ROOT)
    argv = ["benchmark", mode, "--inject-run", str(inject), "--targets", str(targets)]
    argv += ["--mask-catalogs", str(masks), "--catalogs", str(snap), "--workers", "1"]
    if mode == "triage-completeness":
        triage_entry = {"file": "criteria/triage-v1.toml", "sha256": TRIAGE.sha256}
        triaged = write_run(
            runs / B1_TRIAGE_RUN,
            {
                "run_id": B1_TRIAGE_RUN,
                "stage": "triage",
                "search_run": ARTEFACTS_RUN,
                "criteria": [search_entry, triage_entry],
                "inputs": {**snapshot_entries(snap), **snapshot_entries(masks, "mask_"), **read},
                **shared,
            },
        )
        argv += ["--triage-run", str(triaged)]
    else:
        named = tmp_path / "triage-b1-draft.toml"
        named.write_text(
            (ROOT / "criteria" / "triage-v1.toml").read_text().replace("MES = 6.2", "MES = 7.1")
        )
        argv += ["--criteria-triage", str(named)]
    return [*argv, *extra], seen


def runs_of(tmp_path, stage: str) -> list[Path]:
    return sorted((tmp_path / "data" / "runs").glob(f"*-{stage}-*"))


def test_calibration_mode_judges_recovered_injections_under_a_named_file(
    tmp_path, monkeypatch, slice_b
):
    argv, seen = setup_b(tmp_path, monkeypatch, slice_b, "triage-calibration")
    assert main(argv) == 0
    [run] = runs_of(tmp_path, "benchmark-triage-calibration")
    # Only the recovered injection is judged, and under the named file, not triage-v1.
    [judged] = seen["leo"]
    assert judged["triage"]["leo"]["MES"] == 7.1
    rows = pd.read_csv(run / "rows.csv", float_precision="round_trip").set_index("injection")
    assert rows.loc[0, "replay"] == "ok" and pd.isna(rows.loc[1, "replay"])
    assert judged["eph"].period == rows.loc[0, "period"] == rows.loc[0, "found_period"]
    assert rows.loc[0, "novelty_category"] == "known_to_spoc"
    # The replay searched with the inject run's artefact bins and the star's cameras.
    [given] = seen["search"]
    assert given["flagged"] == longsearch.flagged_bins(slice_b[2], 0.3)
    assert given["cameras"] == dict.fromkeys(range(1, 9), CAMERA)
    assert list(pd.read_csv(run / "by_period.csv")["bin"]) == SLICE_B_PERIOD_BINS
    # Nothing of the star's own groups: no search counts or top statistic, and no top signal where
    # nothing matched the injection.
    assert not set(STAR_SEARCH_COLUMNS) & set(rows.columns)
    assert rows.loc[1, "rank"] == 0 and rows.loc[1, ["found_period", "sde"]].isna().all()
    provenance = json.loads((run / "provenance.json").read_text())
    named = load_criteria(tmp_path / "triage-b1-draft.toml")
    assert provenance["production"] is False and provenance["inject_run"] == B1_INJECT_RUN
    assert provenance["criteria"][1]["sha256"] == named.sha256
    assert provenance["summary"]["injections"]["judged"] == 1
    summary = (run / "summary.md").read_text()
    assert "triage-b1-draft.toml" in summary and "a statistic" in summary


def test_calibration_mode_refuses_production(tmp_path, monkeypatch, slice_b):
    argv, seen = setup_b(tmp_path, monkeypatch, slice_b, "triage-calibration", "--production")
    with pytest.raises(SystemExit, match="never a production run"):
        main(argv)
    assert not runs_of(tmp_path, "benchmark-triage-calibration") and not seen["leo"]


def without_flag(argv: list[str], flag: str) -> list[str]:
    i = argv.index(flag)
    return argv[:i] + argv[i + 2 :]


def lead_injected(tmp: Path, argv: list[str]) -> list[str]:
    path = tmp / "data/runs" / B1_INJECT_RUN / "injections.csv"
    rows = pd.read_csv(path)
    lead = pd.DataFrame([{"tic": LEAD, "injection": 0, "status": "no_draw"}])
    pd.concat([rows, lead]).to_csv(path, index=False)
    return argv


def other_controls_criteria(tmp: Path, argv: list[str], monkeypatch) -> list[str]:
    """A controls run beside the inject run, searched under another criteria file."""
    control_argv, _ = controls_run(tmp, monkeypatch, masks=tmp / "masks")
    return [
        *argv,
        *control_argv[control_argv.index("--controls-run") : control_argv.index("--catalogs")],
    ]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            lambda tmp, argv, _: (
                edit_json(
                    tmp / "data/runs" / B1_INJECT_RUN / "provenance.json",
                    lambda p: p.pop("search_code_sha256"),
                )
                or argv
            ),
            "records no search code hash",
        ),
        (
            lambda tmp, argv, _: (
                pd.DataFrame(columns=longsearch.ARTEFACT_COLUMNS).to_parquet(
                    tmp / "data/runs" / ARTEFACTS_RUN / "artefacts.parquet"
                )
                or argv
            ),
            f"{ARTEFACTS_RUN}/artefacts.parquet is not the artefact file {B1_INJECT_RUN} read",
        ),
        (
            lambda tmp, argv, _: without_flag(argv, "--targets"),
            "--inject-run needs --targets and --mask-catalogs",
        ),
        (lambda tmp, argv, _: lead_injected(tmp, argv), f"holds TIC {LEAD}"),
        (other_controls_criteria, "ran other search criteria"),
    ],
)
def test_calibration_mode_refuses_an_inject_run_it_cannot_replay(
    tmp_path, monkeypatch, slice_b, change, message
):
    argv, _ = setup_b(tmp_path, monkeypatch, slice_b, "triage-calibration")
    argv = change(tmp_path, argv, monkeypatch)
    with pytest.raises(SystemExit, match=message):
        main(argv)
    assert not runs_of(tmp_path, "benchmark-triage-calibration")


def test_triage_completeness_replays_a_slice_b_inject_run(tmp_path, monkeypatch, slice_b):
    argv, seen = setup_b(tmp_path, monkeypatch, slice_b, "triage-completeness")
    assert main(argv) == 0
    [run] = runs_of(tmp_path, "benchmark-triage-completeness")
    assert len(seen["leo"]) == 1
    [given] = seen["search"]
    assert given["flagged"] == longsearch.flagged_bins(slice_b[2], 0.3)
    rows = pd.read_csv(run / "rows.csv").set_index("injection")
    assert rows.loc[0, "replay"] == "ok"
    assert list(pd.read_csv(run / "by_period.csv")["bin"]) == SLICE_B_PERIOD_BINS
    provenance = json.loads((run / "provenance.json").read_text())
    assert provenance["inputs"]["artefacts"]["sha256"] == sha256_file(
        tmp_path / "data/runs" / ARTEFACTS_RUN / "artefacts.parquet"
    )
    summary = (run / "summary.md").read_text()
    assert "a statistic (its group's combined depth" in summary and "SDE" not in summary


def in_artefact_bin(lc: LightCurve) -> np.ndarray:
    """The cadences in slice_b's one flagged bin: sector 1, on CAMERA, over DIP_TIME."""
    lo = np.floor(DIP_TIME / RULE["artefact_window_days"]) * RULE["artefact_window_days"]
    return (lc.sector == 1) & (lc.time >= lo) & (lc.time < lo + RULE["artefact_window_days"])


def leo_spy(monkeypatch) -> list:
    given = []

    def fake_leo(lc, star, eph, others, exclude, crit_detrend, crit_triage, fa_only=False):
        given.append({"time": lc.time, "exclude": exclude})
        return passed("leo_flux", "planet candidate", disposition="PC"), LeoOutcome("PC"), None

    monkeypatch.setattr(triage, "leo_flux", fake_leo)
    return given


@pytest.mark.parametrize("mode", ["triage-calibration", "triage-completeness"])
@pytest.mark.parametrize("switch", [True, False])
def test_a_slice_b_replay_leaves_the_inject_runs_artefact_bins_out_of_leo_vetters_input(
    tmp_path, monkeypatch, slice_b, mode, switch
):
    argv, _ = setup_b(tmp_path, monkeypatch, slice_b, mode)
    if switch:
        criteria = switched_on(tmp_path)
        if mode == "triage-completeness":
            judged_under(tmp_path, B1_TRIAGE_RUN, criteria)
            argv += ["--criteria-triage", str(criteria)]
        else:
            argv[argv.index("--criteria-triage") + 1] = str(criteria)
    given = leo_spy(monkeypatch)
    assert main(argv) == 0
    lc = LightCurve.load(tmp_path / "data" / "lc" / "1.npz")
    flagged = in_artefact_bin(lc)
    assert flagged.sum() >= 14
    [judged] = given
    np.testing.assert_array_equal(judged["time"], lc.time)
    # Nothing on the star is catalogued, so the switch decides the whole mask.
    np.testing.assert_array_equal(judged["exclude"], flagged if switch else np.zeros_like(flagged))


def switched_triage(tmp_path, argv: list[str], bins: Path) -> list[str]:
    """The slice B triage run judged under triage-v1 with the switch on, recording `bins` as the
    artefact file its search dropped dips in, as triage does with the switch on; the argv with it."""
    criteria = switched_on(tmp_path)
    judged_under(tmp_path, B1_TRIAGE_RUN, criteria)
    edit_json(
        tmp_path / "data/runs" / B1_TRIAGE_RUN / "provenance.json",
        lambda p: p["inputs"].update(search_artefacts=file_entry(bins)),
    )
    return [*argv, "--criteria-triage", str(criteria)]


def test_triage_completeness_takes_an_inject_run_on_the_bins_the_triage_run_left_out(
    tmp_path, monkeypatch, slice_b
):
    argv, _ = setup_b(tmp_path, monkeypatch, slice_b, "triage-completeness")
    bins = tmp_path / "data/runs" / ARTEFACTS_RUN / "artefacts.parquet"
    given = leo_spy(monkeypatch)
    assert main(switched_triage(tmp_path, argv, bins)) == 0
    assert len(given) == 1 and len(runs_of(tmp_path, "benchmark-triage-completeness")) == 1


def test_triage_completeness_refuses_an_inject_run_on_other_bins_than_the_triage_runs_search(
    tmp_path, monkeypatch, slice_b
):
    argv, seen = setup_b(tmp_path, monkeypatch, slice_b, "triage-completeness")
    # The triage run's search binned its own artefacts; the inject run read another run's.
    other = tmp_path / "search-artefacts.parquet"
    row = {"grid": 0, "sector": 2, "camera": CAMERA, "t_bin": 1360.2}
    row |= {"n_stars": 12, "expected": 0.5, "p": 1e-9}
    pd.DataFrame([row], columns=longsearch.ARTEFACT_COLUMNS).to_parquet(other)
    message = f"{B1_INJECT_RUN} read other artefact bins than the ones {B1_TRIAGE_RUN}"
    with pytest.raises(SystemExit, match=message):
        main(switched_triage(tmp_path, argv, other))
    assert not runs_of(tmp_path, "benchmark-triage-completeness") and not seen["leo"]


def test_triage_completeness_refuses_an_inject_run_on_another_searchs_bins(
    tmp_path, monkeypatch, slice_b
):
    argv, seen = setup_b(tmp_path, monkeypatch, slice_b, "triage-completeness")
    # Under triage-v1 the triage run leaves no bins out of LEO-Vetter's input and records none, so
    # only the run it triaged shows the inject run's search dropped dips by another search's bins.
    other = "20261116T000000Z-longsearch-abc-9"
    runs = tmp_path / "data/runs"
    write_run(runs / other, {"stage": "longsearch", "production": True, "artefacts": RULE})
    edit_json(runs / B1_TRIAGE_RUN / "provenance.json", lambda p: p.update(search_run=other))
    message = f"{B1_INJECT_RUN} took its artefact bins from {ARTEFACTS_RUN}, not from {other}"
    with pytest.raises(SystemExit, match=message):
        main(argv)
    assert not runs_of(tmp_path, "benchmark-triage-completeness") and not seen["leo"]


def test_slice_a_triage_completeness_keeps_its_period_edges(tmp_path, monkeypatch, m2):
    argv, _ = setup(tmp_path, monkeypatch, m2)
    assert main(argv) == 0
    [run] = completeness_runs(tmp_path)
    edges = pd.IntervalIndex.from_breaks(PERIOD_EDGES, closed="left")
    assert list(pd.read_csv(run / "by_period.csv")["bin"]) == [str(i) for i in edges]
    assert f"recovered at SDE {LEVEL:.2f} or above" in (run / "summary.md").read_text()


INNER = Ephemeris(9.9, 1326.0, 2.0 / 24.0)


def control_masks(path: Path) -> Path:
    """The host's catalogued objects: the 45 d control twice (TOI and archive, a period apart in
    the third decimal) and an inner 9.9 d planet."""
    toi = {**FAR_TOI, "TIC ID": 7, "TOI": 70.01, "Period (days)": 45.0}
    toi |= {"Epoch (BJD)": 2458330.0, "Duration (hours)": 4.8}
    inner = {**toi, "TOI": 72.01, "Period (days)": INNER.period}
    inner |= {"Epoch (BJD)": INNER.t0 + BJD_OFFSET, "Duration (hours)": INNER.duration * 24.0}
    archive = {**FAR_ARCHIVE, "pl_name": "Host b", "tic_id": "TIC 7", "pl_orbper": 45.01}
    archive |= {"pl_tranmid": 2458330.0, "pl_trandur": 4.8}
    return write_catalog_snapshot(path, toi_rows=[toi, inner], archive_rows=[archive])


def controls_run(tmp_path, monkeypatch, masks: Path | None = None) -> tuple[list[str], list]:
    """An unscrambled longsearch run that searched two controls on one host, which is also a sample
    star with a group of its own; the calibration mode's argv, and what LEO-Vetter was given. The
    run masked with `masks`, by default control_masks'."""
    data = tmp_path / "data"
    monkeypatch.setenv("TESS_HUNT_DATA", str(data))
    host = {**STAR, "tic": 7}
    lc = data / "lc" / "7.npz"
    make_lc(sectors=(1, 2, 3), tic=7, seed=5).save(lc)
    masks = masks or control_masks(tmp_path / "control-masks")
    criteria = relaxed_b1(tmp_path)
    planets = tmp_path / "known_long_planets.csv"
    pd.DataFrame(
        [
            {"toi": "70.01", "tic": 7, "period": 45.0, "t0": 1330.0, "duration": 0.2},
            {"toi": "71.01", "tic": 7, "period": 80.0, "t0": 1331.0, "duration": 0.2},
        ]
    ).assign(required=[True, False]).to_csv(planets, index=False)
    hosts = tmp_path / "control_targets.parquet"
    pd.DataFrame([host]).to_parquet(hosts)
    run = write_run(
        data / "runs" / CONTROLS_RUN,
        {
            "run_id": CONTROLS_RUN,
            "stage": "longsearch",
            "scramble": None,
            "threshold": None,
            "criteria": [{"file": str(criteria), "sha256": load_criteria(criteria).sha256}],
            "inputs": {
                "controls": file_entry(planets),
                "control_targets": file_entry(hosts),
                **snapshot_entries(masks),
            },
        },
    )

    def signal(rank, period, sde, control, aliases):
        return {"tic": 7, "rank": rank, "period": period, "t0": 1330.0, "duration": 0.2} | {
            "depth": 1e-3,
            "depth_snr": 15.0,
            "sde": sde,
            "n_transits": 3,
            "engine": "dips-v1",
            "control": control,
            "dip_t": [1330.0],
            "dip_sectors": [1],
            "aliases": aliases,
        }

    # The sample star's group comes first, at the control's rank, so a read of it would be judged.
    pd.DataFrame(
        [
            signal(1, 99.0, 30.0, False, []),
            signal(1, 45.0, 20.0, True, [90.0]),
            signal(2, 60.0, 12.0, True, []),
        ],
        columns=longsearch.SIGNAL_COLUMNS,
    ).to_parquet(run / "signals.parquet")
    # The sample row comes last, so a read of it would replace the control's light-curve hash.
    pd.DataFrame(
        [
            {"tic": 7, "control": True, "status": "ok", "lc_sha256": sha256_file(lc)},
            {"tic": 7, "control": False, "status": "ok", "lc_sha256": "0" * 64},
        ]
    ).to_parquet(run / "stars.parquet")
    found = {"recovered": True, "alias": False, "found_period": 45.0, "sde": 20.0, "rank": 1}
    missed = {"recovered": False, "alias": False, "found_period": 45.0, "sde": 20.0, "rank": 0}
    pd.DataFrame(
        [
            {"toi": "70.01", "tic": 7, "period": 45.0, "required": True, **found},
            {"toi": "71.01", "tic": 7, "period": 80.0, "required": False, **missed},
        ]
    ).to_csv(run / "controls.csv", index=False)
    snap = v2_snapshot(tmp_path / "controls-snap", host, 45.0, 1330.0)
    seen = []

    def fake_leo(lc, star, eph, others, exclude, crit_detrend, crit_triage, fa_only=False):
        seen.append({"eph": eph, "others": others, "exclude": exclude, "tic": star["tic"]})
        outcome = LeoOutcome("FA", fa_failed=["MES"])
        return failed("leo_flux", "false alarm", disposition="FA"), outcome, None

    monkeypatch.setattr(triage, "leo_flux", fake_leo)
    monkeypatch.chdir(ROOT)
    argv = ["benchmark", "triage-calibration", "--controls-run", str(run)]
    argv += ["--control-targets", str(hosts), "--mask-catalogs", str(masks)]
    argv += ["--catalogs", str(snap), "--workers", "1"]
    argv += ["--criteria-triage", str(ROOT / "criteria" / "triage-v1.toml")]
    return argv, seen


def test_calibration_mode_judges_recovered_controls_on_their_own_rows(tmp_path, monkeypatch):
    argv, seen = controls_run(tmp_path, monkeypatch)
    assert main(argv) == 0
    [run] = runs_of(tmp_path, "benchmark-triage-calibration")
    # The recovered control's own signal, with the host's other control signal at or above the
    # level dropped.
    [judged] = seen
    assert (judged["eph"].period, judged["tic"]) == (45.0, 7)
    assert [o.period for o in judged["others"]] == [60.0]
    # As triage would: the inner planet's transits excluded, the control's own two catalog entries
    # kept.
    time = LightCurve.load(tmp_path / "data" / "lc" / "7.npz").time
    width = load_criteria(ROOT / "criteria" / "search-b1.toml")["detrend"]["known_mask_width"]
    inner = in_transit(time, INNER, width)
    assert inner.any() and np.array_equal(judged["exclude"], inner)
    own = in_transit(time, Ephemeris(45.0, 1330.0, 0.2))
    assert own.any() and not (judged["exclude"] & own).any()
    table = pd.read_csv(run / "controls.csv", dtype={"toi": str, "masked_periods": str})
    table = table.set_index("toi")
    assert table.loc["70.01", "judged"] == "ok" and pd.isna(table.loc["71.01", "judged"])
    # What was masked is on record: the inner planet only, neither of the control's own entries.
    assert table.loc["70.01", "masked_periods"] == f"{INNER.period:g}"
    assert (table.loc["70.01", "leo_flux"], table.loc["70.01", "fa_failed"]) == ("fail", "MES")
    assert table.loc["70.01", "novelty_category"] == "known_to_spoc"
    assert "masked_periods" in (run / "summary.md").read_text()
    failed_tests = pd.read_csv(run / "controls_failed_tests.csv")
    assert failed_tests.to_dict("records") == [{"kind": "fa_failed", "test": "MES", "controls": 1}]
    provenance = json.loads((run / "provenance.json").read_text())
    assert provenance["controls_run"] == CONTROLS_RUN
    assert provenance["summary"]["controls"]["judged"] == 1
    assert "## Controls" in (run / "summary.md").read_text()


def edit_controls_run(change):
    return lambda tmp: edit_json(tmp / "data/runs" / CONTROLS_RUN / "provenance.json", change)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (edit_controls_run(lambda p: p.update(scramble=7)), "scrambled too"),
        (edit_controls_run(lambda p: p["inputs"].pop("controls")), "searched no controls"),
        (
            edit_controls_run(lambda p: p["inputs"]["control_targets"].update(sha256="0" * 64)),
            "--control-targets differs",
        ),
        (
            lambda tmp: make_lc(sectors=(1, 2, 3), tic=7, seed=6).save(tmp / "data/lc/7.npz"),
            r"light curves of 1 controls run star differ .*\[7\]",
        ),
        (
            edit_controls_run(lambda p: p["criteria"][0].update(sha256="0" * 64)),
            "the search criteria file changed since",
        ),
        (
            lambda tmp: (tmp / "control-masks" / "toi.csv").write_text("TIC ID\n1\n"),
            "--mask-catalogs differs from the snapshot the controls run masked with",
        ),
        (
            lambda tmp: (
                pd.read_csv(tmp / "data/runs" / CONTROLS_RUN / "controls.csv")
                .assign(tic=LEAD)
                .to_csv(tmp / "data/runs" / CONTROLS_RUN / "controls.csv", index=False)
            ),
            f"holds TIC {LEAD}",
        ),
    ],
)
def test_calibration_mode_refuses_a_controls_run_it_cannot_judge(
    tmp_path, monkeypatch, change, message
):
    argv, seen = controls_run(tmp_path, monkeypatch)
    change(tmp_path)
    with pytest.raises(SystemExit, match=message):
        main(argv)
    assert not runs_of(tmp_path, "benchmark-triage-calibration") and not seen


@pytest.mark.parametrize("flag", ["--control-targets", "--mask-catalogs"])
def test_calibration_mode_needs_the_controls_runs_inputs(tmp_path, monkeypatch, flag):
    argv, seen = controls_run(tmp_path, monkeypatch)
    with pytest.raises(SystemExit, match="--controls-run needs --control-targets and --mask"):
        main(without_flag(argv, flag))
    assert not runs_of(tmp_path, "benchmark-triage-calibration") and not seen


# A first-grid bin on the host's camera in sector 1, clear of the inner planet's transits and the
# control's own.
CONTROL_BIN_TIME = 1331.0


def controls_with_bins(tmp_path, monkeypatch) -> tuple[list[str], list]:
    """controls_run's run with the artefact bins it made, judged under triage-v1 with the switch on."""
    argv, seen = controls_run(tmp_path, monkeypatch)
    run = tmp_path / "data" / "runs" / CONTROLS_RUN
    edit_json(
        run / "provenance.json", lambda p: p.update(artefacts={**RULE, "run_id": CONTROLS_RUN})
    )
    window = RULE["artefact_window_days"]
    row = {"grid": 0, "sector": 1, "camera": CAMERA}
    row |= {"t_bin": np.floor(CONTROL_BIN_TIME / window) * window}
    row |= {"n_stars": 12, "expected": 0.5, "p": 1e-9}
    pd.DataFrame([row], columns=longsearch.ARTEFACT_COLUMNS).to_parquet(run / "artefacts.parquet")
    monkeypatch.setattr(
        longsearch, "cameras", lambda stars: {int(s["tic"]): {1: CAMERA} for s in stars}
    )
    argv[argv.index("--criteria-triage") + 1] = str(switched_on(tmp_path))
    return argv, seen


def read_bins_from_a_run_that_has_none(provenance: dict) -> None:
    provenance["artefacts"] = {**RULE, "run_id": ARTEFACTS_RUN}
    provenance["inputs"]["artefacts"] = {"file": "artefacts.parquet", "sha256": "0" * 64}


def test_calibration_mode_leaves_the_controls_runs_artefact_bins_out_of_leo_vetters_input(
    tmp_path, monkeypatch
):
    argv, seen = controls_with_bins(tmp_path, monkeypatch)
    assert main(argv) == 0
    lc = LightCurve.load(tmp_path / "data" / "lc" / "7.npz")
    window = RULE["artefact_window_days"]
    lo = np.floor(CONTROL_BIN_TIME / window) * window
    flagged = (lc.sector == 1) & (lc.time >= lo) & (lc.time < lo + window)
    width = load_criteria(ROOT / "criteria" / "search-b1.toml")["detrend"]["known_mask_width"]
    inner = in_transit(lc.time, INNER, width)
    assert flagged.sum() >= 14 and not (flagged & inner).any()
    [judged] = seen
    np.testing.assert_array_equal(judged["exclude"], inner | flagged)
    [run] = runs_of(tmp_path, "benchmark-triage-calibration")
    provenance = json.loads((run / "provenance.json").read_text())
    artefacts = tmp_path / "data" / "runs" / CONTROLS_RUN / "artefacts.parquet"
    assert provenance["inputs"]["controls_run_artefacts"]["sha256"] == sha256_file(artefacts)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            lambda tmp: (tmp / "data/runs" / CONTROLS_RUN / "artefacts.parquet").unlink(),
            f"{CONTROLS_RUN} has no artefacts.parquet",
        ),
        # A run that names no artefact bins: the switch would leave nothing out.
        (
            edit_controls_run(lambda p: p.pop("artefacts")),
            f"sets .* exclude_artefacts, but {CONTROLS_RUN} has no artefact bins to leave out",
        ),
        (
            edit_controls_run(read_bins_from_a_run_that_has_none),
            f"{ARTEFACTS_RUN}/artefacts.parquet is not the artefact file {CONTROLS_RUN} read",
        ),
    ],
)
def test_calibration_mode_refuses_controls_bins_it_cannot_trust_with_the_switch_on(
    tmp_path, monkeypatch, change, message
):
    argv, seen = controls_with_bins(tmp_path, monkeypatch)
    change(tmp_path)
    with pytest.raises(SystemExit, match=message):
        main(argv)
    assert not runs_of(tmp_path, "benchmark-triage-calibration") and not seen
