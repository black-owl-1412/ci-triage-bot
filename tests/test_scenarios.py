"""Offline checks on the scenario catalog (no network, no CI runs)."""

import shutil

import pytest

from bench.run import DEMO_APP, FIXTURES, apply_edits, unified_diff
from bench.scenarios import CATEGORIES, SCENARIOS


def test_ids_are_unique_and_numbered_in_order():
    ids = [s.id for s in SCENARIOS]
    assert len(ids) == len(set(ids))
    assert [int(i.split("-")[0]) for i in ids] == list(range(1, len(ids) + 1))


def test_every_category_is_covered():
    assert {s.category for s in SCENARIOS} == set(CATEGORIES)


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.id)
def test_scenario_applies_cleanly(scenario, tmp_path):
    workdir = tmp_path / "shop"
    shutil.copytree(DEMO_APP, workdir)
    diff = unified_diff(apply_edits(workdir, scenario))
    assert diff.startswith("diff --git")
    for culprit in scenario.culprit_files:
        assert (DEMO_APP / culprit).exists(), f"{culprit} does not exist in demo_app"


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.id)
def test_fixture_is_generated(scenario):
    folder = FIXTURES / scenario.id
    for name in ("ci.log", "diff.patch", "expected.json"):
        assert (folder / name).is_file(), f"run `python -m bench.run --only {scenario.id[:2]}`"
    assert "##[error]Process completed with exit code" in (folder / "ci.log").read_text()
