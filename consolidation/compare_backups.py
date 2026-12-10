import csv
from pathlib import Path


STAGE1 = Path(r"C:\Users\NITHIN\Desktop\InsightOs2\consolidation\stage-1")
PRIMARY_BACKUP = "primary-20261208T174303Z"
ACCEPTANCE_BACKUP = "acceptance-20261208T174303Z"


def read_source(path: Path) -> dict[str, dict[str, str]]:
    rows = {}
    with path.open("r", newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            rows[row["relative_path"].replace("\\", "/")] = row
    return rows


def read_manifest(path: Path) -> dict[str, dict[str, dict[str, str]]]:
    result = {}
    with path.open("r", newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            result.setdefault(row["backup"], {})[row["relative_path"].replace("\\", "/")] = row
    return result


source_primary = read_source(STAGE1 / "primary_file_inventory.csv")
source_acceptance = read_source(STAGE1 / "acceptance_file_inventory.csv")
manifest_path = STAGE1 / "backup_sha256_manifest.csv"

report_lines = [
    "# Preservation Backup Comparison",
    "",
]
mismatch_rows = []

for label, source, backup_name in (
    ("primary", source_primary, PRIMARY_BACKUP),
    ("acceptance", source_acceptance, ACCEPTANCE_BACKUP),
):
    if not manifest_path.exists():
        report_lines.extend([
            f"## {label}",
            "UNVERIFIED: backup SHA-256 manifest is not available.",
            "",
        ])
        continue

    manifest = read_manifest(manifest_path).get(backup_name, {})
    source_paths = set(source)
    backup_paths = set(manifest)
    missing = sorted(source_paths - backup_paths)
    extra = sorted(backup_paths - source_paths)
    mismatched = []
    for rel in sorted(source_paths & backup_paths):
        source_row = source[rel]
        backup_row = manifest[rel]
        if source_row["sha256"] and backup_row["sha256"]:
            if source_row["sha256"] != backup_row["sha256"]:
                mismatched.append(rel)

    mismatch_rows.extend(
        {"backup": backup_name, "comparison": "missing", "relative_path": rel}
        for rel in missing
    )
    mismatch_rows.extend(
        {"backup": backup_name, "comparison": "extra", "relative_path": rel}
        for rel in extra
    )
    mismatch_rows.extend(
        {"backup": backup_name, "comparison": "hash_mismatch", "relative_path": rel}
        for rel in mismatched
    )

    report_lines.extend([
        f"## {label}",
        f"- Source inventory rows: {len(source)}",
        f"- Backup manifest rows: {len(manifest)}",
        f"- Missing from backup: {len(missing)}",
        f"- Extra in backup: {len(extra)}",
        f"- SHA-256 mismatches: {len(mismatched)}",
        "",
    ])

with (STAGE1 / "backup_comparison_mismatches.csv").open("w", newline="", encoding="utf-8") as output:
    writer = csv.DictWriter(output, fieldnames=["backup", "comparison", "relative_path"])
    writer.writeheader()
    writer.writerows(mismatch_rows)

(STAGE1 / "preservation_backup_comparison.md").write_text(
    "\n".join(report_lines),
    encoding="utf-8",
)
print(f"BACKUP_MISMATCH_ROWS={len(mismatch_rows)}")
