import re
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from synthetic import make_lc, with_products

from tess_hunt import plots, vetting
from tess_hunt.config import load_criteria
from tess_hunt.ephemeris import Ephemeris

ROOT = Path(__file__).resolve().parents[1]
VET3 = load_criteria(ROOT / "criteria" / "vet-v3.toml")
SEARCH = load_criteria(ROOT / "criteria" / "search-v2.toml")
EPH = Ephemeris(5.0, 1326.1, 0.13, 0.0017)
PNG = b"\x89PNG\r\n\x1a\n"
MODSHIFT = {
    "sig_pri": 15.2,
    "sig_sec": 3.1,
    "sig_ter": 3.0,
    "sig_pos": 5.2,
    "phs_pri": 0.0001,
    "phs_sec": 0.759,
    "phs_ter": 0.513,
    "phs_pos": 0.533,
    "dep_sec": 0.00016,
    "err_sec": 0.00005,
    "Fred": 1.12,
}
PIXELS = {
    "sectors": [
        {"sector": 2, "offset_arcsec": 10.9, "quality": 0.92},
        {"sector": 15, "offset_arcsec": 21.6, "quality": 0.61},
    ]
}
NEIGHBOURS = {
    "check": "neighbours",
    "outcome": "pass",
    "reason": "1 of 2 neighbours could host the signal",
    "evidence": {"possible_hosts": [{"source_id": 7, "sep_arcsec": 12.0, "required_depth": 0.02}]},
}


def planet_lc():
    # Two seasons, PDCSAP and QLP in each, so the fold grid has four panels.
    lc = make_lc(sectors=(1, 2, 14, 15), noise_ppm=300.0, signals=[(5.0, 1326.1, 0.13, 0.0017)])
    return with_products(lc, {1: "SPOC", 2: "QLP", 14: "TESS-SPOC", 15: "QLP"})


def draw_all(lc, tmp_path, modshift, pixels, neighbours) -> list[Path]:
    return [
        plots.transits(lc, EPH, tmp_path / "transits.png"),
        plots.folds(
            lc, EPH, VET3["families"], tmp_path / "folds.png", VET3["holdout"]["season_gap_days"]
        ),
        plots.odd_even(lc, EPH, tmp_path / "odd_even.png"),
        plots.phase(lc, EPH, modshift, tmp_path / "phase.png"),
        plots.centroids(pixels, neighbours, tmp_path / "centroids.png", 15.0),
    ]


def test_each_plot_writes_a_png(tmp_path, monkeypatch):
    blank = []
    monkeypatch.setattr(plots, "no_data", lambda path, *a: blank.append(path.name) or path)
    paths = draw_all(planet_lc(), tmp_path / "plots", MODSHIFT, PIXELS, NEIGHBOURS)
    assert blank == []
    for path in paths:
        assert path.read_bytes()[:8] == PNG, path.name
    assert sorted(p.name for p in (tmp_path / "plots").iterdir()) == sorted(p.name for p in paths)


def test_each_plot_is_drawn_for_print(tmp_path, monkeypatch):
    # The figure each plot saves, kept for inspection.
    drawn = {}
    save = plots._save

    def keep(fig, path):
        drawn[path.name] = fig
        return save(fig, path)

    monkeypatch.setattr(plots, "_save", keep)
    draw_all(planet_lc(), tmp_path / "plots", MODSHIFT, PIXELS, NEIGHBOURS)
    for name, fig in drawn.items():
        # At the preprint's text width, so its text prints at one size, with no title above the plot: the caption
        # says what each shows. Grids keep their panel titles.
        assert fig.get_figwidth() == plots.WIDTH_IN, name
        assert fig._suptitle is None, name
        if name in ("phase.png", "centroids.png"):
            assert all(not ax.get_title() for ax in fig.axes), name
    for name in ("transits.png", "folds.png", "odd_even.png"):
        assert (
            drawn[name]
            ._supxlabel.get_text()
            .startswith(("Time from mid-transit (h)", "Time from predicted"))
        )
        assert drawn[name]._supylabel.get_text() == "Relative flux (ppm)"
        assert drawn[name]._supxlabel.get_fontsize() == plots.FONT_PT
    [ax] = drawn["phase.png"].axes
    assert ax.get_xlim() == (-0.25, 0.75)
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("Orbital phase", "Relative flux (ppm)")
    # The ModShift secondary at 0.759 is drawn an orbit earlier, labelled with the phase the record gives.
    lines = {
        line.get_label(): line.get_xdata()[0]
        for line in ax.get_lines()
        if line.get_label().startswith("Mod")
    }
    assert lines == {"ModShift secondary, phase 0.759, 3.1σ": pytest.approx(0.759 - 1.0)}
    assert all(t.get_fontsize() == plots.FONT_PT for t in ax.get_xticklabels())
    # The legend sits in one row above the axes, inside the figure, where it covers no cadence.
    renderer = drawn["phase.png"].canvas.get_renderer()
    legend = ax.get_legend().get_window_extent(renderer)
    assert legend.y0 >= ax.get_window_extent(renderer).y1 - 0.5
    assert legend.y1 <= drawn["phase.png"].bbox.y1
    # Each odd-even panel gives its core median in its title, with a minus sign, and has no legend over the transit.
    odd_even = drawn["odd_even.png"].axes
    assert [a.get_legend() for a in odd_even] == [None, None]
    assert [re.sub(r"\d+", "N", a.get_title()) for a in odd_even] == [
        "Odd, core median −N ppm",
        "Even, core median −N ppm",
    ]
    # Sharp in print and small enough to commit: a 256-colour palette PNG at 300 dpi, which PNG keeps in pixels per
    # metre.
    for path in (tmp_path / "plots").iterdir():
        assert path.stat().st_size < 300_000, path.name
        with Image.open(path) as image:
            assert image.mode == "P", path.name
            assert image.info["dpi"] == pytest.approx((plots.DPI, plots.DPI), abs=0.01), path.name
    # A plot with nothing to show carries no title either, and names the plot it stands in for in its text.
    plots.no_data(tmp_path / "blank.png", "TIC 1: phase", "no finite cadences")
    [ax] = drawn["blank.png"].axes
    assert ax.get_title() == "" and drawn["blank.png"]._suptitle is None
    assert [t.get_text() for t in ax.texts] == ["TIC 1: phase: no data (no finite cadences)"]


def kept(monkeypatch) -> dict:
    """Each figure a plot saves, by file name, kept for inspection."""
    drawn = {}
    save = plots._save

    def keep(fig, path):
        drawn[path.name] = fig
        return save(fig, path)

    monkeypatch.setattr(plots, "_save", keep)
    return drawn


def artists(fig) -> list[tuple]:
    """Each panel's title, its lines (marker, colour and number of points), its patches and its texts."""
    return [
        (
            ax.get_title(),
            [(line.get_marker(), line.get_color(), len(line.get_xdata())) for line in ax.lines],
            len(ax.patches),
            [text.get_text() for text in ax.texts],
        )
        for ax in fig.axes
    ]


def test_folds_without_a_model_draw_what_they_drew(tmp_path, monkeypatch):
    drawn = kept(monkeypatch)
    called = []
    folds = plots.folds
    monkeypatch.setattr(plots, "folds", lambda *a, **k: called.append(k) or folds(*a, **k))
    checks = {
        "dropped_suspect": [],
        "masked": [],
        "pixels": None,
        "modshift": MODSHIFT,
        "neighbours": NEIGHBOURS,
    }
    job = {"crit_search": SEARCH, "crit_vet": VET3, "eph": EPH, "pixel_limit": 15.0}
    assert vetting._plots(planet_lc(), checks, job, tmp_path) == {}
    # The dossier's call passes no model, and its figure holds the artists it held at 30bc756, before the model curve:
    # cadences and bins in each panel, and the band.
    assert called == [{}]
    assert artists(drawn["folds.png"]) == [
        ("pdcsap, season 0 (S1-2)", [(".", "0.65", 150), ("o", "C0", 25)], 1, []),
        ("pdcsap, season 1 (S14-15)", [(".", "0.65", 125), ("o", "C0", 25)], 1, []),
        ("qlp, season 0 (S1-2)", [(".", "0.65", 100), ("o", "C0", 25)], 1, []),
        ("qlp, season 1 (S14-15)", [(".", "0.65", 112), ("o", "C0", 25)], 1, []),
    ]


def test_folds_draws_the_model_when_given_one(tmp_path, monkeypatch):
    drawn = kept(monkeypatch)
    # Season 0's PDCSAP panel holds 2-min S1 and 30-min S2, most of its cadences S1's; season 1's holds 10-min S14;
    # QLP has no season 0 and 30-min S15.
    cadences = {1: 2.0, 2: 30.0, 14: 10.0, 15: 30.0}
    lc = make_lc(
        sectors=tuple(cadences),
        cadences=cadences,
        noise_ppm=300.0,
        signals=[(5.0, 1326.1, 0.13, 0.0017)],
    )
    lc = with_products(lc, {1: "SPOC", 2: "SPOC", 14: "TESS-SPOC", 15: "QLP"})
    gap = VET3["holdout"]["season_gap_days"]
    plots.folds(lc, EPH, VET3["families"], tmp_path / "without.png", gap)
    # A curve for each exposure, told apart by its depth.
    hours = np.linspace(-6.0, 6.0, 241)
    model = {
        float(e): (hours, 1.0 - e * (np.abs(hours) < 1.5)) for e in np.unique(lc.exposure_days())
    }
    plots.folds(lc, EPH, VET3["families"], tmp_path / "with.png", gap, model=model)
    exposure = {s: lc.sources[str(s)]["cadence_s"] / 86400.0 for s in cadences}
    panels = zip(
        drawn["with.png"].axes,
        drawn["without.png"].axes,
        (exposure[1], exposure[14], None, None),
        strict=True,
    )
    for ax, bare, shared in panels:
        if shared is None:
            # The fit read the PDCSAP family alone, so a QLP panel, with data or without, draws no curve.
            assert ax.get_title().startswith("qlp")
            assert len(ax.lines) == len(bare.lines)
            continue
        # One more line than without the model: the curve for the exposure most of the panel's cadences share, in
        # ppm, drawn over the bins.
        assert len(ax.lines) == len(bare.lines) + 1, ax.get_title()
        curve = ax.lines[-1]
        assert np.array_equal(curve.get_xdata(), hours)
        assert np.allclose(curve.get_ydata(), (model[shared][1] - 1.0) * 1e6), ax.get_title()


def test_the_phase_plot_cuts_a_noisy_light_curve_evenly(tmp_path, monkeypatch):
    # At 2-minute cadence the scatter dwarfs the binned flux, which alone set the range and cut the cadences mostly
    # above the out-of-transit level.
    drawn = []
    save = plots._save

    def keep(fig, path):
        drawn.append(fig)
        return save(fig, path)

    monkeypatch.setattr(plots, "_save", keep)
    lc = make_lc(
        sectors=(1, 2), cadence_min=2.0, noise_ppm=600.0, signals=[(5.0, 1326.1, 0.13, 0.0017)]
    )
    plots.phase(with_products(lc, {1: "SPOC", 2: "SPOC"}), EPH, MODSHIFT, tmp_path / "phase.png")
    [ax] = drawn[0].axes
    grey, binned = ax.lines[0], ax.lines[1]
    bottom, top = ax.get_ylim()
    # The binned transit stays in view.
    assert bottom <= binned.get_ydata().min() and binned.get_ydata().max() <= top
    # Few out-of-transit cadences lie outside the range, on either side.
    x, y = grey.get_xdata(), grey.get_ydata()
    out = y[np.abs(x) > EPH.duration / EPH.period]
    assert np.mean(out > top) < 0.01 and np.mean(out < bottom) < 0.01


def test_a_plot_with_nothing_to_show_says_no_data(tmp_path, monkeypatch):
    lc = planet_lc()
    empty = lc.select(np.zeros(len(lc.time), dtype=bool))
    nan = planet_lc()
    nan.flux[:] = np.nan
    said = []
    no_data = plots.no_data

    def spy(path, *args):
        said.append(path.name)
        return no_data(path, *args)

    monkeypatch.setattr(plots, "no_data", spy)
    for name, light_curve in (("empty", empty), ("nan", nan)):
        said.clear()
        empty_pixels = {"sectors": [{"sector": 2, "offset_arcsec": float("nan"), "quality": 0.9}]}
        paths = draw_all(light_curve, tmp_path / name, None, empty_pixels, None)
        assert sorted(said) == sorted(p.name for p in paths), name
        for path in paths:
            assert path.read_bytes()[:8] == PNG, (name, path.name)
    said.clear()
    plots.centroids(None, None, tmp_path / "none.png", None)
    assert said == ["none.png"]
