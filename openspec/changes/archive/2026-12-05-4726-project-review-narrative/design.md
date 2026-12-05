# Design

## Decisions

1. **Typed `Statement` output with digit-free prose and code-side numeric rendering**.
   The pydantic-ai agent uses `output_type=list[Statement]` (`text`, `fact_ids`, `issue_refs`) with `@agent.output_validator` raising `ModelRetry` if `text` contains any digit (`0-9`), if any `fact_id` is absent from `data.facts`, or if any `issue_ref` is absent from the window's known issue numbers. Python renders verified numbers from cited `Fact` records into the final paragraph text so the model cannot fabricate numbers.

2. **One retry then deterministic data-only fallback + counter metric**.
   `build_agent(..., retries=1, stage="project_review")` retries at most once on validation refusal (`ModelRetry`). If both attempts are refused, or if model calls fail or exceed the cost cap (`0.05` USD), narrative generation falls back to deterministic data-only sentences built directly from `data.facts`, sets `result="fallback"`, and increments `devops_cli_project_review_narrative_total{result="fallback"}` (instead of `"model"`).

3. **Separate calls for functional change, lead, and conditional incident summary**.
   Each narrative run calls the model for functional changes by capability and for the lead paragraph, and issues the incident call only when `data.sre` carries a non-null `incident`.

4. **Context-window projection and pre-call USD cap**.
   Before sending prompts, the narrative builder projects detailed fact payloads down to section headings and change titles whenever estimated input tokens exceed `task_cfg.context_window`. It estimates total input/output cost via `PricingRegistry.calculate_request_cost`; if over `0.05` USD, it skips all model calls and uses fallback prose. Effective model timeout is bounded strictly below `job_deadline_seconds`.

5. **Model attribution label (`model-written`) and `project_review` task config**.
   Each model-written paragraph carries `model-written` and the configured model name in rendered output. `AITasksConfig.project_review` allows routing `ai.tasks.project_review` cleanly through `build_agent(..., stage="project_review")`.

## Rejected alternatives

- **Guardrails AI validators**: Rejected because digit/fact/issue checks remain domain-specific and `pydantic-ai` output validators already exist on every agent.
- **Unchecked free-text generation or more than 1 retry**: Rejected because unvalidated text risks fabricated numbers and extra retries increase token spend past the 0.05 USD budget.
- **Separate counters per outcome**: Rejected because a single `devops_cli_project_review_narrative_total` counter with `result` (`model` or `fallback`) follows repository metric conventions.
