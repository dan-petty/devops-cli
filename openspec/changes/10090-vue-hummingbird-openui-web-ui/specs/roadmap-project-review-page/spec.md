## MODIFIED Requirements

### Requirement: Page shell with viewport and gutter
The review page SHALL render through the shared report Jinja2 environment with HTML autoescape, one viewport meta tag, a `padding-inline` gutter, and a relative stylesheet link to the shared Hummingbird Tailwind CSS v4 bundle (`assets/ui/devops-ui.css`).

#### Scenario: Shell of a page
- **WHEN** The page builder renders a fixture review data file whose title holds a less-than sign.
- **THEN** The HTML holds one viewport meta tag, a `padding-inline` declaration, a relative stylesheet link to `devops-ui.css`, and the title shows the escaped form of the less-than sign.

### Requirement: Static page with cluster-hosted Chart.js and no external URL
The review page and content-store index pages SHALL hold no absolute external URL and SHALL load the shared Vue 3, Hummingbird, OpenUI, and Chart.js assets from relative `assets/` paths stored in the cluster content store (or local `assets/` on offline rebuild), paired with accessible `<details>` data tables and zero `eval` calls or uncaught browser runtime errors.

#### Scenario: Relative scripts and no external URL
- **WHEN** The page builder renders a fixture review data file.
- **THEN** The HTML holds no absolute external URL, each script `src` and stylesheet `href` is a relative path pointing to `assets/vendor/chart.js/...` or `assets/ui/devops-ui.*`, every chart renders with zero browser runtime errors and zero visible fallback notices, and every figure provides an accessible `<details>` table view.

### Requirement: Caption and table view per figure
Every figure SHALL have one numbered caption with its sample size `n` without repeating the report window ID, and one `<details>` table view of its values.

#### Scenario: Structure of a figure
- **WHEN** The page builder renders a fixture review data file of each window kind.
- **THEN** The HTML holds one numbered caption with `n=` without repeating `window.id`, and one `<details>` table view for each figure.

### Requirement: Presentation sections for SRE changes, CI/CD baseline, work breakdown, and coverage
The review page SHALL render graphic summary sections with human-readable dates, bold titles with regular paragraph prose, and non-repetitive copy covering SRE reliability and incident threshold charts, tallied cluster alerts, CI/CD baseline comparisons, codebase change and ticket mix charts with collapsed drill-down tables, metric deltas, and grouped unavailable coverage disclosures.

#### Scenario: Presentation sections and grouped coverage
- **WHEN** The page builder renders review data holding SRE SLOs and incident triggers, cluster alerts, CI/CD runs with historical baseline, codebase metrics, labeled work items, releases, prior window history, and skipped metrics.
- **THEN** The HTML embeds Chart.js specs for SRE budget, incident thresholds, cluster alerts, CI/CD daily success and duration, codebase changes, ticket mix by type/priority/scope/label, and metric deltas, formats dates in human-readable form, tucks individual item lists inside collapsed `<details>` disclosures, avoids repeating the window ID across prose and captions, and groups unavailable metrics by status and reason inside collapsible coverage disclosures.
