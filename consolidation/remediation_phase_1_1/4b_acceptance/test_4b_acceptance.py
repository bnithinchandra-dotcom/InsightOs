import importlib.util
from pathlib import Path


def test_all_4b_records_and_arithmetic():
    path = Path(__file__).with_name("audit.py")
    spec = importlib.util.spec_from_file_location("audit_4b", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.audit() == {
        "records": 900, "corrected_records": 450, "unchanged_records": 450,
        "lift_corrections": 300, "pearson_corrections": 150,
    }
