import math

import numpy as np
import pytest
from synthetic import correlated_noise, make_lc

from tess_hunt.dips import (
    Dip,
    Pair,
    data_veto,
    epoch_depth,
    find_dips,
    group_dips,
    red_noise_factors,
    search_dips,
    shortest_period,
)
from tess_hunt.ephemeris import Ephemeris, ephemeris_match
from tess_hunt.search import central_duration

# Provisional until decision 0045: Task 4's draft [search] values where it gives them, the rest
# chosen with this module. The calibration sets them on injections and scrambled light curves.
CFG = {
    "engine": "dips",
    "bin_minutes": 30.0,
    "period_min_days": 40.0,
    "period_max_days": 300.0,
    "min_transits": 3,
    "durations_hours": [2.0, 3.0, 4.5, 6.0, 8.0, 10.0, 13.0, 16.0, 20.0],
    "duration_factor": 2.0,
    "step_fraction": 0.25,
    "dip_snr_min": 4.0,
    "min_coverage": 0.75,
    "timing_tolerance": 0.5,
    "depth_sigma": 2.5,
    "depth_tolerance": 0.1,
    "veto_sigma": 3.0,
    "red_noise_clip_sigma": 5.0,
    "max_submultiple": 30,
    "alias_min_days": 40.0,
    "refine_steps": 21,
    "max_signals": 3,
    "continue_sde": 9.0,
    "max_dips": 60,
}
DURATIONS = np.asarray(CFG["durations_hours"]) / 24.0
NOISE = 300.0  # ppm per 30-minute bin
SIX_HOURS = 0.25

# Spacings of 7 and 9 epochs share no factor, so of the periods from 40 d up only 70 d fits all three.
P70, T70 = 70.0, 1330.0
TIMES = tuple(T70 + P70 * m for m in (0, 7, 16))


@pytest.fixture
def cfg():
    return dict(CFG)


def never(dip):
    return False


def sector_of(t: float) -> int:
    """The synthetic sector (synthetic.sector_times) holding t at least half a day from any gap."""
    s = int((t - 1325.0) // 27.4) + 1
    x = t - (1325.0 + 27.4 * (s - 1))
    assert 0.5 < x < 12.5 or 14.5 < x < 26.5, f"BTJD {t} is near a gap"
    return s


def sectors_for(times) -> tuple[int, ...]:
    return tuple(sorted({sector_of(t) for t in times}))


def with_dips(lc, times, duration, depths):
    """Box dips at the given times only, unlike make_lc's periodic signals."""
    flux = lc.flux.copy()
    for t, depth in zip(times, np.broadcast_to(depths, len(times)), strict=True):
        flux[np.abs(lc.time - t) < 0.5 * duration] -= depth
    lc.flux = flux
    return lc


def found(signals, period, t0, duration):
    truth = Ephemeris(period, t0, duration)
    # search-v2's [match], which search-b1 copies.
    return [
        s for s in signals if ephemeris_match(s.ephemeris(), truth, (1.0,), 2.5, 2.0) is not None
    ]


def planet_70(seed=1):
    return make_lc(
        sectors=sectors_for(TIMES),
        noise_ppm=NOISE,
        signals=[(P70, T70, SIX_HOURS, 1500e-6)],
        seed=seed,
    )


def test_three_transits_past_40_days_make_one_signal(cfg):
    result = search_dips(planet_70(), 1.0, cfg, never)
    assert len(result.signals) == 1
    (signal,) = found(result.signals, P70, T70, SIX_HOURS)
    assert signal.n_transits == 3 and signal.rank == 1
    assert set(result.diagnostics) == {
        "n_dips",
        "n_dropped",
        "n_groups_tried",
        "n_vetoed",
        "n_shorter",
        "top_statistic",
        "budget_exhausted",
    }
    assert result.diagnostics["top_statistic"] == signal.sde


def test_a_single_dip_never_becomes_a_signal(cfg):
    lc = with_dips(make_lc(sectors=(1, 2, 3), noise_ppm=NOISE, seed=2), [1340.0], SIX_HOURS, 3e-3)
    # One dip per neighbourhood, however many boxes overlap it.
    assert len([d for d in find_dips(lc, DURATIONS, cfg) if abs(d.t - 1340.0) < 1.0]) == 1
    result = search_dips(lc, 1.0, cfg, never)
    assert result.signals == [] and result.pairs == []


MISMATCHED = 1100e-6


def pair_lc(depths, seed=3):
    times = (TIMES[0], TIMES[2])
    lc = make_lc(sectors=sectors_for(times), noise_ppm=NOISE, seed=seed)
    return with_dips(lc, times, SIX_HOURS, depths)


def test_a_pair_is_listed_and_never_a_signal(cfg):
    result = search_dips(pair_lc(1500e-6), 1.0, cfg, never)
    assert result.signals == []
    (pair,) = result.pairs
    assert np.min(np.abs(np.array(pair.aliases) - P70)) < 0.05


def test_a_pair_with_no_surviving_alias_is_not_listed(cfg):
    # 82 d apart, so the aliases are 82 d and 41 d. 1372 and 1495 are the 41 d alias's other
    # epochs and 1495 the 82 d alias's, all on flat data.
    times, flat = (1331.0, 1413.0), (1372.0, 1495.0)
    lc = make_lc(sectors=sectors_for(times + flat), noise_ppm=NOISE, seed=4)
    assert search_dips(with_dips(lc, times, SIX_HOURS, 1500e-6), 1.0, cfg, never).pairs == []
    alone = make_lc(sectors=sectors_for(times), noise_ppm=NOISE, seed=4)
    (pair,) = search_dips(with_dips(alone, times, SIX_HOURS, 1500e-6), 1.0, cfg, never).pairs
    assert np.allclose(sorted(pair.aliases), [41.0, 82.0], atol=0.05)


def test_a_pair_of_mismatched_depths_is_not_listed(cfg):
    lc = pair_lc((1500e-6, MISMATCHED))
    (d1, e1, _), (d2, e2, _) = (epoch_depth(lc, t, SIX_HOURS, cfg) for t in (TIMES[0], TIMES[2]))
    # 3 sigma in the comparison's own sigma, the depth tolerance included.
    sigma = math.hypot(e1, e2, cfg["depth_tolerance"] * 0.5 * (d1 + d2))
    assert 2.8 < (d1 - d2) / sigma < 3.5
    assert search_dips(lc, 1.0, cfg, never).pairs == []


def test_a_pairs_statistic_is_its_dips_combined_depth_over_error():
    a = Dip(1330.0, 0.25, 1200e-6, 200e-6, 6.0, 1, 1.0)
    b = Dip(2450.0, 0.25, 900e-6, 300e-6, 3.0, 42, 1.0)
    w = np.array([1 / 200e-6**2, 1 / 300e-6**2])
    depth = (w @ [1200e-6, 900e-6]) / w.sum()
    assert math.isclose(Pair((a, b), (70.0,)).statistic, depth * math.sqrt(w.sum()))


def test_a_period_that_predicts_a_dip_on_flat_data_is_vetoed(cfg):
    flat = T70 + P70 * 3
    lc = make_lc(sectors=sectors_for((*TIMES, flat)), noise_ppm=NOISE, seed=5)
    lc = with_dips(lc, TIMES, SIX_HOURS, 1500e-6)
    result = search_dips(lc, 1.0, cfg, never)
    assert result.signals == [] and result.diagnostics["n_vetoed"] == 1
    # Without the flat sector the same dips group, and that group's veto names the flat epoch.
    alone = with_dips(
        make_lc(sectors=sectors_for(TIMES), noise_ppm=NOISE, seed=5), TIMES, SIX_HOURS, 1500e-6
    )
    (group,) = search_dips(alone, 1.0, cfg, never).groups
    assert data_veto(group, alone, cfg) is None
    assert data_veto(group, lc, cfg).startswith("epoch 3 ")


def test_a_short_period_signal_makes_no_group_at_its_multiples(cfg):
    lc = make_lc(
        sectors=tuple(range(1, 14)),
        noise_ppm=NOISE,
        signals=[(10.0, 1326.0, 0.125, 1500e-6)],
        seed=6,
    )
    result = search_dips(lc, 1.0, cfg, never)
    assert result.signals == []
    assert result.diagnostics["n_shorter"] > 0


P2X, HALF = 69.88, 34.94


def test_the_longer_period_wins_when_the_half_period_epochs_are_flat(cfg):
    transits = tuple(1330.0 + P2X * m for m in (0, 7, 15))
    odd = tuple(1330.0 + HALF * m for m in (7, 15))
    sectors = sectors_for(transits + odd)
    lc = make_lc(
        sectors=sectors, noise_ppm=NOISE, signals=[(P2X, 1330.0, SIX_HOURS, 1500e-6)], seed=7
    )
    result = search_dips(lc, 1.0, cfg, never)
    (signal,) = result.signals
    assert found([signal], P2X, 1330.0, SIX_HOURS) and signal.n_transits == 3
    # Had the odd epochs dipped as deep, the group would have been the half period's multiple.
    half = make_lc(
        sectors=sectors, noise_ppm=NOISE, signals=[(HALF, 1330.0, SIX_HOURS, 1500e-6)], seed=7
    )
    assert shortest_period(result.groups[0], lc, cfg) is None
    assert shortest_period(result.groups[0], half, cfg).startswith("P/2 ")


def three_dips(depths, seed=8):
    lc = make_lc(sectors=sectors_for(TIMES), noise_ppm=NOISE, seed=seed)
    return with_dips(lc, TIMES, SIX_HOURS, depths)


def test_dips_of_mismatched_depth_do_not_group(cfg):
    assert search_dips(three_dips((1500e-6, 1500e-6, 4500e-6)), 1.0, cfg, never).signals == []
    assert len(search_dips(three_dips(1500e-6), 1.0, cfg, never).signals) == 1


def test_a_partial_box_is_neither_a_dip_nor_a_veto(cfg):
    # Sector 8's data end at this epoch, so half of a 6 h box there is on data.
    edge = T70 + P70 * 3
    sectors = sectors_for((*TIMES, edge))

    def cut(lc):
        return lc.select(~((lc.sector == sector_of(edge)) & (lc.time >= edge)))

    lone = cut(
        with_dips(make_lc(sectors=sectors, noise_ppm=NOISE, seed=9), [edge], SIX_HOURS, 1500e-6)
    )
    assert epoch_depth(lone, edge, SIX_HOURS, cfg) is None
    assert all(d.coverage >= cfg["min_coverage"] for d in find_dips(lone, DURATIONS, cfg))
    # Flat there, it can't veto the period, as covered flat data does in the veto test above.
    flat = cut(
        with_dips(make_lc(sectors=sectors, noise_ppm=NOISE, seed=9), TIMES, SIX_HOURS, 1500e-6)
    )
    result = search_dips(flat, 1.0, cfg, never)
    assert result.diagnostics["n_vetoed"] == 0 and found(result.signals, P70, T70, SIX_HOURS)
    # Holding half a transit, it doesn't count as one.
    lc = make_lc(sectors=sectors, noise_ppm=NOISE, seed=9)
    dipped = cut(with_dips(lc, (*TIMES, edge), SIX_HOURS, 1500e-6))
    (signal,) = found(search_dips(dipped, 1.0, cfg, never).signals, P70, T70, SIX_HOURS)
    assert signal.n_transits == 3


def test_a_box_longer_than_the_star_allows_is_not_tried(cfg):
    period, t0, twenty = 45.0, 1330.5, 20.0 / 24.0
    times = tuple(t0 + period * m for m in (0, 5, 12))
    lc = make_lc(
        sectors=sectors_for(times),
        noise_ppm=NOISE,
        signals=[(period, t0, twenty, 1500e-6)],
        seed=10,
    )
    dips = find_dips(lc, DURATIONS, cfg)
    dense = group_dips(dips, lc, 5.0, cfg)
    assert all(
        g.duration <= cfg["duration_factor"] * central_duration(g.period, 5.0) for g in dense
    )
    # A star of a quarter solar density allows boxes the dense one can't, and the planet takes one.
    (sparse, *_) = group_dips(dips, lc, 0.25, cfg)
    assert abs(sparse.period - period) < 0.1
    assert sparse.duration > cfg["duration_factor"] * central_duration(sparse.period, 5.0)


P60, T60, P110, T110 = 60.0, 1335.0, 110.0, 1347.0
EIGHT_HOURS = 8.0 / 24.0


def two_planets():
    times = tuple(T60 + P60 * m for m in (0, 5, 13)) + tuple(T110 + P110 * m for m in (0, 3, 8))
    # Flat data half a 110 d period after its first transit rule out 55 d, which the same dips fit.
    times += (T110 + 0.5 * P110,)
    return make_lc(
        sectors=sectors_for(times),
        noise_ppm=NOISE,
        signals=[(P60, T60, SIX_HOURS, 1500e-6), (P110, T110, EIGHT_HOURS, 2500e-6)],
        seed=11,
    )


def test_ranks_mask_each_emitted_groups_dips(cfg):
    result = search_dips(two_planets(), 1.0, cfg, never)
    assert [s.rank for s in result.signals[:2]] == [1, 2]
    assert found(result.signals[:2], P60, T60, SIX_HOURS)
    assert found(result.signals[:2], P110, T110, EIGHT_HOURS)
    first, second = result.groups[:2]
    assert not set(first.dips) & set(second.dips)


def test_each_signal_comes_with_its_group(cfg):
    result = search_dips(two_planets(), 1.0, cfg, never)
    assert len(result.groups) == len(result.signals) >= 2
    for s, g in zip(result.signals, result.groups, strict=True):
        assert (s.period, s.t0, s.duration, s.depth, s.sde, s.n_transits) == (
            g.period,
            g.t0,
            g.duration,
            g.depth,
            g.statistic,
            len(g.dips),
        )
        assert math.isclose(s.depth_snr, g.depth / g.depth_err)


def test_dropped_dips_never_group(cfg):
    result = search_dips(planet_70(), 1.0, cfg, lambda dip: abs(dip.t - TIMES[1]) < 0.5)
    assert result.signals == [] and result.diagnostics["n_dropped"] == 1


def test_red_noise_factors_see_correlated_noise(cfg):
    clip = cfg["red_noise_clip_sigma"]
    white = make_lc(sectors=(1, 2), noise_ppm=NOISE, seed=12)
    red = make_lc(sectors=(1, 2), noise_ppm=NOISE, seed=12)
    red.flux = red.flux + correlated_noise(red, NOISE, 6.0, seed=13)
    for factors in red_noise_factors(white, DURATIONS, clip).values():
        assert np.all(factors >= 1.0) and np.all(factors < 1.4)
    for factors in red_noise_factors(red, DURATIONS, clip).values():
        assert factors[3] > 1.5


def test_a_long_strong_dip_keeps_its_white_noise_snr(cfg):
    twenty = 20.0 / 24.0
    lc = with_dips(make_lc(sectors=(1, 2, 3), noise_ppm=NOISE, seed=14), [1340.0], twenty, 1.5e-3)
    (dip,) = [d for d in find_dips(lc, DURATIONS, cfg) if abs(d.t - 1340.0) < 0.5]
    bins = dip.coverage * dip.duration * 1440.0 / cfg["bin_minutes"]
    white = dip.depth / (NOISE * 1e-6 / math.sqrt(bins))
    assert dip.duration in (16.0 / 24.0, twenty) and abs(dip.snr - white) / white < 0.15
    # Counting the dip's own bin mean, as no clip does, inflates its error several times over.
    depth, err, _ = epoch_depth(lc, dip.t, dip.duration, {**cfg, "red_noise_clip_sigma": math.inf})
    assert depth / err < 0.5 * white


def test_a_deep_outlier_leaves_the_statistic(cfg):
    deep = T70 + P70 * 3
    lc = make_lc(sectors=sectors_for((*TIMES, deep)), noise_ppm=NOISE, seed=15)
    lc = with_dips(lc, (*TIMES, deep), SIX_HOURS, (1500e-6, 1500e-6, 1500e-6, 6000e-6))
    three = lc.select(lc.sector != sector_of(deep))
    (signal,) = search_dips(lc, 1.0, cfg, never).signals
    (alone,) = search_dips(three, 1.0, cfg, never).signals
    assert signal.n_transits == alone.n_transits == 3
    assert math.isclose(signal.sde, alone.sde, rel_tol=1e-9)


T50 = 1326.0


def test_a_multiple_gives_way_to_its_shorter_period_group(cfg):
    lc = make_lc(
        sectors=sectors_for(tuple(T50 + 50.0 * m for m in (0, 2, 4, 5))),
        noise_ppm=NOISE,
        signals=[(50.0, T50, SIX_HOURS, 1500e-6)],
        seed=16,
    )
    result = search_dips(lc, 1.0, cfg, never)
    # Epochs 0, 2 and 4 fit 100 d too, until epoch 5's transit shows the half period.
    (signal,) = result.signals
    assert found([signal], 50.0, T50, SIX_HOURS) and signal.n_transits == 4
    assert result.diagnostics["n_shorter"] >= 1


def test_a_depth_tolerance_that_would_stop_every_veto_is_refused(cfg):
    with pytest.raises(ValueError, match="1/veto_sigma"):
        search_dips(planet_70(), 1.0, {**cfg, "depth_tolerance": 0.34}, never)
