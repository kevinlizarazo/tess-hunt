import importlib.util
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.stats import chi2

from tess_hunt.lightcurve import LightCurve
from tess_hunt.transit import light_curve

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("leo_look", ROOT / "benchmarks" / "leo_look.py")
look = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(look)

LOCK = """
version = 1

[[package]]
name = "numpy"
version = "1.26.4"

[[package]]
name = "leo-vetter"
version = "1.2.0"
"""


def transit(epoch, depth, n_in=10, rubble=1.0, ses=10.0, chases=1.0, redchi2=1.0, w=100.0):
    """One transit's record as facts() keeps it, at `depth` below a zero point of 1."""
    return {
        "epoch": epoch,
        "odd": epoch % 2 == 0,
        "n_in": n_in,
        "sum_w": w * n_in,
        "sum_wf": w * n_in * (1.0 - depth),
        "rubble": rubble,
        "SES": ses,
        "chases": chases,
        "redchi2": redchi2,
    }


METRICS = {"zpt": 1.0, "sig_w": 0.01, "sig_r": 0.001}


def test_lock_changes_ignore_added_packages():
    added = LOCK + '\n[[package]]\nname = "weasyprint"\nversion = "66.0"\n'
    assert look.lock_changes(LOCK, added) == []
    assert look.locked(added)["weasyprint"] == "66.0"


def test_lock_changes_name_a_moved_or_dropped_package():
    moved = LOCK.replace('version = "1.26.4"', 'version = "2.0.0"')
    assert look.lock_changes(LOCK, moved) == ["numpy 1.26.4 -> 2.0.0"]
    dropped = LOCK.split("[[package]]")[0] + "[[package]]" + LOCK.split("[[package]]")[1]
    assert look.lock_changes(LOCK, dropped) == ["leo-vetter 1.2.0 -> gone"]


def test_held_changes_only_the_width():
    crit = {"leo": {"MES": 6.2}, "leo_metrics": {"rubble": 0.75, "hold_out_durations": 2.0}}
    out = look.held(crit, 1.0)
    assert out["leo_metrics"] == {"rubble": 0.75, "hold_out_durations": 1.0}
    assert out["leo"] is crit["leo"]
    assert crit["leo_metrics"]["hold_out_durations"] == 2.0


def test_recounted_drops_a_partial_transit_at_its_rubble():
    transits = [transit(0, 0.01), transit(1, 0.01), transit(2, 0.02, rubble=0.6)]
    n, mes = look.recounted(METRICS, transits, 0.75)
    assert n == 2
    assert mes == pytest.approx(0.01 / np.sqrt(0.01**2 / 20 + 0.001**2 / 2))
    n, mes = look.recounted(METRICS, transits, 0.5)
    assert n == 3
    assert mes == pytest.approx((0.04 / 3) / np.sqrt(0.01**2 / 30 + 0.001**2 / 3))


def test_recounted_drops_negative_bad_fit_and_chased_transits():
    transits = [
        transit(0, 0.01),
        transit(1, 0.01, ses=-1.0),
        transit(2, 0.01, redchi2=6.0),
        transit(3, 0.01, chases=0.001),
        transit(4, 0.01, redchi2=np.nan),
    ]
    assert look.recounted(METRICS, transits, 0.75)[0] == 2
    # A chased transit counts once more than five transits are seen.
    assert look.recounted(METRICS, transits + [transit(5, 0.01)], 0.75)[0] == 4
    assert look.recounted(METRICS, [transit(0, 0.01, rubble=0.1)], 0.75) == (0, 0.0)


def test_depth_scatter_in_leo_vetters_own_errors():
    err = np.sqrt(0.01**2 / 10 + 0.001**2)
    whole = [transit(k, 0.01 + (err if k % 2 else -err)) for k in range(4)]
    assert look.CHI2_1_MEDIAN == pytest.approx(chi2.median(1))
    judged = {"metrics": METRICS, "transits": whole}
    assert look.depth_scatter(judged) == pytest.approx(1.0 / chi2.median(1))
    partial = whole[:2] + [transit(2, 0.5, rubble=0.9), transit(3, 0.5, rubble=0.5)]
    assert np.isnan(look.depth_scatter({"metrics": METRICS, "transits": partial}))
    assert np.isnan(look.depth_scatter({"outcome": "inconclusive"}))


def test_parity_t_from_the_depths_own_scatter():
    transits = [transit(0, 0.010), transit(2, 0.012), transit(1, 0.020), transit(3, 0.022)]
    judged = {"metrics": METRICS, "transits": transits}
    assert look.parity_t(judged) == pytest.approx(0.01 / np.sqrt(2 * 0.002**2 / 2 / 2))
    assert np.isnan(look.parity_t({"metrics": METRICS, "transits": transits[:3]}))


def test_parity_facts_count_families_and_cadences_per_parity():
    transits = [
        transit(0, 0.01) | {"provenance": "SPOC", "exposure_min": 2.0},
        transit(2, 0.01) | {"provenance": "QLP", "exposure_min": 10.0},
        transit(1, 0.01) | {"provenance": "TESS-SPOC", "exposure_min": 30.0},
    ]
    facts = look.parity_facts({"transits": transits})
    assert facts == {
        "odd": 2,
        "odd_families": "pdcsap+qlp",
        "odd_cadences": "2,10",
        "even": 1,
        "even_families": "pdcsap",
        "even_cadences": "30",
    }


def test_eclipsing_binary_alternates_its_eclipse_depths():
    time = np.arange(1000.0, 1030.0, 2.0 / 1440.0)
    n = len(time)
    lc = LightCurve(
        1, time, np.ones(n), np.full(n, 1e-3), np.ones(n, int), {"1": {"cadence_s": 120}}
    )
    row = {"inj_period": 5.0, "inj_t0": 1001.0, "inj_rp_rs": 0.1, "inj_a_rs": 15.0, "inj_b": 0.3}
    u = (0.40, 0.21)
    planet = light_curve(time, lc.exposure_days(), 1001.0, 5.0, 0.1, 15.0, 0.3, *u)
    same = look.eclipsing_binary(lc, row, 1.0, u)
    # Twice the period over twice the distance keeps the eclipses' timing to first order in the
    # orbital phase; ingress and egress differ by a fraction of a percent of the depth.
    assert np.array_equal(same.flux < 1, planet < 1)
    assert np.allclose(same.flux, planet, atol=5e-3 * (1 - planet.min()))
    binary = look.eclipsing_binary(lc, row, 0.7, u)
    near = [np.abs(time - (1001.0 + 5.0 * k)) < 0.01 for k in range(6)]
    depths = [1 - binary.flux[m].min() for m in near]
    assert depths[1] / depths[0] == pytest.approx(0.7, rel=0.02)
    assert depths[2] == pytest.approx(depths[0], rel=1e-6)
    assert depths[3] == pytest.approx(depths[1], rel=1e-6)


def test_listed_reads_rows_csv_cells():
    assert look.listed("chases, dmm") == ["chases", "dmm"]
    assert look.listed("asymmetric: KeyError") == ["asymmetric"]
    assert look.listed(np.nan) == []
    assert look.listed("") == []


def raw_with(verdict: str, fp: str) -> dict:
    judged = {"outcome": verdict, "fa_failed": [], "fp_failed": [fp] if fp else [], "unknown": []}
    replay = {"tic": 7, "injection": 0, "replay": "ok", "leo_flux": verdict}
    replay |= {"fa_failed": "", "fp_failed": fp, "unknown": "", "base": judged}
    row = {"tic": 7.0, "injection": 0.0, "replay": "ok", "leo_flux": "fail"}
    row |= {"fa_failed": np.nan, "fp_failed": "secondary", "unknown": np.nan}
    return {"rows": [row, {"tic": 8.0, "injection": 0.0, "replay": np.nan}], "injections": [replay]}


def test_check_replay_needs_the_runs_verdict_and_tests():
    look.check_replay(raw_with("fail", "secondary"))
    with pytest.raises(SystemExit, match="TIC 7 injection 0"):
        look.check_replay(raw_with("fail", "odd_even"))
    with pytest.raises(SystemExit, match="TIC 7 injection 0"):
        look.check_replay(raw_with("pass", ""))
    missing = raw_with("fail", "secondary") | {"injections": []}
    with pytest.raises(SystemExit, match="0 replays for 1"):
        look.check_replay(missing)


def test_box_sig_dep_from_the_transit_sums():
    transits = [
        transit(0, 0.010),
        transit(2, 0.010),
        transit(1, 0.012),
        transit(3, 0.012, rubble=0.5),
    ]
    judged = {"metrics": METRICS, "transits": transits}
    err = np.sqrt(0.01**2 / 20 + 0.001**2 / 2)
    assert look.box_sig_dep(judged) == pytest.approx(0.002 / np.sqrt(2 * err**2))
    whole = np.sqrt(err**2 + 0.01**2 / 10 + 0.001**2)
    assert look.box_sig_dep(judged, 0.9) == pytest.approx(0.002 / whole)
    assert np.isnan(look.box_sig_dep({"metrics": METRICS, "transits": transits[:2]}))


def test_deviations_against_the_whole_transits():
    transits = [transit(0, 0.010), transit(1, 0.010), transit(2, 0.012, rubble=0.4)]
    out = look.deviations({"metrics": METRICS, "transits": transits})
    err = np.sqrt(0.01**2 / 10 + 0.001**2)
    assert [round(r, 6) for r, _, _ in out] == [1.0, 1.0, 0.4]
    assert out[2][1] == pytest.approx(0.002 / err)
    assert out[2][2] == pytest.approx(0.2)
    assert look.deviations({"metrics": METRICS, "transits": transits[1:]}) == []


def test_cut_short_allows_one_cadence_of_rounding():
    duration = 0.1  # 72 two-minute cadences
    assert not look.cut_short({"n_in": 71, "exposure_min": 2.0}, duration)
    assert look.cut_short({"n_in": 70, "exposure_min": 2.0}, duration)
    assert not look.cut_short({"n_in": 4, "exposure_min": 30.0}, duration)


def judged_record() -> dict:
    """A judgement whose metrics agree with its transit records at rubble 0.75."""
    transits = [transit(0, 0.010), transit(1, 0.010), transit(2, 0.012, rubble=0.5)]
    judged = {"metrics": dict(METRICS), "transits": transits, "outcome": "pass"}
    m = judged["metrics"]
    m["sig_dep"] = look.box_sig_dep(judged)
    m["new_N_transit"], m["new_MES"] = look.recounted(m, transits, 0.75)
    return judged


def records(judged: dict) -> dict:
    return {"injections": [{"tic": 1, "base": judged}], "controls": [], "binaries": []}


def test_check_records_stops_on_each_mismatch(monkeypatch):
    monkeypatch.setattr(look, "recomputed", lambda judged, thresholds, rubble: "pass")
    look.check_records(records(judged_record()), {}, 0.75)
    good = judged_record()["metrics"]
    for field, value, message in (
        ("sig_dep", good["sig_dep"] * (1 + 1e-4), "sig_dep"),
        ("sig_dep", np.nan, "sig_dep"),
        ("new_N_transit", good["new_N_transit"] + 1, "recount differs"),
        ("new_N_transit", good["new_N_transit"] - 1, "recount differs"),
        ("new_MES", good["new_MES"] * (1 + 1e-6), "recount differs"),
        ("new_MES", np.nan, "recount differs"),
    ):
        judged = judged_record()
        judged["metrics"][field] = value
        with pytest.raises(SystemExit, match=message):
            look.check_records(records(judged), {}, 0.75)
    judged = judged_record()
    judged["outcome"] = "fail"
    with pytest.raises(SystemExit, match="another verdict"):
        look.check_records(records(judged), {}, 0.75)


def test_check_records_allows_rounding_and_a_shared_nan(monkeypatch):
    monkeypatch.setattr(look, "recomputed", lambda judged, thresholds, rubble: "pass")
    judged = judged_record()
    judged["metrics"]["sig_dep"] *= 1 + 1e-8
    judged["metrics"]["new_MES"] *= 1 + 1e-12
    look.check_records(records(judged), {}, 0.75)
    one_parity = judged_record()
    one_parity["transits"] = [t for t in one_parity["transits"] if t["odd"]]
    one_parity["metrics"]["sig_dep"] = np.nan
    n, mes = look.recounted(one_parity["metrics"], one_parity["transits"], 0.75)
    one_parity["metrics"]["new_N_transit"], one_parity["metrics"]["new_MES"] = n, mes
    look.check_records(records(one_parity), {}, 0.75)
    one_parity["metrics"]["sig_dep"] = 1.0
    with pytest.raises(SystemExit, match="sig_dep"):
        look.check_records(records(one_parity), {}, 0.75)


def test_check_records_covers_every_group_and_width(monkeypatch):
    monkeypatch.setattr(look, "recomputed", lambda judged, thresholds, rubble: "pass")
    for group in ("injections", "controls", "binaries"):
        for key in ("base", "hold 1"):
            bad = judged_record()
            bad["metrics"]["sig_dep"] *= 2
            raw = {"injections": [], "controls": [], "binaries": []}
            raw[group] = [{"tic": 1, "base": judged_record(), "hold 1": judged_record()}]
            raw[group][0][key] = bad
            with pytest.raises(SystemExit, match=f"{group} TIC 1 {key}"):
                look.check_records(raw, {}, 0.75)


def test_report_stops_under_another_leo_vetter(monkeypatch):
    monkeypatch.setattr(look, "metadata", SimpleNamespace(version=lambda name: "1.2.1"))
    with pytest.raises(SystemExit, match="1.2.1 is installed, not 1.2.0"):
        look.report({})


def test_wrapped_wraps_prose_and_items_only():
    prose = look.wrapped([("word " * 40).strip()])
    assert len(prose) == 2 and all(len(line) <= 120 and line[0] == "w" for line in prose)
    item = look.wrapped([("- " + "word " * 40).strip()])
    assert item[0].startswith("- ") and item[1].startswith("  word")
    assert all(len(line) <= 120 for line in item)
    kept = ["| " + "x | " * 60, "```python", "    " + "y" * 130, "```"]
    assert look.wrapped(kept) == kept
    with pytest.raises(SystemExit, match="markdown block"):
        look.wrapped(["a" * 119 + " - b"])
