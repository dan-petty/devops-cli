## MODIFIED Requirements

### Requirement: Page shell with viewport and gutter
The review page SHALL render through the shared report Jinja2 environment with HTML autoescape, one viewport meta tag, a `padding-inline` gutter, and a relative stylesheet link to the shared Hummingbird Tailwind CSS v4 bundle (`assets/ui/devops-ui.css`).

#### Scenario: Shell of a page
- **WHEN** The page builder renders a fixture review data file whose title holds a less-than sign.
- **THEN** The HTML holds one viewport meta tag, a `padding-inline` declaration, a relative stylesheet link to `devops-ui.css`, and the title shows the escaped form of the less-than sign.

### Requirement: Static page with cluster-hosted Chart.js and no external URL
The review page and content-store index pages SHALL hold no absolute external URL and SHALL load the shared Vue 3, Hummingbird, OpenUI, and Chart.js assets from relative `assets/` paths stored in the cluster content store (or local `assets/` on offline rebuild), paired with accessible `<details>` data tables and zero `eval` calls.

#### Scenario: Relative scripts and no external URL
- **WHEN** The page builder renders a fixture review data file.
- **THEN** The HTML holds no absolute external URL, each script `src` and stylesheet `href` is a relative path pointing to `assets/vendor/chart.js/...` or `assets/ui/devops-ui.*`, and every figure provides an accessible `<details>` table view.
