# Proposal: #11387

## Why

A review Job whose model reply reached the output token limit writes `class=provider infra=true` in its result line (#11387). The model answered, so this is no failure of the provider. The alert `RoadmapJobInfraShare` counts the line as an infrastructure cut and sends the reader to the provider, the gateway and the runners, which have no fault.

`_judge` in `src/devops_cli/roadmap/steps/review.py` and `_resolve_publish_judgement` in `src/devops_cli/roadmap/steps/review_phases.py` write `FailureClass.PROVIDER` for each failed model call. The other jobs that call a model take the class from `failure_class_of`.

## What Changes

- A failed model call of the step `review` writes the class that `failure_class_of` gives for its error. A cut reply gives `class=output_cap infra=false`.
- The verdict file `out/verdict.json` gets the field `failure_class`. The `agent` phase writes the class, and the `publish` phase writes it in the result line. A verdict file with no class gives `provider`.
- The search and the confirm run of a plan review follow the same rule: an error of the gateway stays `provider`, and a clone that does not hold the judged head gives `ci_infra`.

The change fits one pull request.

## Capabilities

- Modified: `roadmap-pr-review` (a new requirement on the class of a failed model call. The requirement on a search or a confirm run that fails names the class of the error in place of `provider`).

## Impact

Only the fields `class` and `infra` of the result line of a failed `review` attempt change. The job grade of `review` then counts a cut reply as a failure of the job, because it leaves out only infrastructure cuts. No setting, alert rule or model request changes.

## Feasibility

**Premise verdict:** holds

- Before the change, `test_the_result_line_of_a_failed_model_call_holds_the_class_of_its_error[cut reply]` and `test_publish_writes_the_class_that_the_agent_phase_found[cut reply]` fail: the two result lines hold `class=provider infra=true`.
- `CLASS_BY_EXCEPTION` in `src/devops_cli/roadmap/failure.py` maps `OutputTokenLimitError` to `output_cap`, which is not in `INFRA_CLASSES`.

## Existing Tool Considered

No tool applies: the change calls the function `failure_class_of` that the repository has. Cost: about 500 tokens of code and less than 1 hour. It deletes no other code.
