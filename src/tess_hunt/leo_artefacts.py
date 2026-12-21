"""Slice B's LEO-Vetter input leaves out the search's flagged artefact times as well as the known
objects' transits (decision 0045): LEO-Vetter reads an artefact left in its input as a secondary
eclipse or a rival event. A threshold counts the null signals LEO-Vetter passed, so triage checks
this file against the threshold run's as it checks leo.py."""

from collections.abc import Mapping

import numpy as np
import pandas as pd

from tess_hunt import longsearch

# longsearch.py is frozen, so the grids' offset keeps its private name.
from tess_hunt.longsearch import _offset


def excludes_artefacts(crit_triage: Mapping) -> bool:
    """Whether the triage criteria turn the mask on; a file without the key, as triage-v1, does not."""
    return bool(crit_triage["leo_metrics"].get("exclude_artefacts", False))


def bins_by_star(artefacts: pd.DataFrame, window: float, stars: list[Mapping]) -> dict[int, dict]:
    """Each star's flagged bins, cameras and window, as longsearch.search_flat reads them."""
    flagged = longsearch.flagged_bins(artefacts, window)
    placed = longsearch.cameras(stars)
    return {
        int(s["tic"]): {
            "flagged": flagged,
            "cameras": placed.get(int(s["tic"]), {}),
            "window": window,
        }
        for s in stars
    }


def artefact_mask(time: np.ndarray, sector: np.ndarray, bins: Mapping) -> np.ndarray:
    """The cadences whose observed `time` falls in a flagged bin of their sector and the star's
    camera there, on either grid: where longsearch.artefact_rule drops a dip. `bins` holds the
    flagged bins, the star's cameras and the window, as bins_by_star gives them."""
    window = bins["window"]
    out = np.zeros(len(time), dtype=bool)
    for s in np.unique(sector):
        camera = bins["cameras"].get(int(s), longsearch.UNPLACED)
        here = np.flatnonzero(sector == s)
        for grid in longsearch.GRIDS:
            flagged = bins["flagged"].get((grid, int(s), camera), ())
            index = np.floor((time[here] - _offset(grid, window)) / window).astype(np.int64)
            out[here[np.isin(index, list(flagged))]] = True
    return out


def leo_exclude(
    time: np.ndarray,
    sector: np.ndarray,
    known: np.ndarray,
    bins: Mapping | None,
    order: np.ndarray | None = None,
) -> np.ndarray:
    """LEO-Vetter's exclude mask: the known objects' transits `known`, in the cadence order LEO-Vetter
    sees (scrambled, in a null), and with `bins` the cadences in a flagged artefact bin too. In a null,
    `time` and `sector` are the observed light curve's and `order` the scramble's: the bins are in
    observed time, so each scrambled cadence is masked where it was observed, as longsearch.real_time
    takes a dip back to its observed time."""
    if bins is None:
        return known
    flagged = artefact_mask(time, sector, bins)
    return known | (flagged if order is None else flagged[order])
