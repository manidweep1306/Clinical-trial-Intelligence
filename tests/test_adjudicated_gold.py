"""Tests for the independent gold-set label logic in eval/adjudicated_gold.py.

The label comes from the registry's own resultsFirstPostDate, which the
symbolic rule does not read. These tests fix that behaviour.
"""

import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parent.parent / "eval" / "adjudicated_gold.py"


@pytest.fixture(scope="module")
def gold():
    spec = importlib.util.spec_from_file_location("adjudicated_gold", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _record(status, completion, posted=None, has_results=False):
    status_module = {"overallStatus": status}
    if completion:
        status_module["primaryCompletionDateStruct"] = {"date": completion}
    if posted:
        status_module["resultsFirstPostDateStruct"] = {"date": posted}
    return {"protocolSection": {"statusModule": status_module}, "hasResults": has_results}


def test_late_posting_is_a_positive(gold):
    """Posted 480 days after completion: a violation the rule cannot see."""
    row = gold.build_row(
        "NCT02774616", _record("COMPLETED", "2017-12", "2019-03-26", True)
    )
    assert row["days_to_post"] == 480
    assert row["adjudicated_label"] == "1"


def test_on_time_posting_is_a_negative(gold):
    row = gold.build_row(
        "NCT04867785", _record("COMPLETED", "2022-07-08", "2023-07-03", True)
    )
    assert row["adjudicated_label"] == "0"


def test_unposted_after_window_is_a_positive(gold):
    row = gold.build_row("NCT00114452", _record("COMPLETED", "2006-10-04"))
    assert row["adjudicated_label"] == "1"


def test_no_completion_date_is_excluded(gold):
    row = gold.build_row("NCT01021163", _record("COMPLETED", ""))
    assert row["adjudicated_label"] == ""


def test_non_completed_status_is_negative(gold):
    row = gold.build_row("NCT02070393", _record("TERMINATED", "2015-02"))
    assert row["adjudicated_label"] == "0"


def test_sample_is_hash_ordered_and_stable(gold):
    ids = [f"NCT{index:08d}" for index in range(1, 200)]
    first = gold.select_sample(ids, 50)
    second = gold.select_sample(list(reversed(ids)), 50)
    assert first == second
    assert len(first) == 50
    assert first == sorted(first)


def test_manual_override_wins(gold):
    """A reviewer's label replaces the evidence label in scoring."""
    spec = importlib.util.spec_from_file_location(
        "adjudicated_eval", MODULE_PATH.parent / "adjudicated_eval.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    row = {"adjudicated_label": "1", "manual_override": "0"}
    assert module.gold_label(row) == 0
    assert module.gold_label({"adjudicated_label": "1", "manual_override": ""}) == 1
    assert module.gold_label({"adjudicated_label": "", "manual_override": ""}) is None
