# Proposal: Executive summary highlights, section summaries, and distinct label chart colors

## Why
Readers of the Project Review HTML page need immediate context at the top of the report and at the start of every section without having to reverse-engineer charts and tables first. Additionally, the "Work breakdown by top label values" chart (`chart-work-by-label`) assigns green to both "Issues closed" (`ok`) and "Issues opened" (`cat2`), making those two series indistinguishable.

## What Changes
- Fix `chart-work-by-label` in `src/devops_cli/roadmap/project_review/presentation.py` so "Issues opened" uses `cat4` (amber), matching `chart-tickets-by-type` and `chart-tickets-by-scope`.
- Expand `build_executive_summary` to emit structured highlight bullet points covering major outages/reliability issues, project trending direction, performance changes, and evals/self-improvement signals.
- Add data-driven 1–3 sentence summary generators for all four overview sections (`#sre`, `#ci-cd`, `#work-breakdown`, `#metrics`) and every measured catalog section (`changes`, `activity`, `openspec`, `service`, `alerts`, `kubernetes`, `agentic_jobs`, `self_improvement`, `dependencies`, `spend`, plus generic fallback).
- Render the executive highlight bullets and per-section summaries cleanly in `review.html.j2` (bold titles and category labels, regular prose), and remove unnecessary `Source` columns from report tables.

## Impact
- `src/devops_cli/roadmap/project_review/presentation.py`
- `src/devops_cli/roadmap/project_review/page.py`
- `src/devops_cli/roadmap/project_review/templates/review.html.j2`
- `tests/roadmap/project_review/test_review_page.py`
