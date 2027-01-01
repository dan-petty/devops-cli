# Proposal

## Why

`devops roadmap intake` cancels a model call after 45 seconds (#8395), while the slower of the
two local model servers often needs up to 110 seconds for a complete answer. The job that calls
intake then fails and files no issue. In the logs of the last 14 days, nine job runs failed this
way and 24 calls were cancelled after 45 seconds, 20 of them on the slower server (#12389).

## What Changes

- Set the default of `roadmap.intake.call_timeout_s` to 110 seconds, and keep the default of
  `roadmap.intake.total_timeout_s` at 120 seconds, the limit of one issue from #8395.
- Name the reason at the constant `DEFAULT_ROADMAP_INTAKE_CALL_TIMEOUT_S`: the limit is for a
  call that hangs, and not for a slow answer.
- Keep one call per timeout: a timeout is not sent again, so the error still names the phase
  `propose` and the work of the first call is not lost.
- Regenerate `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`, so the settings reference shows
  `intake.call_timeout_s` with the default 110.

No behavior of the timeout path changes other than the number: the retry predicate
`_is_retryable_propose_error` (`src/devops_cli/roadmap/intake/intake_model.py:248`) already
excludes a timed-out call, and `test_proposal_timeout_names_propose_phase`
(`tests/roadmap/intake/test_roadmap_intake_model_reply.py:245`) already proves that the error
names `propose` and that the client got one call. This change keeps that proof and needs no new
test for it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-intake-timing`: the requirement "Intake call and run time limits" names the default
  `call_timeout_s` of 45; it names 110 after this change.

## Impact

- `src/devops_cli/config/defaults.py`: `DEFAULT_ROADMAP_INTAKE_CALL_TIMEOUT_S`.
- `src/devops_cli/config/settings.py`: `RoadmapIntakeConfig.call_timeout_s` takes the new default
  from the constant; its field declaration does not change.
- `tests/roadmap/intake/test_roadmap_intake_model_reply.py`: the expected defaults.
- `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`: generated reference rows.
- `openspec/specs/roadmap-intake-timing/spec.md`: changed when the change archives.
- A user setting in the user `config.yaml` overrides the new default, so no configuration change
  is needed.

This change fits one pull request.

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the code of the default branch:

- `git grep -n DEFAULT_ROADMAP_INTAKE_CALL_TIMEOUT_S -- src` gives
  `src/devops_cli/config/defaults.py:941: DEFAULT_ROADMAP_INTAKE_CALL_TIMEOUT_S: int = 45`, and
  `src/devops_cli/config/settings.py:2394` uses it as the default of the field
  `RoadmapIntakeConfig.call_timeout_s`.
- `src/devops_cli/roadmap/intake/intake_model.py:343-347` passes `timeout=self._config.call_timeout_s`
  to `chat_structured`, so the default is the limit that cancels the call.
- `src/devops_cli/roadmap/intake/intake_model.py:248-255` makes a timeout not retryable, and
  `src/devops_cli/roadmap/time_budget.py:39-48` refuses only the start of a call once
  `total_timeout_s` elapsed. So one call of 110 seconds fits in the 120-second budget.
- `openspec/specs/roadmap-intake-timing/spec.md:66` holds the old value 45, and
  `docs/CONFIGURATION.md:766` shows it as the default.

## Existing Tool Considered

The alternatives check of the issue has the verdict none and names no tool, and the searches
found only gateway timeout settings (LiteLLM proxy timeout, vLLM request timeout). Those are
settings of the model server; the limit of this issue is `roadmap.intake.call_timeout_s` in the
client of this repository (`src/devops_cli/roadmap/intake/intake_model.py:346`), so no setting of
the gateway can change it. The change is one line of a constant with its comment and the
regenerated documents. The cost to build, keep and fix it is a few minutes of work and no new
code path, so no outside tool applies.

Internal code deleted: none.
