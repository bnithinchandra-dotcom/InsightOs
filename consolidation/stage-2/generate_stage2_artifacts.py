import csv
import hashlib
import os
import subprocess
from pathlib import Path


PRIMARY = Path(r"C:\Users\NITHIN\Desktop\InsightOs")
ACCEPTANCE = PRIMARY / "New folder" / "InsightOs-acceptance"
TARGET = Path(r"C:\Users\NITHIN\Desktop\InsightOs2")
STAGE1 = TARGET / "consolidation" / "stage-1"
OUT = TARGET / "consolidation" / "stage-2"
PRESERVATION = TARGET / "_preservation"
BACKUP_MANIFEST = STAGE1 / "backup_sha256_manifest.csv"
BACKUP_VERIFICATION = OUT / "backup_hash_independent_verification.csv"

COMPARISON_OUTPUTS = {
    "consolidation/stage-2/target_file_inventory.csv",
    "consolidation/stage-2/final_file_comparison.csv",
    "consolidation/stage-2/missing_files.csv",
    "consolidation/stage-2/different_hash_files.csv",
    "consolidation/stage-2/target_only_files.csv",
    "consolidation/stage-2/ignored_and_untracked_reconciliation.csv",
    "consolidation/stage-2/file_disposition_manifest.csv",
    "consolidation/stage-2/primary_file_dispositions.csv",
    "consolidation/stage-2/acceptance_file_dispositions.csv",
    "consolidation/stage-2/source_backup_drift.csv",
    "consolidation/stage-2/file_reconciliation_matrix.csv",
    "consolidation/stage-2/feature_reconciliation_matrix.csv",
    "consolidation/stage-2/stage_2_completion_report.md",
    "consolidation/stage-2/final_validation.md",
    "consolidation/stage-2/backend_test_report.md",
    "consolidation/stage-2/application_smoke_test_report.md",
    "consolidation/stage-2/frontend_test_report.md",
    "consolidation/stage-2/quota_test_report.md",
    "consolidation/stage-2/quota_policy_and_implementation_report.md",
    "consolidation/stage-2/langgraph_three_agent_verification.md",
    "consolidation/stage-2/risk_register.md",
    "consolidation/stage-2/feature_parity_report.md",
    "consolidation/stage-2/feature_reconciliation_report.md",
    "consolidation/stage-2/pre_stage_3_readiness_report.md",
    "consolidation/stage-2/stage_2_completion_report.md",
    "consolidation/stage-2/test_coverage_and_validation_gap_report.md",
    "consolidation/stage-2/migration_reconciliation_report.md",
    "consolidation/stage-2/feature_reconciliation_report.md",
    "consolidation/stage-2/test_coverage_and_validation_gap_report.md",
    "consolidation/stage-2/pre_stage_3_readiness_report.md",
    "consolidation/documentation-audit/documentation_reconciliation_summary.md",
    "consolidation/documentation-audit/semantic_duplicate_report.md",
    "consolidation/documentation-audit/documentation_code_verification.csv",
    "consolidation/documentation-audit/documentation_pull_manifest.csv",
    "consolidation/documentation-audit/documentation_worktree_inventory.csv",
    "consolidation/documentation-audit/unresolved_reference_investigation.csv",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def category_for(relative: str) -> str:
    lower = relative.lower().replace("\\", "/")
    suffix = Path(relative).suffix.lower()
    if lower == ".git" or lower.startswith(".git/") or "/.git/" in lower:
        return "git_metadata"
    if lower.startswith("_preservation/"):
        return "preservation_backup"
    if any(token in lower for token in ("/.venv/", "/venv/", "/site-packages/", "/node_modules/", "/__pycache__/", "/.pytest_cache/")):
        return "dependency_or_cache"
    if lower.startswith("frontend/dist/"):
        return "generated_build_output"
    if suffix in {".safetensors", ".bin", ".gguf", ".pt", ".pth", ".onnx"}:
        return "model_artifact"
    if suffix in {".jsonl", ".csv", ".parquet", ".arrow", ".feather"}:
        return "dataset_or_evaluation_data"
    if suffix in {".sqlite", ".sqlite3", ".db"} or Path(relative).name.lower() in {"wal", "shm"}:
        return "database_or_runtime_state"
    if Path(relative).name.lower().startswith(".env") or suffix in {".ini", ".toml", ".yaml", ".yml"}:
        return "configuration"
    if suffix in {".lock"}:
        return "dependency_lock"
    if suffix in {".py", ".js", ".jsx", ".ts", ".tsx", ".css", ".html"}:
        return "source_code"
    if suffix in {".md", ".txt", ".rst"}:
        return "documentation_or_report"
    if suffix in {".log", ".xml"} or "/logs/" in lower or "/evidence/" in lower:
        return "log_or_diagnostic"
    if suffix in {".png", ".jpg", ".jpeg", ".pdf", ".svg"}:
        return "media_or_evidence"
    return "other"


def git_file_sets(root: Path) -> dict[str, set[str]]:
    commands = {
        "tracked": ["ls-files", "-z"],
        "staged": ["diff", "--cached", "--name-only", "-z"],
        "modified": ["diff", "--name-only", "-z"],
        "untracked": ["ls-files", "--others", "--exclude-standard", "-z"],
        "ignored": ["ls-files", "--others", "--ignored", "--exclude-standard", "-z"],
    }
    result: dict[str, set[str]] = {}
    for label, args in commands.items():
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if proc.returncode != 0:
            result[label] = set()
            continue
        result[label] = {
            entry.decode("utf-8", "surrogateescape").replace("\\", "/").casefold()
            for entry in proc.stdout.split(b"\0")
            if entry
        }
    return result


def git_state(relative: str, sets: dict[str, set[str]]) -> str:
    key = relative.replace("\\", "/").casefold()
    if key in sets["staged"]:
        return "staged"
    if key in sets["modified"]:
        return "modified"
    if key in sets["untracked"]:
        return "untracked"
    if key in sets["ignored"]:
        return "ignored"
    if key in sets["tracked"]:
        return "tracked"
    return "untracked_or_excluded"


def inventory_from_csv(path: Path) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    with path.open("r", newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            relative = row["relative_path"].replace("\\", "/")
            result[relative] = {
                "size": row["file_size_bytes"],
                "sha256": row["sha256"],
                "hash_status": row["hash_status"],
                "git_status": row["git_tracking_state"],
                "category": row["category"],
                "kind": row["is_symlink_or_junction"],
                "link_target": row["link_target"],
            }
    return result


def is_link(path: Path) -> bool:
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def target_inventory(git_sets: dict[str, set[str]]) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for current, dirs, files in os.walk(TARGET, topdown=True, followlinks=False):
        current_path = Path(current)
        kept_dirs = []
        for name in dirs:
            item = current_path / name
            relative = item.relative_to(TARGET).as_posix()
            if relative == "_preservation":
                continue
            if is_link(item):
                result[relative] = {
                    "size": "0",
                    "sha256": "",
                    "hash_status": "not_hashed_link",
                    "git_status": git_state(relative, git_sets),
                    "category": category_for(relative),
                    "kind": "junction" if hasattr(item, "is_junction") and item.is_junction() else "symlink",
                    "link_target": os.readlink(item),
                }
            else:
                kept_dirs.append(name)
        dirs[:] = kept_dirs

        for name in files:
            path = current_path / name
            relative = path.relative_to(TARGET).as_posix()
            if relative in COMPARISON_OUTPUTS:
                continue
            if is_link(path):
                try:
                    link_target = os.readlink(path)
                    hash_status = "not_hashed_link"
                except OSError:
                    link_target = "UNREADABLE"
                    hash_status = "link_unreadable"
                result[relative] = {
                    "size": "0",
                    "sha256": "",
                    "hash_status": hash_status,
                    "git_status": git_state(relative, git_sets),
                    "category": category_for(relative),
                    "kind": "symlink",
                    "link_target": link_target,
                }
                continue
            try:
                size = path.stat().st_size
                digest = sha256(path)
                result[relative] = {
                    "size": str(size),
                    "sha256": digest,
                    "hash_status": "ok",
                    "git_status": git_state(relative, git_sets),
                    "category": category_for(relative),
                    "kind": "false",
                    "link_target": "",
                }
            except OSError as error:
                result[relative] = {
                    "size": "",
                    "sha256": "",
                    "hash_status": f"hash_failed:{type(error).__name__}",
                    "git_status": git_state(relative, git_sets),
                    "category": category_for(relative),
                    "kind": "false",
                    "link_target": "",
                }

    verification_rows = list(csv.DictReader(BACKUP_VERIFICATION.open("r", newline="", encoding="utf-8-sig")))
    if verification_rows:
        raise RuntimeError(
            "Preservation backup verification contains exceptions; refusing to trust backup hashes."
        )
    with BACKUP_MANIFEST.open("r", newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            if row["hash_status"] not in {"ok", "not_hashed_link"}:
                continue
            backup = row["backup"]
            relative = f"_preservation/{backup}/{row['relative_path'].replace(chr(92), '/')}"
            result[relative] = {
                "size": row["file_size_bytes"],
                "sha256": row["sha256"],
                "hash_status": row["hash_status"],
                "git_status": git_state(relative, git_sets),
                "category": "preservation_backup",
                "kind": "symlink" if row["hash_status"] == "not_hashed_link" else "false",
                "link_target": row["link_target"],
            }
    return result


def source_disposition(source: dict[str, str], target: dict[str, str] | None) -> tuple[str, str]:
    category = source["category"]
    if category == "git_metadata":
        return "ARCHIVE_GIT_METADATA", "Repository internals are retained by the source backup; never copy as application files."
    if category == "generated_build_output":
        return "REGENERATE_BUILD_OUTPUT", "Frontend dist files are generated artifacts; rebuild from source instead of merging compiled output."
    if category == "configuration":
        return "MANUAL_REVIEW_SENSITIVE_CONFIGURATION", "Do not copy configuration without reviewing for secrets and environment-specific values."
    if category in {"model_artifact", "dataset_or_evaluation_data", "database_or_runtime_state"}:
        return "PRESERVE_AS_SOURCE_ARTIFACT", "Keep in verified preservation; do not overwrite or automatically move into the application."
    if category == "dependency_or_cache":
        return "PRESERVE_OR_REBUILD_CACHE", "Dependency/cache content is inventoried and backed up; not an application-source candidate."
    if target is None:
        if category == "documentation_or_report":
            return "SELECTIVE_DOCUMENTATION_REVIEW", "Review against the documentation pull manifest; preserve history and avoid automatic overwrite."
        return "MANUAL_SOURCE_REVIEW", "Missing from target; determine required behavior before copying or excluding."
    if source["hash_status"] == "ok" and target["hash_status"] == "ok":
        if source["sha256"] == target["sha256"]:
            return "PRESENT_IDENTICAL_IN_TARGET", "Target content has the same SHA-256 as this specific source worktree."
        return "MANUAL_CONTENT_RECONCILIATION", "Target differs from this specific source; retain both versions until behavior is reviewed."
    if source["kind"] not in {"false", ""}:
        if source["link_target"] == target["link_target"]:
            return "PRESENT_IDENTICAL_LINK_IN_TARGET", "Link target matches this source worktree."
        return "MANUAL_LINK_RECONCILIATION", "Link target differs or is unreadable; preserve evidence and review manually."
    return "MANUAL_HASH_REVIEW", "One or both contents could not be compared by SHA-256."


def target_only_disposition(target: dict[str, str]) -> tuple[str, str]:
    category = target["category"]
    if category == "git_metadata":
        return "KEEP_TARGET_GIT_METADATA", "Target repository metadata is not source application content."
    if category == "generated_build_output":
        return "TARGET_GENERATED_BUILD_OUTPUT", "Compiled frontend output is generated from source and is not an application-source candidate."
    if category == "preservation_backup":
        return "KEEP_VERIFIED_PRESERVATION", "Preservation backup content passed the independent hash verification."
    if category == "dependency_or_cache":
        return "TARGET_DEPENDENCY_OR_CACHE", "Target-only cache/dependency; retain or rebuild according to environment needs."
    if category in {"model_artifact", "dataset_or_evaluation_data"}:
        return "TARGET_ONLY_ARTIFACT", "Target-only model/data artifact; preserve pending provenance review."
    if category == "configuration":
        return "TARGET_CONFIGURATION_REVIEW", "Target-only configuration may be environment-specific or sensitive."
    return "TARGET_ONLY_REVIEW", "No same-path source exists; record as target-only and retain unless reviewed."


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


primary = inventory_from_csv(STAGE1 / "primary_file_inventory.csv")
acceptance = inventory_from_csv(STAGE1 / "acceptance_file_inventory.csv")
target_sets = git_file_sets(TARGET)
target = target_inventory(target_sets)

fields = [
    "relative_path",
    "source_worktree",
    "source_location",
    "target_location",
    "source_size",
    "target_size",
    "source_sha256",
    "target_sha256",
    "source_hash_status",
    "target_hash_status",
    "source_git_status",
    "target_git_status",
    "source_category",
    "target_category",
    "comparison_result",
    "disposition",
    "disposition_reason",
]
final_rows: list[dict[str, str]] = []
source_paths = {
    "primary": primary,
    "acceptance": acceptance,
}
all_source_paths = set(primary) | set(acceptance)
identical = different = missing = unverified = 0
same_size_different_hash = 0

for source_name, source_inventory in source_paths.items():
    for relative, source in source_inventory.items():
        target_row = target.get(relative)
        if target_row is None:
            result = "MISSING_FROM_TARGET"
            missing += 1
        elif source["hash_status"] == "ok" and target_row["hash_status"] == "ok":
            if source["sha256"] == target_row["sha256"]:
                result = "IDENTICAL_TO_SOURCE"
                identical += 1
            else:
                result = "DIFFERENT_HASH_FROM_SOURCE"
                different += 1
                if source["size"] == target_row["size"]:
                    same_size_different_hash += 1
        elif source["kind"] not in {"false", ""} and target_row["kind"] not in {"false", ""}:
            if source["link_target"] == target_row["link_target"]:
                result = "IDENTICAL_LINK_TO_SOURCE"
                identical += 1
            else:
                result = "DIFFERENT_LINK_FROM_SOURCE"
                different += 1
        else:
            result = "HASH_UNVERIFIED"
            unverified += 1
        disposition, reason = source_disposition(source, target_row)
        final_rows.append({
            "relative_path": relative,
            "source_worktree": source_name,
            "source_location": source_name,
            "target_location": "InsightOs2" if target_row else "",
            "source_size": source["size"],
            "target_size": target_row["size"] if target_row else "",
            "source_sha256": source["sha256"],
            "target_sha256": target_row["sha256"] if target_row else "",
            "source_hash_status": source["hash_status"],
            "target_hash_status": target_row["hash_status"] if target_row else "",
            "source_git_status": source["git_status"],
            "target_git_status": target_row["git_status"] if target_row else "",
            "source_category": source["category"],
            "target_category": target_row["category"] if target_row else "",
            "comparison_result": result,
            "disposition": disposition,
            "disposition_reason": reason,
        })

for relative, target_row in target.items():
    if relative in all_source_paths:
        continue
    disposition, reason = target_only_disposition(target_row)
    final_rows.append({
        "relative_path": relative,
        "source_worktree": "",
        "source_location": "",
        "target_location": "InsightOs2",
        "source_size": "",
        "target_size": target_row["size"],
        "source_sha256": "",
        "target_sha256": target_row["sha256"],
        "source_hash_status": "",
        "target_hash_status": target_row["hash_status"],
        "source_git_status": "",
        "target_git_status": target_row["git_status"],
        "source_category": "",
        "target_category": target_row["category"],
        "comparison_result": "TARGET_ONLY",
        "disposition": disposition,
        "disposition_reason": reason,
    })

final_rows.sort(key=lambda row: (row["relative_path"].casefold(), row["source_worktree"]))
OUT.mkdir(parents=True, exist_ok=True)
write_csv(OUT / "target_file_inventory.csv", [
    "relative_path", "file_size_bytes", "sha256", "hash_status",
    "git_tracking_state", "category", "is_symlink_or_junction", "link_target",
], [
    {
        "relative_path": relative,
        "file_size_bytes": row["size"],
        "sha256": row["sha256"],
        "hash_status": row["hash_status"],
        "git_tracking_state": row["git_status"],
        "category": row["category"],
        "is_symlink_or_junction": row["kind"],
        "link_target": row["link_target"],
    }
    for relative, row in sorted(target.items(), key=lambda item: item[0].casefold())
])
write_csv(OUT / "final_file_comparison.csv", fields, final_rows)
write_csv(OUT / "file_reconciliation_matrix.csv", fields, final_rows)
write_csv(OUT / "missing_files.csv", fields, [row for row in final_rows if row["comparison_result"] == "MISSING_FROM_TARGET"])
write_csv(OUT / "different_hash_files.csv", fields, [row for row in final_rows if row["comparison_result"] in {"DIFFERENT_HASH_FROM_SOURCE", "DIFFERENT_LINK_FROM_SOURCE"}])
write_csv(OUT / "target_only_files.csv", fields, [row for row in final_rows if row["comparison_result"] == "TARGET_ONLY"])
write_csv(OUT / "file_disposition_manifest.csv", fields, final_rows)
write_csv(OUT / "primary_file_dispositions.csv", fields, [
    row for row in final_rows if row["source_worktree"] == "primary"
])
write_csv(OUT / "acceptance_file_dispositions.csv", fields, [
    row for row in final_rows if row["source_worktree"] == "acceptance"
])
write_csv(OUT / "ignored_and_untracked_reconciliation.csv", fields, [
    row for row in final_rows
    if row["source_git_status"] in {"ignored", "untracked"}
    or row["target_git_status"] in {"ignored", "untracked"}
])

print("PRIMARY_FILES", len(primary))
print("ACCEPTANCE_FILES", len(acceptance))
print("TARGET_FILES", len(target))
print("COMPARISON_ROWS", len(final_rows))
print("IDENTICAL_TO_SPECIFIC_SOURCE", identical)
print("DIFFERENT_FROM_SPECIFIC_SOURCE", different)
print("SAME_SIZE_DIFFERENT_HASH", same_size_different_hash)
print("MISSING_FROM_TARGET", missing)
print("TARGET_ONLY", sum(row["comparison_result"] == "TARGET_ONLY" for row in final_rows))
print("HASH_UNVERIFIED", unverified)
print("PRIMARY_DISPOSITION_ROWS", sum(row["source_worktree"] == "primary" for row in final_rows))
print("ACCEPTANCE_DISPOSITION_ROWS", sum(row["source_worktree"] == "acceptance" for row in final_rows))
print("COMPARISON_SELF_EXCLUSIONS", len(COMPARISON_OUTPUTS))
