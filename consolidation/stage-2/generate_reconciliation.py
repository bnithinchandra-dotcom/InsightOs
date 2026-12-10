import csv
from pathlib import Path


STAGE1 = Path(r"C:\Users\NITHIN\Desktop\InsightOs2\consolidation\stage-1")
STAGE2 = Path(r"C:\Users\NITHIN\Desktop\InsightOs2\consolidation\stage-2")


def read_inventory(path: Path) -> dict[str, dict[str, str]]:
    result = {}
    with path.open("r", newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            result[row["relative_path"].replace("\\", "/")] = row
    return result


def domain_and_treatment(rel: str, primary: dict[str, str] | None, acceptance: dict[str, str] | None) -> tuple[str, str, str, str]:
    value = rel.lower().replace("\\", "/")
    source = primary or acceptance or {}
    category = source.get("category", "other")

    if category == "git_metadata" or "/.git/" in value or value.startswith(".git/") or value == ".git":
        return "Git metadata", "ARCHIVE_ONLY", "Required", "Git and repository metadata must remain in the backup"
    if category == "model_artifact" or "model" in value or "tokenizer" in value:
        return "Model management", "ARCHIVE_ONLY", "Required", "Large model/training assets must not be copied into the clean application"
    if category == "dataset_or_evaluation_data" or "/training/" in value or "/dataset" in value:
        return "Data/evaluation", "ARCHIVE_ONLY", "Required", "Dataset and evaluation assets must remain recoverable"
    if category == "database_or_runtime_state" or ".sqlite" in value or "/.venv/" in value:
        return "Runtime/persistence", "ARCHIVE_ONLY", "Required", "Runtime state/cache is not source code"
    if category == "dependency_or_cache" or "node_modules" in value or "__pycache__" in value:
        return "Dependencies/cache", "ARCHIVE_ONLY", "Required", "Dependency/cache output is reproducible but must remain inventoried"
    if category == "configuration":
        return "Configuration", "NEEDS_MANUAL_REVIEW", "Required", "Configuration may contain secrets or local environment values"
    if category == "documentation_or_report":
        return "Documentation", "MERGE_CONTENT", "Recommended", "Docs contain overlapping and acceptance-only implementation evidence"
    if category == "log_or_diagnostic" or "evidence" in value:
        return "Evidence/logging", "ARCHIVE_ONLY", "Required", "Diagnostic evidence may be useful but is not application source"
    if category in {"source_code", "dependency_lock"} or value.startswith("backend/") or value.startswith("frontend/"):
        domain = "Backend" if value.startswith("backend/") else "Frontend" if value.startswith("frontend/") else "Architecture"
        if primary and acceptance:
            return domain, "MERGE_CONTENT", "Recommended", "Both worktrees contain overlapping implementation"
        if primary:
            return domain, "COPY_PRIMARY_CANDIDATE", "Recommended", "Implementation is primary-only"
        return domain, "COPY_ACCEPTANCE_CANDIDATE", "Recommended", "Implementation is acceptance-only"
    if category == "media_or_evidence":
        return "Evidence/assets", "ARCHIVE_ONLY", "Required", "Media assets are generated/evidence output unless explicitly referenced"
    return "Other", "NEEDS_MANUAL_REVIEW", "Required", "No safe automatic disposition exists"


def relationship(primary: dict[str, str] | None, acceptance: dict[str, str] | None) -> str:
    if primary and not acceptance:
        return "primary_only"
    if acceptance and not primary:
        return "acceptance_only"
    if primary and acceptance:
        ph = primary["sha256"]
        ah = acceptance["sha256"]
        if ph and ah and ph == ah:
            return "identical"
        if ph or ah:
            return "different"
        return "presence_only"
    return "missing"


primary = read_inventory(STAGE1 / "primary_file_inventory.csv")
acceptance = read_inventory(STAGE1 / "acceptance_file_inventory.csv")
paths = sorted(set(primary) | set(acceptance))

fields = [
    "relative_path",
    "primary_presence",
    "acceptance_presence",
    "primary_sha256",
    "acceptance_sha256",
    "content_relationship",
    "feature_domain",
    "recommended_target_treatment",
    "backup_archive_requirement",
    "reason",
    "review_status",
]

with (STAGE2 / "file_reconciliation_matrix.csv").open("w", newline="", encoding="utf-8") as output:
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for rel in paths:
        p = primary.get(rel)
        a = acceptance.get(rel)
        domain, treatment, archive, reason = domain_and_treatment(rel, p, a)
        review = "REVIEWED_AUTOMATICALLY"
        if treatment == "NEEDS_MANUAL_REVIEW":
            review = "PENDING_MANUAL_REVIEW"
        writer.writerow({
            "relative_path": rel,
            "primary_presence": "yes" if p else "no",
            "acceptance_presence": "yes" if a else "no",
            "primary_sha256": p["sha256"] if p else "",
            "acceptance_sha256": a["sha256"] if a else "",
            "content_relationship": relationship(p, a),
            "feature_domain": domain,
            "recommended_target_treatment": treatment,
            "backup_archive_requirement": archive,
            "reason": reason,
            "review_status": review,
        })

print(f"FILE_RECONCILIATION_ROWS={len(paths)}")
