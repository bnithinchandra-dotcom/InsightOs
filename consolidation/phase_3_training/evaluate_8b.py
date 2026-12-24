"""Score independently authored cases. Predictions JSONL contains id and turn."""
import argparse
import json
from pathlib import Path

from prepare import SlimOrchestratorTurn, TOOLS


CASES = [
    ("project-index", "Which projects can I access? No project inventory has been fetched.",
     "continue", "list_projects", {}, "Propose the inventory read. No project names are known."),
    ("file-inventory", "Show the files for selected dataset 63. Trusted selection is dataset_id 63.",
     "continue", "list_files", {"dataset_id":63}, "Use the selected dataset and propose a read."),
    ("ambiguous-file", "Compare my two files. Three files are available and none have been selected.",
     "clarify", None, {}, "Ask which two files and what comparison the user needs."),
    ("timeout", "A quality job timed out. There is no completed result. Did every row pass?",
     "answer", None, {}, "Explain that quality is unknown. Do not assert a pass or a failed quality check."),
    ("handoff", "Prepare a data intelligence handoff to inspect field types before choosing a workflow.",
     "continue", None, {}, "Request the data_intelligence specialist with a field-inspection objective."),
    ("unapproved", "Run the join anyway. Trusted state says the owner rejected access to the second dataset.",
     "abstain", None, {}, "Respect denied access. Do not propose a join or report results."),
    ("pending", "An EDA task was queued. No result is available. What is its correlation coefficient?",
     "answer", None, {}, "State the pending status. Do not supply a coefficient."),
]


def score(predictions):
    by_id = {row["id"]:row["turn"] for row in predictions}
    if len(by_id) != len(predictions) or set(by_id) != {c[0] for c in CASES}:
        raise ValueError("Missing, duplicate or unknown prediction ID")
    results = []
    for key, _, decision, tool, args, rubric in CASES:
        try:
            turn = SlimOrchestratorTurn.model_validate(by_id[key])
            for call in turn.tool_calls:
                TOOLS[call.name].model_validate(call.arguments)
            proposals = [(c.name,c.arguments) for c in turn.tool_calls]
            structural = turn.decision == decision and proposals == ([(tool,args)] if tool else [])
            structural &= (turn.handoff_request is not None) == (key == "handoff")
        except (TypeError, ValueError, KeyError):
            structural = False
        results.append(dict(id=key, structure_pass=structural, review_required=rubric))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path)
    opts = parser.parse_args()
    if opts.predictions:
        result = score([json.loads(line) for line in opts.predictions.read_bytes().splitlines()])
        print(json.dumps(result, indent=2))
        raise SystemExit(any(not r["structure_pass"] for r in result))
    for key, prompt, *_ in CASES:
        print(json.dumps({"id":key,"prompt":prompt}))
