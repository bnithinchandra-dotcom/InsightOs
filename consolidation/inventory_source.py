import csv
import hashlib
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


PRIMARY = Path(r"C:\Users\NITHIN\Desktop\InsightOs")
ACCEPTANCE = Path(r"C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance")
OUTPUT = Path(r"C:\Users\NITHIN\Desktop\InsightOs2\consolidation\stage-1")


def git_lines(root: Path, args: list[str]) -> set[str]:
    proc = subprocess.run(
        ["git", "-C", str(root), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc.returncode != 0:
        return set()
    raw = proc.stdout
    if b"\0" in raw:
        return {
            item.decode("utf-8", "surrogateescape").replace("/", "\\")
            for item in raw.split(b"\0")
            if item
        }
    return {
        item.decode("utf-8", "surrogateescape").replace("/", "\\")
        for item in raw.splitlines()
        if item
    }


def sha256(path: Path) -> str | None:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except (OSError, PermissionError):
        return None


def classify(path: str) -> tuple[str, str]:
    lower = path.lower()
    name = Path(path).name.lower()
    suffix = Path(path).suffix.lower()
    if lower == ".git" or lower.startswith(".git/") or "/.git/" in lower:
        return "git_metadata", "archive"
    if any(part in lower for part in ("/.venv/", "/venv/", "/site-packages/", "/node_modules/", "/__pycache__/")):
        return "dependency_or_cache", "cache"
    if lower.startswith("frontend/dist/"):
        return "generated_build_output", "generated_output"
    if suffix in {".safetensors", ".bin", ".gguf", ".pt", ".pth", ".onnx"}:
        return "model_artifact", "data/model"
    if suffix in {".jsonl", ".csv", ".parquet", ".arrow", ".feather"}:
        return "dataset_or_evaluation_data", "data"
    if suffix in {".zip", ".gz", ".tar"}:
        return "archive", "generated_output"
    if suffix in {".py", ".js", ".jsx", ".ts", ".tsx", ".css", ".html", ".toml"}:
        return "source_code", "source"
    if suffix in {".md", ".txt", ".rst"}:
        return "documentation_or_report", "documentation"
    if suffix in {".sqlite", ".sqlite3", ".db"} or name in {"wal", "shm"}:
        return "database_or_runtime_state", "runtime"
    if name.startswith(".env") or suffix in {".ini", ".toml", ".yaml", ".yml"}:
        return "configuration", "configuration"
    if suffix in {".log", ".xml"} or "/logs/" in lower or "/evidence/" in lower:
        return "log_or_diagnostic", "generated_output"
    if suffix in {".png", ".jpg", ".jpeg", ".pdf", ".svg"}:
        return "media_or_evidence", "generated_output"
    if suffix in {".lock"}:
        return "dependency_lock", "configuration"
    return "other", "unknown"


def inventory(root: Path, label: str) -> list[dict[str, str]]:
    tracked = git_lines(root, ["ls-files", "-z"])
    staged = git_lines(root, ["diff", "--cached", "--name-only", "-z"])
    modified = git_lines(root, ["diff", "--name-only", "-z"])
    untracked = git_lines(root, ["ls-files", "--others", "--exclude-standard", "-z"])
    ignored = git_lines(root, ["ls-files", "--others", "--ignored", "--exclude-standard", "-z"])
    rows: list[dict[str, str]] = []
    pruned_acceptance = root == PRIMARY

    for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        if pruned_acceptance:
            dirs[:] = [
                name for name in dirs
                if (current_path / name).resolve(strict=False) != ACCEPTANCE.resolve(strict=False)
            ]
        kept_dirs = []
        for name in dirs:
            item = current_path / name
            is_link = item.is_symlink()
            is_junction = hasattr(item, "is_junction") and item.is_junction()
            if is_link or is_junction:
                rel = item.relative_to(root).as_posix()
                kind = "junction" if is_junction else "symlink"
                target = ""
                try:
                    target = str(os.readlink(item))
                except OSError:
                    target = "UNREADABLE"
                category, appears = classify(rel)
                stat = item.stat(follow_symlinks=False) if hasattr(item, "stat") else None
                rows.append({
                    "relative_path": rel,
                    "source_worktree": label,
                    "file_size_bytes": "0",
                    "last_modified_utc": (
                        datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
                        if stat else ""
                    ),
                    "sha256": "",
                    "git_tracking_state": "untracked",
                    "is_hidden": str(name.startswith(".")).lower(),
                    "is_symlink_or_junction": kind,
                    "link_target": target,
                    "category": category,
                    "appears_as": appears,
                    "hash_status": "not_hashed_link",
                })
            else:
                kept_dirs.append(name)
        dirs[:] = kept_dirs

        for name in files:
            item = current_path / name
            rel_posix = item.relative_to(root).as_posix()
            rel_windows = rel_posix.replace("/", "\\")
            is_link = item.is_symlink()
            is_junction = hasattr(item, "is_junction") and item.is_junction()
            category, appears = classify(rel_posix)
            size = 0
            mtime = ""
            digest = ""
            hash_status = "not_hashed"
            if is_link or is_junction:
                try:
                    target = str(os.readlink(item))
                except OSError:
                    target = "UNREADABLE"
                hash_status = "not_hashed_link"
            else:
                target = ""
                try:
                    stat = item.stat()
                    size = stat.st_size
                    mtime = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
                    digest = sha256(item)
                    hash_status = "ok" if digest else "hash_failed"
                except (OSError, PermissionError):
                    hash_status = "inaccessible"

            if rel_windows in staged:
                git_state = "staged"
            elif rel_windows in modified:
                git_state = "modified"
            elif rel_windows in untracked:
                git_state = "untracked"
            elif rel_windows in ignored:
                git_state = "ignored"
            elif rel_windows in tracked:
                git_state = "tracked"
            else:
                git_state = "untracked_or_excluded"

            rows.append({
                "relative_path": rel_posix,
                "source_worktree": label,
                "file_size_bytes": str(size),
                "last_modified_utc": mtime,
                "sha256": digest or "",
                "git_tracking_state": git_state,
                "is_hidden": str(name.startswith(".")).lower(),
                "is_symlink_or_junction": ("symlink" if is_link else "junction" if is_junction else "false"),
                "link_target": target,
                "category": category,
                "appears_as": appears,
                "hash_status": hash_status,
            })
    return rows


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


primary_rows = inventory(PRIMARY, "primary")
acceptance_rows = inventory(ACCEPTANCE, "acceptance")
fields = [
    "relative_path",
    "source_worktree",
    "file_size_bytes",
    "last_modified_utc",
    "sha256",
    "git_tracking_state",
    "is_hidden",
    "is_symlink_or_junction",
    "link_target",
    "category",
    "appears_as",
    "hash_status",
]
write_csv(OUTPUT / "primary_file_inventory.csv", fields, primary_rows)
write_csv(OUTPUT / "acceptance_file_inventory.csv", fields, acceptance_rows)

groups: dict[str, list[dict[str, str]]] = {}
for row in primary_rows + acceptance_rows:
    digest = row["sha256"]
    if digest:
        groups.setdefault(digest, []).append(row)

duplicate_rows = []
for digest, rows in groups.items():
    if len(rows) > 1:
        for row in rows:
            duplicate_rows.append({
                "sha256": digest,
                "relative_path": row["relative_path"],
                "source_worktree": row["source_worktree"],
                "file_size_bytes": row["file_size_bytes"],
                "duplicate_group_size": str(len(rows)),
            })
write_csv(
    OUTPUT / "duplicate_and_hash_comparison.csv",
    ["sha256", "relative_path", "source_worktree", "file_size_bytes", "duplicate_group_size"],
    sorted(duplicate_rows, key=lambda row: (row["sha256"], row["source_worktree"], row["relative_path"])),
)

print(f"PRIMARY_ROWS={len(primary_rows)}")
print(f"ACCEPTANCE_ROWS={len(acceptance_rows)}")
print(f"DUPLICATE_ROWS={len(duplicate_rows)}")
