"""Slice B's search on one star (decision 0044): single dips first, then sets of three or more that
fall on one period from 40 days up. Every function reads a detrended light curve binned to
cfg["bin_minutes"], and every depth error carries its sector's red-noise factor at the box's width."""

import math
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

import numpy as np

from tess_hunt.ephemeris import Ephemeris, in_transit
from tess_hunt.lightcurve import LightCurve
from tess_hunt.search import Signal, central_duration

# Decision 0006's bins, as vet-v3's [red_noise] sets them.
MIN_BINS = 20
KEPT_BIN_FRACTION = 0.8
MIN_CADENCES_PER_BIN = 3.0


@dataclass(frozen=True)
class Dip:
    t: float  # BTJD, the box's centre
    duration: float
    depth: float
    err: float
    snr: float
    sector: int
    coverage: float  # share of the box's bins on data


@dataclass(frozen=True)
class Group:
    dips: tuple[Dip, ...]
    period: float
    t0: float
    duration: float
    depth: float
    depth_err: float
    statistic: float
    # Longer periods the same dips fit that the data don't rule out either, shortest first.
    aliases: tuple[float, ...] = ()


@dataclass(frozen=True)
class Pair:
    dips: tuple[Dip, Dip]
    aliases: tuple[float, ...]
    # The two dips' inverse-variance combined depth over its error, at their common width, on the
    # light curve the pair's agreement and vetoes read.
    statistic: float
    duration: float  # that common width, which the aliases' vetoes and duration bound use too


@dataclass
class DipResult:
    signals: list[Signal]
    pairs: list[Pair]
    diagnostics: dict
    groups: list[Group]  # the emitted groups, in the order of signals


def _beta(
    time: np.ndarray, flux: np.ndarray, err: np.ndarray, width: float, clip: float
) -> float | None:
    """The factor at one width, or None when the sector has too few bins there to measure one."""
    index = np.floor((time - time.min()) / width).astype(int)
    counts = np.bincount(index)
    kept = counts >= KEPT_BIN_FRACTION * counts.max()
    if counts[counts > 0].mean() < MIN_CADENCES_PER_BIN or kept.sum() < MIN_BINS:
        return None
    means = np.bincount(index, weights=flux)[kept] / counts[kept]
    off = np.abs(means - np.median(means))
    scale = 1.4826 * np.median(off)
    if scale > 0:
        means = means[off <= clip * scale]
    white = np.median(err) / np.sqrt(np.median(counts[kept]))
    return max(1.0, float(np.std(means, ddof=1) / white))


def red_noise_factors(
    lc: LightCurve, widths: np.ndarray, clip_sigma: float
) -> dict[int, np.ndarray]:
    """Each sector's red-noise factor at each box width (days), in the order of widths: decision
    0006's scatter of bin means over what white noise gives, leaving out bin means more than
    clip_sigma robust standard deviations (1.4826 times the median absolute deviation) from their
    median; never below 1. A width with too few bins for 0006's floors takes the largest factor the
    sector measured at a narrower one of widths, or 1 when it measured none.

    0006 leaves the signal under test out; a dip search has no ephemeris, and counting a dip's own
    bin let a strong dip inflate its own error several times over. checks.photometry.red_noise_beta
    can't take the clipped means, and removing an outlying bin's cadences would shift every bin it
    starts from the earliest cadence, so the few lines are here."""
    widths = np.atleast_1d(np.asarray(widths, dtype=float))
    out = {}
    for sector in np.unique(lc.sector):
        m = lc.sector == sector
        factors = np.empty(len(widths))
        # Red noise grows with timescale, so a narrower width's factor is a lower bound, where 1
        # would assert white noise the data never showed.
        largest = 1.0
        for i in np.argsort(widths, kind="stable"):
            beta = _beta(lc.time[m], lc.flux[m], lc.flux_err[m], widths[i], clip_sigma)
            if beta is not None:
                largest = max(largest, beta)
            factors[i] = largest if beta is None else beta
        out[int(sector)] = factors
    return out


def _apart(depth, err, ref: float, ref_err: float, tolerance: float):
    """How many standard errors depth lies above ref, with tolerance x ref added in quadrature for
    what box timing and duration mismatch do to a depth."""
    return (depth - ref) / np.sqrt(err**2 + ref_err**2 + (tolerance * ref) ** 2)


def _check(cfg: Mapping) -> None:
    # At depth_tolerance x veto_sigma >= 1, flat data could never be veto_sigma below a strong group.
    if cfg["depth_tolerance"] * cfg["veto_sigma"] >= 1.0:
        raise ValueError(
            f"depth_tolerance {cfg['depth_tolerance']:g} must be below 1/veto_sigma "
            f"({1.0 / cfg['veto_sigma']:.3f}), or flat data could never veto a strong group"
        )


class _Boxes:
    """Box depths on a light curve sorted by time, from cumulative sums whose weights fold in each
    sector's red-noise factor at the box's width."""

    def __init__(self, lc: LightCurve, cfg: Mapping):
        self.lc = lc.select(np.argsort(lc.time, kind="stable"))
        self.bin_days = cfg["bin_minutes"] / 1440.0
        self.clip_sigma = cfg["red_noise_clip_sigma"]
        self.ladder = trial_durations(cfg)
        self.ladder_factors: dict[int, np.ndarray] | None = None
        self.sums: dict[float, tuple[np.ndarray, np.ndarray]] = {}

    @property
    def span(self) -> tuple[float, float]:
        return float(self.lc.time[0]), float(self.lc.time[-1])

    def _factors(self, width: float) -> dict[int, float]:
        """Each sector's red-noise factor at width, carried from the trial durations narrower than
        it: measured alone, a width too wide for the sector has nothing narrower to take one from,
        and a box's error must not depend on which widths were measured first."""
        if width not in self.ladder:
            widths = np.r_[self.ladder[self.ladder < width], width]
            return {
                s: float(f[-1])
                for s, f in red_noise_factors(self.lc, widths, self.clip_sigma).items()
            }
        if self.ladder_factors is None:
            self.ladder_factors = red_noise_factors(self.lc, self.ladder, self.clip_sigma)
        i = int(np.searchsorted(self.ladder, width))
        return {s: float(f[i]) for s, f in self.ladder_factors.items()}

    def _cumulative(self, width: float) -> tuple[np.ndarray, np.ndarray]:
        if width not in self.sums:
            scale = np.ones(len(self.lc.time))
            for sector, beta in self._factors(width).items():
                scale[self.lc.sector == sector] = beta
            w = 1.0 / (self.lc.flux_err * scale) ** 2
            # Summing 1 - flux, not flux, keeps the depth's precision when the sums grow large.
            self.sums[width] = (
                np.r_[0.0, np.cumsum(w)],
                np.r_[0.0, np.cumsum(w * (1.0 - self.lc.flux))],
            )
        return self.sums[width]

    def measure(self, centres, width: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Depth, error and coverage of boxes [centre - width/2, centre + width/2)."""
        centres = np.asarray(centres, dtype=float)
        sw, swd = self._cumulative(float(width))
        lo = np.searchsorted(self.lc.time, centres - 0.5 * width)
        hi = np.searchsorted(self.lc.time, centres + 0.5 * width)
        weight = sw[hi] - sw[lo]
        with np.errstate(divide="ignore", invalid="ignore"):
            depth = (swd[hi] - swd[lo]) / weight
            err = 1.0 / np.sqrt(weight)
        coverage = np.minimum(1.0, (hi - lo) * self.bin_days / width)
        return depth, err, coverage


def trial_durations(cfg: Mapping) -> np.ndarray:
    """The search's box widths in days, ascending."""
    return np.sort(np.asarray(cfg["durations_hours"], dtype=float) / 24.0)


def epoch_depth(
    lc: LightCurve, t: float, duration: float, cfg: Mapping
) -> tuple[float, float, float] | None:
    """Depth, error and coverage of a box at t; None when too little of it is on data."""
    depth, err, coverage = _Boxes(lc, cfg).measure([t], duration)
    if coverage[0] < cfg["min_coverage"]:
        return None
    return float(depth[0]), float(err[0]), float(coverage[0])


def find_dips(lc: LightCurve, durations: np.ndarray, cfg: Mapping) -> list[Dip]:
    """Boxes of each duration slid over each sector. A box at or above the floor with enough of its
    bins on data is a dip when it enters no stronger dip's neighbourhood, a full width either side
    of that dip's centre, and no stronger dip enters its own; so a transit's wing or tail leaves no
    second dip beside it. Sorted by time."""
    if len(lc.time) == 0:
        return []
    boxes = _Boxes(lc, cfg)
    durations = np.sort(np.asarray(durations, dtype=float))
    candidates = []
    for sector in np.unique(boxes.lc.sector):
        t = boxes.lc.time[boxes.lc.sector == sector]
        for width in durations:
            centres = np.arange(t[0], t[-1] + 1e-9, cfg["step_fraction"] * width)
            depth, err, coverage = boxes.measure(centres, width)
            with np.errstate(invalid="ignore"):
                snr = depth / err
                keep = (coverage >= cfg["min_coverage"]) & (snr >= cfg["dip_snr_min"])
            candidates += [
                Dip(float(c), float(width), float(d), float(e), float(z), int(sector), float(v))
                for c, d, e, z, v in zip(
                    centres[keep], depth[keep], err[keep], snr[keep], coverage[keep], strict=True
                )
            ]
    kept_t, kept = [], []
    reach = 1.5 * durations[-1]
    for dip in sorted(candidates, key=lambda d: -d.snr):
        lo, hi = bisect_left(kept_t, dip.t - reach), bisect_right(kept_t, dip.t + reach)
        near = (
            abs(dip.t - k.t) < max(dip.duration, k.duration) + 0.5 * min(dip.duration, k.duration)
            for k in kept[lo:hi]
        )
        if any(near):
            continue
        i = bisect_left(kept_t, dip.t)
        kept_t.insert(i, dip.t)
        kept.insert(i, dip)
    return kept


def _fit(epochs, times) -> tuple[float, float]:
    """Least-squares period and epoch-0 time through (epoch, time) points."""
    m, x = np.asarray(epochs, dtype=float), np.asarray(times, dtype=float)
    period = float(np.sum((m - m.mean()) * (x - x.mean())) / np.sum((m - m.mean()) ** 2))
    return period, float(x.mean() - period * m.mean())


def _match(t: np.ndarray, period: float, t0: float, tolerance: float) -> dict[int, int]:
    """Epoch -> index of the dip nearest its predicted time, for dips within the tolerance."""
    m = np.rint((t - t0) / period).astype(int)
    off = np.abs(t - t0 - m * period)
    out: dict[int, int] = {}
    for k in np.flatnonzero(off <= tolerance)[np.argsort(off[off <= tolerance])]:
        out.setdefault(int(m[k]), int(k))
    return out


def _epochs(boxes: _Boxes, period: float, t0: float, width: float):
    """Every epoch of the ephemeris whose box could touch the data, and its centre."""
    first, last = boxes.span
    e = np.arange(
        math.ceil((first - t0 - 0.5 * width) / period),
        math.floor((last - t0 + 0.5 * width) / period) + 1,
    )
    return e, t0 + e * period


def _combined(depth, err, covered) -> tuple[float, float]:
    w = np.where(covered, 1.0 / err**2, 0.0)
    total = float(w.sum())
    if total == 0.0:
        return math.nan, math.inf
    return float(np.sum(np.where(covered, w * depth, 0.0)) / total), 1.0 / math.sqrt(total)


def _refine(boxes, epochs, times, period, width, cfg) -> tuple[float, float, float]:
    """The period, within timing_tolerance of the dips' times, whose covered epochs give the largest
    combined depth over its error; returns it, its epoch-0 time and that statistic. At each trial
    period an epoch more than depth_sigma deeper than the members' depth there is left out, so a deep
    outlier (an artefact, an eclipse) can't raise a group's rank; a shallower one stays in."""
    m = np.asarray(epochs, dtype=float)
    reach = float(np.max(np.abs(m - m.mean())))
    steps = cfg["refine_steps"]
    offsets = np.linspace(-1.0, 1.0, steps) if steps > 1 else np.zeros(1)
    trials = period + offsets * cfg["timing_tolerance"] * width / reach
    t0s = float(np.mean(times)) - m.mean() * trials
    e, _ = _epochs(boxes, period, float(t0s.min()), width)
    e = np.r_[e[0] - 1, e, e[-1] + 1]
    centres = t0s[:, None] + e[None, :] * trials[:, None]
    depth, err, coverage = (a.reshape(centres.shape) for a in boxes.measure(centres.ravel(), width))
    covered = coverage >= cfg["min_coverage"]
    member = np.isin(e, epochs)[None, :] & covered
    w = np.where(member, 1.0 / err**2, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        ref = (np.sum(np.where(member, w * depth, 0.0), axis=1) / w.sum(axis=1))[:, None]
        ref_err = (1.0 / np.sqrt(w.sum(axis=1)))[:, None]
        apart = _apart(depth, err, ref, ref_err, cfg["depth_tolerance"])
    used = covered & (member | ~(apart > cfg["depth_sigma"]))
    w = np.where(used, 1.0 / err**2, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        stat = np.sum(np.where(used, w * depth, 0.0), axis=1) / np.sqrt(w.sum(axis=1))
    best = int(np.argmax(np.where(np.isfinite(stat), stat, -np.inf)))
    return float(trials[best]), float(t0s[best]), float(stat[best])


def _agreeing(depth: np.ndarray, err: np.ndarray, cfg: Mapping) -> np.ndarray:
    """Indices left once the dip furthest from the others' combined depth is dropped, repeatedly,
    until every dip agrees with the rest within depth_sigma."""
    idx = np.arange(len(depth))
    while len(idx) > 2:
        d, e = depth[idx], err[idx]
        w = 1.0 / e**2
        rest_w = w.sum() - w
        rest = (np.sum(w * d) - w * d) / rest_w
        z = np.abs(_apart(d, e, rest, 1.0 / np.sqrt(rest_w), cfg["depth_tolerance"]))
        worst = int(np.argmax(z))
        if z[worst] <= cfg["depth_sigma"]:
            break
        idx = np.delete(idx, worst)
    return idx


def _veto(group: Group, boxes: _Boxes, cfg: Mapping) -> str | None:
    e, centres = _epochs(boxes, group.period, group.t0, group.duration)
    members = [round((d.t - group.t0) / group.period) for d in group.dips]
    others = ~np.isin(e, members)
    e, centres = e[others], centres[others]
    depth, err, coverage = boxes.measure(centres, group.duration)
    with np.errstate(invalid="ignore"):
        sigma = -_apart(depth, err, group.depth, group.depth_err, cfg["depth_tolerance"])
    sigma = np.where(coverage >= cfg["min_coverage"], sigma, -np.inf)
    if len(sigma) == 0 or not sigma.max() > cfg["veto_sigma"]:
        return None
    k = int(np.argmax(sigma))
    return (
        f"epoch {e[k]} (BTJD {centres[k]:.3f}) shows {depth[k] * 1e6:.0f} ppm, {sigma[k]:.1f} sigma "
        f"below the group's {group.depth * 1e6:.0f} ppm"
    )


def data_veto(group: Group, lc: LightCurve, cfg: Mapping) -> str | None:
    """Why the period is ruled out: an epoch with data whose depth falls more than veto_sigma below
    the group's. None when no epoch does."""
    _check(cfg)
    return _veto(group, _Boxes(lc, cfg), cfg)


def _train_periods(group: Group, train: np.ndarray, cfg: Mapping) -> list[float]:
    """Short periods the star's own dips suggest. For each member, g is the spacing of the dips
    around it, within period_min_days, that sit on a train through it at its nearest dip's gap;
    then s = span / N for N within one of n span / g, n from 1 to 3 (a dip or two missing between
    found ones), span being the members' span. The span, not P, fixes s: members on a 3 d train can
    sit 123 d apart in a group at 61.5 d whose odd epochs fell in gaps, and 61.5 d is no whole
    multiple of 3 d."""
    train = np.asarray(train)
    tol = cfg["timing_tolerance"] * group.duration
    times = np.array([d.t for d in group.dips])
    epochs = np.rint((times - group.t0) / group.period)
    span = float(epochs.max() - epochs.min()) * group.period
    periods = set()
    for tm in times:
        near = train - tm
        near = near[(near != 0.0) & (np.abs(near) < cfg["period_min_days"])]
        if len(near) == 0:
            continue
        g = float(np.min(np.abs(near)))
        # One gap between two box centres is too coarse to count the cycles across the span; the
        # neighbours on the same train pin the spacing.
        j = np.rint(near / g)
        on = (j != 0) & (np.abs(near - j * g) <= tol)
        g = float(np.sum(j[on] * near[on]) / np.sum(j[on] ** 2))
        for n in (1, 2, 3):
            cycles = round(n * span / g)
            periods |= {span / c for c in (cycles - 1, cycles, cycles + 1) if c >= 1}
    shorts = np.array(sorted(periods, reverse=True))
    shorts = shorts[shorts < cfg["period_min_days"]]
    # A train that keeps within the timing tolerance of P/k across the span, for k up to
    # max_submultiple, is P/k, which the k loop has judged on all the data, refined; read only
    # between the members, one unrelated dip there would overrule it.
    k = np.rint(group.period / shorts)
    drift = np.abs(group.period / np.maximum(k, 1.0) - shorts) * span / shorts
    submultiple = (k >= 2) & (k <= cfg["max_submultiple"]) & (drift <= tol)
    shorts = shorts[~submultiple]
    # Only a train every member sits on can make the group its multiple.
    position = (epochs - epochs.min())[None, :] * group.period / shorts[:, None]
    on_train = np.all(np.abs(position - np.rint(position)) * shorts[:, None] <= tol, axis=1)
    return [float(s) for s in shorts[on_train]]


def _train_dip(
    group: Group, members: np.ndarray, short: float, k: int | None, boxes: _Boxes, cfg: Mapping
):
    """The best combined dip at the epochs of a shorter period through the group's transits, other
    than the group's own epochs: (period, covered epochs, depth, error), or None when the members
    don't sit on that period's train or none of those epochs is on data.

    For P/k (k given), the epochs span the data and the period is refined as the group's is, pinned
    at its transits: the long period's small error, carried k times as many epochs, would move the
    far boxes off a shorter signal. For a train of the star's dips (k None), the epochs lie between
    the first and last member, where the members pin the train's times, and the period is taken as
    it is."""
    width, min_cov, tol = group.duration, cfg["min_coverage"], cfg["timing_tolerance"]
    position = members * group.period / short
    on_train = np.rint(position)
    if np.any(np.abs(position - on_train) * short > tol * width):
        return None
    pivot = float(on_train.mean())
    anchor = group.t0 + pivot * short
    e, centres = _epochs(boxes, short, group.t0, width)
    # The group's own epochs (members or not) are the veto's to judge.
    if k is not None:
        extra = e % k != 0
    else:
        phase = e * short / group.period
        extra = np.abs(phase - np.rint(phase)) * group.period >= 0.5 * width
        extra &= (e > on_train.min()) & (e < on_train.max())
    _, _, coverage = boxes.measure(centres[extra], width)
    if not (coverage >= min_cov).any():
        return None
    rel = e[extra][coverage >= min_cov] - pivot
    # An epoch at the pivot itself doesn't move with the period, whatever the reach.
    reach = max(1.0, float(np.max(np.abs(rel))))
    steps = cfg["refine_steps"] if k is not None else 1
    offsets = np.linspace(-1.0, 1.0, steps) if steps > 1 else np.zeros(1)
    trials = short + offsets * tol * width / reach
    grid = anchor + rel[None, :] * trials[:, None]
    depth, err, coverage = (a.reshape(grid.shape) for a in boxes.measure(grid.ravel(), width))
    covered = coverage >= min_cov
    w = np.where(covered, 1.0 / err**2, 0.0)
    wd = np.where(covered, w * depth, 0.0).sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        snr = wd / np.sqrt(w.sum(axis=1))
    b = int(np.argmax(np.where(np.isfinite(snr), snr, -np.inf)))
    if not np.isfinite(snr[b]):
        return None
    return float(trials[b]), int(covered[b].sum()), wd[b] / w[b].sum(), 1.0 / math.sqrt(w[b].sum())


def _shortest(group: Group, boxes: _Boxes, cfg: Mapping, train: np.ndarray) -> str | None:
    # Every k up to max_submultiple; past it, a short signal's dips also line up at its prime
    # multiples, which no small k divides, so the trains of the star's own dips are tried too.
    shorts = [
        *((f"P/{k} =", group.period / k, k) for k in range(2, int(cfg["max_submultiple"]) + 1)),
        *(("a train of the star's dips at", s, None) for s in _train_periods(group, train, cfg)),
    ]
    members = np.rint(np.array([(d.t - group.t0) / group.period for d in group.dips]))
    for label, short, k in shorts:
        # Boxes this close would overlap the group's own transits.
        if short <= group.duration:
            continue
        found = _train_dip(group, members, short, k, boxes, cfg)
        if found is None:
            continue
        period, n, d, s = found
        # A dip there, not merely data that fail to rule one out: otherwise a long period whose
        # P/k epochs were never observed would always lose to it. A consistent P/k under
        # period_min_days leaves the signal to slice A; at or above it, the P/k group is a candidate
        # of its own, found from the same dips.
        as_deep = abs(_apart(d, s, group.depth, group.depth_err, cfg["depth_tolerance"]))
        if d / s >= cfg["dip_snr_min"] and as_deep <= cfg["depth_sigma"]:
            return (
                f"{label} {period:.3f} d: its {n} other covered epochs show {d * 1e6:.0f} ppm "
                f"({d / s:.1f} sigma), as deep as the group's {group.depth * 1e6:.0f} ppm"
            )
    return None


def shortest_period(group: Group, lc: LightCurve, cfg: Mapping) -> str | None:
    """Why the group is a multiple of a shorter period: for some k from 2 to max_submultiple, or
    past it at a spacing of the light curve's own dips, the epochs P/k adds show a dip as deep as
    the group's. None when no k does."""
    _check(cfg)
    train = np.array([d.t for d in find_dips(lc, trial_durations(cfg), cfg)])
    return _shortest(group, _Boxes(lc, cfg), cfg, train)


def _at_own_times(dips: list[Dip], boxes: _Boxes, durations: np.ndarray):
    """Each dip's depth, error and coverage at its own time, one column per trial duration."""
    t = np.array([d.t for d in dips])
    rows = [boxes.measure(t, width) for width in durations]
    return tuple(np.stack([r[i] for r in rows], axis=1) for i in range(3))


def _members(i: int, j: int, n: int, tol: float, t: np.ndarray, need: int):
    """The dips on the period that puts dips i and j n epochs apart: those between them first, then
    every dip the fitted ephemeris reaches. Returns (indices, epochs from 0, period, epoch-0 time)
    or None."""
    inside = _match(t[i : j + 1], (t[j] - t[i]) / n, t[i], tol)
    members = {e: k + i for e, k in inside.items() if 0 <= e <= n}
    for _ in range(2):
        if len(members) < need:
            return None
        period, t0 = _fit(list(members), t[list(members.values())])
        members = _match(t, period, t0, tol)
    if len(members) < need:
        return None
    epochs = np.array(sorted(members))
    return [members[e] for e in epochs], epochs - epochs[0], period, t0 + epochs[0] * period


def _group(dips, t, idx, epochs, period, t0, width, boxes, rho, cfg) -> Group | None:
    """The candidate from the members whose epochs have the box on data (Review Focus 2) and whose
    depths agree, at its refined ephemeris, keeping those still on time; None when fewer than
    min_transits remain or the ephemeris leaves the search's range or the star's duration bound."""
    need, min_cov = cfg["min_transits"], cfg["min_coverage"]
    idx, epochs = np.asarray(idx), np.asarray(epochs)
    depth, err, coverage = boxes.measure(t0 + epochs * period, width)
    on_data = coverage >= min_cov
    idx, epochs = idx[on_data], epochs[on_data]
    idx, epochs = (a[_agreeing(depth[on_data], err[on_data], cfg)] for a in (idx, epochs))
    if len(idx) < need:
        return None
    epochs, times = epochs - epochs[0], t[idx]
    period, _ = _fit(epochs, times)
    period, t0, statistic = _refine(boxes, epochs, times, period, width, cfg)
    predicted = t0 + epochs * period
    depth, err, coverage = boxes.measure(predicted, width)
    on_time = np.abs(times - predicted) <= cfg["timing_tolerance"] * width
    keep = (coverage >= min_cov) & on_time
    if keep.sum() < need:
        return None
    if not cfg["period_min_days"] <= period <= cfg["period_max_days"]:
        return None
    if width > cfg["duration_factor"] * central_duration(period, rho):
        return None
    d, e = _combined(depth[keep], err[keep], np.ones(int(keep.sum()), dtype=bool))
    return Group(tuple(dips[k] for k in idx[keep]), period, t0, width, d, e, statistic)


def _groups(dips: list[Dip], boxes: _Boxes, rho: float, cfg: Mapping, train: np.ndarray):
    """The surviving groups, strongest first, and the counts. `train` holds the times of the star's
    dips, for the short spacings shortest_period tries."""
    counts = {"n_groups_tried": 0, "n_vetoed": 0, "n_shorter": 0}
    need = cfg["min_transits"]
    if len(dips) < need:
        return [], counts
    durations = trial_durations(cfg)
    dips = sorted(dips, key=lambda d: d.t)
    t = np.array([d.t for d in dips])
    depth, err, coverage = _at_own_times(dips, boxes, durations)
    usable = coverage >= cfg["min_coverage"]
    w = np.where(usable, 1.0 / err**2, 0.0)
    wd = np.where(usable, w * depth, 0.0)
    tol = cfg["timing_tolerance"]

    def strongest(members: list[int], period: float) -> int | None:
        """Index of the trial duration at which the members are strongest together, among those
        the star allows at the period (decision 0008's bound) and every member has on data."""
        allowed = int(
            np.searchsorted(
                durations, cfg["duration_factor"] * central_duration(period, rho), side="right"
            )
        )
        ok = usable[members].all(axis=0)[:allowed]
        if not ok.any():
            return None
        with np.errstate(divide="ignore", invalid="ignore"):
            snr = wd[members].sum(axis=0)[:allowed] / np.sqrt(w[members].sum(axis=0)[:allowed])
        return int(np.argmax(np.where(ok, snr, -np.inf)))

    seen, survivors = set(), []
    # Each pair of dips is tried as a group's outermost two, at every period that puts them a whole
    # number of epochs apart; a group's other members lie between them. The pair's own best box
    # sets the timing tolerance for finding them.
    for i in range(len(dips) - 2):
        for j in range(i + 2, len(dips)):
            gap = t[j] - t[i]
            lo = max(1, math.ceil(gap / cfg["period_max_days"]))
            n = np.arange(lo, math.floor(gap / cfg["period_min_days"]) + 1)
            if len(n) == 0:
                continue
            periods = gap / n
            allowed = np.searchsorted(
                durations, cfg["duration_factor"] * central_duration(periods, rho), side="right"
            )
            with np.errstate(divide="ignore", invalid="ignore"):
                pair = np.where(
                    usable[i] & usable[j], (wd[i] + wd[j]) / np.sqrt(w[i] + w[j]), -np.inf
                )
            best = np.array([int(np.argmax(pair[: a + 1])) for a in range(len(durations))])
            choice = best[np.maximum(allowed - 1, 0)]
            valid = (allowed > 0) & np.isfinite(pair[choice])
            if not valid.any():
                continue
            widths = durations[choice]
            inner = t[i + 1 : j]
            m = np.rint((inner[None, :] - t[i]) / periods[:, None])
            off = np.abs(inner[None, :] - t[i] - m * periods[:, None])
            near = (off <= tol * widths[:, None]) & (m > 0) & (m < n[:, None])
            for r in np.flatnonzero(valid & (near.sum(axis=1) >= need - 2)):
                found = _members(i, j, int(n[r]), tol * widths[r], t, need)
                if found is None:
                    continue
                idx, epochs, period, t0 = found
                key = (tuple(idx), int(epochs[-1]))
                if key in seen:
                    continue
                seen.add(key)
                counts["n_groups_tried"] += 1
                # The group's one duration, whichever pair found it.
                choice = strongest(idx, period)
                if choice is None:
                    continue
                width = float(durations[choice])
                group = _group(dips, t, idx, epochs, period, t0, width, boxes, rho, cfg)
                if group is None:
                    continue
                if _veto(group, boxes, cfg) is not None:
                    counts["n_vetoed"] += 1
                elif _shortest(group, boxes, cfg, train) is not None:
                    counts["n_shorter"] += 1
                else:
                    survivors.append(group)
    # Periods that the same dips fit, none ruled out by data: the group's period is the shortest the
    # data allow (design 4.3), and the longer ones are its aliases.
    by_dips: dict[frozenset, list[Group]] = {}
    for g in survivors:
        by_dips.setdefault(frozenset(g.dips), []).append(g)
    groups = []
    for same in by_dips.values():
        same.sort(key=lambda g: g.period)
        groups.append(replace(same[0], aliases=tuple(g.period for g in same[1:])))
    return sorted(groups, key=lambda g: -g.statistic), counts


def group_dips(dips: list[Dip], lc: LightCurve, rho: float, cfg: Mapping) -> list[Group]:
    """Sets of at least min_transits dips on one period from period_min_days to period_max_days,
    each within timing_tolerance x the group's duration of its predicted time, their depths
    agreeing within depth_sigma at that one duration, which the star's density bounds. Each passed
    data_veto and shortest_period, the dips given standing for the star's own in the latter. Each
    carries the longer periods its dips also fit as aliases. Strongest statistic first."""
    _check(cfg)
    train = np.array([d.t for d in dips])
    return _groups(dips, _Boxes(lc, cfg), rho, cfg, train)[0]


def _pairs(dips: list[Dip], boxes: _Boxes, rho: float, cfg: Mapping) -> list[Pair]:
    if len(dips) < 2:
        return []
    durations = trial_durations(cfg)
    dips = sorted(dips, key=lambda d: d.t)
    t = np.array([d.t for d in dips])
    depth, err, coverage = _at_own_times(dips, boxes, durations)
    usable = coverage >= cfg["min_coverage"]
    own = [int(np.argmin(np.abs(durations - d.duration))) for d in dips]
    out = []
    for i in range(len(dips) - 1):
        for j in range(i + 1, len(dips)):
            gap = t[j] - t[i]
            if gap < cfg["alias_min_days"]:
                continue
            both = usable[i] & usable[j]
            if not both.any():
                continue
            with np.errstate(divide="ignore", invalid="ignore"):
                w_i, w_j = 1.0 / err[i] ** 2, 1.0 / err[j] ** 2
            snr = np.where(both, (w_i * depth[i] + w_j * depth[j]) / np.sqrt(w_i + w_j), -np.inf)
            b = int(np.argmax(snr))
            # Depths that agree at each dip's own best width as well as the pair's mean the same
            # shape: a short deep dip and a long shallow one part at the short width.
            widths = sorted({own[i], own[j], b})
            if not both[widths].all() or any(
                abs(depth[i, k] - depth[j, k])
                > cfg["depth_sigma"]
                * math.hypot(
                    err[i, k],
                    err[j, k],
                    cfg["depth_tolerance"] * 0.5 * (depth[i, k] + depth[j, k]),
                )
                for k in widths
            ):
                continue
            width = float(durations[b])
            d, e = _combined(depth[[i, j], b], err[[i, j], b], np.ones(2, dtype=bool))
            aliases = []
            for k in range(1, math.floor(gap / cfg["alias_min_days"]) + 1):
                period = gap / k
                if width > cfg["duration_factor"] * central_duration(period, rho):
                    continue
                trial = Group((dips[i], dips[j]), period, t[i], width, d, e, d / e)
                if _veto(trial, boxes, cfg) is None:
                    aliases.append(float(period))
            if aliases:
                out.append(Pair((dips[i], dips[j]), tuple(aliases), d / e, width))
    return out


def pairs(dips: list[Dip], lc: LightCurve, rho: float, cfg: Mapping) -> list[Pair]:
    """Two dips of agreeing depth and duration, with their aliases gap/n from alias_min_days up to
    the gap that pass data_veto and the star's duration bound. A pair with none isn't returned."""
    _check(cfg)
    return _pairs(dips, _Boxes(lc, cfg), rho, cfg)


def search_dips(
    lc: LightCurve, rho: float, cfg: Mapping, dropped: Callable[[Dip], bool]
) -> DipResult:
    """Up to max_signals groups as signals, each emitted group's dips and transits masked before the
    next, stopping after one whose statistic is below continue_sde; then the pairs among the dips
    left. Dips that `dropped` flags (the artefact rule) never group, and their boxes leave the data."""
    _check(cfg)
    found = find_dips(lc, trial_durations(cfg), cfg)
    flags = [bool(dropped(d)) for d in found]
    kept = [d for d, flag in zip(found, flags, strict=True) if not flag]
    data = lc
    if any(flags):
        gone = np.zeros(len(lc.time), dtype=bool)
        for d, flag in zip(found, flags, strict=True):
            if flag:
                gone |= np.abs(lc.time - d.t) < 0.5 * d.duration
        data = lc.select(~gone)
    # Every dip the artefact rule left, capped or not, is evidence of a short-period train.
    train = np.array([d.t for d in kept])
    budget_exhausted = len(kept) > cfg["max_dips"]
    if budget_exhausted:
        kept = sorted(kept, key=lambda d: -d.snr)[: cfg["max_dips"]]
    diagnostics = {
        "n_dips": len(found),
        "n_dropped": sum(flags),
        "n_groups_tried": 0,
        "n_vetoed": 0,
        "n_shorter": 0,
        "top_statistic": math.nan,
        "budget_exhausted": budget_exhausted,
    }
    if len(data.time) == 0:
        return DipResult([], [], diagnostics, [])
    groups, counts = _groups(kept, _Boxes(data, cfg), rho, cfg, train)
    # Counted on the first pass, over all of the star's dips.
    diagnostics |= counts
    if groups:
        diagnostics["top_statistic"] = groups[0].statistic
    signals, emitted = [], []
    while groups and len(signals) < cfg["max_signals"]:
        g = groups[0]
        emitted.append(g)
        signals.append(
            Signal(
                lc.tic,
                len(signals) + 1,
                g.period,
                g.t0,
                g.duration,
                g.depth,
                g.depth / g.depth_err,
                g.statistic,
                len(g.dips),
            )
        )
        kept = [d for d in kept if d not in g.dips]
        # Its transits leave the data too, as slice A masks them, so they can't prop up a later
        # group's statistic or shortest-period test, or veto a pair.
        eph = Ephemeris(g.period, g.t0, g.duration)
        data = data.select(~in_transit(data.time, eph, cfg["iter_mask_width"]))
        if g.statistic < cfg["continue_sde"]:
            break
        groups, _ = _groups(kept, _Boxes(data, cfg), rho, cfg, train)
    return DipResult(signals, _pairs(kept, _Boxes(data, cfg), rho, cfg), diagnostics, emitted)
