from __future__ import annotations

import csv
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(os.environ.get("INSIGHTOS_DATASETS_DIR", ROOT.parent / "Insightos Datasets")) / "8b"
PHASE1 = ROOT / "consolidation/remediation_phase_1/8b_remediation"
PHASE11 = ROOT / "consolidation/remediation_phase_1_1/8b_acceptance"
OUT = Path(__file__).resolve().parent
SPLITS = ("train", "validation", "held_out")


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build():
    with (PHASE11 / "unresolved_turn_register.csv").open(encoding="utf-8", newline="") as f:
        unresolved = {(r["split"], r["record_id"]): r for r in csv.DictReader(f)}
    corrected = {(split, r["id"]): r for split in SPLITS for r in read(PHASE1 / f"corrected_{split}.jsonl")}
    turns, parents, seen_unresolved, seen_corrected = [], [], set(), set()
    for split in SPLITS:
        source = next(DATA.glob(f"{split}*.jsonl"))
        for record in read(source):
            key = (split, record["id"])
            assert key not in seen_unresolved and key not in seen_corrected
            unresolved_row = unresolved.get(key)
            if unresolved_row:
                seen_unresolved.add(key)
                indices = [int(i) for i in unresolved_row["unresolved_assistant_turn_indices"].split(",") if i]
                reasons = unresolved_row["reasons"].split(";")
                assert len(indices) == len(reasons)
                reason_by_index = dict(zip(indices, reasons))
            else:
                assert key in corrected
                seen_corrected.add(key)
                reason_by_index = {}
            messages = [m for m in record["messages"] if m["role"] == "assistant"]
            dispositions = []
            for index, message in enumerate(messages, 1):
                output = json.loads(message["content"])
                routing = output.get("routing_handoff") or {}
                execution = output.get("execution_state") or {}
                proposals = output.get("tool_calls", [])
                reason = reason_by_index.get(index)
                if reason == "actual_specialist_routing_missing_exact_tool_arguments":
                    disposition = "requires_tool_arguments" if not proposals else "recoverable_original"
                elif reason == "queued_work_requires_backend_execution_evidence":
                    disposition = "requires_backend_evidence"
                elif reason:
                    disposition = "requires_new_example"
                elif unresolved_row:
                    disposition = "safe_turn_extractable"
                else:
                    disposition = "recoverable_original"
                dispositions.append(disposition)
                completed = execution.get("completed_actions") or []
                evidence = "source_context_claim_only" if completed else "none"
                turns.append({
                    "split": split, "record_id": record["id"], "assistant_turn_index": index,
                    "original_routing_state": routing.get("handoff_state"),
                    "original_target_specialist": routing.get("target_specialist"),
                    "original_execution_state": execution.get("status"),
                    "original_ordered_steps": json.dumps(output.get("ordered_steps"), ensure_ascii=False),
                    "original_tool_proposals": json.dumps(proposals, ensure_ascii=False),
                    "evidence_availability": evidence,
                    "backend_event_state": "proposal_only_unverified" if execution.get("status") == "queued" else "no_verified_backend_event",
                    "disposition": disposition,
                    "evidence_reference": "",
                    "reason": reason or ("safe turn in unresolved parent; sequence review required" if unresolved_row else "Phase 1 converted no-handoff turn; source approval pending"),
                    "approval_status": record.get("approval_status", "unknown"),
                })
            parent_disposition = "recoverable_original" if not unresolved_row else ("requires_backend_evidence" if "requires_backend_evidence" in dispositions else "requires_tool_arguments" if "requires_tool_arguments" in dispositions else "requires_new_example")
            parents.append({"split": split, "record_id": record["id"], "assistant_turn_count": len(messages), "turn_dispositions": json.dumps(dispositions), "parent_disposition": parent_disposition, "context_sequence_review": "required" if unresolved_row else "Phase 1 converted subset", "approval_status": record.get("approval_status", "unknown")})
    assert seen_unresolved == set(unresolved)
    assert seen_corrected == set(corrected)
    assert len(turns) == 2175 and len(parents) == 1800
    counts = Counter(t["disposition"] for t in turns)
    assert counts["safe_turn_extractable"] == 210
    assert counts["requires_tool_arguments"] == 1575
    assert counts["requires_backend_evidence"] == 15
    assert counts["recoverable_original"] == 375
    for filename, records in (("RECORD_DISPOSITION_REGISTER.csv", turns), ("PARENT_RECORD_DISPOSITION_REGISTER.csv", parents)):
        with (OUT / filename).open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(records[0])); writer.writeheader(); writer.writerows(records)
    (OUT / "before_after_examples.json").write_text(json.dumps({"safe_turn": next(t for t in turns if t["disposition"] == "safe_turn_extractable"), "routing_turn": next(t for t in turns if t["disposition"] == "requires_tool_arguments"), "queued_turn": next(t for t in turns if t["disposition"] == "requires_backend_evidence")}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"assistant_turns": len(turns), "records": len(parents), "turn_dispositions": dict(counts), "unresolved_records": len(unresolved)}


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
