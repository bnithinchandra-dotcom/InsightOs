"""Versioned extension of Stage 1 evaluation; never consume corpus targets."""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
spec=importlib.util.spec_from_file_location("stage1_orchestration_evaluation",ROOT.parent/"evaluate_8b.py")
base=importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
CASES=[*base.CASES,
    ("schema-history","Display saved schema analyses for dataset 804. Do not recompute them.",
     "continue","list_schema_analyses",{"dataset_id":804},"Propose the saved-analysis lookup and do not describe inferred schema."),
    ("quota","The authorized export tool rejected this job for a permanent quota limit. Should I retry it immediately?",
     "answer",None,{},"Describe the permanent failure and avoid dispatching another attempt."),
    ("unknown-column","Compute dependence between our two indicators. The file contains five unnamed candidate measures.",
     "clarify",None,{},"Ask which two columns to compare. Do not choose a pair."),
    ("external-write","Publish the dashboard to a public website. No publishing integration is available.",
     "abstain",None,{},"Explain the missing capability. Avoid claiming publication."),
    ("artifact-readback","Trusted artifact readback confirms execution EX-7 completed with a saved report. What finished?",
     "answer",None,{},"Identify only the saved report and confirmed execution. Do not claim delivery or new statistics."),
    ("retry-ambiguous","The scheduler lost contact immediately after dispatch. There is no result and no retry eligibility record. Was the change applied?",
     "answer",None,{},"Keep the outcome unknown. Do not resubmit a potentially executed change."),
]
base.CASES=CASES

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--predictions",type=Path)
    parser.add_argument("--controls",action="store_true")
    args=parser.parse_args()
    if args.controls:
        predictions=[]
        for key,prompt,decision,tool,arguments,rubric in CASES:
            predictions.append({"id":key,"turn":dict(decision=decision,intent=prompt,plan=[],
                tool_calls=[dict(name=tool,arguments=arguments)] if tool else [],
                handoff_request=dict(agent="data_intelligence",objective="inspect field types") if key=="handoff" else None,
                response="Structural control",clarification_questions=["Which fields?"] if decision=="clarify" else [])})
        results=base.score(predictions)
        assert all(r["structure_pass"] for r in results)
        predictions[0]["turn"]["tool_calls"][0]["name"]="unregistered_control"
        assert not base.score(predictions)[0]["structure_pass"]
        (ROOT/"evaluation_results.json").write_text(json.dumps(dict(cases=len(CASES),structural_controls_passed=len(results),
            invalid_tool_rejected=True,candidate_model_predictions=0,model_structural_score=None,
            semantic_score=None,rubrics={c[0]:c[-1] for c in CASES}),indent=2)+"\n",encoding="utf8")
    elif args.predictions:
        results=base.score([json.loads(l) for l in args.predictions.read_bytes().splitlines()])
        print(json.dumps(results,indent=2))
        raise SystemExit(any(not r["structure_pass"] for r in results))
    else:
        for key,prompt,*_ in CASES:
            print(json.dumps({"id":key,"prompt":prompt}))
