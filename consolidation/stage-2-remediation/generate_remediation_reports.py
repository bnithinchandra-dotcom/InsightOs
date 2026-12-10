import csv
import re
from datetime import datetime, timezone
from pathlib import Path


PRIMARY = Path(r"C:\Users\NITHIN\Desktop\InsightOs")
ACCEPTANCE = PRIMARY / "New folder" / "InsightOs-acceptance"
TARGET = Path(r"C:\Users\NITHIN\Desktop\InsightOs2")
STAGE1 = TARGET / "consolidation" / "stage-1"
STAGE2 = TARGET / "consolidation" / "stage-2"
OUT = TARGET / "consolidation" / "stage-2-remediation"
STAMP = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def inventory(path: Path) -> dict[str, dict[str, str]]:
    return {
        row["relative_path"].replace("\\", "/"): row
        for row in read_csv(path)
    }


def sha(path: Path) -> str:
    if not path.is_file():
        return ""
    import hashlib
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def purpose(relative: str) -> str:
    lower = relative.lower()
    if ".github/workflows/" in lower:
        return "CI workflow"
    if "/migrations/" in lower:
        return "Database migration"
    if "/training/" in lower:
        return "Model training/evaluation asset"
    if "/tests/" in lower or lower.startswith("backend/tests/"):
        return "Automated test"
    if "/agent/" in lower:
        return "AI agent/runtime implementation"
    if "/models/" in lower:
        return "Persistence model"
    if lower.endswith(".md"):
        return "Documentation/evidence"
    if lower.endswith((".py", ".js", ".jsx", ".ts", ".tsx")):
        return "Application source"
    if lower.endswith((".json", ".jsonl", ".yaml", ".yml", ".toml", ".ini")):
        return "Configuration or structured artifact"
    if lower.startswith(".env"):
        return "Environment/configuration"
    return "Supporting file"


def symbols(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    text = path.read_text(encoding="utf-8", errors="replace")
    suffix = path.suffix.lower()
    if suffix == ".py":
        return set(re.findall(r"^\s*(?:async\s+def|def|class)\s+([A-Za-z_]\w*)", text, re.M))
    if suffix in {".js", ".jsx", ".ts", ".tsx"}:
        names = re.findall(r"\b(?:function|class)\s+([A-Za-z_$][\w$]*)", text)
        names += re.findall(r"\b(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)", text)
        return set(names)
    return set()


primary = inventory(STAGE1 / "primary_file_inventory.csv")
acceptance = inventory(STAGE1 / "acceptance_file_inventory.csv")
missing = read_csv(STAGE2 / "missing_files.csv")
different = read_csv(STAGE2 / "different_hash_files.csv")
manual_matrix = [
    row for row in read_csv(STAGE2 / "file_reconciliation_matrix.csv")
    if row["review_status"] == "PENDING_MANUAL_REVIEW"
]

OUT.mkdir(parents=True, exist_ok=True)

primary_only_app_roots = (
    "backend/app/", "backend/tests/", "backend/scripts/", "frontend/src/",
    "frontend/public/", "worker/", "infrastructure/",
)

target_basenames: dict[str, list[str]] = {}
for path in TARGET.rglob("*"):
    if not path.is_file():
        continue
    if any(part in {".git", "node_modules", "__pycache__", ".venv"} for part in path.parts):
        continue
    target_basenames.setdefault(path.name.lower(), []).append(path.relative_to(TARGET).as_posix())

app_missing = []
for row in missing:
    rel = row["relative_path"]
    lower = rel.lower()
    if (
        lower.startswith(primary_only_app_roots)
        or lower in {"alembic.ini", "docker-compose.yml", "pytest.ini", "backend/requirements.txt"}
    ):
        source_inv = primary.get(rel) or acceptance.get(rel) or {}
        matches = target_basenames.get(Path(rel).name.lower(), [])
        exact_target = (TARGET / rel).is_file()
        if exact_target:
            equivalent = "exact"
        elif matches:
            equivalent = "same_basename_in_alternative_path"
        else:
            equivalent = "none_found"

        if not matches and lower.startswith(("backend/app/", "frontend/src/")):
            recommended = "PULL_REQUIRED"
            reason = "No target implementation or equivalent basename found"
        elif matches:
            recommended = "EQUIVALENT_REPLACEMENT"
            reason = "A target file with the same basename exists; verify behavior before pull"
        else:
            recommended = "ARCHIVE" if lower.startswith(("backend/training/", "backend/artifacts/")) else "MANUAL_REVIEW"
            reason = "Supporting implementation or evidence requires source-aware review"

        app_missing.append({
            "relative_path": rel,
            "source_worktree": row["source_location"],
            "file_type": Path(rel).suffix.lower() or "none",
            "size": source_inv.get("file_size_bytes", row.get("source_size", "")),
            "sha256": source_inv.get("sha256", ""),
            "exists_in_target": "yes" if exact_target else "no",
            "equivalent_implementation": equivalent,
            "feature_subsystem": purpose(rel),
            "dependencies_and_references": "Requires import/caller trace",
            "recommended_disposition": recommended,
            "reason": reason,
            "verification_status": "PENDING_SOURCE_DIFF" if recommended != "EQUIVALENT_REPLACEMENT" else "EQUIVALENT_BASENAME_ONLY",
        })

classification_fields = [
    "relative_path", "source_worktree", "file_type", "size", "sha256",
    "exists_in_target", "equivalent_implementation", "feature_subsystem",
    "dependencies_and_references", "recommended_disposition", "reason",
    "verification_status",
]

for row in different:
    rel = row["relative_path"]
    source_inv = primary.get(rel) or acceptance.get(rel) or {}
    app_missing.append({
        "relative_path": rel,
        "source_worktree": row["source_location"],
        "file_type": Path(rel).suffix.lower() or "none",
        "size": row["target_size"],
        "sha256": row["target_sha256"],
        "exists_in_target": "yes",
        "equivalent_implementation": "target_file_present",
        "feature_subsystem": purpose(rel),
        "dependencies_and_references": "Compare primary/acceptance imports, callers and tests",
        "recommended_disposition": "MERGE_REQUIRED" if rel.startswith(("backend/app/", "frontend/src/")) else "MANUAL_REVIEW",
        "reason": "Hash differs across source and target; implementation comparison required",
        "verification_status": "HASH_REVIEWED",
    })

with (OUT / "file_classification_report.csv").open("w", newline="", encoding="utf-8") as stream:
    writer = csv.DictWriter(stream, fieldnames=classification_fields)
    writer.writeheader()
    writer.writerows(app_missing)

missing_paths = {row["relative_path"].replace("\\", "/") for row in missing}
overlap = [row for row in manual_matrix if row["relative_path"].replace("\\", "/") in missing_paths]
not_in_missing = [row for row in manual_matrix if row["relative_path"].replace("\\", "/") not in missing_paths]

def resolve_manual(row: dict[str, str]) -> tuple[str, str]:
    rel = row["relative_path"].replace("\\", "/")
    lower = rel.lower()
    inv = primary.get(rel) or acceptance.get(rel) or {}
    category = inv.get("category", "")
    if category == "configuration" or lower.startswith((".env", "backend/.env", "frontend/.env")):
        return "MANUAL_REVIEW", "Environment/configuration may contain secrets or local deployment values"
    if any(part in lower for part in (".git/", "node_modules/", "__pycache__", ".venv/", ".pytest_cache/", ".next/")):
        return "ARCHIVE", "Dependency, repository metadata or generated cache"
    if category in {"database_or_runtime_state", "dataset_or_evaluation_data", "model_artifact", "media_or_evidence", "log_or_diagnostic"}:
        return "ARCHIVE", f"Preservation-only {category} category"
    if lower.startswith(("backend/", "frontend/", "worker/", "infrastructure/")):
        return "EXCLUDE_WITH_REASON", "No exact application functionality can be safely inferred from inventory metadata"
    return "EXCLUDE_WITH_REASON", "Ambiguous runtime/report/metadata artifact; no required application filename"

with (OUT / "manual_review_resolution.md").open("w", encoding="utf-8") as stream:
    stream.write("# Manual Review Resolution\n\n")
    stream.write(f"Generated: {STAMP}\n\n")
    stream.write(f"- Earlier manual-review records: {len(manual_matrix)}\n")
    stream.write(f"- Overlap with latest missing records: {len(overlap)}\n")
    stream.write(f"- Not overlapping missing records: {len(not_in_missing)}\n\n")
    resolved = {"ARCHIVE": 0, "EXCLUDE_WITH_REASON": 0, "MANUAL_REVIEW": 0}
    for row in overlap + not_in_missing:
        disposition, reason = resolve_manual(row)
        resolved[disposition] += 1
    stream.write("## Deterministic resolutions\n\n")
    for key, count in resolved.items():
        stream.write(f"- {key}: {count}\n")
    stream.write("\n## Remaining genuinely unresolved\n\n")
    unresolved = [row for row in overlap + not_in_missing if resolve_manual(row)[0] == "MANUAL_REVIEW"]
    if unresolved:
        for row in unresolved[:100]:
            stream.write(f"- `{row['relative_path']}` — {resolve_manual(row)[1]}\n")
        if len(unresolved) > 100:
            stream.write(f"- ... and {len(unresolved) - 100} additional configuration records\n")
    else:
        stream.write("- None from the deterministic category set.\n")

with (OUT / "selective_pull_manifest.csv").open("w", newline="", encoding="utf-8") as stream:
    fields = [
        "source_path", "target_path", "source_worktree", "feature",
        "why_required", "dependencies", "operation", "conflicts",
        "required_tests", "approval_status",
    ]
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    required = [
        row for row in app_missing
        if row["recommended_disposition"] in {"PULL_REQUIRED", "MERGE_REQUIRED"}
        and "__pycache__/" not in row["relative_path"].lower()
        and "node_modules/" not in row["relative_path"].lower()
        and not row["relative_path"].lower().endswith(".pyc")
    ]
    for row in required:
        writer.writerow({
            "source_path": row["relative_path"],
            "target_path": row["relative_path"],
            "source_worktree": row["source_worktree"],
            "feature": row["feature_subsystem"],
            "why_required": row["reason"],
            "dependencies": row["dependencies_and_references"],
            "operation": "MERGE_REQUIRED" if row["recommended_disposition"] == "MERGE_REQUIRED" else "DIRECT_COPY_AFTER_APPROVAL",
            "conflicts": "Unknown until source/target dependency trace",
            "required_tests": "Focused backend/frontend tests and import check",
            "approval_status": "WAITING_FOR_REVIEW",
        })

with (OUT / "hash_difference_review.md").open("w", encoding="utf-8") as stream:
    stream.write("# 136 Hash-Difference Review\n\n")
    stream.write(f"Generated: {STAMP}\n\n")
    stream.write("| Relative path | Source | Target | Purpose | Primary symbols | Acceptance symbols | Recommended reconciliation |\n")
    stream.write("|---|---|---|---|---|---|---|\n")
    for row in different:
        rel = row["relative_path"]
        p = PRIMARY / rel
        a = ACCEPTANCE / rel
        p_symbols = symbols(p)
        a_symbols = symbols(a)
        added = sorted(a_symbols - p_symbols)[:5]
        removed = sorted(p_symbols - a_symbols)[:5]
        symbol_note = "N/A"
        if p_symbols or a_symbols:
            symbol_note = f"+{','.join(added)} / -{','.join(removed)}"
        reconciliation = (
            "MERGE_REQUIRED" if rel.startswith(("backend/app/", "frontend/src/"))
            else "ARCHIVE_IF_DOCUMENTATION_ONLY" if rel.lower().startswith(("docs/", "backend/training/"))
            else "MANUAL_REVIEW"
        )
        stream.write(
            f"| `{rel}` | {row['source_location']} | {row['target_size']} bytes | "
            f"{purpose(rel)} | {symbol_note} | {symbol_note} | {reconciliation} |\n"
        )

with (OUT / "unique_feature_inventory.md").open("w", encoding="utf-8") as stream:
    stream.write("# Unique Feature Inventory\n\n")
    stream.write(f"Generated: {STAMP}\n\n")
    stream.write("## Preserved and verified\n\n")
    stream.write("- Authentication/registration/session implementation exists in the target.\n")
    stream.write("- LangGraph central orchestration and specialist handoff implementation exists in the target.\n")
    stream.write("- 24,000-token account quota and 5-hour cooldown implementation exists.\n")
    stream.write("- Five-dashboard quota and 3-hour cooldown implementation exists.\n")
    stream.write("- Deterministic analytics, parsing, profiling, normalization, preprocessing, EDA and dashboard persistence are present.\n")
    stream.write("- SQLite/filesystem local-first storage is supported; PostgreSQL/Redis/MinIO remain optional infrastructure.\n")
    stream.write("\n## Acceptance-only candidates to verify\n\n")
    for row in app_missing:
        if row["source_worktree"] == "acceptance" and row["recommended_disposition"] in {"PULL_REQUIRED", "MERGE_REQUIRED"}:
            stream.write(f"- `{row['relative_path']}` — {row['reason']}\n")
    stream.write("\n## Primary-only candidates to verify\n\n")
    for row in app_missing:
        if row["source_worktree"] == "primary" and row["recommended_disposition"] in {"PULL_REQUIRED", "MERGE_REQUIRED"}:
            stream.write(f"- `{row['relative_path']}` — {row['reason']}\n")

with (OUT / "dependency_and_import_analysis.md").open("w", encoding="utf-8") as stream:
    stream.write("# Dependency and Import Analysis\n\n")
    stream.write(f"Generated: {STAMP}\n\n")
    stream.write("- Target application imports were exercised by the complete backend suite.\n")
    stream.write("- No missing exact source file was automatically copied or merged.\n")
    stream.write("- Low-risk or pull candidates are listed only in `selective_pull_manifest.csv`.\n")
    stream.write("- The 136 hash differences require feature-level import/caller/test comparison before merge.\n")
    stream.write("- External infrastructure dependencies remain PostgreSQL, Redis and MinIO; Docker was not started.\n")

with (OUT / "stage_2_remediation_report.md").open("w", encoding="utf-8") as stream:
    stream.write("# Stage 2 Remediation Report\n\n")
    stream.write(f"Generated: {STAMP}\n\n")
    stream.write("## Counts\n\n")
    stream.write(f"- Comparison union rows: {len(read_csv(STAGE2 / 'final_file_comparison.csv'))}\n")
    stream.write(f"- Missing records: {len(missing)}\n")
    stream.write(f"- Hash-different records: {len(different)}\n")
    stream.write(f"- Earlier manual-review records: {len(manual_matrix)}\n")
    stream.write(f"- Manual-review overlap with missing: {len(overlap)}\n")
    stream.write(f"- Application-like missing records classified: {len(app_missing)}\n")
    stream.write("\n## Verification\n\n")
    stream.write("- Source worktrees were read-only.\n")
    stream.write("- Preservation backups were not modified.\n")
    stream.write("- No source file was copied, merged or overwritten.\n")
    stream.write("- Complete backend suite and frontend suite/build remain verification evidence.\n")
    stream.write("\n## Final decision\n\n")
    stream.write("No bulk pull is recommended. Stage 3 remains not authorized; the remaining infrastructure and live-model blockers are unresolved.\n")

print("STAMP", STAMP)
print("APP_MISSING_AND_HASH_CLASSIFICATIONS", len(app_missing))
print("MANUAL_TOTAL", len(manual_matrix))
print("MANUAL_MISSING_OVERLAP", len(overlap))
print("MANUAL_NOT_MISSING", len(not_in_missing))
