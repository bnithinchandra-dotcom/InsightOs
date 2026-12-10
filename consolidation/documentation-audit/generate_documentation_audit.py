import csv
import hashlib
import math
import re
from collections import Counter, defaultdict
from pathlib import Path


PRIMARY = Path(r"C:\Users\NITHIN\Desktop\InsightOs")
ACCEPTANCE = PRIMARY / "New folder" / "InsightOs-acceptance"
TARGET = Path(r"C:\Users\NITHIN\Desktop\InsightOs2")
AUDIT = TARGET / "consolidation" / "documentation-audit"
STAGE1 = TARGET / "consolidation" / "stage-1"
PRESERVATION_BACKUP = "primary-20261208T174303Z"
PULL_CANDIDATES = {
    "docs/INSIGHTOS_END_TO_END_ROOT_CAUSE_AND_IMPLEMENTATION_PLAN.md",
    "docs/INSIGHTOS_END_TO_END_WORKFLOW_ACCEPTANCE_REPORT.md",
}

WORKTREES = {
    "primary": PRIMARY,
    "acceptance": ACCEPTANCE,
    "target": TARGET,
}

REFERENCE_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])"
    r"((?:\.\.?/|(?:[A-Za-z0-9_.@+-]+/)+)"
    r"[A-Za-z0-9_.@+-]+\."
    r"(?:jsonl|safetensors|parquet|feather|arrow|sqlite3|sqlite|tsx|jsx|"
    r"toml|yaml|yml|html|json|py|ts|js|css|sql|md|ini|sh|ps1))"
    r"(?![A-Za-z0-9])",
    re.IGNORECASE,
)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8-sig") as source:
        return list(csv.DictReader(source))


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def normalized_path(value: str) -> str:
    return value.replace("\\", "/").removeprefix("./").casefold()


def docs_by_worktree() -> dict[str, dict[str, dict[str, str]]]:
    result: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    for row in read_csv(AUDIT / "documentation_worktree_inventory.csv"):
        result[row["worktree"]][row["relative_path"].replace("\\", "/")] = row
    return result


def refresh_documentation_inventory() -> None:
    inventory_path = AUDIT / "documentation_worktree_inventory.csv"
    original_rows = read_csv(inventory_path)
    refreshed = []
    excluded_target_reports = {
        "consolidation/documentation-audit/documentation_reconciliation_summary.md",
        "consolidation/documentation-audit/semantic_duplicate_report.md",
    }
    for row in original_rows:
        worktree = row["worktree"]
        relative = row["relative_path"].replace("\\", "/")
        if worktree == "target" and relative in excluded_target_reports:
            continue
        path = WORKTREES[worktree] / relative
        if not path.is_file():
            raise FileNotFoundError(f"Inventoried documentation is missing: {worktree}:{relative}")
        refreshed.append({
            "worktree": worktree,
            "relative_path": relative,
            "size_bytes": str(path.stat().st_size),
            "sha256": content_hash(path),
        })
    write_csv(inventory_path, ["worktree", "relative_path", "size_bytes", "sha256"], refreshed)


def resolve_reference(worktree: str, document_path: str, reference: str) -> tuple[str, str]:
    tree = WORKTREES[worktree]
    reference = reference.replace("\\", "/").strip()
    if reference.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", reference):
        if reference.startswith(("/app/", "/workspace/")):
            return "DEPLOYMENT_OR_CONTAINER_PATH", ""
        return "ABSOLUTE_PATH_NOT_LOCAL", ""

    relative = Path(reference)
    candidates: list[tuple[Path, str]] = []
    document_parent = tree / Path(document_path).parent
    candidates.append((document_parent / relative, "relative_to_document"))
    candidates.append((tree / relative, "worktree_root"))

    if not reference.lower().startswith(("backend/", "frontend/")):
        for prefix in ("backend", "backend/app", "frontend", "frontend/src"):
            candidates.append((tree / prefix / relative, prefix))
        parts = relative.parts
        if len(parts) > 2 and parts[:2] == ("..", "..") and parts[2] in {"app", "tests"}:
            candidates.append((tree / "backend" / Path(*parts[2:]), "legacy_backend_root"))
        if reference.lower().startswith("reference_eda/"):
            candidates.append((tree / "backend" / "training" / relative, "backend_training_root"))

    seen: set[str] = set()
    for candidate, basis in candidates:
        resolved = candidate.resolve(strict=False)
        key = str(resolved).casefold()
        if key in seen:
            continue
        seen.add(key)
        try:
            local = resolved.relative_to(tree.resolve()).as_posix()
        except ValueError:
            continue
        if resolved.is_file():
            return ("EXACT_WORKTREE_PATH" if basis in {"relative_to_document", "worktree_root"}
                    else "RESOLVED_ALTERNATE_BASE", local)

    if relative.suffix.lower() == ".js":
        for alternate_suffix in (".jsx", ".tsx"):
            alternate = relative.with_suffix(alternate_suffix)
            for base in (document_parent, tree, tree / "backend", tree / "backend" / "app",
                         tree / "frontend", tree / "frontend" / "src"):
                resolved = (base / alternate).resolve(strict=False)
                try:
                    local = resolved.relative_to(tree.resolve()).as_posix()
                except ValueError:
                    continue
                if resolved.is_file():
                    return "EXTENSION_MISMATCH_CANDIDATE", local

    for other_name, other_tree in WORKTREES.items():
        if other_name == worktree:
            continue
        for base in (other_tree / Path(document_path).parent, other_tree,
                     other_tree / "backend", other_tree / "backend" / "app",
                     other_tree / "frontend", other_tree / "frontend" / "src"):
            resolved = (base / relative).resolve(strict=False)
            try:
                local = resolved.relative_to(other_tree.resolve()).as_posix()
            except ValueError:
                continue
            if resolved.is_file():
                return "EXISTS_ONLY_IN_OTHER_WORKTREE", f"{other_name}:{local}"

    for backup_name in (PRESERVATION_BACKUP, "acceptance-20261208T174303Z"):
        backup_root = TARGET / "_preservation" / backup_name
        for base in (backup_root / Path(document_path).parent, backup_root,
                     backup_root / "backend", backup_root / "backend" / "app",
                     backup_root / "frontend", backup_root / "frontend" / "src"):
            resolved = (base / relative).resolve(strict=False)
            try:
                local = resolved.relative_to(TARGET.resolve()).as_posix()
            except ValueError:
                continue
            if resolved.is_file():
                return "PRESERVED_BACKUP_ONLY", local

    if reference.lower().endswith("backend/app/agent/model_budget.py"):
        candidate = tree / "backend" / "app" / "agent" / "account_budget.py"
        if candidate.is_file():
            return "RELATED_IMPLEMENTATION_CANDIDATE", "backend/app/agent/account_budget.py"

    if "raw_outputs/" in reference.lower():
        return "HISTORICAL_ARTIFACT_NOT_PRESENT", ""
    if "training/" in reference.lower() or "evaluation" in reference.lower():
        return "HISTORICAL_OR_REMOVED_REFERENCE", ""
    if reference.startswith("../../"):
        return "HISTORICAL_OR_MOVED_RELATIVE_REFERENCE", ""
    return "NOT_FOUND_IN_ANY_WORKTREE", ""


def is_url_match(line: str, start: int) -> bool:
    before = line[:start]
    return re.search(r"https?://[^\s`)]*$", before, re.IGNORECASE) is not None


def extract_references(document_text: str):
    for line_number, line in enumerate(document_text.splitlines(), start=1):
        for match in REFERENCE_RE.finditer(line):
            if is_url_match(line, match.start()):
                continue
            reference = match.group(1)
            if reference.lower().startswith((
                "application/", "text/", "image/", "audio/", "video/", "font/"
            )):
                continue
            yield line_number, reference


def content_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def similarity_report(documents: dict[str, dict[str, dict[str, str]]]) -> tuple[list[dict[str, str]], list[dict[str, str]], int]:
    unique_docs: dict[tuple[str, str], tuple[str, str, str]] = {}
    for worktree, docs in documents.items():
        root = WORKTREES[worktree]
        for relative, row in docs.items():
            path = root / relative
            if not path.is_file():
                continue
            digest = row["sha256"] or content_hash(path)
            unique_docs.setdefault((relative, digest), (relative, digest, path.read_text(encoding="utf-8", errors="replace")))

    digest_paths: dict[str, set[str]] = defaultdict(set)
    for relative, digest, _ in unique_docs.values():
        digest_paths[digest].add(relative)
    exact_rows = []
    for digest, paths in digest_paths.items():
        if len(paths) > 1:
            for relative in sorted(paths, key=str.casefold):
                exact_rows.append({
                    "sha256": digest,
                    "relative_path": relative,
                    "duplicate_path_count": str(len(paths)),
                })

    docs_list = list(unique_docs.values())
    tokenized: list[Counter[str]] = []
    for _, _, text in docs_list:
        tokens = re.findall(r"[a-z][a-z0-9_]{2,}", text.lower())
        tokenized.append(Counter(tokens))
    df: Counter[str] = Counter()
    for tokens in tokenized:
        df.update(tokens.keys())
    vectors: list[dict[str, float]] = []
    for tokens in tokenized:
        vector = {
            term: count * (math.log((len(docs_list) + 1) / (df[term] + 1)) + 1)
            for term, count in tokens.items()
        }
        norm = math.sqrt(sum(value * value for value in vector.values())) or 1.0
        vectors.append({term: value / norm for term, value in vector.items()})

    candidates_by_paths: dict[tuple[str, str], dict[str, str]] = {}
    for left in range(len(docs_list)):
        for right in range(left + 1, len(docs_list)):
            path_a, digest_a, _ = docs_list[left]
            path_b, digest_b, _ = docs_list[right]
            if digest_a == digest_b or path_a == path_b:
                continue
            a, b = vectors[left], vectors[right]
            if len(a) > len(b):
                a, b = b, a
            score = sum(value * b.get(term, 0.0) for term, value in a.items())
            if score >= 0.65:
                paths = tuple(sorted((path_a, path_b), key=str.casefold))
                candidate = {
                    "similarity": f"{score:.3f}",
                    "document_a": paths[0],
                    "document_b": paths[1],
                    "assessment": "Review signal only; not evidence of duplicate content.",
                }
                previous = candidates_by_paths.get(paths)
                if previous is None or float(candidate["similarity"]) > float(previous["similarity"]):
                    candidates_by_paths[paths] = candidate
    candidates = list(candidates_by_paths.values())
    candidates.sort(key=lambda row: float(row["similarity"]), reverse=True)
    return exact_rows, candidates, len(unique_docs)


def source_comparison_rows(documents: dict[str, dict[str, dict[str, str]]]) -> list[dict[str, str]]:
    rows = []
    target = documents.get("target", {})
    backup_names = {
        "primary": PRESERVATION_BACKUP,
        "acceptance": "acceptance-20261208T174303Z",
    }
    for source_name in ("primary", "acceptance"):
        for relative, source in sorted(documents.get(source_name, {}).items(), key=lambda item: item[0].casefold()):
            destination = target.get(relative)
            if destination is not None and destination["sha256"] == source["sha256"]:
                continue
            if destination is None:
                is_candidate = source_name == "primary" and relative in PULL_CANDIDATES
                action = "REVIEW_COPY_CANDIDATE_NOT_EXECUTED" if is_candidate else "PRESERVE_BACKUP_ONLY_NO_COPY"
                destination_path = (
                    TARGET / relative if is_candidate
                    else TARGET / "_preservation" / backup_names[source_name] / relative
                )
                reason = (
                    "Unique technical plan/report; review before adding without overwriting target content."
                    if is_candidate
                    else "Historical or unique documentation remains in the verified source preservation backup."
                )
                relationship = f"{source_name.upper()}_ONLY_PATH"
                target_hash = ""
            else:
                action = "NO_COPY_TARGET_PATH_PRESENT"
                destination_path = TARGET / relative
                reason = "Same-path target documentation already exists; preserve both versions if hashes differ."
                target_hash = destination["sha256"]
                relationship = "SAME_PATH_IDENTICAL" if target_hash == source["sha256"] else "SAME_PATH_DIFFERENT_HASH"
            rows.append({
                "source_worktree": source_name,
                "relative_path": relative,
                "source_sha256": source["sha256"],
                "target_same_path_sha256": target_hash,
                "relationship": relationship,
                "copy_action": action,
                "destination_path": str(destination_path),
                "verified_backup_path": str(TARGET / "_preservation" / backup_names[source_name] / relative),
                "reason": reason,
            })
    return rows


def behavior_rows() -> list[dict[str, str]]:
    checks = [
        {
            "document": "consolidation/stage-2/quota_policy_and_implementation_report.md",
            "claim": "Dashboard quota uses five successful generations and a three-hour cooldown.",
            "code": "backend/app/agent/dashboard_quota.py",
            "needles": ["DASHBOARD_GENERATION_LIMIT = 5", "DASHBOARD_GENERATION_COOLDOWN = timedelta(hours=3)"],
            "status": "STATIC_CODE_MATCH_RUNTIME_TEST_NOT_RUN",
            "evidence": "Constants match the documented limit/cooldown; focused pytest is unavailable in this environment.",
        },
        {
            "document": "consolidation/stage-2/quota_policy_and_implementation_report.md",
            "claim": "Quota denial says the next reset is weekly.",
            "code": "backend/app/agent/dashboard_quota.py",
            "needles": ["You’ve used this week’s dashboard generations.", "DASHBOARD_GENERATION_COOLDOWN = timedelta(hours=3)"],
            "status": "BEHAVIORAL_COPY_MISMATCH",
            "evidence": "The denial copy promises a weekly reset while the configured cooldown is three hours.",
        },
        {
            "document": "consolidation/stage-2/quota_policy_and_implementation_report.md",
            "claim": "Account model budget is 24,000 tokens with a five-hour cooldown.",
            "code": "backend/app/agent/account_budget.py",
            "needles": ["ACCOUNT_MODEL_TOKEN_LIMIT = 24_000", "ACCOUNT_MODEL_COOLDOWN = timedelta(hours=5)"],
            "status": "STATIC_CODE_MATCH_RUNTIME_TEST_NOT_RUN",
            "evidence": "Constants match; backend tests were not run because pytest/dependencies could not be installed.",
        },
        {
            "document": "consolidation/stage-2/migration_reconciliation_report.md",
            "claim": "Disposable SQLite migration upgrade through d6f458ac12e1 passed.",
            "code": "backend/app/migrations/versions/d6f458ac12e1_add_dashboard_generation_quota.py",
            "needles": ["revision = \"d6f458ac12e1\""],
            "status": "HISTORICAL_CLAIM_NOT_REPRODUCED",
            "evidence": "Revision is present; current environment lacks Alembic/SQLAlchemy and no migration was executed in this audit.",
        },
        {
            "document": "consolidation/stage-2/backend_test_report.md",
            "claim": "A complete backend suite passed in a prior report.",
            "code": "backend/tests",
            "needles": [],
            "status": "CONFLICTING_HISTORICAL_REPORTS_UNVERIFIED",
            "evidence": "The current validation attempt could not run pytest; prior report claims are retained as unverified history, not accepted as current evidence.",
        },
        {
            "document": "consolidation/stage-2/frontend_test_report.md",
            "claim": "Frontend unit tests and production build pass.",
            "code": "frontend",
            "needles": [],
            "status": "RUNTIME_CONFIRMED",
            "evidence": "Current run: Vitest 18 files/137 tests passed; Vite production build passed (262 modules).",
        },
        {
            "document": "consolidation/stage-2/application_smoke_test_report.md",
            "claim": "A running-app smoke test was executed.",
            "code": "frontend and backend service",
            "needles": [],
            "status": "NOT_EXECUTED",
            "evidence": "No application service, database, Docker container, or live model was started during this audit.",
        },
    ]
    output = []
    for check in checks:
        code_path = TARGET / check["code"]
        lines = code_path.read_text(encoding="utf-8", errors="replace").splitlines() if code_path.is_file() else []
        matched = []
        for needle in check["needles"]:
            number = next((i for i, line in enumerate(lines, start=1) if needle in line), 0)
            matched.append(f"{check['code']}:{number}" if number else f"{check['code']}:needle-not-found")
        output.append({
            "worktree": "target",
            "document_path": check["document"],
            "line": "",
            "referenced_path": check["code"],
            "verification_status": check["status"],
            "resolved_workspace_path": check["code"] if code_path.exists() else "",
            "verification_scope": "Claim checked against implementation and available test/build evidence.",
            "behavioral_verification_status": check["status"],
            "evidence": check["evidence"] + (" Evidence: " + "; ".join(matched) if matched else ""),
        })
    return output


def investigate_legacy_unresolved(
    old_rows: list[dict[str, str]],
    old_classifications: dict[tuple[str, str, str], str],
) -> list[dict[str, str]]:
    old_rows = [row for row in old_rows if row["verification_status"] == "NOT_FOUND_IN_WORKSPACE"]
    output = []
    for row in old_rows:
        worktree = "target"
        document = row["document_path"]
        doc_path = TARGET / document
        lines = doc_path.read_text(encoding="utf-8", errors="replace").splitlines() if doc_path.is_file() else []
        line_number = int(row["line"])
        line = lines[line_number - 1] if 0 < line_number <= len(lines) else ""
        reference = row["referenced_path"]
        corrected = reference
        classification = ""
        note = ""
        if ("application/vnd" in line.lower() and reference in line) or "pyinstaller.org/" in line.lower():
            classification = "FALSE_POSITIVE_MIME_OR_EXTERNAL_URL"
            note = "The matched text is a MIME type or external documentation URL, not a local repository path."
        elif "http://" in line.lower() or "https://" in line.lower():
            classification = "FALSE_POSITIVE_LOCALHOST_OR_EXTERNAL_URL"
            note = "The matched text is part of an HTTP URL/probe rather than a worktree-relative path."
        elif "/app/app/" in line.lower() or reference.lower().startswith("app/app/"):
            classification = "DEPLOYMENT_CONTAINER_PATH"
            note = "The reference describes an absolute container import path, not a repository-relative file."
        if not classification and reference.lower().endswith(".js"):
            index = line.find(reference)
            suffix = line[index + len(reference):].lower() if index >= 0 else ""
            if suffix.startswith("onl"):
                corrected = reference + "onl"
                classification = "PARSER_SUFFIX_TRUNCATION_JSONL"
            elif suffix.startswith("on"):
                corrected = reference + "on"
                classification = "PARSER_SUFFIX_TRUNCATION_JSON"
            elif suffix.startswith("x"):
                corrected = reference + "x"
                classification = "PARSER_SUFFIX_TRUNCATION_JSX"
        if not classification:
            classification, resolved = resolve_reference(worktree, document, reference)
            if classification == "NOT_FOUND_IN_ANY_WORKTREE" and classification != "DEPLOYMENT_OR_CONTAINER_PATH":
                note = "No exact path was located in any of the three inventories; retain as historical/removed evidence."
            elif classification == "EXTENSION_MISMATCH_CANDIDATE":
                note = f"An alternate extension exists at {resolved}; it is a candidate, not proven equivalent."
        corrected_status, resolved_path = resolve_reference(worktree, document, corrected)
        if classification.startswith("PARSER_SUFFIX_TRUNCATION"):
            if corrected_status in {"EXACT_WORKTREE_PATH", "RESOLVED_ALTERNATE_BASE",
                                    "EXISTS_ONLY_IN_OTHER_WORKTREE", "PRESERVED_BACKUP_ONLY"}:
                note = f"The original scanner truncated the real suffix; corrected path resolves to {resolved_path}."
                classification = "PARSER_FALSE_POSITIVE_RESOLVED"
            else:
                if "raw_outputs/" in corrected.lower() or "artifacts/evaluation-results/" in corrected.lower():
                    classification = "HISTORICAL_OUTPUT_NOT_PRESENT"
                    note = "The corrected path is a historical run artifact absent from worktrees and preserved snapshots."
                elif "review_report.json" in corrected.lower():
                    classification = "GENERATED_REPORT_NOT_PRESENT"
                    note = "This is a CLI output path; the generated report is absent because the command was not run."
                else:
                    note = "The original scanner truncated a suffix, but the corrected candidate is not present."
                    classification = "PARSER_FALSE_POSITIVE_TARGET_ABSENT"
        elif classification in {"FALSE_POSITIVE_MIME_OR_EXTERNAL_URL",
                                "FALSE_POSITIVE_LOCALHOST_OR_EXTERNAL_URL",
                                "DEPLOYMENT_CONTAINER_PATH"}:
            pass
        elif classification == "NOT_FOUND_IN_ANY_WORKTREE":
            if "backend/ml/" in corrected.lower() or "kaggle/" in corrected.lower():
                classification = "MISSING_HISTORICAL_CODE_REFERENCE"
                note = "The cited training/helper code is absent from all worktrees and preserved backup snapshots."
            elif "review_report.json" in corrected.lower():
                classification = "GENERATED_REPORT_NOT_PRESENT"
                note = "This is a CLI output path; the generated report is absent because the command was not run."
        elif classification == "HISTORICAL_OR_MOVED_RELATIVE_REFERENCE":
            note = "The relative reference points outside its moved document directory; no exact repository path resolves."
        elif classification == "RELATED_IMPLEMENTATION_CANDIDATE":
            note = f"Related path exists at {resolved_path}; equivalence to the documented module is unverified."
        if not note:
            note = f"Corrected resolution: {corrected_status}" + (f" at {resolved_path}." if resolved_path else ".")
        output.append({
            "document_path": document,
            "line": row["line"],
            "legacy_referenced_path": reference,
            "corrected_referenced_path": corrected,
            "legacy_classification": old_classifications.get(
                (document, row["line"], reference), ""
            ),
            "investigation_result": classification,
            "candidate_locations": resolved_path,
            "source_context": line.strip()[:300],
            "investigation_note": note,
        })
    return output


def main() -> None:
    refresh_documentation_inventory()
    documents = docs_by_worktree()
    legacy_investigation = read_csv(AUDIT / "unresolved_reference_investigation.csv")
    if legacy_investigation and "legacy_referenced_path" in legacy_investigation[0]:
        legacy_verification = [
            {
                "document_path": row["document_path"],
                "line": row["line"],
                "referenced_path": row["legacy_referenced_path"],
                "verification_status": "NOT_FOUND_IN_WORKSPACE",
            }
            for row in legacy_investigation
        ]
        old_classifications = {
            (row["document_path"], row["line"], row["legacy_referenced_path"]):
                row.get("legacy_classification") or row.get("investigation_result", "")
            for row in legacy_investigation
        }
    else:
        legacy_verification = read_csv(AUDIT / "documentation_code_verification.csv")
        old_classifications = {
            (row["document_path"], row["line"], row["referenced_path"]): row["classification"]
            for row in legacy_investigation
        }
    code_rows = []
    for worktree, docs in documents.items():
        tree = WORKTREES[worktree]
        for document in sorted(docs, key=str.casefold):
            path = tree / document
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            lines = text.splitlines()
            for line_number, reference in extract_references(text):
                line = lines[line_number - 1]
                if reference.lower().startswith("app/app/") and "/app/app/" in line.lower():
                    status, resolved = "DEPLOYMENT_OR_CONTAINER_PATH", ""
                elif "/site-packages/" in reference.lower():
                    status, resolved = "EXTERNAL_VENDOR_PATH", ""
                else:
                    status, resolved = resolve_reference(worktree, document, reference)
                code_rows.append({
                    "worktree": worktree,
                    "document_path": document,
                    "line": str(line_number),
                    "referenced_path": reference,
                    "verification_status": status,
                    "resolved_workspace_path": resolved,
                    "verification_scope": "Path resolution only; see behavior-check rows for claim verification.",
                    "behavioral_verification_status": "NOT_ASSESSED_BY_PATH_CHECK",
                    "evidence": "",
                })
    behavior = behavior_rows()
    code_fields = [
        "worktree", "document_path", "line", "referenced_path", "verification_status",
        "resolved_workspace_path", "verification_scope", "behavioral_verification_status", "evidence",
    ]
    unresolved_rows = investigate_legacy_unresolved(legacy_verification, old_classifications)
    write_csv(AUDIT / "documentation_code_verification.csv", code_fields, code_rows + behavior)
    unresolved_fields = [
        "document_path", "line", "legacy_referenced_path", "corrected_referenced_path",
        "legacy_classification", "investigation_result", "candidate_locations",
        "source_context", "investigation_note",
    ]
    write_csv(AUDIT / "unresolved_reference_investigation.csv", unresolved_fields, unresolved_rows)

    exact_rows, similarity_rows, unique_count = similarity_report(documents)
    exact_table = "\n".join(
        f"| `{row['relative_path']}` | `{row['sha256']}` | {row['duplicate_path_count']} |"
        for row in exact_rows
    ) or "| None | - | - |"
    similarity_table = "\n".join(
        f"| {row['similarity']} | `{row['document_a']}` | `{row['document_b']}` | {row['assessment']} |"
        for row in similarity_rows
    ) or "| - | - | - | No candidate met the 0.35 review threshold. |"
    semantic_report = f"""# Semantic Duplicate Report

## Scope and method

Compared {unique_count} distinct relative-path/content-hash document versions
across the independently inventoried primary, acceptance, and target worktrees.
Identical copies of the same relative path across worktrees are collapsed for
similarity scoring. Exact duplicate content at different paths is reported
separately. Similarity uses normalized term-frequency/inverse-document-frequency
cosine scores; a score is a review signal, not proof of duplication.

## Exact duplicate content at different paths

| Relative path | SHA-256 | Number of paths |
|---|---|---:|
{exact_table}

## Similarity candidates (score >= 0.65)

| Score | Document A | Document B | Assessment |
|---:|---|---|---|
{similarity_table}

## Disposition

No document was deleted, moved, or overwritten. Keep historical evaluation runs
and stage-specific implementation/security/test reports as distinct evidence
unless an owner confirms which version is authoritative.
"""
    (AUDIT / "semantic_duplicate_report.md").write_text(semantic_report, encoding="utf-8")

    pull_rows = source_comparison_rows(documents)
    write_csv(AUDIT / "documentation_pull_manifest.csv", [
        "source_worktree", "relative_path", "source_sha256", "target_same_path_sha256",
        "relationship", "copy_action", "destination_path", "verified_backup_path", "reason",
    ], pull_rows)

    counts = {name: len(items) for name, items in documents.items()}
    status_counts = Counter(row["verification_status"] for row in code_rows)
    investigations = Counter(row["investigation_result"] for row in unresolved_rows)
    exact_group_count = len({row["sha256"] for row in exact_rows})
    summary = f"""# Documentation Reconciliation Summary

## Scope and method

Inventories are independent by worktree and include Markdown/documentation files
recorded in `documentation_worktree_inventory.csv`; dependency caches and
preservation copies are excluded. The audit analyzed {sum(counts.values())}
worktree/document entries across primary ({counts.get('primary', 0)}),
acceptance ({counts.get('acceptance', 0)}), and target ({counts.get('target', 0)}).
The two generated summary/duplicate reports are excluded from the input inventory
to avoid self-referential findings; they are deliverables of this audit.
Cross-worktree copies are compared by relative path and SHA-256 rather than
treated as separate documents for similarity scoring.

The path checker uses suffix-boundary-aware references and resolves paths
relative to the document, worktree root, and known backend/frontend bases.
Path existence is not behavioral proof. Seven separate behavior checks compare
reported claims against code and available test/build evidence.

## Results

- Independent worktree documentation entries: {sum(counts.values())}.
- Distinct path/hash document versions analyzed for similarity: {unique_count}.
- Exact duplicate groups across different paths: {exact_group_count}.
- Similarity candidates at or above 0.65: {len(similarity_rows)}.
- Correctly parsed path-reference occurrences: {len(code_rows)}.
- Path-resolution outcomes: {dict(status_counts)}.
- Previously reported unresolved occurrences investigated individually: {len(unresolved_rows)}.
- Legacy unresolved investigation outcomes: {dict(investigations)}.
- Primary-only documentation paths absent from target: {sum(row['relationship'] == 'PRIMARY_ONLY_PATH' for row in pull_rows)}.

## Reconciliation decisions

No source or target documentation was deleted or overwritten. The pull manifest
recommends review-only copying of the two unique end-to-end technical
plan/acceptance documents; no copy was executed. Other primary-only historical,
training, and evaluation documents remain in the independently verified
preservation backup. Target documentation at same paths is retained, including
different-hash variants.

Similarity scores are review signals, not proof of duplication. Historical
evaluation runs and stage-specific implementation/security/test reports remain
separate evidence unless an owner approves consolidation.

## Behavioral verification limitations

The quota constants and user-facing cooldown text were compared directly with
the implementation. The three-hour dashboard cooldown conflicts with denial
copy that says "this week" and "next reset". Frontend tests/build were executed
successfully. Backend tests and disposable migration execution could not be
reproduced because pytest, SQLAlchemy, and Alembic are missing and package
installation was unavailable. Their previous pass claims remain unverified
historical reports. No live database, Docker service, model, or app server was
started.
"""
    (AUDIT / "documentation_reconciliation_summary.md").write_text(summary, encoding="utf-8")
    print("DOCUMENTS", counts)
    print("CODE_REFERENCES", len(code_rows))
    print("REFERENCE_OUTCOMES", dict(status_counts))
    print("LEGACY_UNRESOLVED_INVESTIGATED", len(unresolved_rows))
    print("LEGACY_UNRESOLVED_OUTCOMES", dict(investigations))
    print("EXACT_DUPLICATE_GROUPS", exact_group_count)
    print("SIMILARITY_CANDIDATES", len(similarity_rows))
    print("PULL_ROWS", len(pull_rows))


if __name__ == "__main__":
    main()
