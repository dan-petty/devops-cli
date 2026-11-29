# Design

## Decisions
- **Shared writer and failure taxonomy**: Emit `jev` attempts through `log_job_result` (`src/devops_cli/roadmap/job_result.py`), mapping `TimeoutError -> FailureClass.TIMEOUT`, `ModelAPIError -> FailureClass.PROVIDER`, `(UnexpectedModelBehavior, UserError, DecisionStepError) -> FailureClass.PARSER`, and other errors to `FailureClass.CI_INFRA`.
- **Emit at call sites owning context (`ResolverChain._resolve`/`_aresolve` and `ask_jev`)**: Keep `decide_all`/`adecide_all` free of job result logging so batch eval runs do not inflate `jev` job counts.
- **No free text on result lines**: Write closed-set `answer` values (`Band` or `JevAnswer.answer`, `"none"` on failure) and `repo=""` (`repo=none`). `ask-jev` always writes `item=none`.
- **First-pass rule**: Register `RoadmapJob.JEV` in `SUCCESS_RESULTS` (`{"decided"}`) and both `FIRST_PASS` and `FIRST_PASS_LIMITS` (`CountLimit("retries", 0)`), logging `counts={"retries": 0}`.

## Rejected alternatives
- **Log inside `decide_all`**: Rejected because offline/eval callers share `decide_all` and lack the fitted band or item subject.
- **Store last eval score in grade report here**: Deferred per #6397.
