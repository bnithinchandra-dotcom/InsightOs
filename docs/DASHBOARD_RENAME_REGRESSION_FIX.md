# Dashboard rename regression fix

## Root cause and fix

Verified checkout `InsightOs-acceptance`, branch `integration/langgraph-acceptance`, HEAD `2007af24a80fde574c507de2b9946b490ee941c9`. The parser and its tests were already untracked; their existing work was retained.

The conversion pattern ran before rename and treated any destination ending in “chart,” “graph,” or “plot” as a type. That sent `Revenue` to renderer validation instead of the rename handler. Reordering the two patterns alone would let overlapping conversion commands rename a chart.

The parser now evaluates whether the command matches the legacy rename form. An explicit type command, a conversion form outside the legacy rename syntax, an article such as `a` before the type, or an exact type recognized by the renderer catalog keeps the request on the conversion path. Validation still rejects types that the target card does not support. A bare, unknown destination in the overlapping legacy form is a title; the trailing chart/graph/plot marker is stripped. Use `Rename chart …` or quote the destination to keep that word as part of the title. To request an unsupported type unambiguously, use `Change chart … to a radar chart` or `Set the chart type of … to radar`.

Rename now checks active title matches alongside the legacy catalog match and refuses to edit if the chart cannot be uniquely identified. No renderer, data binding, layout, dependency, or persistence code changed.

## Before and after

| Command | Before this fix | After this fix |
| --- | --- | --- |
| `Change chart Monthly sales to Revenue chart` | Rejected `Revenue` as an unsupported type | Renames Monthly sales to **Revenue** |
| `Rename chart Monthly sales to Revenue` | Renamed the chart | Still renames the chart |
| `Change Sales mix by category to a pie chart.` | Converted category mix to pie | Still converts category mix to pie |
| `Change chart Monthly sales to a radar chart` | Rejected the unsupported type | Still rejects it, without renaming |

## Verification

- Focused parser run (`npm.cmd test -- src/dashboardDesign.test.js`): **27 passed**. The 17 new cases cover legacy and explicit renames, quoted and type-like titles, donut ↔ pie, unsupported requests without a rename fallback, duplicate names, and missing targets. The existing exact pie request and other editing regressions remain covered.
- Complete frontend suite (`npm.cmd test`): **134 passed** across **18 files**; no failures or skips.
- `npm.cmd run lint`: exit **0**, four existing warnings and no new ones.
- `npm.cmd run build`: exit **0**. Vite verification used the previously required Windows subprocess permission.
- Scoped `git diff --check` and per-file `git diff --no-index --check` against the empty device (for untracked files): no whitespace findings.
- Browser: submitted both exact requests through **Design dashboard** on the running test frontend with mocked API responses and a disposable account. Confirmed the **Revenue** heading, three SVG pie slices, both stored overrides, and both edits after reload. Restored the browser test storage afterward. No live-account verification or deployment was performed.

## Files modified by this task

- [dashboardDesign.js](../frontend/src/dashboardDesign.js): intent disambiguation and unique target validation for rename.
- [dashboardDesign.test.js](../frontend/src/dashboardDesign.test.js): regression and edge-case coverage.
- [DASHBOARD_RENAME_REGRESSION_FIX.md](./DASHBOARD_RENAME_REGRESSION_FIX.md): this report.
