# Design

## Decisions

### D1: A typed error at the source, mapped by type

`run_structured_output` catches `OutputTokenLimitExceeded` before `UnexpectedModelBehavior` and raises `OutputTokenLimitError`, a subclass of `AIClientError`. Every caller that catches `AIClientError` keeps working, and `failure_class_of` reads the type, never the text (`src/devops_cli/roadmap/failure.py`).

### D2: The existing class `output_cap`

`FailureClass.OUTPUT_CAP` already means "a model reply reached the output cap" (`docs/ROADMAP_WORKFLOW.md`), its action is `raise_limit`, and it is not in `INFRA_CLASSES`. The change adds no class.

### D3: A wait of 6 hours

The spec requires a wait for each class of `CLASS_BY_EXCEPTION` (`openspec/specs/roadmap-failure-taxonomy/spec.md`, "A failure class has a wait"). A new try with the same prompt and the same limit gives the same cut reply, as a reply that never validates does, so `output_cap` takes the wait of `parser`. `output_cap` is not in `URGENT_RETRY_CLASSES`, so an urgent item also waits 6 hours.

### D4: Refine counts the cut reply against the item

The model answered about the item, and the text of the item brings the same reply again. `RefineFailure.of` sets `item_caused` for `OutputTokenLimitError`, so the second failure on the same body settles the item until a body edit (`_record_failure` in `src/devops_cli/roadmap/refine/refine.py`).

## Rejected alternatives

- Reuse `AgentLimitReachedError` (`src/devops_cli/ai/client/models.py`): it maps to `limit_reached`, which is in `INFRA_CLASSES` (`src/devops_cli/roadmap/job_result.py`), so the result line would still hold `infra=true`.
- Map the error to `parser` through `StructuredOutputValidationError`: a cut JSON reply already went that way, because its cause is a `ValidationError`, but the schema is not at fault and the error then holds no limit or token count. The issue asks for a distinct error.
- Match the text of the error in `classify_failure`: the refine, stage and intake jobs read the class with `failure_class_of`, by type, so a text rule would not apply to them.
