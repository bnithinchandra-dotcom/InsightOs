# Draft 1 Final Acceptance Report

**Date:** 2026-12-17  
**Branch:** integration/langgraph-acceptance  
**HEAD:** 2086f33

## Executive summary

The repository has substantial implementation evidence across the eight workstreams.
The remaining critical gaps are clean-machine installation/upgrade/uninstall
acceptance, realistic browser E2E and medium/large live dataset testing.
Draft 1 is therefore **INCOMPLETE**, not COMPLETE or conditionally complete.

## Architecture

The central LangGraph request graph, PostgreSQL checkpoints, four model assignments,
deterministic backend engines and existing authorization/registry architecture are
preserved. No model training or model role changes were made.

## Workstream status

| Workstream | Status |
|---|---|
| 1. Runtime performance | IMPLEMENTED — NOT VERIFIED |
| 2. Execution reconciliation | IMPLEMENTED — NOT VERIFIED |
| 3. Concurrency/recovery | VERIFIED WITH LIMITATIONS |
| 4. Resource lifecycle | IMPLEMENTED — NOT VERIFIED |
| 5. Dataset E2E | NOT VERIFIED |
| 6. RAM optimization | IMPLEMENTED — NOT VERIFIED |
| 7. Windows installation/uninstallation | IMPLEMENTED — NOT VERIFIED |
| 8. Frontend UI/UX redesign | IMPLEMENTED — NOT VERIFIED |

## Backend verification

- Complete backend suite: 1392 passed, 12 skipped, 764 subtests passed.
- PostgreSQL request/recovery suite: 42 passed.
- Missing-assistant replay PostgreSQL regression passed in 5.54 seconds.
- Dataset engine suite: 144 passed, 68 subtests passed.
- The two EDA training-release schema mismatch failures were resolved by published
  schema compatibility without changing training data or manifests.

## Frontend verification

- Complete frontend suite, serial: 139/139 passed.
- Production build passed.
- Lint passed with four existing warnings.
- The previous Schema Architect timeout passed serially and in isolation.

## Runtime and recovery

Native Uvicorn was restored and `/health` plus database/resource health endpoints
passed against a disposable PostgreSQL process. Direct live Ollama role calls were
recorded, but live application workflows and P95 measurement remain incomplete.

## Resource measurement

One Windows machine reported 15 GB physical RAM and 3 GB available RAM. The live
backend process RSS was 289.8 MB. This does not establish 8 GB or 32 GB compatibility.

## Windows packaging

A real NSIS 3.11 installer was generated:

- `dist/InsightOS-Setup-0.1.0.exe`
- Size: 299,502,176 bytes
- SHA-256: `239336F380601B40943BE132B1846E8437FAA2120134FBC996517731D276423B`

The PyInstaller sidecar was tested directly and `/health` passed. A clean VM install,
model provisioning, upgrade, rollback and standard/complete uninstall remain blocked
by the absence of an isolated clean Windows target and signing/signoff process.

## UI/UX

A complete design token and responsive shell already exists across major pages.
The frontend suite and build verify it, but browser screenshot, visual journey and
automated accessibility acceptance remain unperformed.

## Outstanding defects

- No realistic live medium/large dataset browser workflow.
- No P50/P95 application benchmark set with adequate samples.
- No clean-machine, upgrade or uninstall test.
- No real browser screenshot/accessibility review.
- No live operation-specific reconciliation evidence for all engine types.

## Final decision

**INCOMPLETE**

## Latest correction status — 2026-12-18

- Operational timeout hardening: production defaults and proxy/browser/database/task
  budgets were increased by exactly five minutes or 300,000 milliseconds.
- Complete timeout register: `runtime_reliability/TIMEOUT_BEFORE_AFTER.csv`.
- Four-model live direct matrix: 1.7B, 8B, 4B and 0.6B successfully answered
  role-appropriate live requests.
- P90 relevance: live 4B output was P90=4.6 only; mean was not included.
- Authenticated HTTP: registration, conversation and Everyday Chat replay passed.
- Browser: login, navigation and completed Everyday Chat response passed.
- Final backend suite: 1392 passed, 12 skipped, 764 subtests.
- Final frontend suite: 139 passed serially.
- Critical remaining gates: medium/large live datasets, complete browser E2E,
  clean-machine upgrade/uninstall, P95, and all model-output scenarios.
