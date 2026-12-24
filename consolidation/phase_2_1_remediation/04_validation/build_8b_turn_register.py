"""Classify every candidate turn by actual runtime fields and source context."""
import hashlib
import json
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "03_datasets/8b/turn_register.jsonl"
items = []
counts = Counter()
for split in ("train", "validation", "held_out"):
    path = BASE / "03_datasets/8b" / f"{split}.jsonl"
    for ordinal, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        row = json.loads(line)
        for message_index, message in enumerate(row["messages"]):
            if message["role"] != "assistant":
                continue
            target = json.loads(message["content"])
            decision = target["decision"]
            predecessor_roles = [m["role"] for m in row["messages"][:message_index]]
            reasons = []
            if decision == "continue" and not target["tool_calls"] and target["handoff_request"] is None:
                reasons.append("continuation_without_executable_proposal_requires_semantic_review")
            if decision == "clarify":
                reasons.append("clarification_semantics_require_review")
            if decision == "abstain":
                reasons.append("refusal_semantics_require_review")
            items.append({"split": split, "source_ordinal": ordinal, "record_id": row.get("id"), "message_index": message_index, "turn_index": sum(m["role"] == "assistant" for m in row["messages"][:message_index + 1]), "decision": decision, "tool_call_count": len(target["tool_calls"]), "handoff_agent": (target["handoff_request"] or {}).get("agent"), "preceding_roles": predecessor_roles, "target_sha256": hashlib.sha256(message["content"].encode()).hexdigest(), "status": "unresolved", "reasons": reasons or ["semantic_and_evidence_review_pending"]})
            counts[decision] += 1
if len(items) != 2175:
    raise ValueError(len(items))
OUT.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in items) + "\n", encoding="utf-8")
print(dict(counts))
