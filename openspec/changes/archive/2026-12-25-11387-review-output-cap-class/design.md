# Design

## Decisions

- The `agent` phase finds the class, because only its process holds the exception. The field `failure_class` of `ReviewVerdictFile` has the type `FailureClass`. So `_read_verdict` refuses a value that is no class, as it refuses each verdict file that is not of its model.
- The two reviewers get one class: `agent_phase` and `_judge` stop at the first call that fails.
- A request over `roadmap.review.token_budget` keeps the class `limit_reached`. `CLASS_BY_EXCEPTION` has no entry for `RoadmapPullReviewLimitError`, and each site handles that error before the other errors.

## Rejected alternatives

- **The `publish` phase reads the class from the error text with `classify_failure`.** The verdict file holds only the masked text. `failure_class_of` in `src/devops_cli/roadmap/failure.py` reads the type and never the text, so a new message cannot change the class.
- **A new alert rule that leaves out the reason of the cut.** The rule reads the field `infra` of the result line, so the wrong line stays the cause. The dashboard and the job grade read the same field.
