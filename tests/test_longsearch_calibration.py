import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from synthetic import make_lc, relaxed_b1, write_catalog_snapshot

from tess_hunt import longsearch
from tess_hunt.benchmark import DIPS_PERIOD_EDGES
from tess_hunt.catalogs import snapshot_inputs
from tess_hunt.config import load_criteria
from tess_hunt.provenance import sha256_file

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "longsearch_calibration", ROOT / "benchmarks" / "longsearch_calibration.py"
)
calibration = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(calibration)

INJECT = "20261117T040000Z-benchmark-inject-abc-a"
SCRAMBLED = "20261117T050000Z-longsearch-abc-b"
PASS1 = "20261117T060000Z-longsearch-abc-c"
CONTROLS = "20261117T070000Z-longsearch-abc-d"
STAR = {"ra": 30.0, "dec": -40.0, "rad": 1.0, "mass": 1.0, "teff": 5800.0, "logg": 4.4}
DIP_TIME = 1342.05
LEAD = 410399327


def write_run(path: Path, provenance: dict, hours: float | None = 1.0) -> Path:
    path.mkdir(parents=True)
    times = {"ended_at": "2026-11-17T09:00:00+00:00"}
    if hours is not None:
        start = pd.Timestamp("2026-11-17T09:00:00+00:00") - pd.Timedelta(hours=hours)
        times["started_at"] = start.isoformat()
    (path / "provenance.json").write_text(json.dumps({"run_id": path.name, **times, **provenance}))
    return path


def argv_workers(n: int) -> list[str]:
    return ["tess-hunt", "longsearch", "--workers", str(n)]


def signal(tic, rank, period, t0, sde, control, aliases=()) -> dict:
    return {
        "tic": tic,
        "rank": rank,
        "period": period,
        "t0": t0,
        "duration": 0.3,
        "depth": 1e-3,
        "depth_snr": 15.0,
        "sde": sde,
        "n_transits": 3,
        "engine": longsearch.ENGINE,
        "control": control,
        "dip_t": [t0],
        "dip_sectors": [1],
        "aliases": list(aliases),
    }


def dip(tic, sector, camera, t, control=False) -> dict:
    return {
        "tic": tic,
        "control": control,
        "t": t,
        "t_real": t,
        "duration": 0.25,
        "depth": 1e-3,
        "err": 2e-4,
        "snr": 5.0,
        "sector": sector,
        "camera": camera,
        "coverage": 1.0,
    }


def injection(tic, k, status, period=np.nan, radius=np.nan, way=None, runtime=np.nan) -> dict:
    row = {"tic": tic, "injection": k, "status": status, "engine": "dips"}
    row |= {"inj_period": period, "inj_rp_rearth": radius, "runtime_s": runtime}
    row |= {"recovered": way == "period", "alias": way in ("group_alias", "harmonic")}
    return row | {"recovered_as": way}


@pytest.fixture
def trial(tmp_path, monkeypatch):
    """A trial's four runs, the scrambled run's stars on disk, and the script's argv."""
    data = tmp_path / "data"
    monkeypatch.setenv("TESS_HUNT_DATA", str(data))
    runs = data / "runs"
    criteria = relaxed_b1(tmp_path)
    entry = [{"file": str(criteria), "sha256": load_criteria(criteria).sha256}]

    inject = write_run(
        runs / INJECT,
        {"stage": "benchmark-inject", "argv": argv_workers(4), "summary": {"stars": 4}},
    )
    pd.DataFrame(
        [
            injection(11, 0, "ok", 50.0, 3.0, "period", 2.0),
            injection(11, 1, "ok", 110.0, 3.0, "group_alias", 4.0),
            injection(12, 0, "ok", 210.0, 9.0, "harmonic", 6.0),
            injection(12, 1, "ok", 70.0, 0.7, "missed", 8.0),
            injection(13, 0, "no_draw"),
            injection(13, 1, "no_draw"),
            injection(14, 0, "error"),
        ]
    ).to_csv(inject / "injections.csv", index=False)

    targets = tmp_path / "targets.parquet"
    pd.DataFrame([{**STAR, "tic": t} for t in (21, 22, 23)]).to_parquet(targets)
    masks = write_catalog_snapshot(tmp_path / "masks")
    curves = {}
    for tic in (21, 22):
        curves[tic] = data / "lc" / f"{tic}.npz"
        make_lc(sectors=(1, 2), tic=tic, seed=tic).save(curves[tic])
    snapshot = {
        n: {"file": p.name, "sha256": sha256_file(p)} for n, p in snapshot_inputs(masks).items()
    }
    scrambled = write_run(
        runs / SCRAMBLED,
        {
            "stage": "longsearch",
            "scramble": 3,
            "argv": argv_workers(2),
            "criteria": entry,
            "inputs": {"targets": {"sha256": sha256_file(targets)}, **snapshot},
        },
        hours=2.0,
    )
    pd.DataFrame(
        [
            {"tic": 21, "control": False, "status": "ok", "n_dips": 5, "n_dropped": 1}
            | {"lc_sha256": sha256_file(curves[21])},
            {"tic": 22, "control": False, "status": "ok", "n_dips": 3, "n_dropped": 0}
            | {"lc_sha256": sha256_file(curves[22])},
            {"tic": 23, "control": False, "status": "too_few_points"},
            {"tic": 99, "control": True, "status": "ok", "n_dips": 100, "n_dropped": 50},
        ]
    ).to_parquet(scrambled / "stars.parquet")
    pd.DataFrame(
        [
            signal(21, 1, 45.0, 1330.0, 7.5, False),
            signal(21, 2, 61.0, 1331.0, 6.0, False),
            signal(22, 1, 80.0, 1332.0, 8.0, False),
            # A scrambled control's group is no false group of the sample.
            signal(99, 1, 50.0, 1333.0, 50.0, True),
        ],
        columns=longsearch.SIGNAL_COLUMNS,
    ).to_parquet(scrambled / "signals.parquet")
    pd.DataFrame(
        [dip(21, 1, 2, 1330.0), dip(21, 1, 2, 1331.0), dip(22, 2, 1, 1360.0)],
        columns=longsearch.DIP_COLUMNS,
    ).to_parquet(scrambled / "dips.parquet")

    rule = {"artefact_window_days": 0.3, "artefact_p": 1e-4, "run_id": PASS1}
    pass1 = write_run(
        runs / PASS1,
        {"stage": "longsearch", "scramble": None, "argv": argv_workers(16), "artefacts": rule},
    )
    pd.DataFrame(
        [
            {"tic": 31, "control": False, "status": "ok", "n_dips": 2},
            {"tic": 32, "control": False, "status": "ok", "n_dips": 1},
            {"tic": 33, "control": False, "status": "ok", "n_dips": 0},
            {"tic": 99, "control": True, "status": "ok", "n_dips": 4},
        ]
    ).to_parquet(pass1 / "stars.parquet")
    pd.DataFrame(
        [
            dip(31, 1, 2, DIP_TIME),
            dip(31, 1, 2, 1330.0),
            dip(32, 5, 0, 1440.0),
            dip(99, 1, 2, DIP_TIME, control=True),
        ],
        columns=longsearch.DIP_COLUMNS,
    ).to_parquet(pass1 / "dips.parquet")
    flagged = {"t_bin": np.floor(DIP_TIME / 0.3) * 0.3, "n_stars": 9, "expected": 0.4, "p": 1e-8}
    pd.DataFrame(
        [
            {"grid": 0, "sector": 1, "camera": 2, **flagged},
            {"grid": 1, "sector": 1, "camera": 3, **flagged},
        ],
        columns=longsearch.ARTEFACT_COLUMNS,
    ).to_parquet(pass1 / "artefacts.parquet")

    planets = tmp_path / "known_long_planets.csv"
    pd.DataFrame(
        [
            {"toi": "410.01", "tic": 41, "period": 110.0, "t0": 1347.0, "duration": 0.3},
            {"toi": "420.01", "tic": 42, "period": 70.0, "t0": 1330.0, "duration": 0.3},
            {"toi": "430.01", "tic": 43, "period": 50.0, "t0": 1330.0, "duration": 0.3},
        ]
    ).assign(required=[True, True, False]).to_csv(planets, index=False)
    controls = write_run(
        runs / CONTROLS,
        {
            "stage": "longsearch",
            "scramble": None,
            "threshold": None,
            "criteria": entry,
            "inputs": {"controls": {"sha256": sha256_file(planets)}},
        },
        hours=None,
    )
    pd.DataFrame(
        [
            # The host is a sample star too, with a group at the control's period: read, it would
            # make the control recovered at its period.
            signal(41, 1, 110.0, 1347.0, 30.0, False),
            signal(41, 1, 55.0, 1347.0, 20.0, True, aliases=(110.0,)),
            signal(42, 1, 70.0, 1330.0, 15.0, True),
        ],
        columns=longsearch.SIGNAL_COLUMNS,
    ).to_parquet(controls / "signals.parquet")
    pd.DataFrame([{"tic": t, "control": True, "status": "ok"} for t in (41, 42, 43)]).to_parquet(
        controls / "stars.parquet"
    )

    log = tmp_path / "pass1-time.log"
    log.write_text(
        '\tCommand being timed: "uv run tess-hunt longsearch --dips-only"\n'
        "\tMaximum resident set size (kbytes): 2097152\n"
    )
    argv = ["--inject", INJECT, "--scrambled", str(scrambled), "--pass1", PASS1]
    argv += ["--controls-run", CONTROLS, "--controls", str(planets), "--time-log", str(log)]
    argv += ["--sample-stars", "1", "--targets", str(targets), "--catalogs", str(masks)]
    return argv + ["--out", str(tmp_path / "out")]


def table(tmp_path, name: str) -> pd.DataFrame:
    return pd.read_csv(tmp_path / "out" / f"{name}.csv", dtype={"toi": str, "bin": str})


def test_the_script_writes_a_trials_tables(tmp_path, trial):
    assert calibration.main(trial) == 0
    summary = (tmp_path / "out" / "summary.md").read_text()

    by_period = table(tmp_path, "injections_by_period").set_index("bin")
    edges = [str(i) for i in pd.IntervalIndex.from_breaks(DIPS_PERIOD_EDGES, closed="left")]
    assert list(by_period.index) == edges
    ways = by_period[["searched", "period", "group_alias", "harmonic", "missed"]]
    assert ways.loc[edges[0]].tolist() == [1, 1, 0, 0, 0]
    assert ways.loc[edges[1]].tolist() == [1, 0, 0, 0, 1]
    assert ways.loc[edges[2]].tolist() == [1, 0, 1, 0, 0]
    assert ways.loc[edges[3]].tolist() == [0, 0, 0, 0, 0]
    assert ways.loc[edges[4]].tolist() == [1, 0, 0, 1, 0]
    assert by_period.loc[edges[0], "share_period"] == 1.0
    assert table(tmp_path, "injections_by_radius")["searched"].sum() == 4
    statuses = table(tmp_path, "injection_statuses").set_index("status")["injections"]
    assert statuses.to_dict() == {"ok": 4, "no_draw": 2, "error": 1}
    assert "the draw refused 2" in summary

    # The control host's sample group is never read: 410.01 is found only at its group's alias.
    controls = table(tmp_path, "controls").set_index("toi")
    assert controls["recovered_as"].to_dict() == {
        "410.01": "group_alias",
        "420.01": "period",
        "430.01": "missed",
    }
    assert controls.loc["410.01", "group_alias_period"] == 110.0
    assert "recovered at its period: no: 410.01 (group_alias)" in summary

    [false] = table(tmp_path, "false_groups").to_dict("records")
    assert (false["groups"], false["stars_with_groups"], false["stars_searched"]) == (3, 2, 2)
    assert (false["statistic_max"], false["dips"], false["dips_dropped"]) == (8.0, 8, 1)

    per_star = table(tmp_path, "dips_per_star").set_index("per_star")
    assert (per_star.loc["dips", "total"], per_star.loc["dips", "q50"]) == (3, 1.0)
    assert per_star.loc["dropped", "total"] == 1
    bins = table(tmp_path, "artefact_bins")
    assert bins[["grid", "sector", "camera", "bins"]].values.tolist() == [
        [0, 1, 2, 1],
        [1, 1, 3, 1],
    ]
    spread = table(tmp_path, "camera_spread")
    assert spread[["sector", "camera", "stars"]].values.tolist() == [[1, 2, 1], [5, 0, 1]]

    timing = table(tmp_path, "seconds_per_star").set_index("role")
    assert timing.loc["inject", "worker_s_per_star"] == 3600.0
    assert timing.loc["inject", "search_s_q50"] == 5.0
    assert timing.loc["scrambled", "wall_s_per_star"] == 1800.0
    assert (timing.loc["pass1", "workers"], timing.loc["pass1", "passes"]) == (16, "1")
    assert timing.loc["controls-run", "timing"] == "missing"
    assert table(tmp_path, "memory")["peak_rss_gib"].tolist() == [2.0]

    widths = table(tmp_path, "red_noise_by_width")
    hours = load_criteria(ROOT / "criteria" / "search-b1.toml")["search"]["durations_hours"]
    assert np.allclose(widths["width_hours"], hours) and (widths["n"] == 2).all()
    factors = table(tmp_path, "red_noise_factors")
    assert factors["tic"].nunique() == 1 and (factors["factor"] >= 1.0).all()
    assert "1 of 1 sampled stars read" in summary
    # Each table names the run it read.
    for name, run in [
        ("injections_by_period", INJECT),
        ("controls", CONTROLS),
        ("false_groups", SCRAMBLED),
        ("dips_per_star", PASS1),
        ("camera_spread", PASS1),
        ("red_noise_factors", SCRAMBLED),
    ]:
        assert set(table(tmp_path, name)["run"]) == {run}


def unscrambled_with_groups(tmp_path) -> Path:
    run = write_run(
        tmp_path / "data" / "runs" / "20261117T080000Z-longsearch-abc-e",
        {"stage": "longsearch", "scramble": None, "inputs": {}},
    )
    pd.DataFrame([signal(51, 1, 60.0, 1330.0, 12.0, False)]).to_parquet(run / "signals.parquet")
    return run


def put_the_lead_in(tmp_path) -> None:
    stars = tmp_path / "data" / "runs" / SCRAMBLED / "stars.parquet"
    pd.concat(
        [pd.read_parquet(stars), pd.DataFrame([{"tic": LEAD, "control": False, "status": "ok"}])]
    ).to_parquet(stars)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            lambda tmp, argv: [*argv, "--pass1", str(unscrambled_with_groups(tmp))],
            "holds the unscrambled sample's groups",
        ),
        (
            lambda tmp, argv: [*argv, "--scrambled", str(unscrambled_with_groups(tmp))],
            "is not a scrambled run",
        ),
        (
            lambda tmp, argv: [*argv, "--controls-run", SCRAMBLED, "--controls", "x.csv"],
            "is not an unscrambled run that searched controls",
        ),
        (lambda tmp, argv: put_the_lead_in(tmp) or argv, f"holds TIC {LEAD}"),
    ],
)
def test_the_script_refuses_what_the_calibration_must_not_read(tmp_path, trial, change, message):
    argv = change(tmp_path, trial)
    with pytest.raises(SystemExit, match=message):
        calibration.main(argv)
    assert not (tmp_path / "out").exists()
