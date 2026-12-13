# Proposal

## Why

Intake sets `P0-Critical` or `P1-High` on too many items that agents file (#9557). In the issue's sample, 12 of the 14 items that intake set at P0 or P1 and an agent later changed moved down, and none of the 12 met a criterion of the priority that intake set. The reason line held a wrong fact, or it applied a broad criterion word for word to a small or designed effect. The evidence path has the opposite fault: on an agent-filed item, a model P0 with no evidence stays P0, and a model P0 with evidence that GitHub confirms falls to P1, because code does not trust an agent-filed item. Thus the proposal with more support gets the lower priority, and the stage and implement jobs take work in the wrong order.

The issue reports the sample counts and the 17 cases. This plan run did not re-run the sample. It confirmed the code path, the 13 devops-cli cases in the read-only snapshot, and the absence of a priority check against the item text.

## What Changes

- The model returns `priority_facts`, a list of urgency facts, not a priority label alone. Each fact names one written P0 or P1 criterion and quotes the sentence of the title or body that supports it.
- Code accepts a fact only when its quote is a substring of the title or body, and, for a blocker fact, an issue that the item blocks, named under a Dependencies heading, has the same or a higher priority label. A new parser reads that direction (`body_blocks`), because `body_dependencies` reads the issues that block the item. The priority is the highest of the passing P0 fact, the confirmed evidence (P0) and the passing P1 fact, so a fact that adds support never lowers it.
- With no passing fact and no confirmed evidence, the model's `P2-Medium` or `P3-Low` stands. A model `P1-High` falls to `P2-Medium`. A model `P0-Critical` caps at `P1-High`, unless GitHub confirms its evidence.
- Confirmed evidence on an agent-filed item grants `P0-Critical` without a trust test, because the issue asks for parity on that item only. An item that no agent filed keeps the write-access test, so an outsider who quotes a real failed run still gets `P1-High`. `Subject.trusted` becomes `Subject.evidence_trusted`, and the message `intake_why_untrusted` stays. The text of `intake_p0_granted` no longer says "from a trusted source".
- The reason comment names each checked fact and each refused fact with its refusal reason. It does not copy the model's wrong reason for a refused fact.
- The intake prompt and `docs/roadmap/intake.md` define a CI failure, slow CI (a required check that averages more than 6 minutes, by rule 5 of `AGENTS.md`) and a service-job failure exactly, and list four counterexamples: a latent risk, a feature that never worked, an incident severity on its fix item, and a working fallback.
- A new fixture `src/devops_cli/roadmap/intake_priority_cases.json` holds 17 cases. `devops roadmap eval intake --priority` runs them, prints the recorded, corrected and run priority of each case, and prints the count at the corrected priority. The pass bar is at least 13 of 17, and P0 for #9468, #9478 and #9502.
- The `intake.py` module docstring describes the new rule.

The change carries a spec delta. The priority, the reason comment, the model reply schema and the new eval option are observable behavior. The existing `intake_label_cases.json` does not change: its `LabelCase` needs the type, priority, Value and Effort that a person set on a closed issue, and its bodies stop at 400 characters, so a quote check can refuse a correct quote.

## Capabilities

### New Capabilities

- `roadmap-intake-priority`: the urgency fact model, the quote and blocker checks, the priority that code computes from the passing facts, the P0 evidence parity, the 17-case regression fixture, the `--priority` evaluation, and the exact criteria in the prompt and page.

### Modified Capabilities

- `roadmap-intake-reply-schema`: the proposal schema lists `priority_facts`, with a `criterion` enum and a `quote`.
- `roadmap-intake-reason-comment`: the Priority line names the checked facts and each refused fact with its reason, and a lowered P2 posts the line.

## Impact

- `src/devops_cli/roadmap/intake/intake.py`: `_priority`, `_p0_refusal`, `_reason_lines` (and its docstring), `Subject.trusted` (renamed `Subject.evidence_trusted`), the module docstring (the proposal paragraph and the Writes paragraph).
- `src/devops_cli/roadmap/refine/refine.py`: new `body_blocks`, the reader of the issues that the item blocks.
- `src/devops_cli/roadmap/intake/intake_model.py`: `ModelPriorityFact`, `ModelProposal.priority_facts`, `proposal_schema`.
- `src/devops_cli/roadmap/intake/priority.py`: new criterion table and checks.
- `src/devops_cli/config/constants.py`: delete `CONST_ROADMAP_JEV_PRIORITY_CRITERIA`, an unread copy of the broad P0 and P1 criteria.
- `src/devops_cli/roadmap/priority_eval.py`: new fixture model, seeded roadmap, evaluation and report.
- `src/devops_cli/roadmap/intake_priority_cases.json`: new 17-case fixture.
- `src/devops_cli/commands/roadmap_eval_intake.py`: the `--priority` option.
- `src/devops_cli/lang/en/messages.py` and `src/devops_cli/lang/en/help.py`: new messages, the new text of `intake_p0_granted`, the new help `eval_intake_priority`, and the edit of the help `eval_intake`.
- `src/devops_cli/ai/tasks/roadmap_intake_system.md`: the urgency fact request and the exact criteria.
- `docs/roadmap/intake.md`: the new rule, the exact criteria, the evaluation row, and the sentence of "What intake writes" (step 4) that says when the reason comment holds a Priority reason.
- `docs/commands/roadmap.md`: generated by `devops docs generate` (the section `devops roadmap eval intake`).
- `tests/roadmap/refine/test_roadmap_refine_body_blocks.py`, `tests/roadmap/intake/test_roadmap_intake_priority.py`, `tests/roadmap/intake/test_roadmap_intake_evidence.py`, `tests/roadmap/intake/test_roadmap_intake_reason_comment.py`, `tests/roadmap/intake/test_roadmap_intake_model_reply.py`, `tests/roadmap/test_roadmap_priority_eval.py`, `tests/commands/test_roadmap_eval_intake.py`: the proof.
- `tests/support/roadmap_intake.py` (`DEFAULT_PROPOSAL` gets `"priority_facts": []`, and the `REGRESSION` fixture proposes `P0-Critical`), and the `_PROPOSAL` dicts of `tests/research/test_sweep.py`, `tests/research/test_sweep_judge.py`, `tests/commands/test_survey_cmd.py`, `tests/review/test_review_intake_handoff.py` and `tests/roadmap/test_roadmap_duplicate_eval.py` (`PROPOSAL`) (each gets `"priority_facts": []`, because the schema requires the key) and the existing tests that set a model P0 or P1 with no fact or that expect an agent's text to earn no P0: `tests/roadmap/intake/test_roadmap_intake_agent_candidates.py`, `tests/roadmap/intake/test_roadmap_intake_write_failures.py`, `tests/roadmap/intake/test_roadmap_intake_untrusted_text.py`, `tests/roadmap/intake/test_roadmap_intake_placement.py`, `tests/roadmap/intake/test_roadmap_intake_dry_run.py`, `tests/roadmap/intake/test_roadmap_intake_github_requests.py` and `tests/roadmap/intake/test_roadmap_intake_sub_issues.py`.

## Feasibility

Confirmed against the source of this checkout. `_priority` at `src/devops_cli/roadmap/intake/intake.py:1279` keeps the model priority when the proposal cites no evidence. `_p0_refusal` at `:1267` refuses evidence from an author with no write access. `Subject.trusted` at `:367` is false for an issue with `source/agent` and for an author outside `CONST_ROADMAP_TRUSTED_AUTHORS`. `_priority_choice` at `:1112` only normalizes `P0` and defaults an empty answer to P2. `_reason_lines` at `:1330` writes the Priority line only for a priority other than P2 or a proposal with evidence. `ModelProposal` at `src/devops_cli/roadmap/intake/intake_model.py:63` has no urgency facts, and `proposal_schema` at `:96` lists only `type`, `priority`, `value` and `effort`. The model criteria are at `src/devops_cli/ai/tasks/roadmap_intake_system.md:23-41`, and the page criteria are at `docs/roadmap/intake.md:36-58`. The priority constants are `CONST_ROADMAP_CRITICAL_PRIORITY`, `CONST_ROADMAP_P1_PRIORITY` and `CONST_ROADMAP_P2_PRIORITY` (`src/devops_cli/config/constants.py:4435-4438`) and `CONST_ROADMAP_MODEL_PRIORITIES` (`:4648`). The stale docstring is at `intake.py:40` and `:49`: `git grep -n -e "from P1 to P3" -e "P0 needs evidence" src/devops_cli/roadmap/intake/intake.py` finds both.

`devops roadmap eval intake` at `src/devops_cli/commands/roadmap_eval_intake.py:18` scores only the duplicate judgement. `evaluate_labels` at `src/devops_cli/roadmap/jev_eval.py:178` scores the model proposal before `_priority`, one total for each field. `intake_label_cases.json` holds 25 cases, and its longest body is 400 characters. `LabelCase` at `jev_eval.py:57` requires the type, priority, Value and Effort that a person set.

The 13 devops-cli cases are in the read-only snapshot at `/run/roadmap/work/github/issues/`: their current labels are the corrected priorities of the issue body. The 4 homelab cases are not in that snapshot. This plan run did not read their bodies or their first priority label event. The implementation reads them from `dan-petty/homelab`, a private repository, with the GraphQL edit history and the events API, and scrubs each body for the private data of rule 10 of `AGENTS.md` before the commit. For all 17 cases it takes the title and body as filed (the oldest body version), not the current text. The issue's sample counts (372 issues, 49 P0, 84 P1 and 19 changes) come from the issue data and are not re-run here.

## Existing Tool Considered

The alternatives check of 2026-12-12 in the issue body gives the verdict `none` and names no tool. No open, maintained tool reads this project's intake criteria, compares a reason fact with an issue body, or holds the priority of a blocked issue. The change reuses the sentence and reference helpers of the internal parser in `src/devops_cli/roadmap/refine/refine.py` (`body_dependencies` at `:1641`, `own_blockers` at `:1612`), and `field_values` at `src/devops_cli/roadmap/stores/store.py:1074`. The evaluation uses `pydantic_evals` (`Dataset`, `Case` and the `EqualsExpected` evaluator), which the repository already depends on. `duplicate_eval.evaluate_duplicates` and `resolve_eval` use it the same way. So `evaluate_priorities` builds a `Dataset` of one `Case` for each fixture case, with the corrected Priority as the expected output, and reads the run Priority and the failures from the report. Only the fixture model, the seeded roadmap and the text report are new code. No new dependency.

The cost to build, keep and fix the urgency fact model, the checks and the evaluation until it meets the 13-of-17 bar is about 30,000 to 50,000 tokens and 2 to 3 days elapsed. Internal code deleted: the trust test for an agent-filed item, the broad priority list of the prompt and the page, and the stale docstring text. `intake_label_cases.json` stays.

The change fits one pull request.
