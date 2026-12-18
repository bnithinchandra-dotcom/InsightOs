# Cross-dataset and cross-conversation dashboard editing acceptance

**Decision: do not accept cross-dataset chart editing.** All six primary datasets rendered correctly, including the supplied payments CSV. On every generated dashboard, both requested structural edits failed. With the built-in Sales Dashboard, pie conversion, rename, safe rejection, account-scoped persistence and isolation from unrelated charts worked. A separate generated-donut rendering defect affects a single positive category.

## Environment and safety

- Windows, 7 December 2026. Verified worktree `C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance`, branch `integration/langgraph-acceptance`, HEAD `2007af24a80fde574c507de2b9946b490ee941c9`. Complete pre-test porcelain status appears below (82 modified, 76 untracked). The parser, its tests and both earlier reports were part of the protected baseline.
- Used the existing built production frontend (including the rename fix), headless Chrome at 1560 × 1100, a fresh temporary browser profile per pass, and a temporary loopback-only HTTP origin serving that build. Browser API connections were restricted to that origin. No live browser account, database, upload, source change, migration, model invocation, service restart, or Git write was needed.
- **F**: fixture HTTP API for dashboard snapshots and chat transport, real UI, real browser localStorage, synthetic account 71507. The designer created **22 distinct conversation IDs** 7101–7122. Each was reopened from the real UI’s History list. **S**: independent supplementary fixture run, including accounts 71507 and 71508.
- **N**: independent integration pass using the repository’s FastAPI conversation and dashboard list/detail endpoints, test principal, real ORM records, and a new SQLite **in-memory** test database. Nine conversations were created from the designer, plus one empty conversation. Only the unrelated question’s model response was stubbed; lookup, message persistence, structural parsing, rendering, and rejection were not stubbed. Static test profile/health and other auxiliary endpoints were fixtures; this is **not** a live-auth or provider acceptance test.
- Evidence baseline: SHA-256 over sorted `<file SHA-256> <relative path>` entries for all 158 pre-existing modified/untracked files, UTF-8 joined with LF: `4f9f75477e8757b6f33c73946c81d08969400fa434e737e470b4f64006143fec`. Evidence screenshots and this report are the only intended new files.

Final safety check: all 158 protected file hashes and the original CSV checksum matched their pre-test values. Git status differed only by this report and eight PNG screenshots. Nothing was staged, HEAD was unchanged, all evidence links resolved, and no temporary browser profiles remained.

## Catalog and expectations

The Sales catalog allows **category-mix: donut ↔ pie**. Monthly/cumulative sales are line, regional sales bar, average sale scatter, and monthly distribution histogram, with no alternative type for those Sales cards. A supported renderer is not necessarily an enabled editor action. The separate generated-dashboard renderer supports pie and donut as well as bar and line, among others. Consequently the tests asked for renderable, semantically compatible changes, not conversion to an invented type. “FAIL” below means the requested cross-dataset capability was absent, not that a rejection corrupted the dashboard.

## Dataset matrix: input rows, aggregations and results

The first five are deliberately small **test dashboard configurations**. The supplied raw rows below define their primary and independent control aggregations; no actual user dataset was uploaded. Each target was a donut and its control a bar. Conversion expected a pie with exactly the same groups and sums. Rename expected only a new title. Browser checks located the displayed heading, read the chart type/dimension/measure and detailed values, and compared complete chart-card markup before/after and after remount.

| Dataset / columns (in row order) | Input rows | Target / expected sum by group | Control / expected sum by group | Convert / rename |
| --- | --- | --- | --- | --- |
| Sales — category, revenue, quantity, profit | `Outdoor / 340 / 4 / 72`; `Office / 210 / 3 / 45`; `Outdoor / 60 / 1 / 8` | Sales revenue by category: Outdoor: 400; Office: 210 | Control: profit by category: Outdoor: 80; Office: 45 | FAIL / FAIL |
| Customer — customer_segment, age_group, region, customer_count | `SMB / 25–34 / North / 13`; `Enterprise / 35–44 / West / 7`; `SMB / 45–54 / South / 9` | Customer count by segment: SMB: 22; Enterprise: 7 | Control: customer_count by age_group: 25–34: 13; 35–44: 7; 45–54: 9 | FAIL / FAIL |
| Product — product_category, product_name, units_sold, revenue | `Audio / Headset / 6 / 540`; `Desk / Stand / 4 / 160`; `Audio / Mic / 3 / 270` | Product units by category: Audio: 9; Desk: 4 | Control: revenue by product_category: Audio: 810; Desk: 160 | FAIL / FAIL |
| Monthly performance — month, revenue, expenses, profit | `2026-01 / 4800 / 3900 / 900`; `2026-02 / 5600 / 4250 / 1350`; `2026-03 / 5300 / 4450 / 850` | Monthly revenue: 2026-01: 4,800; 2026-02: 5,600; 2026-03: 5,300 | Control: expenses by month: 2026-01: 3,900; 2026-02: 4,250; 2026-03: 4,450 | FAIL / FAIL |
| Custom orchard — grove, crate_grade, pallets | `Elm / A / 11`; `Pine / B / 8`; `Elm / C / 2` | Pallets by grove: Elm: 13; Pine: 8 | Control: pallets by crate_grade: A: 11; B: 8; C: 2 | FAIL / FAIL |
| Supplied payments CSV — 19,955 rows | Actual file, profiled below | Listed price by course (all statuses), then native Payment status breakdown | All-status listed price by payment status; native captured-fees charts | FAIL / FAIL in both configurations |

**Data integrity:** Generated targets and all controls remained unchanged, including dimensions, measure labels, order and figures. Numeric rows were compared with the fixture group sums. In the first Windows fixture pass the synthetic age-band dash was transported as a question mark (e.g. `25?34`); the Unicode-safe real-API rerun (IDs 3/4) displayed `25–34`, `35–44`, `45–54` with counts 13, 7, 9. This was a harness encoding issue, not an application defect.

### Supplied CSV: profile and independently checked dashboard values

Read the original `C:\Users\NITHIN\Downloads\cleaned-table-1.csv` without writing to it. **2,978,752 bytes; 19,955 data rows; 10 columns; 0 exact duplicate rows**. SHA-256: `08ca691dd40917f62934d18c265112c41f5a7ac9a53706f744fc6ff70505114e`. Every column had zero blanks or tested null markers (blank, NA, N/A, NaN, None, NULL; case-insensitive). Repeated names/emails were **not** treated as duplicate records. Representative personal values are intentionally not reproduced.

| Column | Inferred type | Distinct nonmissing | Use / representative values |
| --- | --- | --- | --- |
| srno | Integer | 19955 | Row identifier, 1–19,955; not a measure |
| order_id | String | 19955 | Order identifier; distinct order count |
| student_name | String | 11424 | High-cardinality personal label; not used as a chart dimension |
| payment_date | Date (DD-MM-YYYY) | 161 | All parsed; 2023-07-01 through 2024-01-03; suitable for month grouping |
| course_name | Categorical string | 6 | Python, Power BI, SQL, Advance Excel, Tally Prime, Google Sheets |
| price | Integer | 5 | 2,500; 3,499; 4,999; 8,500; 9,500. Sum or average; no currency assumed |
| payment_status | Categorical string | 5 | captured, failed, refunded, authorized, created |
| payment_id | String | 19955 | Unique transaction identifier; count, not sum |
| email | String | 17823 | Personal identifier; not included in evidence |
| state | Categorical string | 36 | Regional grouping; e.g. Andhra Pradesh, Arunachal Pradesh, Assam |

Two intentionally different CSV dashboards were tested:

1. **All-status custom snapshot (F 7111/7112).** Sum of listed prices = **128,176,320**. This is **not** cash collected. Course totals: Python: 32,053,000; Power BI: 31,141,000; SQL: 28,475,000; Advance Excel: 16,501,699; Tally Prime: 11,823,121; Google Sheets: 8,182,500. Status totals: captured: 89,289,344; failed: 38,850,480; refunded: 27,998; created: 4,999; authorized: 3,499. Both charts’ 11 displayed group/value pairs matched the CSV.
2. **Native generated report (N 8/9).** Read the original CSV into Arrow and passed it to the application’s [automatic dashboard generator](../backend/app/agent/automatic_dashboard.py). Seeded the resulting definition as a saved dashboard in disposable SQLite and opened it using the normal frontend list/detail endpoints. **Captured rows: 13,908; recorded paid fees: 89,289,344.** The donut is an all-status **row count**: captured 13,908; failed 6,041; refunded 4; authorized 1; created 1. Captured fees by course: Python 22,287,000; Power BI 21,451,000; SQL 20,051,500; Advance Excel 11,617,676; Tally Prime 8,159,668; Google Sheets 5,722,500. Independent SQL against the CSV matched **all 40 browser table values**: 15 state sums, seven monthly sums, seven monthly counts, six course sums, five status counts. Before and after, “Payment status breakdown” remained a donut, “Recorded paid fees by course” remained a horizontal bar under its original title, and the state bar and monthly combo chart were unchanged. Both edit attempts left the saved definition and output unchanged. No row names, emails or transaction IDs were needed by the browser.

## Conversation and edit evidence

**How to read the tables:** Each case starts on the dataset above or the built-in Sales dashboard. `✓/✓/✓` means identical post-operation chart-card snapshots after **designer close/reopen, navigation away/back, and full reload**, respectively. For a failed edit, this proves the **unchanged original** survived; it is not evidence that the requested edit persisted. “No change” compares both the complete ordered card snapshot and the Sales presentation key. For local layout/order/label changes, the stored settings were read separately. “None” means a fresh designer session handled the prompt without even allocating a conversation ID.

For every numbered designer conversation, the exact seed prompt was **`What is a calendar week? Reference <case>.`**, where `<case>` is the case label in that row. F/S reply: **`Fixture acknowledgement <ID>.`**; N reply: **`Fixture acknowledgement.`**. This unrelated exchange establishes a genuine distinct conversation context without manufacturing a model response to an edit. All edit replies in the tables are the actual frontend replies. No structural prompt posted a message or wrote a dashboard through the API. Passing rejection cases expect no writes.

### Real API conversations (N): requested roles and CSV

| ID | Case | Exact edit prompt | Actual reply | Before → after | Verdict; persistence |
| --- | --- | --- | --- | --- | --- |
| 1 | API A | `Change Sales mix by category to a pie chart` | Changed "Sales mix by category" to a pie chart. | Sales mix by category (donut) → Sales mix by category (pie) | PASS; ✓/✓/✓ |
| 2 | API B | `Rename chart Monthly revenue to Revenue by month` | Could not identify exactly one chart to rename. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 3 | API Customer convert | `Change Customer count by segment to a pie chart` | Could not identify exactly one chart. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 4 | API Customer rename | `Rename chart Customer count by segment to Count verified` | Could not identify exactly one chart to rename. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 5 | API C | `Change Product units by category to a pie chart` | Could not identify exactly one chart. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 6 | API D | `Rename chart Monthly sales to Revenue Chart` | Renamed the chart to “Revenue Chart”. | Monthly sales (line) → Revenue Chart (line) | PASS; ✓/✓/✓ |
| 7 | API E | `Change Sales mix by category to a radar chart` | The radar chart type is unsupported for "Sales mix by category". Supported types: donut, pie. | No change | PASS; ✓/✓/✓ |
| 8 | Native CSV type | `Change Payment status breakdown to a pie chart` | Could not identify exactly one chart. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 9 | Native CSV rename | `Rename chart Recorded paid fees by course to Captured fees per course` | Could not identify exactly one chart to rename. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 10 opened; edit unbound | API fresh | `Change Sales mix by category to a donut chart` | Changed "Sales mix by category" to a donut chart. | Sales mix by category (pie) → Sales mix by category (donut) | PASS; ✓/✓/✓ |

A/B/C/D/E were **separate real API conversation records**, not five prompts in one transcript. B expected a displayed monthly revenue chart to be renamed; C expected the product donut to become a pie. Both failed, while the other three roles behaved as intended. N 8/9 exercised separate real conversations on the same native CSV report. All real API history lookups returned HTTP 200: IDs 1–9 retained exactly the two unrelated seed messages, not the edit. ID 10 was created empty, opened in History, and still had **0** messages after the designer edit. The designer did not bind that edit to ID 10. For project-scoped N cases the persisted transcript was checked via the actual detail endpoint, not claimed as a second UI replay.

### Browser fixture conversations (F/S): all datasets and Sales regressions

| ID | Case | Exact edit prompt | Actual reply | Before → after | Verdict; persistence |
| --- | --- | --- | --- | --- | --- |
| 7101 | Sales convert | `Change Sales revenue by category to a pie chart` | Could not identify exactly one chart. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 7102 | Sales rename | `Rename chart Sales revenue by category to Sales revenue by category verified` | Could not identify exactly one chart to rename. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 7103 | Customer convert | `Change Customer count by segment to a pie chart` | Could not identify exactly one chart. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 7104 | Customer rename | `Rename chart Customer count by segment to Customer count by segment verified` | Could not identify exactly one chart to rename. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 7105 | Product convert | `Change Product units by category to a pie chart` | Could not identify exactly one chart. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 7106 | Product rename | `Rename chart Product units by category to Product units by category verified` | Could not identify exactly one chart to rename. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 7107 | Monthly performance convert | `Change Monthly revenue to a pie chart` | Could not identify exactly one chart. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 7108 | Monthly performance rename | `Rename chart Monthly revenue to Monthly revenue verified` | Could not identify exactly one chart to rename. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 7109 | Custom orchard convert | `Change Pallets by grove to a pie chart` | Could not identify exactly one chart. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 7110 | Custom orchard rename | `Rename chart Pallets by grove to Pallets by grove verified` | Could not identify exactly one chart to rename. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 7111 | CSV convert | `Change Listed price by course to a pie chart` | Could not identify exactly one chart. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 7112 | CSV rename | `Rename chart Listed price by course to Listed price by course verified` | Could not identify exactly one chart to rename. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |
| 7113 | A | `Change Sales mix by category to a pie chart` | Changed "Sales mix by category" to a pie chart. | Sales mix by category (donut) → Sales mix by category (pie) | PASS; ✓/✓/✓ |
| 7114 | B | `Change chart Monthly sales to Revenue chart` | Renamed the chart to “Revenue”. | Monthly sales (line) → Revenue (line) | PASS; ✓/✓/✓ |
| 7115 | D | `Rename chart Revenue to Revenue Chart Review` | Renamed the chart to “Revenue Chart Review”. | Revenue (line) → Revenue Chart Review (line) | PASS; ✓/✓/✓ |
| 7116 | E | `Change Sales mix by category to a radar chart` | The radar chart type is unsupported for "Sales mix by category". Supported types: donut, pie. | No change | PASS; ✓/✓/✓ |
| 7117 | C-same | `Change Sales mix by category to a donut chart` | Changed "Sales mix by category" to a donut chart. | Sales mix by category (pie) → Sales mix by category (donut) | PASS; ✓/✓/✓ |
| none | fresh | `Change Sales mix by category to a pie chart` | Changed "Sales mix by category" to a pie chart. | Sales mix by category (donut) → Sales mix by category (pie) | PASS; ✓/✓/✓ |
| 7118 | explicit | `Rename chart Monthly sales to Revenue` | Renamed the chart to “Revenue”. | Revenue Chart Review (line) → Revenue (line) | PASS; ✓/✓/✓ |
| 7119 | similar | `Rename chart Sales by region to Revenue by region` | Renamed the chart to “Revenue by region”. | Sales by region (bar) → Revenue by region (bar) | PASS; ✓/✓/✓ |
| 7120 | exact | `Rename chart Revenue by region to Revenue` | Renamed the chart to “Revenue”. | Revenue by region (bar) → Revenue (bar) | PASS; ✓/✓/✓ |
| 7121 | ambiguous | `Rename chart Revenue to First` | Could not identify exactly one chart to rename. Use its full displayed title or a unique chart ID. | No change | PASS; ✓/✓/✓ |
| 7122 | ambiguous-type | `Change Revenue to a pie chart` | Could not identify exactly one chart. Use its full displayed title or a unique chart ID (monthly-sales, sales-by-region). | No change | PASS; ✓/✓/✓ |
| none | layout | `Use stacked layout` | Changed the dashboard to the stacked layout. | grid → stacked; cards unchanged | PASS; ✓/✓/✓ |
| none | move | `Move chart category-mix before chart monthly-sales` | Moved “Sales mix by category” before “Revenue”. | category-mix: third → first; other cards retain relative order | PASS; ✓/✓/✓ |
| none | add | `Add a cumulative sales line chart` | Added the line chart “Cumulative sales”. | 4 → 5 cards; Cumulative sales (line) appended | PASS; ✓/✓/✓ |
| none | labels | `Change labels of chart category-mix to Hardware, Stock, Other` | Updated the labels for “Sales mix by category”. | Category labels Equipment/Supplies/Accessories → Hardware/Stock/Other | PASS; ✓/✓/✓ |
| 9101 | Product bar to line | `Change Control: revenue by product_category to a line chart` | Could not identify exactly one chart. Use its full displayed title or a unique chart ID. | No change | FAIL; ✓/✓/✓ |

**Expectations by case:** convert = preserve data and change donut to pie (S 9101 specifically bar to line); rename = change only the target title to the requested text. A, C-same and fresh expect pie/donut/pie respectively; B, D, explicit, similar and exact expect exactly the new heading. E and both ambiguous cases expect rejection with no write. Layout, move, add and labels expect only the named change. In the move case the stored order became `category-mix, monthly-sales, sales-by-region, average-sale-by-quantity`. In the labels case the stored overrides were `Hardware, Stock, Other`.

## Cross-conversation isolation

- **Two charts / same dashboard:** F 7113 changed category mix; F 7114 renamed Monthly sales. Both changes coexisted; no other card changed. F 7115 then found the renamed card by its displayed title. **Pass.**
- **Same chart / different conversations:** F 7113 set pie; F 7117 set donut; the fresh, unbound session set pie again. The current account’s dashboard, not a conversation-specific clone, determined the starting state. **Pass for the implemented account-sharing contract.**
- **Fresh and unrelated context:** The non-edit seed referenced no chart. Fresh designer edits (no ID) succeeded the same way. Opening real empty conversation 10 beforehand did not cause the designer to append an edit there or inherit a target. **Pass for selection; no conversation-bound edit history.**
- **Similar, then identical titles:** F 7119 created “Revenue by region” next to “Revenue”. F 7120 renamed just the longer exact title; with both now “Revenue”, F 7121 and 7122 made no change. **Pass.**
- **Reopen/duplicate check:** Opened all **22 F conversations** by selecting their individual History entries. Observed each matching detail request and seed reply in the chat UI. In each case there were two persisted messages, no edit message, no new POST, and no change to the stored presentation. **Pass: no replay.** This also demonstrates a limitation: reopening chat cannot reconstruct the designer transcript.
- **Cross-account control (S, separate account profiles on the same browser storage):** With no existing key, submitted `Change Sales mix by category to a pie chart` on 71507. Actual reply: `Changed "Sales mix by category" to a pie chart.` Only `category-mix` changed; legend unchanged, and the three slice tooltips were **Equipment: $2,800 (56%)**, **Supplies: $1,500 (30%)**, **Accessories: $700 (14%)**. All three persistence checkpoints passed. Profile 71508 showed the default donut with no presentation key; returning to 71507 restored the identical pie. **Pass for frontend key isolation**, not an authorization/security test.

## Data correctness and edge cases

These are rendered-data probes, **not edit prompts**: conversation ID, prompt and assistant reply are N/A. Each generated configuration had a donut target and a separate row-count bar. Supplementary browser checks confirmed the same rendered cards through all three persistence checkpoints on every row. Group values below are the actual fixtures, not suggested future tests.

| Fixture and source values | Expected | Browser observation | Verdict |
| --- | --- | --- | --- |
| Normal positives: Equipment 2,800; Supplies 1,500; Accessories 700 | 3 proportional slices; preserve original values | Exact figures and 56% / 30% / 14% in native SVG tooltips; unchanged legend | PASS |
| Mixed: Positive 18, Zero 0, Missing null, Refund −4 | Do not present invalid parts as percentages | Generic renderer shows ‘No chartable values are available.’ Detailed rows retain finite amounts, including −4; no invented slice | PASS safe fallback |
| Only 23 | One filled 100% ring and correct legend | Legend Only: 23; one SVG path, bounding box width 0, height 78, length 156. No visible sector | FAIL |
| Empty [] | Empty state; no fictitious amount | No chartable values; target has no detail rows | PASS |
| Group 1: 1 through Group 80: 80 | 80 categories/amounts; no silent loss | 80 paths and legend through Group 80: 80. Detailed-values table has only 60 rows, omitting groups 61–80 and the control; no truncation notice | PASS plot; FAIL detail completeness/disclosure |
| First 0, Second 0 | No undefined shares or full ring | Empty state; numeric zero rows retained in details | PASS |
| A 6, B 0 | A fills ring; B has no area | A legend value is 6, but A’s SVG path also has width 0, height 78; zero slice cannot fill ring | FAIL |
| Refund −3 only | Reject negative share, preserve amount | No chartable values; negative detail retained | PASS |
| Unknown null only | No slice; no false zero | No chartable values; null omitted from numeric details | PASS |
| NaN, +Infinity, −Infinity (separate backend inputs) | Reject before JSON/chart rendering | Called actual build_chart_spec for a pie; each returned chart_numeric_metric_required | PASS at validation; no browser payload |

The 100% ring defect is in the **generated** renderer, not the built-in Sales pie’s full-circle implementation. The chart-detail cap is independent of the full 80-entry legend. Null-category label normalization and arbitrary non-JSON numeric tokens were not injected into the live app.

## Regression verification

The two original prompts and explicit rename were exercised through the browser (F 7113, 7114, 7118); unsupported radar, labels, add, move, layout, ambiguity, and save/reopen were also rechecked above. Existing automated regression command:

```text
npm.cmd test -- src/dashboardDesign.test.js src/SalesCategoryPie.test.jsx src/SalesDashboard.test.jsx src/Dashboards.test.jsx
4 files passed; 46 tests passed; 0 failed; exit 0.
```

The focused suite supplements, rather than substitutes for, the cross-dataset browser results. It covers additional existing commands, stored-state validation and empty/single-positive Sales pie behavior. No implementation or test files were edited.

## Reproduced defects and limitations

1. **Generated dashboards reject structural edits to unique visible cards.** Open any generated snapshot listed above → Design dashboard → copy its target heading → submit the exact conversion or rename prompt in the evidence row. Actual: “Could not identify exactly one chart…”, no changed card or saved definition. Works on built-in Sales, including after reload. **Source observation:** [DashboardWorkspace.jsx](../frontend/src/DashboardWorkspace.jsx) calls the Sales design parser, whereas [Dashboards.jsx](../frontend/src/Dashboards.jsx) supplies presentation editing but no structural design callback or per-dashboard chart catalog. [SalesDashboard.jsx](../frontend/src/SalesDashboard.jsx) supplies both. Renderer availability alone is insufficient.
2. **Generated donut with one positive category can render no sector.** Open the single-category fixture (Only=23), or A=6/B=0. The amount is present in the legend but the positive path has zero width. **Source observation:** [Dashboards.jsx](../frontend/src/Dashboards.jsx) constructs a full turn with a single arc back to its starting point. Independent of editing; see screenshot below.
3. **Large generated details table silently stops at 60 rows.** Load the 80-category snapshot; compare the last legend entry with the table. The plot and input contain all 80. [Dashboards.jsx](../frontend/src/Dashboards.jsx) slices flattened details to 60, across cards, with no displayed partial-results notice.
4. **Conversation history is not an edit log.** The designer’s immediate response is real, but local edit prompts/replies are absent from reopened conversations. This is an **observed product limitation**, not evidence that another conversation was edited or that replay failed. [DashboardWorkspace.jsx](../frontend/src/DashboardWorkspace.jsx) handles structural commands locally; [salesDashboardPresentation.js](../frontend/src/salesDashboardPresentation.js) reads account-keyed presentation storage. Independent conversation-level dashboard copies are not part of this architecture.

## Evidence, errors and verification boundaries

- CSV custom configuration: [before](./dashboard-cross-data-evidence/csv-dashboard.png), [conversion attempt](./dashboard-cross-data-evidence/csv-convert.png), [rename attempt](./dashboard-cross-data-evidence/csv-rename.png).
- Native CSV report: [source dashboard](./dashboard-cross-data-evidence/csv-native-source.png), [conversion reply](./dashboard-cross-data-evidence/csv-native-convert.png), [rename reply](./dashboard-cross-data-evidence/csv-native-rename.png).
- Controls/defects: [successful Sales edit](./dashboard-cross-data-evidence/sales-pie.png), [single-category generated donut](./dashboard-cross-data-evidence/one-category.png). Screenshots contain aggregate values only.
- Browser runtime exceptions, warning/error console events and HTTP responses ≥400 were monitored. In completed matrix runs the only recorded error was a **favicon.ico 404** on the test origin; no dashboard/chat API errors or uncaught application exceptions were recorded. Some test-server responses were cancelled by the browser during navigation. A preliminary integration run used invalid fixture IDs and received expected dashboard-detail 404s; the reported N results were rerun with valid 32-character IDs. An initial harness initialization error stopped before launching a browser. Neither was counted as a product defect.
- Test boundaries: disposable profiles/records and deterministic seed replies, no live sign-in, Ollama, live database, upload/storage round trip, mobile layout, PDF export or cross-device storage sync. The CSV was actually read and aggregated; fixture storage keys/checksums for normalized artifacts do not establish an upload or production provenance chain. Non-finite values were rejected by the backend chart builder, not transmitted as invalid JSON. Successful persistence of generated **edits** cannot be verified because no such edit was accepted.
- **Recommendation:** accept only the tested built-in Sales behavior. Do not sign off on general editing of saved/generated dashboards or on conversation-backed structural edit transcripts. No defect was fixed in this investigation.

<details>
<summary>Complete initial Git status (porcelain v1, all untracked paths)</summary>

```text
 M .env.example
 M backend/UPLOAD_FORMAT_POLICY.md
 M backend/app/agent/api.py
 M backend/app/agent/config.py
 M backend/app/agent/contracts.py
 M backend/app/agent/data_cleaning.py
 M backend/app/agent/model_lifecycle.py
 M backend/app/agent/model_router.py
 M backend/app/agent/orchestrator.py
 M backend/app/agent/providers.py
 M backend/app/agent/runtime.py
 M backend/app/agent/slim_orchestrator.py
 M backend/app/agent/tools.py
 M backend/app/main.py
 M backend/app/models/__init__.py
 M backend/app/models/conversation.py
 M backend/app/models/user.py
 M backend/app/models/workflow.py
 M backend/app/normalization.py
 M backend/app/parsing.py
 M backend/app/preprocessing.py
 M backend/requirements.txt
 M backend/scripts/benchmarks/qwen3_live_benchmark.py
 M backend/tests/integration/test_postgres_minio.py
 M backend/tests/test_agent_api.py
 M backend/tests/test_agent_engine_tools.py
 M backend/tests/test_agent_inspection_handoff.py
 M backend/tests/test_agent_model_lifecycle.py
 M backend/tests/test_agent_model_router.py
 M backend/tests/test_agent_orchestrator.py
 M backend/tests/test_agent_runtime.py
 M backend/tests/test_dashboard_api.py
 M backend/tests/test_eda_api.py
 M backend/tests/test_hardening.py
 M backend/tests/test_ml_forecasting_api.py
 M backend/tests/test_multi_dataset_analytics_api.py
 M backend/tests/test_parsing.py
 M backend/tests/test_preprocessing_api.py
 M backend/tests/test_quality_catalog.py
 M backend/tests/test_qwen3_live_benchmark.py
 M backend/tests/test_schema_analysis_api.py
 M backend/tests/test_task_execution.py
 M backend/tests/test_upload_flow.py
 M backend/tests/test_workspace_api.py
 M backend/training/milestone4/qwen3-8b-orchestration-benchmark-v2.json
 M backend/training/milestone5/kaggle-environment-v4.json
 M backend/training/milestone5/qwen3-8b-baseline-bundle-v6.json
 M backend/training/milestone5/qwen3-8b-gold-responses-v1.json
 M backend/training/milestone5/qwen3-8b-orchestration-benchmark-v4.json
 M backend/training/qwen3-8b/releases/insightos-agent-sft-v3/insightos-agent-sft-v3.jsonl
 M backend/training/reference_eda/dataset_v3/dataset_report.json
 M backend/training/reference_eda/dataset_v3/held_out.jsonl
 M backend/training/reference_eda/dataset_v3/human_review_suite.json
 M backend/training/reference_eda/dataset_v3/release_manifest.json
 M backend/training/reference_eda/dataset_v3/review_manifest.json
 M backend/training/reference_eda/dataset_v3/synthetic_fixtures.json
 M backend/training/reference_eda/dataset_v3/train.jsonl
 M backend/training/reference_eda/dataset_v3/validation.jsonl
 M frontend/package-lock.json
 M frontend/package.json
 M frontend/src/App.css
 M frontend/src/App.jsx
 M frontend/src/App.test.jsx
 M frontend/src/ConversationWorkspace.jsx
 M frontend/src/ConversationWorkspace.test.jsx
 M frontend/src/DashboardWorkspace.css
 M frontend/src/DashboardWorkspace.jsx
 M frontend/src/Dashboards.jsx
 M frontend/src/Dashboards.test.jsx
 M frontend/src/DataExplorer.jsx
 M frontend/src/DataExplorer.test.jsx
 M frontend/src/DataWorkspace.jsx
 M frontend/src/DataWorkspace.test.jsx
 M frontend/src/SalesDashboard.css
 M frontend/src/SalesDashboard.jsx
 M frontend/src/VisualizationCanvas.jsx
 M frontend/src/WorkspacePages.jsx
 M frontend/src/WorkspacePages.test.jsx
 M frontend/src/api.js
 M frontend/src/main.jsx
 M frontend/src/redesign.css
 M frontend/src/salesDashboardPresentation.js
?? backend/app/agent/account_budget.py
?? backend/app/agent/automatic_dashboard.py
?? backend/app/auth.py
?? backend/app/authorization.py
?? backend/app/migrations/versions/af134abe7230_add_account_model_cooldown.py
?? backend/app/migrations/versions/b42f20ce18a7_isolate_stream_test_conversations.py
?? backend/app/migrations/versions/c21c0f1e2a73_add_conversation_history_classification.py
?? backend/app/migrations/versions/e71b92af460c_add_authenticated_sessions.py
?? backend/scripts/provision_legacy_account.py
?? backend/tests/auth_support.py
?? backend/tests/test_account_model_budget.py
?? backend/tests/test_agent_history_classification_migration.py
?? backend/tests/test_agent_stream_test_migration.py
?? backend/tests/test_agent_streaming_foundation.py
?? backend/tests/test_agent_streaming_integration.py
?? backend/tests/test_automatic_dashboard.py
?? docs/AI_MODEL_FAILURE_ROOT_CAUSE_REPORT.md
?? docs/APPLICATION_READINESS_REPORT.md
?? docs/AUTHENTICATION_AUTHORIZATION_DESIGN.md
?? docs/AUTOMATIC_DASHBOARD_READINESS.md
?? docs/CODEX_KNOWLEDGE_TRANSFER.md
?? docs/DASHBOARD_CHART_TYPE_EDITING_IMPLEMENTATION.md
?? docs/DASHBOARD_RENAME_REGRESSION_FIX.md
?? docs/DESKTOP_MIGRATION_RISKS.md
?? docs/DESKTOP_MIGRATION_ROADMAP.md
?? docs/DESKTOP_READINESS_SUMMARY.md
?? docs/DESKTOP_SECURITY_COMPATIBILITY.md
?? docs/FIRST_RESPONSE_LATENCY_OPTIMIZATION_REPORT.md
?? docs/LOCAL_FIRST_DEPENDENCY_AUDIT.md
?? docs/LOCAL_STORAGE_AND_DATABASE_STRATEGY.md
?? docs/MULTI_USER_ISOLATION_TEST_REPORT.md
?? docs/NORMAL_AI_RESPONSE_LATENCY_REPORT.md
?? docs/OLLAMA_RUNTIME_MANAGEMENT_DESIGN.md
?? docs/PERFORMANCE_VALIDATION_REPORT.md
?? docs/PHASE_3_STAGE_B_IMPLEMENTATION_REPORT.md
?? docs/PHASE_3_STAGE_C1_CORRECTION_AUDIT.md
?? docs/PHASE_3_STAGE_C1_IMPLEMENTATION_REPORT.md
?? docs/PHASE_3_STAGE_C1_PROVIDER_INTEGRATION_DESIGN.md
?? docs/PHASE_3_STAGE_C1_SECURITY_AND_CANCELLATION.md
?? docs/PHASE_3_STAGE_C1_STREAM_LIFECYCLE.md
?? docs/PHASE_3_STAGE_C1_TEST_PLAN.md
?? docs/PHASE_3_STAGE_C2_1_AUDIT_CORRECTIONS.md
?? docs/PHASE_3_STAGE_C2_1_DEPLOYMENT_MIGRATION_ACCEPTANCE.md
?? docs/PHASE_3_STAGE_C2_1_FINAL_CORRECTION_DESIGN.md
?? docs/PHASE_3_STAGE_C2_1_FINAL_CORRECTION_IMPLEMENTATION.md
?? docs/PHASE_3_STAGE_C2_1_FINAL_CORRECTION_SECURITY_REVIEW.md
?? docs/PHASE_3_STAGE_C2_1_FINAL_CORRECTION_TEST_RESULTS.md
?? docs/PHASE_3_STAGE_C2_1_FINAL_INDEPENDENT_REVIEW.md
?? docs/PHASE_3_STAGE_C2_1_IMPLEMENTATION_REPORT.md
?? docs/PHASE_3_STAGE_C2_1_ISSUE_1_2_RESOLUTION_REPORT.md
?? docs/PHASE_3_STAGE_C2_1_SECOND_INDEPENDENT_REVIEW.md
?? docs/PHASE_3_STAGE_C2_1_SECURITY_AND_LIFECYCLE.md
?? docs/PHASE_3_STAGE_C2_1_TEST_RESULTS.md
?? docs/PHASE_3_STREAMING_AND_SPECIALIST_LATENCY_REPORT.md
?? docs/SECURITY_ENDPOINT_AUDIT.md
?? docs/SECURITY_IMPLEMENTATION_REPORT.md
?? docs/WINDOWS_DESKTOP_ARCHITECTURE.md
?? docs/WINDOWS_INSTALLER_DESIGN.md
?? docs/WORKSPACE_PROFILE_401_INVESTIGATION.md
?? frontend/src/DatasetTablePreview.css
?? frontend/src/DatasetTablePreview.jsx
?? frontend/src/ProjectWorkspace.jsx
?? frontend/src/ProjectWorkspace.test.jsx
?? frontend/src/SalesCategoryPie.jsx
?? frontend/src/SalesCategoryPie.test.jsx
?? frontend/src/SalesDashboard.test.jsx
?? frontend/src/SessionGate.css
?? frontend/src/SessionGate.jsx
?? frontend/src/SessionGate.test.jsx
?? frontend/src/assistantStream.js
?? frontend/src/assistantStream.test.js
?? frontend/src/dashboardDesign.js
?? frontend/src/dashboardDesign.test.js
?? frontend/src/dashboardPdf.js
?? frontend/src/sales-dashboard-data.json
?? frontend/src/sales-dashboard-example.json
```

</details>
