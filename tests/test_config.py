import hashlib
from pathlib import Path

import pytest

from tess_hunt.config import data_dir, load_criteria

ROOT = Path(__file__).resolve().parents[1]


def test_data_dir_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("TESS_HUNT_DATA", str(tmp_path / "d"))
    assert data_dir() == tmp_path / "d"
    assert (tmp_path / "d").is_dir()


def test_data_dir_default_is_outside_repo(tmp_path, monkeypatch):
    monkeypatch.delenv("TESS_HUNT_DATA", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert data_dir() == tmp_path / ".cache" / "tess-hunt"


def test_criteria_hash_is_of_file_bytes(tmp_path):
    path = tmp_path / "c.toml"
    path.write_text("[a]\nx = 1\n")
    criteria = load_criteria(path)
    assert criteria["a"]["x"] == 1
    assert criteria.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_triage_b1_is_triage_v1_with_rubble_artefacts_left_out_and_wider_novelty_harmonics():
    # Decision 0045: LEO-Vetter's rubble at 0.5, the search's artefact bins left out of its input, and
    # novelty's harmonics out to 1/46; nothing else differs.
    v1 = load_criteria(ROOT / "criteria" / "triage-v1.toml").values
    b1 = load_criteria(ROOT / "criteria" / "triage-b1.toml").values
    assert set(b1) == set(v1)
    for section in ("threshold", "leo", "pixels"):
        assert b1[section] == v1[section]
    assert b1["leo_metrics"] == {**v1["leo_metrics"], "rubble": 0.5, "exclude_artefacts": True}
    harmonics = b1["novelty"].pop("harmonics")
    assert harmonics == pytest.approx([1.0, 0.5, 2.0, 1 / 3, 3.0, *(1 / n for n in range(4, 47))])
    assert b1["novelty"] == {k: v for k, v in v1["novelty"].items() if k != "harmonics"}


def test_repo_criteria_files_parse():
    assert load_criteria(ROOT / "criteria" / "search-v1.toml")["sample"]["teff_min"] == 5300.0
    assert load_criteria(ROOT / "criteria" / "vet-v1.toml")["novelty"]["neighbour_arcmin"] == 2.5
