import math
from pathlib import Path

import numpy as np
import pandas as pd

from tess_hunt import longsearch
from tess_hunt.config import load_criteria
from tess_hunt.dips import Dip
from tess_hunt.leo_artefacts import artefact_mask, bins_by_star, excludes_artefacts

ROOT = Path(__file__).resolve().parents[1]
WINDOW = load_criteria(ROOT / "criteria" / "search-b1.toml")["artefacts"]["artefact_window_days"]
# Sector 1 on camera 2, sector 2 on camera 3; tess-point places the star in no camera in sector 3.
CAMERAS = {1: 2, 2: 3}
STARTS = {1: 1325.0, 2: 1352.4, 3: 1379.8}


def bin_at(t: float, grid: int) -> int:
    return math.floor((t - 0.5 * grid * WINDOW) / WINDOW)


# Flagged bins on both grids, on the star's camera in sectors 1 and 2 and on the unplaced camera in
# sector 3; and bins on cameras that are not the star's in those sectors, which must not apply.
FLAGGED = {
    (0, 1, 2): {bin_at(1325.3, 0), bin_at(1325.6, 0)},
    (1, 1, 2): {bin_at(1325.85, 1)},
    (0, 1, 3): {bin_at(1326.1, 0)},
    (0, 2, 3): {bin_at(1352.7, 0)},
    (1, 3, longsearch.UNPLACED): {bin_at(1380.15, 1)},
    (0, 3, 2): {bin_at(1379.9, 0)},
}


def times_and_sectors() -> tuple[np.ndarray, np.ndarray]:
    """A spread of times over each sector's first two days, and every flagged bin's edges with the
    float just below each."""
    times, sectors = [], []
    for sector, start in STARTS.items():
        spread = list(np.arange(start, start + 2.0, 0.01))
        for (grid, s, _), flagged in FLAGGED.items():
            offset = 0.5 * grid * WINDOW
            for b in flagged if s == sector else ():
                for edge in (b * WINDOW + offset, (b + 1) * WINDOW + offset):
                    spread += [edge, float(np.nextafter(edge, -np.inf))]
        times += spread
        sectors += [sector] * len(spread)
    return np.array(times), np.array(sectors, dtype=np.int16)


def test_the_mask_leaves_out_a_cadence_exactly_where_the_artefact_rule_drops_a_dip():
    time, sector = times_and_sectors()
    bins = {"flagged": FLAGGED, "cameras": CAMERAS, "window": WINDOW}
    mask = artefact_mask(time, sector, bins)
    rule = longsearch.artefact_rule(FLAGGED, CAMERAS, WINDOW, lambda t, s: t)
    dropped = [
        rule(Dip(float(t), 0.25, 2e-3, 1e-4, 20.0, int(s), 1.0))
        for t, s in zip(time, sector, strict=True)
    ]
    assert mask.tolist() == dropped
    # Each of the star's flagged bins masks something, and no bin of another camera does.
    for (grid, s, camera), flagged in FLAGGED.items():
        here = (sector == s) & np.isin([bin_at(t, grid) for t in time], list(flagged))
        star_camera = CAMERAS.get(s, longsearch.UNPLACED)
        assert here.any() and mask[here].all() == (camera == star_camera)
    assert not mask.all()


def test_the_mask_of_a_star_with_no_flagged_bin_is_empty():
    time, sector = times_and_sectors()
    bins = {"flagged": {}, "cameras": CAMERAS, "window": WINDOW}
    assert not artefact_mask(time, sector, bins).any()


def test_the_switch_is_on_in_triage_b1_and_off_without_the_key():
    assert excludes_artefacts(load_criteria(ROOT / "criteria" / "triage-b1.toml")) is True
    # triage-v1 has no such key: slice A's LEO-Vetter input stays as it was.
    v1 = load_criteria(ROOT / "criteria" / "triage-v1.toml")
    assert "exclude_artefacts" not in v1["leo_metrics"] and excludes_artefacts(v1) is False


def test_each_star_gets_the_flagged_bins_its_own_cameras_and_the_window(monkeypatch):
    row = {"grid": 1, "sector": 1, "camera": 2, "t_bin": 1325.0 + 0.5 * WINDOW}
    table = pd.DataFrame([row | {"n_stars": 9, "expected": 0.5, "p": 1e-12}])
    placed = {5: {1: 2, 3: 4}, 6: {}}
    monkeypatch.setattr(
        longsearch, "cameras", lambda stars: {int(s["tic"]): placed[s["tic"]] for s in stars}
    )
    stars = [{"tic": 5, "ra": 1.0, "dec": -70.0}, {"tic": 6, "ra": 2.0, "dec": -70.0}]
    out = bins_by_star(table, WINDOW, stars)
    flagged = longsearch.flagged_bins(table, WINDOW)
    assert out == {
        5: {"flagged": flagged, "cameras": {1: 2, 3: 4}, "window": WINDOW},
        6: {"flagged": flagged, "cameras": {}, "window": WINDOW},
    }
