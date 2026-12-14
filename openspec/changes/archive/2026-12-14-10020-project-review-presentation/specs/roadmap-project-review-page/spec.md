## REMOVED Requirements

### Requirement: Static page with no script or URL
**Reason**: Replaced by cluster-hosted relative Chart.js and report runtime scripts while continuing to forbid external absolute URLs.
**Migration**: Load `chart.umd.min.js` and `report.js` from relative `assets/` paths staged locally on rebuild or hosted once per bucket in the cluster content store.

## ADDED Requirements

### Requirement: Static page with cluster-hosted Chart.js and no external URL
The review page SHALL hold no absolute external URL and SHALL load its Chart.js bundle and review runtime scripts from relative asset paths stored in the cluster content store (or local `assets/` on offline rebuild), paired with accessible `<details>` data tables.

#### Scenario: Relative scripts and no external URL
- **WHEN** The page builder renders a fixture review data file.
- **THEN** The HTML holds no absolute external URL, each script `src` and link `href` is a relative path pointing to the shared assets or store navigation, and every figure provides an accessible `<details>` table view.

### Requirement: Presentation sections for SRE changes, CI/CD baseline, work breakdown, and coverage
The review page SHALL render dedicated presentation sections for SRE reliability changes, CI/CD success rate and duration compared with a trailing historical average, work breakdown by issue, release, and label value, metric deltas across prior windows, and grouped collapsible disclosures for unavailable catalog metrics.

#### Scenario: Presentation sections and grouped coverage
- **WHEN** The page builder renders review data holding SRE SLOs, CI/CD runs with historical baseline, labeled work items, releases, prior window history, and skipped metrics.
- **THEN** The HTML embeds Chart.js specs for SRE budget, CI/CD daily success and duration, work by label, commits by type, and metric deltas, and groups unavailable metrics by status and reason inside collapsible coverage disclosures.
