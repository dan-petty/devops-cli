## ADDED Requirements

### Requirement: Executive summary highlights and per-section summaries
The rendered Project Review HTML page SHALL present an Executive Summary containing bullet-point highlights covering major outages or reliability issues, project trending direction, performance changes, and evals/self-improvement changes, and SHALL render a 1–3 sentence summary paragraph under every visible section heading.

#### Scenario: Rendered report includes executive highlights, section summaries, and distinct label chart colors
- **WHEN** `render_review_page()` renders a `ReviewData` payload with SRE, CI/CD, work breakdown, metrics, and catalog sections.
- **THEN** The Executive Summary renders bullet-point highlights covering outages/reliability, project direction, performance, and evals/quality; every visible section renders a 1–3 sentence `.section-summary` paragraph; report tables omit `Source` columns; and `chart-work-by-label` assigns distinct color keys (`ok`, `cat1`, `cat4`) to `Issues closed`, `Pull requests merged`, and `Issues opened`.
