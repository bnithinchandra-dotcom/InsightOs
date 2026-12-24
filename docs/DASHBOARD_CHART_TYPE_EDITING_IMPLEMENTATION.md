# Dashboard chart-type editing implementation

## Verified baseline and root cause

- Worktree: `InsightOs-acceptance`; branch: `integration/langgraph-acceptance`; starting HEAD: `2007af24a80fde574c507de2b9946b490ee941c9`. Existing modified and untracked work was retained.
- The Sales Dashboard designer passed prompts to `parseSalesDesignPrompt`. That parser recognized other structural commands but had no chart-type edit. The reported prompt therefore hit its generic design-help fallback. The Sales Dashboard also rendered the category chart unconditionally as a CSS donut. The separate backend-backed chart renderer in [Dashboards.jsx](../frontend/src/Dashboards.jsx) already supports pie/donut, but does not render this Sales Dashboard.

## Reproduction and persistence

1. Open **Sales Dashboard** from Dashboards (route: `#sales-dashboard`).
2. Open **Design dashboard**.
3. Submit exactly: **Change Sales mix by category to a pie chart.**

**Before:** Running the exact prompt through the original parser returned: “Try adding a cumulative sales line chart or monthly sales histogram, renaming a chart, changing its labels, moving charts, or choosing a grid, wide, or stacked layout.” No patch was returned and the chart remained a donut.

**After:** The designer integration test submitted the exact prompt, observed the SVG pie replace the donut in the live editor canvas, and received `Changed "Sales mix by category" to a pie chart.` The same card rendered Equipment ($2,800, 56%), Supplies ($1,500, 30%), and Accessories ($700, 14%), using the original sales figures and ordering. In the preservation fixture, the existing “Gear” label override continued to display instead of “Equipment.”

The existing account-scoped local-storage key, `insightos-sales-dashboard-presentation:<accountId>` (or the existing `preview` suffix), stores `chart_types["category-mix"] = "pie"`. The test compared the entire stored presentation to its prior value plus the single override, confirmed the pie after closing and reopening the designer, then verified the reverse edit to donut. A separate App hash-route regression navigated to Dashboards and back, confirmed the original chart DOM had unmounted, and verified that the remounted pie matched both the rendered SVG and the unchanged stored configuration. A simulated storage failure kept the preview unchanged and did not report success.

## Design and changed files

| File | Change |
| --- | --- |
| [dashboardDesign.js](../frontend/src/dashboardDesign.js) | Recognizes chart-type commands, matches exactly one active card by displayed title or stable ID, validates the requested type per card, and returns a patch containing only the chart-type map. Also validates stored type overrides. |
| [DashboardWorkspace.jsx](../frontend/src/DashboardWorkspace.jsx) | Shows an example for the editable Sales Dashboard and reports unavailable structural editing when applicable. Keeps the existing flow of acknowledging successful edits only after the save handler returns. |
| [SalesDashboard.jsx](../frontend/src/SalesDashboard.jsx) | Uses the saved override to render the pie in the existing category card. It supplies the same category sales, label overrides, colors, and currency formatting. Its existing save handler writes storage before updating React state. |
| [SalesCategoryPie.jsx](../frontend/src/SalesCategoryPie.jsx), [SalesDashboard.css](../frontend/src/SalesDashboard.css) | Add a responsive, view-box-based SVG renderer with native slice tooltips and an always-visible legend, styled with the existing chart palette and category layout. No dependencies changed. |
| [dashboardDesign.test.js](../frontend/src/dashboardDesign.test.js), [SalesDashboard.test.jsx](../frontend/src/SalesDashboard.test.jsx), [SalesCategoryPie.test.jsx](../frontend/src/SalesCategoryPie.test.jsx), [App.test.jsx](../frontend/src/App.test.jsx) | Cover prompt parsing, matching and validation, rendered values, preview and write failure, and navigation persistence. |

[salesDashboardPresentation.js](../frontend/src/salesDashboardPresentation.js) did not require edits: its existing read path uses the updated design normalizer. Saved layouts without a type override still use their original defaults. The type edit does not rebuild the chart or change source bindings, measures, aggregation, filters, sorting, labels, titles, descriptions, number formats, chart order, or positions.

## Sales Dashboard chart-type matrix

| Card | Default renderer | Valid type for this card | Available conversion |
| --- | --- | --- | --- |
| Monthly sales | Line | Line | None |
| Sales by region | Bar | Bar | None |
| Sales mix by category | Donut | Donut, pie | Donut ↔ pie |
| Average sale by quantity | Scatter | Scatter | None |
| Cumulative sales | Line | Line | None |
| Monthly sales distribution | Histogram | Histogram | None |

A type supported by a different card is not necessarily a valid conversion for the target card. Unsupported, missing, and ambiguous targets do not change the chart; requesting the current type also produces no write.

## Test results

- `npm.cmd test`: **117 passed, 0 failed, 0 skipped** across **18 files**. Eleven added cases cover the exact request, IDs and renamed titles, similar and duplicate names, ambiguous IDs/titles, unsupported and inactive targets, stored override validation, rendered pie/legend/tooltip, preservation and designer reopen, failed writes, empty/null/zero/negative data, and route remount. Existing add, rename, relabel, move, swap, layout, appearance, and chat tests passed.
- `npm.cmd run lint`: exit **0**, four existing warnings in unchanged files; no new warnings.
- `npm.cmd run build`: exit **0**. The initial sandboxed test/build commands hit Vite’s Windows subprocess restriction (`spawn EPERM`); the unrestricted reruns passed.

## Limitations and verification boundaries

- Type edits are scoped to the Sales Dashboard and to the conversion listed above. Backend-backed dashboards and their renderer are unchanged.
- A pie measures positive values only. Zero has no slice and shows 0% when a positive total exists. Null/non-finite values read “No data,” and negatives retain their formatted values in the legend but do not contribute to shares. With no positive total, the renderer shows an empty state and no pie. The donut was not changed.
- Responsive sizing is implemented by the SVG view box, flexible CSS width, and the existing category layout; the test checks the view box and real SVG markup. A browser viewport/device sweep, PDF visual check, and live deployment smoke test were not run. Backend and live Ollama tests were not run because no backend or model behavior changed.
