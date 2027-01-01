# Design

## Context

See `proposal.md` - Why. The default of one setting is the whole change:

- `DEFAULT_ROADMAP_INTAKE_CALL_TIMEOUT_S: int = 45`
  (`src/devops_cli/config/defaults.py:941`) is the default of
  `RoadmapIntakeConfig.call_timeout_s` (`src/devops_cli/config/settings.py:2392-2396`).
- `GatewayIntakeModel._call_propose` passes it as `timeout` to `chat_structured`
  (`src/devops_cli/roadmap/intake/intake_model.py:343-347`).
- The budget of `total_timeout_s` is checked only before a call starts
  (`src/devops_cli/roadmap/intake/intake_model.py:344` with
  `src/devops_cli/roadmap/time_budget.py:39-48`), so a call of 110 seconds that starts at the
  first second of the budget ends inside the 120 seconds.
- `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` are generated from the field defaults and the
  field descriptions: `src/devops_cli/docs/generator.py:122` binds `CONFIGURATION.md` to
  `src/devops_cli/config/settings.py`, and the hook `docs-check` runs `devops docs check` on them
  (`.pre-commit-config.yaml:395`).

## Goals / Non-Goals

**Goals:**

- The default call limit of an intake proposal is 110 seconds, under the 120-second budget of one
  issue.
- A call that reaches the limit fails as it does today: the error names `propose`, and no second
  call runs.

**Non-Goals:**

- Change the retry rule for a retryable 5xx status, the budget arithmetic, or the total limit.
- Change the default in the user `config.yaml`, which keeps its own value.

## Decisions

**Decision: raise `DEFAULT_ROADMAP_INTAKE_CALL_TIMEOUT_S` to 110 and leave
`DEFAULT_ROADMAP_INTAKE_TOTAL_TIMEOUT_S` at 120.**

110 is the largest round value under the 120-second limit of #8395 that leaves the same 10 seconds
of room for the wait before a retry. It covers the 64 of the last 67 complete chat calls of the
slower server that took 110 seconds or less (numbers of the issue body).

**Decision: put the reason in a comment at the constant, not in the field description.**

The field description of `call_timeout_s` is "Per-call HTTP timeout in seconds for intake proposal
requests (#8395)" and it becomes the row description of `docs/CONFIGURATION.md:766`. A comment at
`DEFAULT_ROADMAP_INTAKE_CALL_TIMEOUT_S` in `src/devops_cli/config/defaults.py`, beside the comment
that already covers the four intake constants, names the reason without changing a generated
document beyond the number.

**Decision: add no retry after a timeout.**

A timeout is already not retryable: `_is_retryable_propose_error`
(`src/devops_cli/roadmap/intake/intake_model.py:248-255`) requires
`isinstance(exc, AIClientError) and not exc.timed_out`. Two calls of 110 seconds are 220 seconds,
which passes the 120-second budget, and the first call keeps no work. The behavior that the
acceptance criteria ask for already exists, so this change adds no code and no test for it.

## Rejected alternatives

- **Try a second call after a timeout.** Evidence: `_is_retryable_propose_error`
  (`src/devops_cli/roadmap/intake/intake_model.py:248-255`) excludes `exc.timed_out` on purpose,
  and the retry loop is `stop_after_attempt(self._config.max_attempts)`
  (`src/devops_cli/roadmap/intake/intake_model.py:369-376`). Two calls of 110 seconds are 220
  seconds, above the 120-second `total_timeout_s`, and the timed-out call keeps no work.
- **Raise `total_timeout_s` above 120.** Evidence: the issue keeps the 2-minute limit of one issue
  from #8395 ("Keep `total_timeout_s` at 120, so the limit of #8395 for one issue stays"), and the
  requirement "Intake call and run time limits" holds 120 with the scenario
  "Proposal call carries timeout and obeys total budget".
- **Set `call_timeout_s` equal to `total_timeout_s`, 120.** Evidence: after a retryable 5xx the
  retry waits `backoff_s` before the next call (`src/devops_cli/roadmap/intake/intake_model.py:369-376`),
  and the second call would start past a 120-second limit that a 120-second first call already
  spent. The 10-second gap keeps two attempts of the retry rule possible inside the budget.

## Risks / Trade-offs

- **A long call that fails with a retryable 5xx can start a retry near the end of the budget.** The
  budget check runs before each call only (`src/devops_cli/roadmap/time_budget.py:39-48`), so a
  503 at 108 seconds can start a second call that ends past 120 seconds. This is the behavior of
  the existing rule and the requirement allows it ("no call starts after it"), and the new default
  widens the window from 45 to 110 seconds. The issue asks for no change here; an answer belongs
  to a separate item on the budget arithmetic.
- **A job that waits 110 seconds per call takes longer.** The daily job `pages_health` files its
  issues one after the other. The extra wait is the answer of a slow server that today ends in an
  error and a filed issue of none.

## Open Questions

- Should the budget of `total_timeout_s` also bound the end of a call, so a retry near the limit
  does not pass it? This change leaves the arithmetic as the requirement states it.
