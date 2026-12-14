import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from synthetic import FIXTURE_ARTEFACTS, make_lc, relaxed_b1, write_catalog_snapshot

from tess_hunt import longsearch
from tess_hunt.cli import main
from tess_hunt.config import load_criteria
from tess_hunt.dips import Dip, search_dips
from tess_hunt.ephemeris import Ephemeris, ephemeris_match
from tess_hunt.provenance import sha256_file
from tess_hunt.search import search_code_sha256
from tess_hunt.search import search_input as slice_a_input

ROOT = Path(__file__).resolve().parents[1]
B1 = ROOT / "criteria" / "search-b1.toml"
CAMERA = 2
SIX_HOURS = 0.25
DEPTH = 2000e-6
# Three of test_dips' 70 d planet's transits, in sectors 1, 19 and 42.
P70, T70 = 70.0, 1330.0
PLANET_SECTORS = (1, 19, 42)
# An artefact at the same real times on many stars: the centres of three 0.3 d bins in the second
# orbits of sectors 1, 3 and 5, 55.2 d apart, so a star with all three would make a group.
SECTORS = (1, 3, 5)
ART_TIMES = (1342.05, 1397.25, 1452.45)


def with_dips(lc, times, depth=DEPTH, duration=SIX_HOURS):
    """Box dips at the given times only."""
    for t in times:
        lc.flux[np.abs(lc.time - t) < 0.5 * duration] -= depth
    return lc


def background(tic: int) -> list[float]:
    """One dip at a random time in the first orbit of two of the three sectors: the sample's dip rate,
    clear of the artefact days, and never three on one star."""
    rng = np.random.default_rng(tic)
    return [
        1325.0 + 27.4 * (s - 1) + rng.uniform(1.0, 12.0)
        for k, s in enumerate(SECTORS)
        if k != tic % 3
    ]


def planet_lc(tic=1, sectors=PLANET_SECTORS, seed=1):
    return make_lc(
        tic=tic,
        sectors=sectors,
        noise_ppm=300.0,
        signals=[(P70, T70, SIX_HOURS, 1500e-6)],
        seed=seed,
    )


def save_stars(tmp_path, monkeypatch, stars: dict) -> Path:
    """Each light curve under the data directory, a targets table of Sun-like stars, all on one
    camera in every sector."""
    monkeypatch.setenv("TESS_HUNT_DATA", str(tmp_path / "data"))
    for tic, lc in stars.items():
        lc.save(tmp_path / "data" / "lc" / f"{tic}.npz")
    targets = tmp_path / "targets.parquet"
    pd.DataFrame(
        {"tic": list(stars), "ra": 10.0, "dec": -60.0, "rad": 1.0, "mass": 1.0, "rho": 1.0}
    ).to_parquet(targets)
    monkeypatch.setattr(
        longsearch,
        "cameras",
        lambda rows: {int(r["tic"]): dict.fromkeys(range(1, 60), CAMERA) for r in rows},
    )
    monkeypatch.chdir(ROOT)
    return targets


def run_cli(tmp_path, targets, *extra, criteria=None) -> tuple[int, Path]:
    runs = tmp_path / "data" / "runs"
    before = set(runs.iterdir()) if runs.exists() else set()
    argv = ["longsearch", "--targets", str(targets), "--catalogs"]
    argv += [str(write_catalog_snapshot(tmp_path / "snap")), "--workers", "1"]
    code = main([*argv, "--criteria", str(criteria or relaxed_b1(tmp_path)), *extra])
    (run,) = set(runs.iterdir()) - before
    return code, run


def artefact_stars(n: int, with_background=True) -> dict:
    """Stars 1 to n on sectors 1, 3 and 5, each with the artefact's three dips."""
    out = {}
    for tic in range(1, n + 1):
        times = [*ART_TIMES, *(background(tic) if with_background else [])]
        out[tic] = with_dips(make_lc(tic=tic, sectors=SECTORS, noise_ppm=300.0, seed=tic), times)
    return out


def near(times, targets, tolerance=0.05) -> bool:
    return any(abs(t - x) < tolerance for t in times for x in targets)


def found(signals: pd.DataFrame, period: float, t0: float) -> pd.DataFrame:
    truth = Ephemeris(period, t0, SIX_HOURS)
    hit = [
        ephemeris_match(Ephemeris(r.period, r.t0, r.duration), truth, (1.0,), 2.5, 2.0) is not None
        for r in signals.itertuples()
    ]
    return signals[np.array(hit, dtype=bool)]


def test_the_null_light_curve_is_the_one_threshold_replays():
    # threshold.py replays a null's signals on search.search_input's light curve and mask.
    lc = planet_lc()
    crit = load_criteria(B1).values
    known = [Ephemeris(9.3, 1327.0, 0.2)]
    scrambled, exclude, order = longsearch.search_input(lc, known, crit, 3)
    replayed, replayed_exclude = slice_a_input(lc, known, crit, 3)
    for name in ("time", "flux", "flux_err", "sector"):
        np.testing.assert_array_equal(getattr(scrambled, name), getattr(replayed, name))
    np.testing.assert_array_equal(exclude, replayed_exclude)
    assert exclude.any() and not np.array_equal(order, np.arange(len(lc.time)))
    np.testing.assert_array_equal(scrambled.flux, lc.flux[order])


def test_a_changed_light_curve_is_refused(tmp_path, monkeypatch):
    targets = save_stars(tmp_path, monkeypatch, {1: planet_lc()})
    baseline = tmp_path / "baseline"
    baseline.mkdir()
    (baseline / "provenance.json").write_text(
        json.dumps({"stage": "search", "ended_at": "2026-10-14T00:00:00+00:00"})
    )
    same = sha256_file(tmp_path / "data" / "lc" / "1.npz")
    # Star 1's light curve differs from the baseline's; then the baseline has no row for it; then
    # it is the same.
    for tic, sha, status in ((1, "0" * 64, "lc_changed"), (9, same, "lc_changed"), (1, same, "ok")):
        stars = pd.DataFrame({"tic": [tic], "control": [False], "lc_sha256": [sha]})
        stars.to_parquet(baseline / "stars.parquet")
        _, run = run_cli(tmp_path, targets, "--baseline-search", str(baseline))
        row = pd.read_parquet(run / "stars.parquet").set_index("tic").loc[1]
        assert row["status"] == status
        dips = pd.read_parquet(run / "dips.parquet")
        signals = pd.read_parquet(run / "signals.parquet")
        summary = json.loads((run / "provenance.json").read_text())["summary"]
        if status == "lc_changed":
            # Never searched: no dips, no signal.
            assert dips.empty and signals.empty and row["lc_sha256"] == same
            assert row["baseline_lc_sha256"] == (sha if tic == 1 else None)
        else:
            assert len(found(signals, P70, T70)) == 1
        assert summary["lc_changed_not_in_baseline"] == int(tic == 9)
    provenance = json.loads((run / "provenance.json").read_text())
    assert provenance["baseline_search"] == "baseline"
    assert provenance["inputs"]["baseline_stars"]["sha256"] == sha256_file(
        baseline / "stars.parquet"
    )


def test_a_dip_many_stars_share_is_dropped(tmp_path, monkeypatch):
    stars = artefact_stars(12, with_background=False)
    # Star 1 also hosts the 70 d planet, at other times.
    stars[1] = with_dips(planet_lc(sectors=(*SECTORS, 19, 42)), ART_TIMES)
    for tic in range(13, 41):
        lc = make_lc(tic=tic, sectors=SECTORS, noise_ppm=300.0, seed=tic)
        stars[tic] = with_dips(lc, background(tic))
    targets = save_stars(tmp_path, monkeypatch, stars)
    criteria = relaxed_b1(tmp_path)
    code, run = run_cli(tmp_path, targets, criteria=criteria)
    assert code == 0
    artefacts = pd.read_parquet(run / "artefacts.parquet")
    window = load_criteria(criteria)["artefacts"]["artefact_window_days"]
    # Every flagged bin, on either grid, holds the artefact, and only the first grid's bins are
    # centred on it.
    assert all(near([t + 0.5 * window], ART_TIMES, window) for t in artefacts["t_bin"])
    assert set(artefacts["camera"]) == {CAMERA} and (artefacts["p"] < 1e-4).all()
    first = artefacts[artefacts["grid"] == 0].sort_values("sector")
    assert list(first["sector"]) == list(SECTORS) and list(first["n_stars"]) == [12, 12, 12]
    for t_bin, t in zip(first["t_bin"], ART_TIMES, strict=True):
        assert t_bin <= t < t_bin + window
    rows = pd.read_parquet(run / "stars.parquet").set_index("tic")
    assert (rows["status"] == "ok").all()
    assert (rows.loc[1:12, "n_dropped"] == 3).all() and (rows.loc[13:, "n_dropped"] == 0).all()
    dips = pd.read_parquet(run / "dips.parquet")
    # Nothing is scrambled, so each dip's real time is its own.
    assert (dips["t_real"] == dips["t"]).all() and (dips["camera"] == CAMERA).all()
    signals = pd.read_parquet(run / "signals.parquet")
    assert not any(near(ts, ART_TIMES, 0.5) for ts in signals["dip_t"])
    (planet,) = found(signals, P70, T70).itertuples()
    assert planet.tic == 1 and planet.n_transits >= 3
    # Kept, the artefact's dips would make a 55.2 d group on each of those stars.
    cfg = load_criteria(B1)["search"]
    job = {
        "star": {"tic": 2, "rad": 1.0, "mass": 1.0, "rho": 1.0},
        "control": False,
        "known": [],
        "criteria": load_criteria(relaxed_b1(tmp_path)).values,
        "search": cfg,
        "scramble": None,
        "check_baseline": False,
        "baseline_sha256": None,
        "cameras": {},
    }
    _, prepared = longsearch.prepare(job)
    kept = search_dips(prepared.binned, prepared.rho, cfg, lambda dip: False).signals
    assert [round(s.period, 1) for s in kept] == [55.2]


def test_null_dips_carry_their_real_times(tmp_path, monkeypatch):
    targets = save_stars(tmp_path, monkeypatch, artefact_stars(12))
    _, run = run_cli(tmp_path, targets, "--scramble", "1")
    dips = pd.read_parquet(run / "dips.parquet")
    for tic, own in dips.groupby("tic"):
        # Each artefact dip is found where the scramble moved it and carries its real time back.
        real = [t for t in own["t_real"] if near([t], ART_TIMES)]
        assert len(real) == 3, (tic, sorted(own["t_real"]))
    artefact = dips[[near([t], ART_TIMES) for t in dips["t_real"]]]
    assert (np.abs(artefact["t"] - artefact["t_real"]) > 1.0).any()
    # The artefact rule reads those times in the null as it does in production.
    first = pd.read_parquet(run / "artefacts.parquet").query("grid == 0")
    assert sorted(first["sector"]) == list(SECTORS) and (first["n_stars"] == 12).all()
    rows = pd.read_parquet(run / "stars.parquet")
    assert (rows["n_dropped"] == 3).all()
    assert json.loads((run / "provenance.json").read_text())["scramble"] == 1


def controls(tmp_path, required_period: float) -> list[str]:
    known = tmp_path / "known.csv"
    rows = [
        {"toi": "100.01", "period": required_period, "required": True},
        {"toi": "200.01", "period": 95.0, "required": False},
    ]
    pd.DataFrame([{**r, "tic": 21, "t0": T70, "duration": SIX_HOURS} for r in rows]).to_csv(
        known, index=False
    )
    hosts = tmp_path / "control_targets.parquet"
    pd.DataFrame(
        {"tic": [21], "ra": 5.0, "dec": -60.0, "rad": 1.0, "mass": 1.0, "rho": 1.0}
    ).to_parquet(hosts)
    return ["--controls", str(known), "--control-targets", str(hosts)]


def table_stars() -> dict:
    """A planet, a pair of transits, a control host with the planet, and star 4 with no light curve."""
    pair = with_dips(
        make_lc(tic=2, sectors=PLANET_SECTORS, noise_ppm=300.0, seed=3), (1330.0, 2450.0)
    )
    return {1: planet_lc(), 2: pair, 21: planet_lc(tic=21, seed=4)}


def test_longsearch_writes_its_tables_and_provenance(tmp_path, monkeypatch):
    targets = save_stars(tmp_path, monkeypatch, table_stars())
    pd.DataFrame(
        {"tic": [1, 2, 4], "ra": 10.0, "dec": -60.0, "rad": 1.0, "mass": 1.0, "rho": 1.0}
    ).to_parquet(targets)
    criteria = relaxed_b1(tmp_path)
    code, run = run_cli(tmp_path, targets, *controls(tmp_path, P70), criteria=criteria)
    assert code == 0
    dips = pd.read_parquet(run / "dips.parquet")
    assert list(dips.columns) == longsearch.DIP_COLUMNS and set(dips["tic"]) == {1, 2, 21}
    artefacts = pd.read_parquet(run / "artefacts.parquet")
    assert list(artefacts.columns) == longsearch.ARTEFACT_COLUMNS and artefacts.empty
    stars = pd.read_parquet(run / "stars.parquet").set_index("tic")
    diagnostics = ["n_dips", "n_dropped", "n_groups_tried", "n_vetoed", "n_shorter"]
    assert {*diagnostics, "top_statistic", "lc_sha256", "n_bins", "rho"} <= set(stars.columns)
    assert stars.loc[4, "status"] == "no_light_curve"
    assert stars.loc[[1, 2], "status"].eq("ok").all() and stars.loc[21, "control"]
    signals = pd.read_parquet(run / "signals.parquet")
    assert list(signals.columns) == longsearch.SIGNAL_COLUMNS
    assert set(signals["engine"]) == {"dips-v1"}
    (planet,) = found(signals[signals["tic"] == 1], P70, T70).itertuples()
    assert planet.sde == stars.loc[1, "top_statistic"] and len(planet.dip_t) == planet.n_transits
    assert list(planet.dip_sectors) == list(PLANET_SECTORS)
    assert np.min(np.abs(np.asarray(planet.dip_t) - T70)) < 0.1
    pairs = pd.read_parquet(run / "pairs.parquet")
    assert list(pairs.columns) == longsearch.PAIR_COLUMNS
    (pair,) = pairs[pairs["tic"] == 2].itertuples()
    assert abs(pair.t1 - 1330.0) < 0.1 and abs(pair.t2 - 2450.0) < 0.1 and pair.statistic > 10
    assert len(pair.aliases) > 0 and not pair.control and pair.duration == SIX_HOURS
    table = pd.read_csv(run / "controls.csv", dtype={"toi": str}).set_index("toi")
    assert bool(table.loc["100.01", "recovered"])
    provenance = json.loads((run / "provenance.json").read_text())
    assert provenance["stage"] == "longsearch"
    assert provenance["search_code_sha256"] == longsearch.code_sha256(ROOT)
    assert provenance["search_code_sha256"] != search_code_sha256(ROOT)
    assert provenance["criteria"][0]["sha256"] == load_criteria(criteria).sha256
    inputs = provenance["inputs"]
    assert inputs["targets"]["sha256"] == sha256_file(targets)
    assert {"toi.csv", "ctoi.csv", "pscomppars.csv", "controls", "control_targets"} <= set(inputs)
    assert provenance["artefacts"] == {**FIXTURE_ARTEFACTS, "run_id": run.name}
    summary = provenance["summary"]
    assert summary["controls_valid"] and summary["controls_missed"] == ["200.01"]
    assert summary["stars"] == 3 and summary["control_rows"] == 1
    assert summary["signals"] == int((~signals["control"]).sum())


def test_a_run_missing_a_required_control_is_invalid(tmp_path, monkeypatch):
    targets = save_stars(tmp_path, monkeypatch, {21: planet_lc(tic=21, seed=4)})
    pd.DataFrame({"tic": [5], "ra": 10.0, "dec": -60.0}).to_parquet(targets)
    code, run = run_cli(tmp_path, targets, *controls(tmp_path, 95.3))
    summary = json.loads((run / "provenance.json").read_text())["summary"]
    assert code == 1 and not summary["controls_valid"]
    assert summary["controls_required_missed"] == ["100.01"]


def test_a_production_longsearch_needs_its_threshold_and_controls(tmp_path, monkeypatch):
    targets = save_stars(tmp_path, monkeypatch, {})
    base = ["longsearch", "--targets", str(targets), "--catalogs", "snap", "--production"]
    full = ["--threshold", "t.json", "--controls", "c.csv", "--control-targets", "c.parquet"]
    for extra, message in (
        ([], "--threshold, --controls and --control-targets"),
        (full, "--baseline-search"),
        (["--scramble", "1"], "--baseline-search"),
        (["--scramble", "1", "--baseline-search", "b", "--dips-only"], "calibration"),
        (["--scramble", "1", "--baseline-search", "b", "--sample", "5"], "calibration"),
        (
            ["--scramble", "1", "--baseline-search", "b", "--artefacts-from", "r"],
            "its own artefact",
        ),
        (["--scramble", "1", "--threshold", "t.json"], "exclude each other"),
    ):
        with pytest.raises(SystemExit, match=message):
            main([*base, *extra])
    assert not (tmp_path / "data" / "runs").exists()


def test_a_threshold_from_other_search_code_is_refused(tmp_path, monkeypatch):
    targets = save_stars(tmp_path, monkeypatch, {1: planet_lc()})
    criteria = relaxed_b1(tmp_path)
    threshold = tmp_path / "threshold.json"
    threshold.write_text(
        json.dumps(
            {
                "threshold": 12.0,
                "search_criteria_sha256": load_criteria(criteria).sha256,
                "search_code_sha256": search_code_sha256(ROOT),
            }
        )
    )
    with pytest.raises(SystemExit, match="other search code"):
        run_cli(tmp_path, targets, "--threshold", str(threshold), criteria=criteria)
    assert not (tmp_path / "data" / "runs").exists()


def test_artefacts_from_another_run(tmp_path, monkeypatch):
    targets = save_stars(tmp_path, monkeypatch, artefact_stars(12))
    _, source = run_cli(tmp_path, targets, "--dips-only")
    assert not (source / "signals.parquet").exists()
    assert (pd.read_parquet(source / "artefacts.parquet")["grid"] == 0).sum() == 3
    one = tmp_path / "one.parquet"
    pd.read_parquet(targets).query("tic == 2").to_parquet(one)

    def no_second_pass(dips, cfg):
        raise AssertionError("pass 2 ran")

    monkeypatch.setattr(longsearch, "artefact_bins", no_second_pass)
    _, run = run_cli(tmp_path, one, "--artefacts-from", str(source))
    pd.testing.assert_frame_equal(
        pd.read_parquet(run / "artefacts.parquet"), pd.read_parquet(source / "artefacts.parquet")
    )
    # Alone, star 2's artefact makes no bin of its own; the other run's bins drop its dips.
    assert pd.read_parquet(run / "stars.parquet").set_index("tic").loc[2, "n_dropped"] == 3
    assert pd.read_parquet(run / "signals.parquet").empty
    provenance = json.loads((run / "provenance.json").read_text())
    assert provenance["artefacts"]["run_id"] == source.name
    assert provenance["inputs"]["artefacts"]["sha256"] == sha256_file(source / "artefacts.parquet")
    wider = relaxed_b1(tmp_path, ("artefact_window_days = 0.3", "artefact_window_days = 0.5"))
    with pytest.raises(SystemExit, match="another rule"):
        run_cli(tmp_path, one, "--artefacts-from", str(source), criteria=wider)
    with pytest.raises(SystemExit, match="--dips-only makes"):
        run_cli(tmp_path, one, "--artefacts-from", str(source), "--dips-only")


def test_a_cluster_across_a_bin_edge_is_flagged_on_the_offset_grid():
    window = 0.3
    cfg = {"artefact_window_days": window, "artefact_p": 1e-4}
    edge = 4460 * window
    # Eight stars' box centres scattered across a first-grid bin edge, four each side, and one dip on
    # each of 43 other stars, spread over the sector.
    cluster = [edge + d for d in (-0.04, -0.03, -0.02, -0.01, 0.01, 0.02, 0.03, 0.04)]
    spread = [t for t in 1325.2 + 0.6 * np.arange(45) if abs(t - edge) > 0.5]
    times = [*cluster, *spread]
    dips = pd.DataFrame({"tic": range(len(times)), "t_real": times, "sector": 1, "camera": CAMERA})
    artefacts = longsearch.artefact_bins(dips, cfg)
    # Four stars in a bin are no rarity at this rate; eight in one bin are.
    (row,) = artefacts.itertuples()
    assert (row.grid, row.n_stars) == (1, 8) and row.t_bin <= edge < row.t_bin + window
    flagged = longsearch.flagged_bins(artefacts, window)
    rule = longsearch.artefact_rule(flagged, {1: CAMERA}, window, lambda t, sector: t)

    def dip(t: float) -> Dip:
        return Dip(t, SIX_HOURS, DEPTH, 1e-4, 20.0, 1, 1.0)

    assert all(rule(dip(t)) for t in cluster) and not any(rule(dip(t)) for t in spread)


def test_cameras_come_from_tess_point_and_a_star_with_no_position_has_none():
    # tess-point works from its own pointing tables, offline.
    star = {"tic": 5, "ra": 10.0, "dec": -60.0}
    placed = longsearch.cameras([star, {"tic": 6, "ra": float("nan"), "dec": -60.0}])
    assert placed[5][1] == 3 and placed[5][103] == 4 and placed[6] == {}
    # Placing no star at all, tess-point answers with one row of -1s.
    assert longsearch.cameras([{"tic": 6, "ra": pd.NA, "dec": None}]) == {6: {}}
