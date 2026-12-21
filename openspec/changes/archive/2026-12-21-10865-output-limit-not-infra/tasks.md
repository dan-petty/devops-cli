# Tasks

## 1. Map a cut structured reply to a typed error and the class output_cap

Kind: behavior.

- [x] 1.1 Write the failing tests: `run_structured_output` raises `OutputTokenLimitError` with `limit`, `output_tokens` and `reason` for a reply with no output and for a cut JSON reply; `failure_class_of` gives `output_cap`, which is not in `INFRA_CLASSES`; `RETRY_AFTER` gives `output_cap` 6 hours; `RefineFailure.of` sets `item_caused`.
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_ai_client_structured.py tests/roadmap/test_roadmap_failure.py tests/roadmap/refine/test_roadmap_refine_failure_class.py`
- [x] 1.2 Add `OutputTokenLimitError` to `src/devops_cli/ai/client/models.py`, raise it in `run_structured_output`, map it in `CLASS_BY_EXCEPTION` and `RETRY_AFTER`, and set `item_caused` for it in `RefineFailure.of`.
  - Verification: `$ uv run pytest -n 4 tests/ai/client/test_ai_client_structured.py tests/roadmap/test_roadmap_failure.py tests/roadmap/refine/test_roadmap_refine_failure_class.py`

## 2. Documents

Kind: documents.

- [x] 2.1 Regenerate `docs/ERRORS.md`, and state the class of the error in `docs/ROADMAP_WORKFLOW.md`, `docs/roadmap/stage.md` and the pydantic-ai page of the knowledge base.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that holds this change is deployed, run the Loki query `{service_name="devops-cli"} |= "roadmap job result" |= "job=refine" |= "item=#9701"` over the next 24 hours, and post in one comment on #10865 that the failed attempts hold `class=output_cap infra=false`, or that the item settled.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
