# InsightOS UI/UX Design System

## Inventory

Major routes and components:

- Session gate and authentication.
- Overview/command center.
- Assistant chat workspace.
- Data/dataset workspace and project workspace.
- Data explorer and schema architect.
- Dashboard workspace and sales dashboard.
- Visualization canvas.
- History and models/agents pages.
- System and settings pages.
- Browser execution and download flows.

## Existing implementation

The frontend already contains shared theme tokens, light/dark themes, responsive
breakpoints, reusable panels, buttons, status indicators and feature-specific
layout refinements in `App.css`, `redesign.css`, `index.css` and page CSS files.

The application shell includes sidebar navigation, mobile navigation, conversation
history, workspace headers, infrastructure status and settings access.

## Verification

- Full frontend suite: 139 tests passed when run with one worker.
- Frontend production build passed.
- Frontend lint passed with four existing warnings.
- Light/dark theme tests are included in the frontend suite.
- A browser instance was not shared, so visual screenshot and browser-journey
  acceptance remain unperformed.

Browser verification on 2026-12-18:

- Integrated browser login/create-account screen passed.
- Main assistant navigation loaded.
- Everyday chat submitted and returned a completed assistant response.
- Desktop screenshot was captured.
- Tablet/narrow screenshots and automated accessibility audit remain unperformed.

## Remaining UI acceptance

- Browser-based critical journey testing.
- Screenshot review of major redesigned pages.
- Automated accessibility audit with a browser runner.
- Responsive visual verification at desktop, tablet and narrow widths.
