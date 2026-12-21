import json
import pickle
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from synthetic import make_lc, make_transit_lc, write_catalog_snapshot

from tess_hunt import longsearch, triage
from tess_hunt.catalogs import KNOWN_COLUMNS, snapshot_inputs
from tess_hunt.checks import failed, inconclusive, passed
from tess_hunt.cli import main
from tess_hunt.config import load_criteria
from tess_hunt.ephemeris import Ephemeris, in_transit, transit_times_in_data
from tess_hunt.leo import LeoOutcome
from tess_hunt.pixels import asked_ephemeris
from tess_hunt.predict import btjd, load_sectors
from tess_hunt.provenance import sha256_file
from tess_hunt.search import search_code_sha256
from tess_hunt.threshold import LEO_ARTEFACTS

ROOT = Path(__file__).resolve().parents[1]
CRITERIA = load_criteria(ROOT / "criteria" / "search-v2.toml")
TRIAGE = load_criteria(ROOT / "criteria" / "triage-v1.toml")
SIGNALS = [  # (tic, rank, period, t0, sde)
    (11, 1, 3.0, 1326.0, 40.0),  # matches only a SPOC TCE
    (12, 1, 4.0, 1327.0, 35.0),  # matches a TOI
    (13, 1, 5.0, 1328.0, 30.0),  # new
    (13, 2, 7.3, 1329.0, 20.0),  # new, the same star's second signal
    (14, 1, 6.0, 1330.0, 5.0),  # below the threshold
]
THRESHOLD_RUN = "20261020T000000Z-threshold-abc-1"
NULL_RUN = "20261019T000000Z-search-abc-0"
HEAD = subprocess.run(
    ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
).stdout.strip()


def write_run(path: Path, provenance: dict, **tables) -> Path:
    path.mkdir(parents=True)
    (path / "provenance.json").write_text(
        json.dumps({"ended_at": "2026-10-20T00:00:00+00:00", **provenance})
    )
    for name, frame in tables.items():
        frame.to_parquet(path / f"{name}.parquet")
    return path


def setup(
    tmp_path,
    monkeypatch,
    controls_valid=True,
    threshold=10.0,
    suspect=(),
    masks_known=None,
    rows=SIGNALS,
    **target_columns,
):
    data = tmp_path / "data"
    monkeypatch.setenv("TESS_HUNT_DATA", str(data))
    for tic in (11, 12, 13, 14):
        lc = make_lc(sectors=(1, 2, 98), tic=tic)
        for sector in suspect:
            lc.sources[str(sector)]["timing_suspect"] = True
        lc.save(data / "lc" / f"{tic}.npz")
    if masks_known is None:
        masks = write_catalog_snapshot(tmp_path / "masks")
    else:
        masks = tmp_path / "masks"
        masks.mkdir()
        masks_known.to_parquet(masks / "known.parquet")
        (masks / "manifest.json").write_text("{}")
    targets = tmp_path / "targets.parquet"
    pd.DataFrame(
        {
            "tic": [11, 12, 13, 14],
            "ra": [1.0 + 0.5 * 3, 1.0 + 0.5 * 4, 9.0, 11.0],
            "dec": -70.0,
            "rad": 1.0,
            "mass": 1.0,
            "teff": 5800.0,
            "logg": 4.4,
            "ruwe": 1.0,
            **target_columns,
        }
    ).to_parquet(targets)
    signals = pd.DataFrame(
        [
            {
                "tic": t,
                "rank": r,
                "period": p,
                "t0": t0,
                "duration": 0.1,
                "depth": 1e-3,
                "depth_snr": 10.0,
                "sde": s,
                "n_transits": 5,
                "engine": "bls",
                "control": False,
            }
            for t, r, p, t0, s in rows
        ]
    )
    hashes = {
        "search_criteria_sha256": CRITERIA.sha256,
        "search_code_sha256": search_code_sha256(ROOT),
    }
    inputs = {
        name: {"file": p.name, "sha256": sha256_file(p)}
        for name, p in snapshot_inputs(masks).items()
    }
    # What the search searched: triage holds a run to its targets and light curves.
    inputs["targets"] = {"file": targets.name, "sha256": sha256_file(targets)}
    lc_sha256 = [sha256_file(data / "lc" / f"{tic}.npz") for tic in (11, 12, 13, 14)]
    stars = pd.DataFrame(
        {"tic": [11, 12, 13, 14], "status": "ok", "control": False, "lc_sha256": lc_sha256}
    )
    # The null behind the threshold searched the same light curves.
    write_run(data / "runs" / NULL_RUN, {}, stars=stars)
    search = write_run(
        data / "runs" / "s1",
        {
            "criteria": [{"file": "criteria/search-v2.toml", "sha256": CRITERIA.sha256}],
            "search_code_sha256": hashes["search_code_sha256"],
            "threshold": {"value": threshold, "file": "threshold.json"},
            "inputs": inputs,
            "summary": {"controls_valid": controls_valid},
        },
        signals=signals,
        stars=stars,
    )
    criteria = [
        {"file": "criteria/search-v2.toml", "sha256": CRITERIA.sha256},
        {"file": "criteria/triage-v1.toml", "sha256": TRIAGE.sha256},
    ]
    # Made at this checkout, so LEO-Vetter judges here as it did there.
    thr = write_run(
        data / "runs" / THRESHOLD_RUN,
        {
            "run_id": THRESHOLD_RUN,
            "criteria": criteria,
            "git": {"commit": HEAD, "dirty_paths": []},
            "uv_lock_sha256": sha256_file(ROOT / "uv.lock"),
        },
    )
    (thr / "threshold.json").write_text(
        json.dumps({"threshold": threshold, "null_run": NULL_RUN, **hashes})
    )
    snap = tmp_path / "snap"
    snap.mkdir()
    base = {"ra": 1.0, "dec": -70.0, "duration": 0.1, "depth_ppm": 1000.0}
    known = pd.DataFrame(
        [
            {**base, "source": s, "kind": k, "name": n, "tic": t, "period": p, "t0": t0}
            for s, k, n, t, p, t0 in [
                ("TOI", "candidate", "far", 999, 2.5, 100.0),
                ("CTOI", "candidate", "far2", 998, 3.5, 100.0),
                ("archive", "planet", "far3", 997, 4.5, 100.0),
                ("SPOC-TCE", "tce", "TCE s0098 x", 11, 3.0, 1326.0),
                ("TOI", "candidate", "TOI-5.01", 12, 4.0, 1327.0),
                ("TESS-EB", "eb", "far EB", 996, 5.5, 100.0),
            ]
        ]
    )[KNOWN_COLUMNS]
    for i in known.index:
        known.loc[i, "ra"] = 1.0 + 0.5 * i  # spread the stars beyond each other's 2.5' radius
    known.to_parquet(snap / "known.parquet")
    (snap / "manifest.json").write_text("{}")
    leo_calls = []

    def fake_leo(lc, star, eph, others, exclude, crit_detrend, crit_triage, fa_only=False):
        leo_calls.append((int(star["tic"]), eph.period, sorted(o.period for o in others)))
        return (
            passed("leo_flux", "planet candidate", disposition="PC"),
            LeoOutcome("PC"),
            type("T", (), {"metrics": {"tic": star["tic"]}})(),
        )

    monkeypatch.setattr(triage, "leo_flux", fake_leo)
    monkeypatch.setattr(
        triage,
        "pixel_check",
        lambda tlc, star, sectors, cfg, tdi: passed("pixels", "ok", offset_qual_arcsec=3.0),
    )
    monkeypatch.setattr(
        triage.literature,
        "search",
        lambda tic, session, pause=3.0: {"zenodo": {"status": "ok", "hits": []}},
    )
    monkeypatch.chdir(ROOT)
    argv = [
        "triage",
        "run",
        "--search",
        str(search),
        "--threshold",
        str(thr),
        "--catalogs",
        str(snap),
        "--mask-catalogs",
        str(masks),
        "--targets",
        str(targets),
        "--workers",
        "1",
    ]
    return argv, leo_calls


def latest_triage(tmp_path):
    return sorted((tmp_path / "data" / "runs").glob("*-triage-*"))[-1]


def test_triage_shortlists_only_new_signals(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch)
    assert main(argv) == 0
    run = latest_triage(tmp_path)
    table = pd.read_parquet(run / "signals.parquet").set_index(["tic", "rank"])
    assert len(table) == 4  # the SDE 5 signal is below the threshold
    assert table.loc[(11, 1), "novelty_category"] == "known_to_spoc"
    assert table.loc[(12, 1), "novelty"] == "fail"
    shortlist = pd.read_csv(run / "shortlist.csv")
    assert sorted(zip(shortlist["tic"], shortlist["rank"], strict=True)) == [(13, 1), (13, 2)]
    assert list(pd.read_csv(run / "known_to_spoc.csv")["tic"]) == [11]
    assert (run / "evidence" / "13-1.json").exists() and (run / "summary.md").exists()


def test_triage_two_signals_on_one_star(tmp_path, monkeypatch):
    # The star's third signal is below the threshold: neither vetted nor dropped from the others.
    argv, calls = setup(tmp_path, monkeypatch, rows=[*SIGNALS, (13, 3, 9.1, 1330.0, 5.0)])
    main(argv)
    by_period = {p: others for tic, p, others in calls if tic == 13}
    assert by_period[5.0] == [7.3] and by_period[7.3] == [5.0]
    assert 9.1 not in by_period


def test_triage_refuses_an_invalid_search(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch, controls_valid=False)
    with pytest.raises(SystemExit, match="controls"):
        main(argv)


def test_triage_refuses_a_search_below_a_grown_null(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch)
    grown = tmp_path / "data" / "runs" / "20261021T000000Z-threshold-abc-2"
    write_run(grown, {})
    hashes = {
        "search_criteria_sha256": CRITERIA.sha256,
        "search_code_sha256": search_code_sha256(ROOT),
    }
    (grown / "threshold.json").write_text(json.dumps({"threshold": 12.5, **hashes}))
    with pytest.raises(SystemExit, match="12.5"):
        main(argv)


def test_inconclusive_leo_keeps_a_signal_off_the_shortlist(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch)
    monkeypatch.setattr(
        triage,
        "leo_flux",
        lambda *a, **k: (
            inconclusive("leo_flux", "tests not judged: chi"),
            LeoOutcome(None, unknown=["chi"]),
            None,
        ),
    )
    main(argv)
    assert len(pd.read_csv(latest_triage(tmp_path) / "shortlist.csv")) == 0


def table_of(run: Path) -> pd.DataFrame:
    return pd.read_parquet(run / "signals.parquet").set_index(["tic", "rank"])


def edit_json(path: Path, change) -> None:
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))


def tlc(metrics=None):
    return type("T", (), {"metrics": metrics or {}})()


def no_triage_run(tmp_path) -> bool:
    return not list((tmp_path / "data" / "runs").glob("*-triage-*"))


def change_null_star(tmp: Path, tic: int) -> None:
    """The null searched another light curve of `tic` than the search did."""
    path = tmp / "data/runs" / NULL_RUN / "stars.parquet"
    stars = pd.read_parquet(path)
    stars.loc[stars["tic"] == tic, "lc_sha256"] = "0" * 64
    stars.to_parquet(path)


def test_triage_records_each_step_and_searches_the_literature_of_shortlisted_stars(
    tmp_path, monkeypatch
):
    argv, _ = setup(tmp_path, monkeypatch)
    searched = []

    def search(tic, session, pause=3.0):
        searched.append(tic)
        return {
            "zenodo": {"status": "error", "hits": [], "error": "HTTP 503"},
            "arxiv": {"status": "ok", "hits": []},
        }

    monkeypatch.setattr(triage.literature, "search", search)
    assert main(argv) == 0
    run = latest_triage(tmp_path)
    assert searched == [13] and [p.name for p in (run / "literature").iterdir()] == ["13.json"]
    evidence = json.loads((run / "evidence" / "12-1.json").read_text())
    assert evidence["novelty"]["outcome"] == "fail" and evidence["leo_flux"]["outcome"] == "pass"
    assert (
        evidence["pixels"]["outcome"] == "inconclusive"
        and "not run" in evidence["pixels"]["reason"]
    )
    provenance = json.loads((run / "provenance.json").read_text())
    assert provenance["threshold"] == {
        "value": 10.0,
        "file": "threshold.json",
        "run_id": THRESHOLD_RUN,
    }
    assert provenance["search_run"] == "s1"
    summary = provenance["summary"]
    assert (summary["signals"], summary["shortlisted"], summary["known_to_spoc"]) == (4, 2, 1)
    assert summary["novelty"] == {"pass": 2, "fail": 1, "inconclusive": 1}
    assert summary["pixels"] == {"pass": 2, "fail": 0, "inconclusive": 0}
    assert summary["literature_incomplete"] == [13]
    text = (run / "summary.md").read_text()
    assert "| novelty | 4 | 2 | 1 | 1 |" in text and "| pixels | 2 | 2 | 0 | 0 |" in text
    assert "TIC 13 (zenodo)" in text


def test_leo_input_masks_only_the_search_mask_sources(tmp_path, monkeypatch):
    base = {"ra": 9.0, "dec": -70.0, "tic": 13, "duration": 0.1, "depth_ppm": 1000.0}
    masks = pd.DataFrame(
        [
            {
                **base,
                "source": "TOI",
                "kind": "candidate",
                "name": "TOI-7.01",
                "period": 9.0,
                "t0": 1326.5,
            },
            {
                **base,
                "source": "SPOC-TCE",
                "kind": "tce",
                "name": "TCE s0001 y",
                "period": 11.0,
                "t0": 1327.5,
            },
        ]
    )[KNOWN_COLUMNS]
    argv, _ = setup(tmp_path, monkeypatch, masks_known=masks)
    excluded = {}

    def leo(lc, star, eph, others, exclude, crit_detrend, crit_triage, fa_only=False):
        excluded[eph.period] = lc.time[exclude]
        return passed("leo_flux", "planet candidate", disposition="PC"), LeoOutcome("PC"), tlc()

    monkeypatch.setattr(triage, "leo_flux", leo)
    main(argv)
    time = make_lc(sectors=(1, 2, 98), tic=13).time
    toi = in_transit(time, Ephemeris(9.0, 1326.5, 0.1), CRITERIA["detrend"]["known_mask_width"])
    assert toi.any() and np.array_equal(excluded[5.0], time[toi])


def test_each_signal_gets_its_own_difference_image_directory(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch)
    seen = []

    def check(tlc, star, sectors, cfg, tdi):
        seen.append((Path(tdi), int(star["tic"]), sorted(sectors), cfg["max_offset_arcsec"]))
        return passed("pixels", "ok", offset_qual_arcsec=3.0)

    monkeypatch.setattr(triage, "pixel_check", check)
    main(argv)
    tdi = tmp_path / "data" / "tdi" / latest_triage(tmp_path).name
    assert sorted(seen) == [
        (tdi / "13-1", 13, [1, 2, 98], 15.0),
        (tdi / "13-2", 13, [1, 2, 98], 15.0),
    ]


@pytest.mark.parametrize(
    ("result", "outcome", "why"),
    [
        (
            failed("pixels", 'centroid offset 40.0" exceeds 15"', offset_qual_arcsec=40.0),
            "fail",
            "exceeds",
        ),
        (
            inconclusive("pixels", "no sector gave a usable difference image", sectors=[]),
            "inconclusive",
            "usable",
        ),
        (RuntimeError("tess-point broke"), "inconclusive", "RuntimeError: tess-point broke"),
    ],
)
def test_a_pixel_fail_or_inconclusive_is_listed_with_its_reason_not_shortlisted(
    tmp_path, monkeypatch, result, outcome, why
):
    argv, _ = setup(tmp_path, monkeypatch)

    def check(tlc, star, sectors, cfg, tdi):
        if Path(tdi).name == "13-2":
            return passed("pixels", "ok", offset_qual_arcsec=3.0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(triage, "pixel_check", check)
    main(argv)
    run = latest_triage(tmp_path)
    table = table_of(run)
    assert list(pd.read_csv(run / "shortlist.csv")["rank"]) == [2]
    assert table.loc[(13, 1), "pixels"] == outcome and why in table.loc[(13, 1), "pixels_reason"]
    assert table.loc[(13, 1), "pixels_reason"] in (run / "summary.md").read_text()


def test_a_flux_false_positive_stays_off_the_shortlist_and_skips_pixels(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch)

    def leo(lc, star, eph, others, exclude, crit_detrend, crit_triage, fa_only=False):
        if eph.period == 5.0:
            return (
                failed("leo_flux", "FP: odd_even", disposition="FP"),
                LeoOutcome("FP", fp_failed=["odd_even"]),
                tlc(),
            )
        return passed("leo_flux", "planet candidate", disposition="PC"), LeoOutcome("PC"), tlc()

    looked = []
    monkeypatch.setattr(triage, "leo_flux", leo)
    monkeypatch.setattr(
        triage,
        "pixel_check",
        lambda tlc, star, sectors, cfg, tdi: (
            looked.append(Path(tdi).name) or passed("pixels", "ok")
        ),
    )
    main(argv)
    run = latest_triage(tmp_path)
    table = table_of(run)
    assert looked == ["13-2"] and list(pd.read_csv(run / "shortlist.csv")["rank"]) == [2]
    assert (table.loc[(13, 1), "leo_flux"], table.loc[(13, 1), "leo_disposition"]) == ("fail", "FP")


def test_leo_unknowns_are_counted_per_test_and_an_exception_is_inconclusive(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch)
    unknown = ["asymmetric", "sinusoidal: KeyError"]

    def leo(lc, star, eph, others, exclude, crit_detrend, crit_triage, fa_only=False):
        if eph.period == 5.0:
            raise ValueError("odd light curve")
        return (
            inconclusive("leo_flux", f"tests not judged: {', '.join(unknown)}"),
            LeoOutcome(None, unknown=unknown),
            tlc(),
        )

    monkeypatch.setattr(triage, "leo_flux", leo)
    main(argv)
    run = latest_triage(tmp_path)
    table = table_of(run)
    assert (
        table.loc[(13, 1), "leo_flux"] == "inconclusive"
        and "ValueError: odd light curve" in table.loc[(13, 1), "leo_reason"]
    )
    assert json.loads((run / "provenance.json").read_text())["summary"]["leo_unknown"] == {
        "asymmetric": 3,
        "sinusoidal": 3,
    }
    assert "asymmetric 3" in (run / "summary.md").read_text()
    assert len(pd.read_csv(run / "shortlist.csv")) == 0


def test_triage_counts_transits_in_timing_suspect_sectors(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch, suspect=(98,))
    main(argv)
    expected = len(transit_times_in_data(make_lc(sectors=(98,)).time, Ephemeris(5.0, 1328.0, 0.1)))
    assert (
        expected > 0
        and table_of(latest_triage(tmp_path)).loc[(13, 1), "timing_suspect_transits"] == expected
    )


def test_triage_shows_ruwe_and_takes_a_missing_value_as_missing(tmp_path, monkeypatch):
    argv, _ = setup(
        tmp_path,
        monkeypatch,
        ruwe=[1.1, 1.2, np.nan, 1.4],
        dr3_source_id=pd.array([1, 2, pd.NA, 4], dtype="Int64"),
    )
    assert main(argv) == 0
    table = table_of(latest_triage(tmp_path))
    assert table.loc[(11, 1), "ruwe"] == 1.1 and np.isnan(table.loc[(13, 1), "ruwe"])
    assert (table["timing_suspect_transits"] == 0).all()


def test_triage_with_no_signal_above_the_threshold_writes_empty_tables(tmp_path, monkeypatch):
    argv, calls = setup(tmp_path, monkeypatch, threshold=50.0)
    assert main(argv) == 0
    run = latest_triage(tmp_path)
    assert calls == [] and len(pd.read_parquet(run / "signals.parquet")) == 0
    assert (
        len(pd.read_csv(run / "shortlist.csv")) == 0
        and "Shortlisted: 0" in (run / "summary.md").read_text()
    )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            lambda tmp: edit_json(
                tmp / "data/runs/s1/provenance.json", lambda p: p.update(ended_at=None)
            ),
            "s1 has not finished",
        ),
        (
            lambda tmp: edit_json(
                tmp / "data/runs" / THRESHOLD_RUN / "provenance.json",
                lambda p: p.update(ended_at=None),
            ),
            f"{THRESHOLD_RUN} has not finished",
        ),
        (
            lambda tmp: edit_json(
                tmp / "data/runs/s1/provenance.json",
                lambda p: p["criteria"][0].update(sha256="0" * 64),
            ),
            "criteria file changed",
        ),
        (
            lambda tmp: edit_json(
                tmp / "data/runs/s1/provenance.json",
                lambda p: p.update(search_code_sha256="0" * 64),
            ),
            "search code changed",
        ),
        (lambda tmp: (tmp / "masks" / "toi.csv").write_text("TIC ID\n1\n"), "mask-catalogs"),
        (
            lambda tmp: pd.DataFrame({"tic": [11, 12, 13, 14]}).to_parquet(tmp / "targets.parquet"),
            "targets",
        ),
        (
            lambda tmp: (tmp / "targets.parquet").unlink(),
            "--targets targets.parquet does not exist",
        ),
        (
            lambda tmp: make_lc(sectors=(1, 2, 98), tic=13, seed=1).save(tmp / "data/lc/13.npz"),
            r"light curves of 1 search star differ .*\[13\]",
        ),
        (
            lambda tmp: (tmp / "data/lc/12.npz").unlink(),
            r"light curves of 1 search star differ .*\[12\]",
        ),
        (
            lambda tmp: edit_json(
                tmp / "data/runs" / THRESHOLD_RUN / "provenance.json",
                lambda p: p["criteria"][1].update(sha256="0" * 64),
            ),
            r"criteria/triage-v1.toml changed since .* \[leo\] and \[leo_metrics\]",
        ),
        (
            lambda tmp: edit_json(
                tmp / "data/runs" / THRESHOLD_RUN / "provenance.json",
                lambda p: p.update(run_id="20261020T000000Z-threshold-abc-2"),
            ),
            f"{THRESHOLD_RUN} is not the run its provenance names",
        ),
        (
            lambda tmp: change_null_star(tmp, 13),
            f"light curves of 1 triaged star differ from the ones the null {NULL_RUN} searched "
            rf"for {THRESHOLD_RUN}: \[13\]",
        ),
        (
            lambda tmp: (tmp / "data/runs" / NULL_RUN / "stars.parquet").unlink(),
            f"{THRESHOLD_RUN} names a null run with no stars.parquet: {NULL_RUN}",
        ),
    ],
)
def test_triage_refuses_a_run_it_cannot_trust(tmp_path, monkeypatch, change, message):
    argv, _ = setup(tmp_path, monkeypatch)
    change(tmp_path)
    with pytest.raises(SystemExit, match=message):
        main(argv)
    assert no_triage_run(tmp_path)


def test_triage_refuses_a_threshold_below_the_current_null(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch)
    # The search ran at the grown null's value, so only the cut at the older threshold is wrong.
    edit_json(
        tmp_path / "data/runs/s1/provenance.json", lambda p: p["threshold"].update(value=12.5)
    )
    grown = tmp_path / "data" / "runs" / "20261021T000000Z-threshold-abc-2"
    write_run(grown, {})
    hashes = {
        "search_criteria_sha256": CRITERIA.sha256,
        "search_code_sha256": search_code_sha256(ROOT),
    }
    (grown / "threshold.json").write_text(json.dumps({"threshold": 12.5, **hashes}))
    with pytest.raises(
        SystemExit, match=f"{THRESHOLD_RUN} sets 10.0, below the current null threshold 12.5"
    ):
        main(argv)
    assert no_triage_run(tmp_path)


def drop_eb_rows(tmp: Path) -> None:
    known = pd.read_parquet(tmp / "snap" / "known.parquet")
    known[known["kind"] != "eb"].to_parquet(tmp / "snap" / "known.parquet")


@pytest.mark.parametrize(
    ("catalogs", "change", "message"),
    [
        # The v1 mask snapshot: TOIs, CTOIs and archive planets only.
        ("masks", lambda tmp: None, "masks is not a v2 snapshot"),
        ("snap", drop_eb_rows, "no rows of kind eb"),
    ],
)
def test_triage_refuses_a_novelty_catalog_without_tce_or_binary_rows(
    tmp_path, monkeypatch, catalogs, change, message
):
    argv, _ = setup(tmp_path, monkeypatch)
    change(tmp_path)
    argv[argv.index("--catalogs") + 1] = str(tmp_path / catalogs)
    with pytest.raises(SystemExit, match=message):
        main(argv)
    assert no_triage_run(tmp_path)


@pytest.mark.parametrize(
    ("old", "new", "refused"),
    [
        ("\nMES = 6.2\n", "\nMES = 7.1\n", True),
        ("max_offset_arcsec = 15.0", "max_offset_arcsec = 20.0", False),
    ],
)
def test_triage_takes_only_the_leo_settings_the_threshold_was_counted_under(
    tmp_path, monkeypatch, old, new, refused
):
    argv, _ = setup(tmp_path, monkeypatch)
    text = (ROOT / "criteria" / "triage-v1.toml").read_text()
    assert old in text
    criteria = tmp_path / "triage.toml"
    criteria.write_text(text.replace(old, new))
    argv += ["--criteria-triage", str(criteria)]
    if refused:
        with pytest.raises(SystemExit, match=r"\[leo\] and \[leo_metrics\]"):
            main(argv)
        assert no_triage_run(tmp_path)
    else:
        assert main(argv) == 0


def test_production_triage_refuses_a_search_that_was_not_production(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch)
    with pytest.raises(SystemExit, match="s1 is not a production search"):
        main([*argv, "--production"])
    assert no_triage_run(tmp_path)


def test_production_triage_refuses_a_threshold_run_that_was_not_production(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch)
    edit_json(tmp_path / "data/runs/s1/provenance.json", lambda p: p.update(production=True))
    with pytest.raises(SystemExit, match=f"{THRESHOLD_RUN} is not a production threshold run"):
        main([*argv, "--production"])
    assert no_triage_run(tmp_path)


def test_triage_refuses_a_threshold_run_under_another_lock(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch)
    edit_json(
        tmp_path / "data/runs" / THRESHOLD_RUN / "provenance.json",
        lambda p: p.update(uv_lock_sha256="0" * 64),
    )
    with pytest.raises(
        SystemExit, match=f"LEO-Vetter would not judge as in {THRESHOLD_RUN}: uv.lock differs"
    ):
        main(argv)
    assert no_triage_run(tmp_path)


def test_triage_compares_only_the_triaged_stars_light_curves_with_the_null(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch)
    # Star 14's only signal is below the threshold, so no signal of it is judged.
    change_null_star(tmp_path, 14)
    assert main(argv) == 0


# leo-vetter 1.2.0's secondary test negates a bool with ~ (see test_leo.py).
@pytest.mark.filterwarnings("ignore:Bitwise inversion '~' on bool:DeprecationWarning")
def test_real_leo_vetter_metrics_come_back_from_a_worker_and_reach_the_pixel_check(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("TESS_HUNT_DATA", str(tmp_path))
    lc = make_transit_lc(rp_rs=0.04, period=5.0, t0=1326.1)
    lc.tic = 13
    lc.save(tmp_path / "lc" / "13.npz")
    star = {
        "tic": 13,
        "ra": 10.0,
        "dec": -60.0,
        "rad": 1.0,
        "e_rad": 0.05,
        "mass": 1.0,
        "e_mass": 0.05,
        "teff": 5770.0,
        "e_teff": 100.0,
        "logg": 4.44,
        "dr3_source_id": pd.NA,
    }
    row = {"tic": 13, "rank": 1, "period": 5.0, "t0": 1326.1, "duration": 0.13, "depth": 1.6e-3}
    job = {
        "star": star,
        "rows": [row],
        "known": [],
        "detrend": CRITERIA["detrend"],
        "triage": TRIAGE.values,
    }
    [out] = pickle.loads(pickle.dumps(triage._leo_star_job(job)))  # as a process pool hands it back
    asked = []
    monkeypatch.setattr(
        triage,
        "pixel_check",
        lambda tlc, star, sectors, cfg, tdi: (
            asked.append(asked_ephemeris(tlc.metrics)) or passed("pixels", "ok")
        ),
    )
    pixels = triage._pixel_job(
        {
            "metrics": out["metrics"],
            "star": star,
            "sectors": out["sectors"],
            "cfg": TRIAGE["pixels"],
            "tdi": tmp_path / "tdi",
        }
    )
    assert (
        out["leo"]["outcome"] == "pass"
        and out["metrics"]["tic"] == 13
        and out["sectors"] == [1, 2, 64]
    )
    assert pixels["outcome"] == "pass" and asked[0][0] == pytest.approx(5.0, rel=1e-3)


def publish(tmp_path, monkeypatch, run_id: str) -> int:
    monkeypatch.setattr(triage, "repo_root", lambda: tmp_path / "repo")
    return main(["triage", "publish", "--run", run_id])


def test_triage_publish_copies_the_results_and_the_threshold_they_were_cut_at(
    tmp_path, monkeypatch
):
    argv, _ = setup(tmp_path, monkeypatch)
    main(argv)
    run = latest_triage(tmp_path)
    assert publish(tmp_path, monkeypatch, run.name) == 0
    dest = tmp_path / "repo" / "results" / "triage" / run.name
    names = [
        "known_to_spoc.csv",
        "provenance.json",
        "shortlist.csv",
        "signals.csv",
        "summary.md",
        "threshold.json",
    ]
    assert sorted(p.name for p in dest.iterdir()) == names
    threshold = tmp_path / "data" / "runs" / THRESHOLD_RUN / "threshold.json"
    assert sha256_file(dest / "threshold.json") == sha256_file(threshold)
    with pytest.raises(SystemExit, match="exists"):
        publish(tmp_path, monkeypatch, run.name)


def bare_triage_run(tmp: Path) -> None:
    """A finished triage run that left only its summary."""
    threshold = tmp / "data/runs" / THRESHOLD_RUN / "threshold.json"
    provenance = {
        "stage": "triage",
        "threshold": {"run_id": THRESHOLD_RUN},
        "inputs": {"threshold": {"sha256": sha256_file(threshold)}},
    }
    (write_run(tmp / "data/runs/t1", provenance) / "summary.md").write_text("# t\n")


@pytest.mark.parametrize(
    ("change", "run_id", "message"),
    [
        (
            lambda tmp: (tmp / "data/runs" / THRESHOLD_RUN / "threshold.json").write_text("{}"),
            None,
            "not the threshold file",
        ),
        (lambda tmp: None, "s1", "not a triage run"),
        (bare_triage_run, "t1", "has no shortlist.csv"),
    ],
)
def test_triage_publish_refuses_a_changed_threshold_another_stage_or_missing_outputs(
    tmp_path, monkeypatch, change, run_id, message
):
    argv, _ = setup(tmp_path, monkeypatch)
    main(argv)
    run_id = run_id or latest_triage(tmp_path).name
    change(tmp_path)
    with pytest.raises(SystemExit, match=message):
        publish(tmp_path, monkeypatch, run_id)
    assert not (tmp_path / "repo" / "results" / "triage" / run_id).exists()


def test_triage_refuses_a_longsearch_run_under_slice_a_threshold(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch)
    b1 = load_criteria(ROOT / "criteria" / "search-b1.toml")
    edit_json(
        tmp_path / "data" / "runs" / "s1" / "provenance.json",
        lambda p: p.update(
            stage="longsearch",
            criteria=[{"file": "criteria/search-b1.toml", "sha256": b1.sha256}],
            search_code_sha256=longsearch.code_sha256(ROOT),
        ),
    )
    # The run reproduces under its own stage's code, and its threshold is slice A's.
    with pytest.raises(SystemExit, match="ran other criteria .* ran other code than the null"):
        main(argv)
    assert no_triage_run(tmp_path)


B1 = load_criteria(ROOT / "criteria" / "search-b1.toml")
TRIAGE_B1 = ROOT / "criteria" / "triage-b1.toml"
WINDOW = B1["artefacts"]["artefact_window_days"]
# Every star's cameras: tess-point places them on camera 2 in sectors 1 and 2.
CAMERAS = {1: 2, 2: 2, 98: 1}
B1_SEARCH = {"file": "criteria/search-b1.toml", "sha256": B1.sha256}
# Where tess-point places every star from vet-v3's first_sector on: benchmarks/tess_sectors.csv dates
# 112 and will never date 999.
UPCOMING = [112, 999]
PREDICT = load_criteria(ROOT / "criteria" / "vet-v3.toml")["predict"]


def bin_start(t: float, grid: int) -> float:
    offset = 0.5 * grid * WINDOW
    return np.floor((t - offset) / WINDOW) * WINDOW + offset


def in_bin(time, sector, s: int, t: float, grid: int) -> np.ndarray:
    lo = bin_start(t, grid)
    return (sector == s) & (time >= lo) & (time < lo + WINDOW)


# Bins on both grids on the stars' camera in sector 1, and one on another camera in sector 2.
ARTEFACT_ROWS = [
    {"grid": g, "sector": s, "camera": c, "t_bin": bin_start(t, g)}
    | {"n_stars": 12, "expected": 0.5, "p": 1e-12}
    for g, s, c, t in [(0, 1, 2, 1330.0), (1, 1, 2, 1335.0), (0, 2, 4, 1355.0)]
]
TOI_ON_13 = pd.DataFrame(
    [
        {"ra": 9.0, "dec": -70.0, "tic": 13, "duration": 0.1, "depth_ppm": 1000.0}
        | {"source": "TOI", "kind": "candidate", "name": "TOI-7.01", "period": 9.0, "t0": 1326.5}
    ]
)[KNOWN_COLUMNS]


def without_switch(tmp: Path) -> Path:
    """triage-b1 with no exclude_artefacts key, which leaves the switch off."""
    text = TRIAGE_B1.read_text()
    assert "\nexclude_artefacts = true\n" in text
    path = tmp / "triage-b1-off.toml"
    path.write_text(text.replace("\nexclude_artefacts = true\n", "\n"))
    return path


def slice_b(
    tmp_path,
    monkeypatch,
    criteria=TRIAGE_B1,
    counted_under=None,
    pairs=(),
    dips=None,
    suspect=(),
):
    """setup's search as a slice B longsearch run that made its own artefact bins and found `pairs`,
    each signal's dips in the sectors `dips` gives for its (tic, rank) (1, 2 and 98 by default), its
    threshold counted under `counted_under` (by default `criteria`), and triage under `criteria`;
    then what LEO-Vetter was given for each signal."""
    argv, _ = setup(tmp_path, monkeypatch, masks_known=TOI_ON_13, suspect=suspect)
    runs = tmp_path / "data" / "runs"
    code = longsearch.code_sha256(ROOT)
    edit_json(
        runs / "s1" / "provenance.json",
        lambda p: p.update(
            run_id="s1",
            stage="longsearch",
            criteria=[B1_SEARCH],
            search_code_sha256=code,
            artefacts={**B1["artefacts"], "run_id": "s1"},
        ),
    )
    signals = pd.read_parquet(runs / "s1" / "signals.parquet")
    keys = list(zip(signals["tic"], signals["rank"], strict=True))
    sectors = [np.array((dips or {}).get(k, (1, 2, 98))) for k in keys]
    signals["dip_t"] = [
        t0 + period * np.arange(len(s))
        for t0, period, s in zip(signals["t0"], signals["period"], sectors, strict=True)
    ]
    signals["dip_sectors"] = sectors
    signals["aliases"] = [np.array([]) for _ in keys]
    signals.to_parquet(runs / "s1" / "signals.parquet")
    pd.DataFrame(list(pairs), columns=longsearch.PAIR_COLUMNS).to_parquet(
        runs / "s1" / "pairs.parquet"
    )
    monkeypatch.setattr(triage, "upcoming_sectors", lambda tic, ra, dec, first: UPCOMING)
    table = pd.DataFrame(ARTEFACT_ROWS, columns=longsearch.ARTEFACT_COLUMNS)
    table.to_parquet(runs / "s1" / "artefacts.parquet")
    edit_json(
        runs / THRESHOLD_RUN / "threshold.json",
        lambda t: t.update(search_criteria_sha256=B1.sha256, search_code_sha256=code),
    )
    counted = Path(counted_under or criteria)
    entry = {"file": str(counted), "sha256": load_criteria(counted).sha256}
    edit_json(
        runs / THRESHOLD_RUN / "provenance.json", lambda p: p.update(criteria=[B1_SEARCH, entry])
    )
    monkeypatch.setattr(
        longsearch, "cameras", lambda stars: {int(s["tic"]): CAMERAS for s in stars}
    )
    given = {}

    def leo(lc, star, eph, others, exclude, crit_detrend, crit_triage, fa_only=False):
        given[(int(star["tic"]), eph.period)] = (lc, exclude)
        return passed("leo_flux", "planet candidate", disposition="PC"), LeoOutcome("PC"), tlc()

    monkeypatch.setattr(triage, "leo_flux", leo)
    return [*argv, "--criteria-triage", str(criteria)], given


@pytest.mark.parametrize("switch", [True, False])
def test_slice_b_triage_leaves_the_searchs_artefact_bins_out_of_leo_vetters_input(
    tmp_path, monkeypatch, switch
):
    criteria = TRIAGE_B1 if switch else without_switch(tmp_path)
    argv, given = slice_b(tmp_path, monkeypatch, criteria)
    assert main(argv) == 0
    lc = make_lc(sectors=(1, 2, 98), tic=13)
    flagged = in_bin(lc.time, lc.sector, 1, 1330.0, 0) | in_bin(lc.time, lc.sector, 1, 1335.0, 1)
    # The bin on another camera than the stars' covers cadences too, and they stay.
    assert flagged.sum() >= 14 and in_bin(lc.time, lc.sector, 2, 1355.0, 0).any()
    width = B1["detrend"]["known_mask_width"]
    toi = in_transit(lc.time, Ephemeris(9.0, 1326.5, 0.1), width)
    assert toi.any() and (toi & ~flagged).any()
    assert sorted(given) == [(11, 3.0), (12, 4.0), (13, 5.0), (13, 7.3)]
    for (tic, _), (judged, exclude) in given.items():
        np.testing.assert_array_equal(judged.time, lc.time)
        known = toi if tic == 13 else np.zeros(len(lc.time), bool)
        np.testing.assert_array_equal(exclude, known | flagged if switch else known)
    inputs = json.loads((latest_triage(tmp_path) / "provenance.json").read_text())["inputs"]
    if switch:
        artefacts = tmp_path / "data" / "runs" / "s1" / "artefacts.parquet"
        assert inputs["search_artefacts"]["sha256"] == sha256_file(artefacts)
    else:
        assert "search_artefacts" not in inputs


def read_from_another_run(tmp: Path) -> None:
    """The search read its bins from run a1, whose file changed since."""
    source = tmp / "data" / "runs" / "a1"
    source.mkdir()
    table = pd.DataFrame(ARTEFACT_ROWS, columns=longsearch.ARTEFACT_COLUMNS)
    table.to_parquet(source / "artefacts.parquet")
    read = {"file": "artefacts.parquet", "sha256": sha256_file(source / "artefacts.parquet")}

    def change(p):
        p["artefacts"]["run_id"] = "a1"
        p["inputs"]["artefacts"] = read

    edit_json(tmp / "data" / "runs" / "s1" / "provenance.json", change)
    table.head(1).to_parquet(source / "artefacts.parquet")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            lambda tmp: (tmp / "data" / "runs" / "s1" / "artefacts.parquet").unlink(),
            "s1 has no artefacts.parquet",
        ),
        (read_from_another_run, "a1/artefacts.parquet is not the artefact file s1 read"),
        (
            lambda tmp: edit_json(
                tmp / "data" / "runs" / THRESHOLD_RUN / "provenance.json",
                lambda p: p["git"].update(dirty_paths=["src/tess_hunt/leo_artefacts.py"]),
            ),
            f"LEO-Vetter would not judge as in {THRESHOLD_RUN}: src/tess_hunt/leo_artefacts.py "
            "had uncommitted changes",
        ),
    ],
)
def test_slice_b_triage_refuses_artefact_bins_or_a_mask_it_cannot_trust(
    tmp_path, monkeypatch, change, message
):
    argv, given = slice_b(tmp_path, monkeypatch)
    change(tmp_path)
    with pytest.raises(SystemExit, match=message):
        main(argv)
    assert no_triage_run(tmp_path) and not given


def test_triage_refuses_a_threshold_counted_with_the_switch_set_otherwise(tmp_path, monkeypatch):
    argv, given = slice_b(tmp_path, monkeypatch, counted_under=without_switch(tmp_path))
    with pytest.raises(SystemExit, match=r"must set \[leo\] and \[leo_metrics\]"):
        main(argv)
    assert no_triage_run(tmp_path) and not given


def test_triage_with_the_switch_on_refuses_a_search_with_no_artefact_bins(tmp_path, monkeypatch):
    # Slice A's search makes no artefact bins, so the switch would leave nothing out.
    argv, calls = setup(tmp_path, monkeypatch)
    entry = {"file": str(TRIAGE_B1), "sha256": load_criteria(TRIAGE_B1).sha256}
    edit_json(
        tmp_path / "data" / "runs" / THRESHOLD_RUN / "provenance.json",
        lambda p: p.update(criteria=[p["criteria"][0], entry]),
    )
    message = "triage-b1.toml sets .* exclude_artefacts, but s1 has no artefact bins to leave out"
    with pytest.raises(SystemExit, match=message):
        main([*argv, "--criteria-triage", str(TRIAGE_B1)])
    assert no_triage_run(tmp_path) and not calls


def checkout_before_the_mask(tmp: Path) -> tuple[Path, str]:
    """A checkout with this repo's leo.py and uv.lock committed, then its leo_artefacts.py; the
    commit before the mask."""
    root = tmp / "checkout"
    (root / "src" / "tess_hunt").mkdir(parents=True)

    def git(*args: str) -> str:
        identity = ["-c", "user.name=test", "-c", "user.email=test@example.org"]
        ran = subprocess.run(
            ["git", *identity, *args], cwd=root, check=True, capture_output=True, text=True
        )
        return ran.stdout.strip()

    git("init", "-q")
    for name in ("uv.lock", "src/tess_hunt/leo.py"):
        (root / name).write_bytes((ROOT / name).read_bytes())
    git("add", ".")
    git("commit", "-q", "-m", "before the mask")
    before = git("rev-parse", "HEAD")
    (root / LEO_ARTEFACTS).write_bytes((ROOT / LEO_ARTEFACTS).read_bytes())
    git("add", ".")
    git("commit", "-q", "-m", "the mask")
    return root, before


@pytest.mark.parametrize("switch", [False, True])
def test_triage_checks_the_mask_code_of_a_threshold_from_before_it_only_with_the_switch_on(
    tmp_path, monkeypatch, switch
):
    argv, calls = setup(tmp_path, monkeypatch)
    root, before = checkout_before_the_mask(tmp_path)
    monkeypatch.setattr(triage, "repo_root", lambda: root)
    path = tmp_path / "data" / "runs" / THRESHOLD_RUN / "provenance.json"
    edit_json(path, lambda p: p["git"].update(commit=before))
    if not switch:
        # Slice A's threshold from before the mask: triage-v1 masks nothing, so leo.py decides.
        assert main(argv) == 0
        return
    entry = {"file": str(TRIAGE_B1), "sha256": load_criteria(TRIAGE_B1).sha256}
    edit_json(path, lambda p: p.update(criteria=[p["criteria"][0], entry]))
    with pytest.raises(SystemExit, match=f"{LEO_ARTEFACTS} at {before[:7]} cannot be read"):
        main([*argv, "--criteria-triage", str(TRIAGE_B1)])
    assert no_triage_run(tmp_path) and not calls


SLICE_A = ROOT / "tests" / "fixtures" / "m6-triage" / "slice-a"


def test_slice_a_triage_outputs_unchanged(tmp_path, monkeypatch):
    argv, _ = setup(tmp_path, monkeypatch, suspect=(98,))
    assert main(argv) == 0
    run = latest_triage(tmp_path)
    for name in ("signals.csv", "shortlist.csv", "known_to_spoc.csv"):
        assert (run / name).read_bytes() == (SLICE_A / name).read_bytes(), name
    summary = (run / "summary.md").read_text().replace(run.name, "RUN_ID")
    assert summary == (SLICE_A / "summary.md").read_text()
    before = sorted((SLICE_A / "evidence").iterdir())
    assert sorted(p.name for p in (run / "evidence").iterdir()) == [p.name for p in before]
    for path in before:
        assert (run / "evidence" / path.name).read_bytes() == path.read_bytes(), path.name
    expected = json.loads((SLICE_A / "run.json").read_text())
    provenance = json.loads((run / "provenance.json").read_text())
    assert sorted(p.name for p in run.iterdir()) == expected["files"]
    assert sorted(provenance) == expected["provenance_keys"]
    assert sorted(provenance["inputs"]) == expected["input_names"]
    assert provenance["summary"] == expected["summary"]


def pair(tic, t1, t2, statistic, aliases=None, control=False) -> dict:
    """A pair as longsearch writes it, by default with the aliases dT and dT / 2."""
    gap = t2 - t1
    return {
        "tic": tic,
        "control": control,
        "t1": t1,
        "t2": t2,
        "depth1": 1e-3,
        "depth2": 1.2e-3,
        "duration": 0.25,
        "aliases": np.array([gap, gap / 2] if aliases is None else aliases),
        "statistic": statistic,
    }


def two_transit(tmp_path) -> pd.DataFrame:
    cells = {name: str for name in ("aliases", "novelty", "next_sectors", "windows")}
    return pd.read_csv(
        latest_triage(tmp_path) / "two_transit.csv", dtype=cells, keep_default_na=False
    )


def test_longsearch_signals_are_named_with_b(tmp_path, monkeypatch):
    argv, _ = slice_b(tmp_path, monkeypatch)
    looked = []
    monkeypatch.setattr(
        triage,
        "pixel_check",
        lambda tlc, star, sectors, cfg, tdi: (
            looked.append(Path(tdi).name) or passed("pixels", "ok")
        ),
    )
    assert main(argv) == 0
    run = latest_triage(tmp_path)
    assert sorted(looked) == ["13-b1", "13-b2"]
    evidence = sorted(p.name for p in (run / "evidence").iterdir())
    assert evidence == ["11-b1.json", "12-b1.json", "13-b1.json", "13-b2.json"]
    assert list(pd.read_csv(run / "signals.csv")["name"]) == ["11-b1", "12-b1", "13-b1", "13-b2"]
    assert list(pd.read_csv(run / "shortlist.csv")["name"]) == ["13-b1", "13-b2"]
    assert "| 13-b1 |" in (run / "summary.md").read_text()


def test_a_slice_b_summary_names_its_threshold_by_the_groups_statistic(tmp_path, monkeypatch):
    argv, _ = slice_b(tmp_path, monkeypatch)
    assert main(argv) == 0
    summary = (latest_triage(tmp_path) / "summary.md").read_text()
    named = "Threshold: the group's statistic, its combined depth over its red-noise error, of "
    assert named in summary and "SDE" not in summary


@pytest.mark.parametrize(("suspect", "trusted"), [((), [3, 3]), ((98,), [2, 1])])
def test_shortlist_counts_dips_outside_suspect_sectors(tmp_path, monkeypatch, suspect, trusted):
    # Every signal has a dip in sector 98, and 13-b2 has two.
    argv, _ = slice_b(tmp_path, monkeypatch, dips={(13, 2): (98, 2, 98)}, suspect=suspect)
    assert main(argv) == 0
    run = latest_triage(tmp_path)
    shortlist = pd.read_csv(run / "shortlist.csv")
    assert list(shortlist["n_transits_trusted"]) == trusted
    assert list(shortlist["dip_sectors"]) == ["1;2;98", "98;2;98"]
    signals = pd.read_csv(run / "signals.csv").set_index("name")
    assert signals.loc["13-b2", "n_transits_trusted"] == trusted[1]
    assert (
        json.loads((run / "evidence" / "13-b2.json").read_text())["n_transits_trusted"]
        == (trusted[1])
    )
    assert "n_transits_trusted" in (run / "summary.md").read_text()


def test_two_transit_list_carries_aliases_and_novelty(tmp_path, monkeypatch):
    third = 160.0 / 3
    pairs = [
        # TOI-5.01 on star 12 (4.0 d from 1327.0) has a transit at both dips; star 13 has no
        # known object; star 14 has one with no period.
        pair(12, 1367.0, 1379.0, 20.0, [12.0, 6.0, 4.0]),
        pair(13, 4140.0, 4300.0, 30.0, [160.0, 80.0, third]),
        pair(14, 4140.0, 4300.0, 25.0),
    ]
    argv, _ = slice_b(tmp_path, monkeypatch, pairs=pairs)
    snap = tmp_path / "snap" / "known.parquet"
    no_period = {"source": "TOI", "kind": "candidate", "name": "TOI-9.01", "tic": 14}
    no_period |= {"ra": 11.0, "dec": -70.0, "period": np.nan, "t0": np.nan}
    no_period |= {"duration": np.nan, "depth_ppm": np.nan}
    known = pd.read_parquet(snap)
    pd.concat([known, pd.DataFrame([no_period])[KNOWN_COLUMNS]], ignore_index=True).to_parquet(snap)
    asked = []
    monkeypatch.setattr(
        triage,
        "upcoming_sectors",
        lambda tic, ra, dec, first: asked.append((tic, first)) or UPCOMING,
    )
    assert main(argv) == 0
    table = two_transit(tmp_path)
    assert list(table.columns) == [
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
    on_12, on_13, on_14 = table.to_dict("records")
    assert (on_12["tic"], on_12["t1"], on_12["t2"]) == (12, 1367.0, 1379.0)
    assert (on_12["depth1"], on_12["depth2"], on_12["duration"]) == (1e-3, 1.2e-3, 0.25)
    assert on_12["aliases"] == "12.0;6.0;4.0" and on_13["aliases"] == f"160.0;80.0;{third}"
    # 12 d is three times TOI-5.01's period, one of triage-b1's harmonics; 6 d is 1.5 times it.
    assert on_12["novelty"] == "fail:TOI-5.01;pass;fail:TOI-5.01"
    assert on_13["novelty"] == "pass;pass;pass"
    assert on_14["novelty"] == "inconclusive:no_period_object;inconclusive:no_period_object"
    first = PREDICT["first_sector"]
    assert sorted(asked) == [(12, first), (13, first), (14, first)]
    assert on_13["next_sectors"] == "112 999"
    dated = load_sectors(PREDICT["sectors_file"]).set_index("sector")
    start, end = btjd(dated.at[112, "start_utc"]), btjd(dated.at[112, "end_utc"])
    # Sector 112 holds a transit only at 160/3 d, and sector 999 has no dates, so no window.
    mid = 4300.0 + 2 * third
    assert start <= mid < end
    assert on_13["windows"] == f"-;-;S112:{mid:.3f}" and on_14["windows"] == "-;-"
    windows = on_12["windows"].split(";")
    assert len(windows) == 3 and all(w.startswith("S112:") for w in windows)
    inputs = json.loads((latest_triage(tmp_path) / "provenance.json").read_text())["inputs"]
    assert inputs["vet_criteria"]["sha256"] == sha256_file(ROOT / "criteria" / "vet-v3.toml")
    assert inputs["tess_sectors"]["sha256"] == sha256_file(ROOT / PREDICT["sectors_file"])


def test_two_transit_rows_below_the_threshold_are_left_out(tmp_path, monkeypatch):
    pairs = [
        pair(13, 4140.0, 4300.0, 9.99),  # the threshold is 10
        pair(13, 4150.0, 4310.0, 10.0),
        pair(12, 4160.0, 4320.0, 50.0, control=True),
    ]
    argv, _ = slice_b(tmp_path, monkeypatch, pairs=pairs)
    assert main(argv) == 0
    table = two_transit(tmp_path)
    assert list(zip(table["tic"], table["t1"], strict=True)) == [(13, 4150.0)]
    assert len(pd.read_csv(latest_triage(tmp_path) / "two_transit_many_dips.csv")) == 0


def test_two_transit_stars_with_many_dips_get_one_row(tmp_path, monkeypatch):
    t = [4100.0 + 50.0 * i for i in range(6)]
    pairs = [
        # Star 11: six dips in five pairs at or above the threshold.
        *(pair(11, a, b, 11.0 + i) for i, (a, b) in enumerate(zip(t, t[1:], strict=False))),
        # Star 13: five dips at or above it, and a sixth only in a pair below it.
        pair(13, t[0], t[1], 12.0),
        pair(13, t[2], t[3], 12.0),
        pair(13, t[3], t[4], 12.0),
        pair(13, t[0], t[4], 12.0),
        pair(13, t[4], t[5], 9.0),
    ]
    argv, _ = slice_b(tmp_path, monkeypatch, pairs=pairs)
    assert main(argv) == 0
    run = latest_triage(tmp_path)
    many = pd.read_csv(run / "two_transit_many_dips.csv")
    assert many.to_dict("records") == [
        {"tic": 11, "n_dips": 6, "n_pairs": 5, "top_statistic": 15.0}
    ]
    table = two_transit(tmp_path)
    assert list(table["tic"]) == [13] * 4
    assert json.loads((run / "provenance.json").read_text())["summary"]["two_transit"] == {
        "max_dips": 5,
        "first_sector": PREDICT["first_sector"],
        "sectors_file": PREDICT["sectors_file"],
        "pairs": 9,
        "stars": 2,
        "listed_pairs": 4,
        "listed_stars": 1,
        "many_dips_stars": 1,
    }
    summary = (run / "summary.md").read_text()
    assert "too many dips to read as two transits" in summary
    assert f"the sectors from {PREDICT['first_sector']} on that tess-point places" in summary
    assert (
        "No row of either list is vetted, a candidate or preregistered, and none has a call."
        in (summary)
    )


def test_slice_b_publish_adds_the_two_transit_lists(tmp_path, monkeypatch):
    argv, _ = slice_b(tmp_path, monkeypatch, pairs=[pair(13, 4140.0, 4300.0, 30.0)])
    assert main(argv) == 0
    run = latest_triage(tmp_path)
    assert publish(tmp_path, monkeypatch, run.name) == 0
    dest = tmp_path / "repo" / "results" / "triage" / run.name
    assert sorted(p.name for p in dest.iterdir()) == [
        "known_to_spoc.csv",
        "provenance.json",
        "shortlist.csv",
        "signals.csv",
        "summary.md",
        "threshold.json",
        "two_transit.csv",
        "two_transit_many_dips.csv",
    ]
