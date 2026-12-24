# Frontend audit

Audit date: 2026-12-16. Current checkout; audit only.


Unmodified frontend suite passed **138 tests across 19 files**; production build passed with audit-only output/cache configuration. These jsdom/component tests frequently mock APIs and are not browser E2E. Lint exited zero with four warnings: dashboardPdf control-character regex; ConversationComposer unnecessary escape; App memoization dependency mismatch; ConversationWorkspace synchronous effect setState. No dedicated typecheck script is configured.

| Surface | Actual implementation/evidence | Limit |
|---|---|---|
| Auth | SessionGate.jsx, api.js; real register/login/me/logout, credentials and account-change handling | Browser cookie/origin behavior unverified |
| Shell | App.jsx hash routes; App.test.jsx navigation/history/advanced settings | Exhaustive clicks/refresh not executed |
| Dataset | DataWorkspace, ProjectWorkspace, DataExplorer, DatasetTablePreview and tests | Actual SQLite upload fails |
| Chat | ConversationWorkspace/Composer, assistantStream.js and tests | Error/loading/event handling exists; successful live stream unverified |
| Dashboards | Dashboards/DashboardWorkspace, rendering/export helpers and tests | Empty API persistence passed; generated real chart unverified |
| Example sales | SalesDashboard and example JSON | Explicit synthetic example; local presentation changes are not user analytics |
| Entry metrics | SessionGate hardcoded 99.4% / 148.2K style marketing figures | Decorative claims, not runtime measurements |
| Selection/state | Hash routes, account-scoped presentation state, API reload | Component subsets; active real analysis refresh unverified |
| Responsive/accessibility | CSS/components | No multi-viewport/keyboard/browser acceptance |

Earlier runner-loader attempts failed with require-not-defined; restricted native workers failed with EPERM/no tests. Successful native outside-sandbox unit/build receipts supersede those harness limitations for this scope, while preserving all failed attempts. Build output is in phase_1_audit/frontend_build, not original frontend/dist. Actual production hosting, secure-cookie behavior, every navigation item/button and live backend state remain release acceptance requirements.
