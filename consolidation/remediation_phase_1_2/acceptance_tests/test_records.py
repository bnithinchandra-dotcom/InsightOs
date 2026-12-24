import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "consolidation/remediation_phase_1_2"


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def test_every_8b_turn_has_disposition():
    result = module(BASE / "8b_record_resolution/build_register.py", "record12").build()
    assert result["assistant_turns"] == 2175
    assert result["records"] == 1800
    assert result["unresolved_records"] == 1425
    assert result["turn_dispositions"] == {"requires_tool_arguments": 1575, "recoverable_original": 375, "safe_turn_extractable": 210, "requires_backend_evidence": 15}


def test_4b_id_bindings_and_arithmetic():
    result = module(BASE / "4b_provenance/audit.py", "audit12").audit()
    assert result == {"records": 900, "corrected_records": 450, "unchanged_records": 450, "lift_corrections": 300, "pearson_corrections": 150}
