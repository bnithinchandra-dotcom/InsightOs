import importlib.util
from pathlib import Path


def test_full_8b_reconciliation_and_semantics():
    path = Path(__file__).with_name("review.py")
    spec = importlib.util.spec_from_file_location("review_8b", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    counts, questionable = module.review()
    assert counts["records"] == 1800
    assert counts["assistant_turns"] == 2175
    assert counts["records_with_actual_routing"] == 1410
    assert counts["assistant_turns_with_actual_routing"] == 1575
    assert counts["records_with_queued_work"] == 15
    assert counts["assistant_turns_with_queued_work"] == 15
    assert counts["corrected_records"] == 375
    assert counts["unresolved_records"] == 1425
    assert counts["converted_assistant_turns"] == 375
    assert counts["unresolved_assistant_turns"] == 1590
    assert questionable == []
