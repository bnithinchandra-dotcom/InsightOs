import csv
import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path


PRESERVATION = Path(r"C:\Users\NITHIN\Desktop\InsightOs2\_preservation")
STAGE1 = Path(r"C:\Users\NITHIN\Desktop\InsightOs2\consolidation\stage-1")


def sha256(path: Path) -> str | None:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except (OSError, PermissionError):
        return None


def manifest(root: Path, label: str) -> list[dict[str, str]]:
    rows = []
    for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        kept_dirs = []
        for name in dirs:
            item = current_path / name
            if item.is_symlink():
                rows.append({
                    "relative_path": item.relative_to(root).as_posix(),
                    "backup": label,
                    "file_size_bytes": "0",
                    "sha256": "",
                    "hash_status": "not_hashed_link",
                    "link_target": str(os.readlink(item)),
                })
            else:
                kept_dirs.append(name)
        dirs[:] = kept_dirs
        for name in files:
            item = current_path / name
            rel = item.relative_to(root).as_posix()
            if item.is_symlink():
                try:
                    target = str(os.readlink(item))
                except OSError:
                    target = "UNREADABLE"
                rows.append({
                    "relative_path": rel,
                    "backup": label,
                    "file_size_bytes": "0",
                    "sha256": "",
                    "hash_status": "not_hashed_link",
                    "link_target": target,
                })
                continue
            try:
                size = item.stat().st_size
                digest = sha256(item)
                status = "ok" if digest else "hash_failed"
            except (OSError, PermissionError):
                size = 0
                digest = None
                status = "inaccessible"
            rows.append({
                "relative_path": rel,
                "backup": label,
                "file_size_bytes": str(size),
                "sha256": digest or "",
                "hash_status": status,
                "link_target": "",
            })
    return rows


backups = sorted(path for path in PRESERVATION.iterdir() if path.is_dir())
all_rows = []
for backup in backups:
    all_rows.extend(manifest(backup, backup.name))

fields = ["relative_path", "backup", "file_size_bytes", "sha256", "hash_status", "link_target"]
with (STAGE1 / "backup_sha256_manifest.csv").open("w", newline="", encoding="utf-8") as output:
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    writer.writerows(sorted(all_rows, key=lambda row: (row["backup"], row["relative_path"])))

print(f"BACKUP_MANIFEST_ROWS={len(all_rows)}")
