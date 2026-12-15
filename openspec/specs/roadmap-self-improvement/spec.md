# roadmap-self-improvement Specification

## Purpose

Tracks workflow grades, tool friction rankings, before/after fix effect evaluations, open owner decisions, and live configuration limits & coverage in `devops roadmap review` (#5219).

## Requirements

### Requirement: Workflow grades and fix effects section in project review
The project review SHALL collect and render the `self_improvement` section (`Workflow grades and improvements`) ordered after `agentic_jobs` and before `dependencies`, evaluating linked items offline from the listing snapshot and git history without extra GitHub requests and within a 60-query telemetry budget for 20 signal lines.

#### Scenario: Offline rebuild renders section order, `<details>` tables, `dot_interval` omissions, N.8 decisions, and N.9 limits
- **WHEN** `devops roadmap review rebuild <data.json>` renders a review containing `self_improvement` data with completed, `too few`, `pending`, `removed`, and `check the measure` rows alongside N.8 owner decisions and N.9 settings bounds/coverage rows
- **THEN** the HTML places `self_improvement` after `agentic_jobs` and before `dependencies`, includes `<details>` tables for every figure, plots no dots on `dot_interval` for rows without confidence intervals, renders N.8 and N.9 tables cleanly, and links `prometheus.runner_jobs_slo2` without duplicating the fact

### Requirement: Open owner decisions include only open devops-study items
The project review SHALL include `devops-study` rows in `owner_decisions` only for issues in the listing snapshot whose state is `open` and that are not pull requests.

#### Scenario: Closed issues with devops-study lines are excluded from owner decisions
- **WHEN** `evaluate_self_improvement` runs on a `ListingSnapshot` containing one open issue with a `devops-study` line, one closed issue with a `devops-study` line, and one open pull request with a `devops-study` line
- **THEN** `owner_decisions` contains the `devops-study` row only for the open issue and omits the closed issue and the pull request
