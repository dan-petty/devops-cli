# Proposal: #12260

## Why

The result line of an intake candidate reports a wrong `fallbacks` count, so a reader of the log cannot measure how often Jev is unavailable (#12260). Two faults make the count wrong. `IntakePlanner._place` copies the running total of the one `JevIntakeModel` that serves all candidates of a round (`src/devops_cli/roadmap/intake/intake.py:1717`, `src/devops_cli/roadmap/intake/intake_jev.py:350`, `:404`), so two candidates whose Jev request returns HTTP 503 log `fallbacks=1` and `fallbacks=2`, and a candidate that Jev answers after a fallback candidate logs a count above 0 with `first_pass=false`. In the command `devops roadmap intake` the count is always 0, because `SpendMeter.model` wraps the model in `_MeteredModel` (`src/devops_cli/commands/roadmap_jobs.py:205`, `src/devops_cli/roadmap/intake/intake_requests.py:248`), which holds no `fallbacks` attribute, and `getattr(self.run.model, "fallbacks", 0)` gives 0 for it.

The requirement "A Jev failure falls back to the triage model" of `openspec/specs/roadmap-intake-jev/spec.md:36` already says that the result line of the intake job counts the fallback, so the code is wrong and the specification does not need a correction of that sentence. The change adds the missing behavior requirements: one candidate's own count, zero for an answered candidate, the count across a model wrapper, and a visible error when no count is published.

## What Changes

- `src/devops_cli/roadmap/intake/intake_model.py`: one place holds the fallback count of the candidate that the current `IntakeModel.propose` call decides. `publish_fallback_count(count)` sets it, `clear_fallback_count()` sets it to "no count yet", and `candidate_fallback_count()` returns it or raises the new `RoadmapIntakeFallbackCountError` when no call published it. The `IntakeModel` protocol states the contract: `propose` publishes the fallback count of the candidate. `GatewayIntakeModel.propose` publishes 0, because the `triage` model falls back to nothing.
- `src/devops_cli/roadmap/intake/intake_jev.py`: `JevIntakeModel.propose` publishes 1 for a candidate that fell back to `triage` and 0 for a candidate that Jev answered, and the running counter `JevIntakeModel.fallbacks` is deleted.
- `src/devops_cli/roadmap/intake/intake.py`: `IntakePlanner._propose` clears the count before the model call of one candidate. `_place` reads the count of that candidate with `candidate_fallback_count()` instead of `getattr(self.run.model, "fallbacks", 0)`. The result line of a candidate whose placement write fails also carries the count of its decision.
- `src/devops_cli/roadmap/intake/intake_replay.py`: `_Asking.propose` keeps the published count of the candidate it asked in `IntakeAnswers.fallbacks`, `_Answered.propose` publishes the kept count, and the `_Asking.fallbacks` property, which read the running total through `getattr`, is deleted.
- `src/devops_cli/exceptions/roadmap.py` and `src/devops_cli/lang/en/messages.py`: the new `RoadmapIntakeFallbackCountError` with its message. `docs/ERRORS.md` is generated from the error classes, so `uv run devops docs generate` adds its row and `tests/docs/test_exceptions.py` keeps the row and the class equal.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-intake-jev`: the result line of an intake candidate counts the fallbacks of its own Jev decision, also when the spend meter wraps the model; a candidate that Jev answers records `fallbacks=0` and `first_pass=true`; intake raises an error instead of recording 0 when a Jev-mode decision publishes no fallback count.

## Impact

- Changed source: `src/devops_cli/roadmap/intake/intake_model.py`, `src/devops_cli/roadmap/intake/intake_jev.py`, `src/devops_cli/roadmap/intake/intake.py`, `src/devops_cli/roadmap/intake/intake_replay.py`, `src/devops_cli/exceptions/roadmap.py`, `src/devops_cli/lang/en/messages.py`. The issue names `intake.py` and `intake_jev.py`; the count needs one owner that the spend meter and the replay model pass through, so the mechanism lives in `intake_model.py` and the replay keeps its count in `intake_replay.py`.
- Test support and test doubles: `tests/support/roadmap_intake.py` (`FakeModel`), `tests/support/roadmap_run.py` (`IntakeModel`), and the doubles that `plan_intake` asks in `tests/roadmap/intake/test_roadmap_intake_replay.py`, `tests/roadmap/intake/test_roadmap_intake_retitle_fault.py`, `tests/roadmap/refine/test_roadmap_refine_deferred.py`, `tests/roadmap/refine/test_roadmap_refine_event_comment.py`, `tests/roadmap/refine/test_roadmap_refine_phases.py`, `tests/roadmap/test_roadmap_retitle_type.py` and `tests/survey/test_survey_capabilities.py`. Each publishes the count of the candidate it proposes, because intake now raises when no count was published. `tests/support/fakes/jev.py` gets one way to make Jev fail for one candidate of a round and answer the others.
- Tests: `tests/roadmap/intake/test_roadmap_intake_jev.py`, `tests/roadmap/intake/test_roadmap_intake_job_result.py`, `tests/docs/test_exceptions.py` (existing row check, no edit of the test).
- No new dependency, command, option, setting, environment variable, manifest or egress host. `docs/ERRORS.md` changes, and it is a generated document (`src/devops_cli/docs/generator.py:123`, `:1972`): `uv run devops docs generate` writes it. No change to `docs/roadmap/job-success.md`: the counts and names of the `intake` result line stay the same, and the document is generated from `src/devops_cli/roadmap/job_result.py`.
- No change to the evaluation commands `devops roadmap eval intake` and `devops roadmap eval jev`: they wrap their model in `SpendMeter.model` too and read the count through the same published value, and `devops roadmap eval jev` runs with no fallback, so it publishes 0 or raises.

## Feasibility

**Premise verdict:** holds

- Fault 1 is in the code: `IntakePlanner._place` sets `fallbacks=getattr(self.run.model, "fallbacks", 0)` (`src/devops_cli/roadmap/intake/intake.py:1717`) on every `IntakeDecision` of the round, and that attribute is one counter that `JevIntakeModel.__init__` sets to 0 (`src/devops_cli/roadmap/intake/intake_jev.py:350`) and `JevIntakeModel.propose` adds 1 to at each fallback (`:404`). `plan_intake` builds one model for the whole round, and `JevIntakeModel.propose` publishes nothing else for one candidate.
- Fault 2 is in the code: the command `devops roadmap intake` passes `model=meter.model(build_intake_model())` to `plan_intake` (`src/devops_cli/commands/roadmap_jobs.py:205`) and `SpendMeter.model` returns `_MeteredModel(model, self.counts)` (`src/devops_cli/roadmap/intake/intake_requests.py:248`, `:293-294`). `_MeteredModel` declares only `embed`, `propose` and `observe` (`:253-270`) and no `fallbacks` attribute, so `getattr(..., "fallbacks", 0)` returns the default 0.
- The consequence on the line: `_count_candidate` writes `fallbacks` into the `job=intake` result line (`src/devops_cli/roadmap/intake/intake.py:2151`), and `is_first_pass` gives `first_pass=true` only when `fallbacks` is 0 for `RoadmapJob.INTAKE` (`src/devops_cli/roadmap/job_result.py:338`, `:348`). So a candidate that Jev answered after a fallback candidate of the same round logs `fallbacks=1` and `first_pass=false`.
- The specification already asks for the count on the line: `openspec/specs/roadmap-intake-jev/spec.md:36` ("The result line of the intake job SHALL count the fallback in `fallbacks`") with the scenario "Jev is unavailable" at `:38-41`. No test reads the count of one candidate today: `grep -rn "\.fallbacks" tests` returns no line, and the only `fallbacks` a test asserts is the `0` of a `FakeModel` result line (`tests/roadmap/intake/test_roadmap_intake_job_result.py:53`).
- `_place` is reached only from `_propose` (`src/devops_cli/roadmap/intake/intake.py:1613`), so one clear before the model call of a candidate covers every decision that reads the count.
- Every reader of a counted candidate goes through `model.propose` of the wrapper chain, so a value published inside `JevIntakeModel.propose` crosses `_MeteredModel.propose` (`src/devops_cli/roadmap/intake/intake_requests.py:259`) and `_Asking.propose` (`src/devops_cli/roadmap/intake/intake_replay.py:142`) with no attribute lookup.
- No live read is necessary: both faults show in the source lines above, and the acceptance criteria run offline with the `jev` and `roadmap` fixtures of the test suite.

## Existing Tool Considered

The alternatives check of 2026-12-31 in the issue body records the verdict `none` and names no open tool, because the fault is in the intake code of this project and the check asks for no external tool. No library covers "give one candidate's fallback count to the caller of a model that another object wraps": the standard answer of the Python data model is to expose the attribute that a wrapper hides (`https://runebook.dev/en/docs/python/reference/datamodel/object.__getattr__`, searched by the alternatives check), and a `__getattr__` of `_MeteredModel` still reads a running total that belongs to the round, not to the candidate.

Cost of building the small mechanism instead: about 2,000 tokens to build, under 1,000 tokens to keep and under 1,000 tokens to fix, and about 30 minutes elapsed. Internal code deleted: the running counter `JevIntakeModel.fallbacks` (`src/devops_cli/roadmap/intake/intake_jev.py:350`, `:404`) and the property `_Asking.fallbacks` (`src/devops_cli/roadmap/intake/intake_replay.py:131-133`).
