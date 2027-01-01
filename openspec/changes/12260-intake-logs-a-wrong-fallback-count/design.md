# Design

## Context

See `proposal.md` - Why.

`IntakePlanner._propose` asks `self.run.model.propose(request)` for one candidate (`src/devops_cli/roadmap/intake/intake.py:1603`) and `IntakePlanner._place` builds the `IntakeDecision` of that candidate with `fallbacks=getattr(self.run.model, "fallbacks", 0)` (`:1717`). `_count_candidate` writes that number into the `job=intake` result line (`:2151`), and `is_first_pass` reads it against `CountLimit("fallbacks", 0)` for `RoadmapJob.INTAKE` (`src/devops_cli/roadmap/job_result.py:338`).

`JevIntakeModel` is one object for the whole round and holds the count as a running counter of the object (`src/devops_cli/roadmap/intake/intake_jev.py:350`, `:404`). The command `devops roadmap intake` passes `meter.model(build_intake_model())` (`src/devops_cli/commands/roadmap_jobs.py:205`), and `_MeteredModel` (`src/devops_cli/roadmap/intake/intake_requests.py:248`) has no `fallbacks` attribute, so the default of `getattr` hides the count. The replay of intake reads the same attribute through `_Asking.fallbacks` (`src/devops_cli/roadmap/intake/intake_replay.py:131-133`) and keeps the round total in `IntakeAnswers.fallbacks` (`:120`, `:199`).

`plan_intake` is synchronous, and `model.propose` runs on the thread of its caller. `JevIntakeModel.propose` publishes its count after `answers` returns, and the other thread and event loop of `answers` (`src/devops_cli/roadmap/intake/intake_jev.py:380-393`) has ended by then.

## Goals / Non-Goals

**Goals:**

- The result line of a candidate records the Jev fallbacks of that candidate's own decision: 1 when Jev failed and the `triage` model decided, 0 when Jev answered.
- The count reaches intake through the spend meter of the command and through the replay wrappers, with no attribute lookup and no default of 0.
- A model that returns a proposal without a count fails with an explicit error of the project.

**Non-Goals:**

- Change the contract of `IntakeModel.propose`, which returns `ModelProposal` (`src/devops_cli/roadmap/intake/intake_model.py:180`).
- Count the retries or the failovers of the gateway inside the gateway. `fallbacks` counts the decisions that the `triage` model made in place of Jev.
- Change the counts, names or format of the `job=intake` result line, the metric `devops_cli_roadmap_intake_candidates_total`, or the rules of `first_pass`.

## Decisions

### D1: One context-local place holds the count of the candidate under decision

`src/devops_cli/roadmap/intake/intake_model.py` owns three functions and one `ContextVar[int | None]` whose default is `None`:

- `publish_fallback_count(count: int) -> None` sets the count of the candidate that the current `propose` call decides;
- `clear_fallback_count() -> None` sets it back to `None`, "no count yet";
- `candidate_fallback_count() -> int` returns the count, and raises `RoadmapIntakeFallbackCountError` when the value is `None`.

The `ContextVar` holds no attribute on any model object, so a wrapper that delegates `propose` carries the count to the caller with no code of its own. A `ContextVar` also keeps two candidates apart when one process plans them in different contexts, which a module-level global number would not.

`intake_model.py` is the owner because both sides import it already: `IntakePlanner` (`src/devops_cli/roadmap/intake/intake.py:169-177`) and `JevIntakeModel` (`src/devops_cli/roadmap/intake/intake_jev.py:57-63`). `intake.py` imports no Jev module, so `intake_jev.py` cannot own the reader.

### D2: Every intake model publishes the count of the candidate, and intake clears before each candidate

| Site | Change |
| --- | --- |
| `IntakePlanner._propose` (`intake.py:1603`) | call `clear_fallback_count()` just before `self.run.model.propose(request)` |
| `IntakePlanner._place` (`intake.py:1717`) | `fallbacks=candidate_fallback_count()` |
| `_record_failed_candidate` result count (`intake.py:2200-2208`) | pass `fallbacks=decision.fallbacks`, so a candidate whose write failed records the count of its decision too |
| `GatewayIntakeModel.propose` (`intake_model.py:317`) | publish 0: the `triage` model falls back to nothing |
| `JevIntakeModel.propose` (`intake_jev.py:394-405`) | publish 0 for the Jev answer and 1 before it returns `self._base.propose(request)`; delete the counter `self.fallbacks` (`:350`, `:404`) |
| `_MeteredModel.propose` (`intake_requests.py:259`) | no change: it delegates |
| `ShadowIntakeModel.propose` (`intake_jev_shadow.py:194`) | no change: it delegates to the `triage` model |
| `_Asking.propose` (`intake_replay.py:142`) | after the inner `propose` returns, keep `candidate_fallback_count()` in `self.answers.fallbacks`; delete the property `_Asking.fallbacks` (`:131-133`) |
| `_Answered.propose` (`intake_replay.py:176`) | publish `self.answers.fallbacks` before it returns the kept proposal |

`_NoModel.propose` (`intake_replay.py:48`) raises before it returns a proposal, so no decision reads a count there.

The clear before each candidate is what makes the missing count visible. Without it a candidate whose model publishes nothing would read the count of the candidate before it. A candidate is cleared and decided in the same call of `_propose`, and `_place` is called only from `_propose` (`intake.py:1613`), so the value that `_place` reads belongs to the candidate of that one model call.

`fallbacks` stays `0` on a decision that intake skips (`_skipped`, `intake.py:1670-1672`): no proposal was decided for it, so no model answered for it. `IntakeDecision.fallbacks` keeps its default `0` (`intake.py:451`) for the same reason.

`fix_placed_titles` asks the model once for each title rewrite (`intake.py:1633`) and reads no count; the clear of the next candidate covers the value that it publishes.

### D3: The error is a project error with its own catalog row

`RoadmapIntakeFallbackCountError(DevOpsCLIError)` goes in `src/devops_cli/exceptions/roadmap.py` beside `RoadmapIntakeError` (`:408`), with a docstring of the fault, `error_code = "ROADMAP_INTAKE_FALLBACK_COUNT_MISSING"` and its `exit_code` inherited from the base. Its message is a new `intake_fallback_count_missing` entry of `RoadmapMessages` in `src/devops_cli/lang/en/messages.py`, beside `intake_jev_fallback` (`:5844`). The command wrapper of `new_typer()` reports the error and exits with its code (CONTRIBUTING.md, "Strongly Typed Domain Exceptions"), so the fault reaches the reader of the command.

`docs/ERRORS.md` holds one row for each error class and is a generated document (`src/devops_cli/docs/generator.py:123`, `:1972`). `test_each_error_class_declares_the_codes_of_its_catalog_row` (`tests/docs/test_exceptions.py:196-205`) builds `{cls.__name__: _declared_codes(cls)}` from every `DevOpsCLIError` subclass and compares it with the rows of the file, so a new class without a row fails that test. The task runs `uv run devops docs generate` after the class is written: the generator writes the row with the class name, its error code, its exit code, the domain and the first line of its docstring, as it writes `| \`RoadmapIntakeError\` | \`ROADMAP_INTAKE_FAILED\` | \`1\` | Roadmap | ... |` (`docs/ERRORS.md:145`).

The error names the fault of a model that returns a proposal without a count. A test asserts it with a model whose `propose` returns a proposal and publishes nothing (`tests/roadmap/intake/test_roadmap_intake_jev.py`).

### D4: Every intake model double of the test suite publishes its count

Intake now raises when the model of a candidate published no count, so each test double that `plan_intake` asks must publish the count of the candidate it proposes. The census of the plan run is `grep -rn "def propose(" tests/`: 12 definitions, of which 11 return a `ModelProposal` into an intake plan: 9 doubles that define `propose` themselves, and 2 that call `super().propose` of one of them (`_TimedModel`, `tests/roadmap/intake/test_roadmap_intake_timing.py:100`, and `_LeavingIntakeModel`, `tests/roadmap/test_roadmap_other_rows_item_left.py:881`, both of `FakeModel`). The twelfth definition is the answer function `propose` of `ModelFake` (`tests/support/roadmap_intake.py:261`), which is no intake model. Each of the 9 doubles is given `publish_fallback_count(0)` at the end of its `propose`:

| Double | Path |
| --- | --- |
| `FakeModel` | `tests/support/roadmap_intake.py:94` (also serves `_TimedModel`, `tests/roadmap/intake/test_roadmap_intake_timing.py:80`, and `_LeavingIntakeModel`, `tests/roadmap/test_roadmap_other_rows_item_left.py:881`) |
| `IntakeModel` | `tests/support/roadmap_run.py:498` (also serves `CountingModel`, `tests/roadmap/intake/test_roadmap_intake_failure_class.py:47`) |
| `_Model` | `tests/roadmap/intake/test_roadmap_intake_replay.py:59` |
| `_StubIntakeModel` | `tests/roadmap/intake/test_roadmap_intake_retitle_fault.py:33` |
| `_Intake` | `tests/roadmap/refine/test_roadmap_refine_deferred.py:213` |
| `_DeferredIntake` | `tests/roadmap/refine/test_roadmap_refine_event_comment.py:580` |
| `_IntakeModel` | `tests/roadmap/refine/test_roadmap_refine_phases.py:113` |
| `_StubModel` | `tests/roadmap/test_roadmap_retitle_type.py:50` |
| `_FakeIntakeModel` | `tests/survey/test_survey_capabilities.py:185` |

`_DeferredIntake`, `_Intake` and `_IntakeModel` of the refine tests reach `_place` through `plan_refine`, which plans intake with the model that `refine.build_intake_model` returns (`tests/roadmap/refine/test_roadmap_refine_phases.py:128-133`). No other double of `tests/` implements `IntakeModel`: `grep -rn "def embed(" tests/` lists 17 files, and the ones outside the table above are embedder fakes of a gateway model, which publishes 0 through `GatewayIntakeModel.propose` (`src/devops_cli/roadmap/intake/intake_model.py:317`), or plain embedding functions.

## Rejected alternatives

- **Return the count beside the proposal** (`propose -> tuple[ModelProposal, int]`). It changes the protocol `IntakeModel.propose` (`src/devops_cli/roadmap/intake/intake_model.py:174-181`) that seven classes implement: `GatewayIntakeModel` (`intake_model.py:317`), `JevIntakeModel` (`intake_jev.py:394`), `ShadowIntakeModel` (`intake_jev_shadow.py:194`), `_MeteredModel` (`intake_requests.py:259`), `_Asking` (`intake_replay.py:142`), `_Answered` (`intake_replay.py:176`) and `_NoModel` (`intake_replay.py:48`). It also changes each call site: `intake.py:1603`, `intake.py:1633`, `intake_jev.py:405`, `intake_jev_shadow.py:196`, `intake_replay.py:144`, `intake_replay.py:261` and `intake_requests.py:261`.
- **Read a model attribute before and after the call and subtract.** The attribute of `JevIntakeModel` is one counter for the round (`intake_jev.py:350`, `:404`), and `JevIntakeModel` is one object for all candidates of a round, so the count of two candidates with a 503 is the sequence 1 and 2 that the issue reports. The read also needs the attribute of the wrapped model: `_MeteredModel` (`intake_requests.py:248-270`) declares `model` and `counts` only, so the read of the command finds nothing and `getattr(..., 0)` gives 0.
- **Add `__getattr__` to `_MeteredModel` so it forwards any attribute of the model it wraps.** It removes fault 2 and keeps fault 1: the forwarded `fallbacks` of `JevIntakeModel` is still the total of the round, and the value of each candidate still comes from one shared counter.
- **Keep the default 0 of `getattr`.** It hides a wrapper that drops the count and a model that publishes nothing, which is the cause of fault 2 (`intake.py:1717`).

## Open questions

None.
