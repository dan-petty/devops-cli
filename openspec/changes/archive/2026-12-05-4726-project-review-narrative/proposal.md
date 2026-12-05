# Proposal: #4726

## Why

The project review builds checked facts, charts, and tables (`data.json` and `review.html`), but lacks factual narrative prose for functional changes by capability, the lead paragraph, and triggered incident summaries. Letting a model invent numbers or unverified issue references risks false reporting.

## What Changes

- Add `src/devops_cli/ai/tasks/project_review_narrative.md` loaded through `load_task_prompt`.
- Add `project_review` to `AITasksConfig` and narrative cap/timeout/deadline defaults in `src/devops_cli/config/defaults.py` and `src/devops_cli/config/settings.py`.
- Add `PROJECT_REVIEW_NARRATIVE_TOTAL` (`devops_cli_project_review_narrative_total`) to `src/devops_cli/telemetry/instruments.py`.
- Add `Statement`, `NarrativeParagraph`, and `ReviewNarrative` models (`extra="forbid"`, `frozen=True`), input projection (compact headings and change titles when over `context_window`), pre-call USD cost estimation cap (`0.05` USD), output validators rejecting digits (`0-9`), unknown `fact_ids`, and unknown `issue_refs` with 1 retry (`ModelRetry` + `retries=1`), code-side numeric rendering from cited facts, data-only fallback sentences, and `"model-written (<model>)"` labelling in `src/devops_cli/roadmap/project_review/narrative.py`.
- Add optional `narrative: ReviewNarrative | None = None` to `ReviewData` (`data.py`) and render narrative paragraphs in `render_review_page` (`page.py`, `templates/review.html.j2`).
- Add unit, gateway route/spend ledger (`stage="project_review"`), fallback, projection, cost-cap, timeout, HTML rendering, and `v0.111.0..v0.112.1` golden tests.

## Capabilities

### Modified Capabilities

- `roadmap-project-review-page`: Generate validated, cost-capped, model-written (or data-only fallback) narrative paragraphs cited to verified facts and issues and render them on the review page.

## Impact

- New module: `src/devops_cli/roadmap/project_review/narrative.py`.
- New prompt: `src/devops_cli/ai/tasks/project_review_narrative.md`.
- Modified modules: `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/roadmap/project_review/data.py`, `src/devops_cli/roadmap/project_review/page.py`, `src/devops_cli/roadmap/project_review/templates/review.html.j2`.
- Generated docs updated via `uv run devops docs generate`.

## Feasibility

Verified against current repository source:
- `build_agent` (`src/devops_cli/ai/client/factory.py:263`) supports `task="project_review"`, `output_type=list[Statement]`, `retries=1`, and `stage="project_review"` (`_spend_capability` records accepted gateway spend with `stage="project_review"`).
- `load_task_prompt` (`src/devops_cli/ai/task_loader.py:16`) reads prompt files under `src/devops_cli/ai/tasks/`.
- `PricingRegistry.calculate_request_cost` (`src/devops_cli/ai/spend/pricing.py:842`) computes request USD estimates from token counts and `ai.price_overrides`.
- `ReviewData`, `render_review_page`, and `review.html.j2` exist in `src/devops_cli/roadmap/project_review/` (`#4720` is closed).

## Existing Tool Considered

Uses `pydantic-ai` (`https://github.com/pydantic/pydantic-ai`, already in use) for typed `list[Statement]` output, output validation, and 1-retry handling via `ModelRetry`. Custom code adds only digit/fact/issue validation, cost cap enforcement, large-window projection, numeric rendering, and data-only fallback (~200 lines).
