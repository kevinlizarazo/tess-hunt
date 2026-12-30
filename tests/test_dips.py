import math

import numpy as np
import pytest
from synthetic import correlated_noise, make_lc

from tess_hunt.dips import (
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
    "iter_mask_width": 2.0,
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


def pair_lc(depths, seed=3, noise=NOISE):
    times = (TIMES[0], TIMES[2])
    lc = make_lc(sectors=sectors_for(times), noise_ppm=noise, seed=seed)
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
    # 1,500 and 1,105 ppm are 3 sigma apart in the comparison's own sigma, the depth tolerance's
    # 10% included. At 50 ppm a bin the noise moves that by about 0.15 sigma, so any draw is 3 sigma.
    lc = pair_lc((1500e-6, 1105e-6), noise=50.0)
    (d1, e1, _), (d2, e2, _) = (epoch_depth(lc, t, SIX_HOURS, cfg) for t in (TIMES[0], TIMES[2]))
    sigma = math.hypot(e1, e2, cfg["depth_tolerance"] * 0.5 * (d1 + d2))
    assert 2.6 < (d1 - d2) / sigma < 3.4
    assert search_dips(lc, 1.0, cfg, never).pairs == []
    assert len(search_dips(pair_lc(1500e-6, noise=50.0), 1.0, cfg, never).pairs) == 1


def test_a_pairs_statistic_is_measured_at_its_common_width(cfg):
    lc = pair_lc(1500e-6)
    (pair,) = search_dips(lc, 1.0, cfg, never).pairs
    best, common = -math.inf, None
    for width in DURATIONS:
        measured = [epoch_depth(lc, d.t, width, cfg) for d in pair.dips]
        if None not in measured:
            w = np.array([1.0 / e**2 for _, e, _ in measured])
            snr = sum(w * [d for d, _, _ in measured]) / math.sqrt(w.sum())
            if snr > best:
                best, common = snr, width
    assert math.isclose(pair.statistic, best, rel_tol=1e-9)
    # The pair carries that width as its duration.
    assert pair.duration == common == SIX_HOURS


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


@pytest.mark.parametrize("period", [3.0, 5.0])
def test_a_short_period_train_makes_no_group_at_its_prime_multiples(cfg, period):
    # 31 x 3 d and 31 x 5 d lie past max_submultiple; only the dips' own spacing reveals them.
    lc = make_lc(
        sectors=tuple(range(1, 14)),
        noise_ppm=NOISE,
        signals=[(period, 1326.0, 0.125, 2000e-6)],
        seed=17,
    )
    assert search_dips(lc, 1.0, cfg, never).signals == []


def test_an_unrelated_dip_near_a_member_leaves_the_period_alone(cfg):
    # One deep dip 35 d before a transit sits on the 35 d train through the members, but flat data
    # at 2485, an odd 35 d epoch past the last transit, show 70 d is no multiple of 35 d.
    stray, flat = TIMES[1] - 35.0, TIMES[2] + 35.0
    lc = make_lc(
        sectors=sectors_for((*TIMES, stray, flat)),
        noise_ppm=NOISE,
        signals=[(P70, T70, SIX_HOURS, 1500e-6)],
        seed=1,
    )
    result = search_dips(with_dips(lc, [stray], SIX_HOURS, 1500e-6), 1.0, cfg, never)
    assert found(result.signals, P70, T70, SIX_HOURS)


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
    # The half on data is found, by a box that is itself on data, counted here from the cadences.
    near = [d for d in find_dips(lone, DURATIONS, cfg) if abs(d.t - edge) < 0.5]
    assert near
    for d in near:
        on_data = np.sum(np.abs(lone.time - d.t) < 0.5 * d.duration) / (d.duration * 48.0)
        assert on_data >= cfg["min_coverage"]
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
    assert dense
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


def test_ranks_mask_each_emitted_groups_transits(cfg):
    # A shallow 70 d planet's transit at 1820 is the only other covered epoch of the 100 d alias of
    # a deeper pair (1620, 1720). Masked once the planet is emitted, it can't veto that alias.
    pair = (1620.0, 1720.0)
    lc = make_lc(
        sectors=sectors_for((*TIMES, *pair)),
        noise_ppm=NOISE,
        signals=[(P70, T70, SIX_HOURS, 700e-6)],
        seed=18,
    )
    result = search_dips(with_dips(lc, pair, SIX_HOURS, 1500e-6), 1.0, cfg, never)
    assert found(result.signals, P70, T70, SIX_HOURS)
    (listed,) = [p for p in result.pairs if abs(p.dips[0].t - pair[0]) < 0.2]
    # Box centres sit on a grid of a quarter box, so the gap is 100 d to within about 0.1 d.
    assert any(abs(a - 100.0) < 0.25 for a in listed.aliases)


def test_dropped_dips_never_group(cfg):
    result = search_dips(planet_70(), 1.0, cfg, lambda dip: abs(dip.t - TIMES[1]) < 0.5)
    assert result.signals == [] and result.diagnostics["n_dropped"] == 1


def test_a_dropped_dips_box_leaves_the_data(cfg):
    # Four equal transits; the fourth dropped counts no more than if its sector were gone.
    fourth = T70 + P70 * 3
    lc = make_lc(
        sectors=sectors_for((*TIMES, fourth)),
        noise_ppm=NOISE,
        signals=[(P70, T70, SIX_HOURS, 1500e-6)],
        seed=19,
    )
    result = search_dips(lc, 1.0, cfg, lambda dip: abs(dip.t - fourth) < 0.5)
    (alone,) = search_dips(lc.select(lc.sector != sector_of(fourth)), 1.0, cfg, never).signals
    (signal,) = result.signals
    assert result.diagnostics["n_dropped"] == 1 and signal.n_transits == 3
    assert math.isclose(signal.sde, alone.sde, rel_tol=1e-9)


def test_the_period_is_the_shortest_the_data_allow(cfg):
    # No 55 d epoch between the 110 d planet's transits is observed, so 55 d stands, with 110 d
    # as its alias.
    lc = make_lc(
        sectors=sectors_for(tuple(T110 + P110 * m for m in (0, 3, 8))),
        noise_ppm=NOISE,
        signals=[(P110, T110, SIX_HOURS, 1500e-6)],
        seed=20,
    )
    result = search_dips(lc, 1.0, cfg, never)
    (signal,) = found(result.signals, P110 / 2, T110, SIX_HOURS)
    (group,) = [g for g in result.groups if g.period == signal.period]
    assert any(abs(a - P110) < 0.5 for a in group.aliases)


def test_red_noise_factors_see_correlated_noise(cfg):
    clip = cfg["red_noise_clip_sigma"]
    white = make_lc(sectors=(1, 2), noise_ppm=NOISE, seed=12)
    red = make_lc(sectors=(1, 2), noise_ppm=NOISE, seed=12)
    red.flux = red.flux + correlated_noise(red, NOISE, 6.0, seed=13)
    for factors in red_noise_factors(white, DURATIONS, clip).values():
        assert np.all(factors >= 1.0) and np.all(factors < 1.4)
    for factors in red_noise_factors(red, DURATIONS, clip).values():
        assert factors[3] > 1.5


def test_a_constant_sector_skips_the_clip(cfg):
    clip = cfg["red_noise_clip_sigma"]
    lc = make_lc(sectors=(1,), noise_ppm=NOISE, seed=21)
    lc.flux = np.ones(len(lc.time))
    assert np.all(red_noise_factors(lc, DURATIONS, clip)[1] == 1.0)
    # With every other bin mean the same, the robust scale is 0 and nothing is clipped, so the
    # dip's own bin means raise the factor.
    lc = with_dips(lc, [1340.0], SIX_HOURS, 3000e-6)
    assert red_noise_factors(lc, DURATIONS, clip)[1][3] > 1.5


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


def short_red_sector(seed=30):
    """One sector of correlated noise cut to 16 days: enough bins for decision 0006's floors at
    every trial width but the widest, as a quarter of the star-sectors in Task 5's first trial."""
    lc = make_lc(sectors=(1,), noise_ppm=NOISE, seed=seed)
    lc.flux = lc.flux + correlated_noise(lc, NOISE, 6.0, seed=seed + 100)
    return lc.select(lc.time < 1341.0)


def test_a_width_too_wide_to_measure_takes_the_largest_narrower_factor(cfg):
    clip = cfg["red_noise_clip_sigma"]
    lc = short_red_sector()
    alone = np.array([red_noise_factors(lc, [w], clip)[1][0] for w in DURATIONS])
    # Alone, every narrower width measures the correlated noise, and the widest, which can't be
    # measured, has nothing narrower to take a factor from.
    assert np.all(alone[:-1] > 1.5) and alone[-1] == 1.0
    factors = red_noise_factors(lc, DURATIONS, clip)[1]
    assert np.array_equal(factors[:-1], alone[:-1])
    assert factors[-1] == alone[:-1].max() > 2.5
    # Here the largest narrower factor is also the nearest (16 h); without 16 h it isn't, which
    # tells the largest from the last measured.
    rest = np.delete(alone, 7)[:-1]
    assert rest.argmax() != len(rest) - 1
    assert red_noise_factors(lc, np.delete(DURATIONS, 7), clip)[1][-1] == rest.max()


def test_a_sector_measured_at_no_width_gets_one_at_every_width(cfg):
    lc = make_lc(sectors=(1, 2), noise_ppm=NOISE, seed=31)
    lc.flux = lc.flux + correlated_noise(lc, NOISE, 6.0, seed=131)
    # A day and a half of sector 2 holds 18 two-hour bins, too few for decision 0006's floors.
    lc = lc.select((lc.sector == 1) | (lc.time < 1353.9))
    factors = red_noise_factors(lc, DURATIONS, cfg["red_noise_clip_sigma"])
    assert np.all(factors[2] == 1.0)
    # Sector 1 measures the same noise, and its factors don't reach sector 2.
    assert np.all(factors[1] > 1.5)


def test_widths_out_of_order_get_the_same_factors(cfg):
    clip = cfg["red_noise_clip_sigma"]
    lc = short_red_sector()
    # The widest first, so a carry taken in the order given would find nothing narrower.
    order = np.array([8, 2, 5, 0, 7, 3, 6, 1, 4])
    shuffled = red_noise_factors(lc, DURATIONS[order], clip)[1]
    assert np.array_equal(shuffled, red_noise_factors(lc, DURATIONS, clip)[1][order])


def test_a_box_too_wide_to_measure_carries_the_narrower_factor_into_its_error(cfg):
    lc = short_red_sector()
    carried = red_noise_factors(lc, DURATIONS, cfg["red_noise_clip_sigma"])[1][-1]
    assert carried > 2.5
    t = 1330.01
    # epoch_depth measures one box at one width, so the search's narrower trial durations must
    # supply the factor; 19 h, between two of them and too wide to measure here too, takes theirs.
    for width in (DURATIONS[-1], 19.0 / 24.0):
        _, err, _ = epoch_depth(lc, t, width, cfg)
        n = np.sum((lc.time >= t - 0.5 * width) & (lc.time < t + 0.5 * width))
        assert math.isclose(err, NOISE * 1e-6 / math.sqrt(n) * carried, rel_tol=1e-9)


def test_a_six_hour_transit_stays_six_hours_where_twenty_hour_bins_are_too_few(cfg):
    # Task 5's first trial found such transits, 9,400 ppm deep among them, as 20-h boxes hours
    # off, the 20-h error lacking the sector's red noise.
    t = 1331.0
    lc = with_dips(short_red_sector(), [t], SIX_HOURS, 9400e-6)
    (dip,) = [d for d in find_dips(lc, DURATIONS, cfg) if abs(d.t - t) < 0.5]
    assert 4.5 / 24.0 <= dip.duration <= 8.0 / 24.0 and abs(dip.t - t) < 1.0 / 24.0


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
