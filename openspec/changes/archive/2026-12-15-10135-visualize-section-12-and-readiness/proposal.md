# Proposal: Visualize Section 12 and readiness tables as charts (#10135)

## Why

Section 12 (`Workflow grades and improvements`) renders six raw tables wide open on the page—including an 86-row checked settings table and a 28-row configuration commit log—making the report noisy for human technical readers. Section 1 (`Production readiness across repositories`) also displays an 8-row numeric table without a visual summary.

## What Changes

- Add Chart.js visualization builders for Section 12 subsections in `src/devops_cli/roadmap/project_review/page.py` (job outcomes and grade bands, failure modes by job and class, tokens and duration per successful job, configuration/ADR changes by path area, owner decisions by kind, tool friction, and checked settings by subsystem prefix plus drifted overrides).
- Add a stacked horizontal bar chart (`chart-sre-readiness`) for Section 1 `Production readiness across repositories` in `src/devops_cli/roadmap/project_review/presentation.py`.
- Update `src/devops_cli/roadmap/project_review/templates/review.html.j2` so subsections render their chart grid above a collapsible `<details class="figure-table">` drill-down table (keeping exact values accessible without cluttering the page).
- Add unit tests covering the new charts and collapsible detail tables.

## Impact

- Replaces 160+ rows of unvisualized raw tables with concise executive charts and on-demand drill-downs.
- Closes #10135.
