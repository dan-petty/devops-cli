# Proposal: #9579

## Why
Refine gives no remedy when a proposal stops at `unknown_path` (#9579). 8 of 43 refine failure lines in 12 hours (2026-12-12), about 2.76M tokens, stopped there. The items #1339 (`k8s/monitoring/blackbox-exporter-values.yaml`) and #8871 (`.github/workflows/labels.yml`) cite a file that the change itself creates, with no `*(target)*` mark. The text of the failure (`refine_failure_unknown_path` in `src/devops_cli/lang/en/messages.py`) names the path only. `roadmap_refine_proposal.md` says "correct the path", and `roadmap_refine_reply.md` never names `*(target)*`: the rule sits in a side clause of the proposal prompt.

## What Changes
- Add one sentence to `refine_failure_unknown_path`: if the change creates the path, write `*(target)*` right after it; if the path exists elsewhere, correct it.
- Add one sentence to the `acceptance_criteria` line of `roadmap_refine_reply.md`: a `when` or a `then` that names a file that the change creates marks it `*(target)*`, and a command that serves only as test input, or that must fail, is marked `*(example)*`.
- Change the clause on the path in the paragraph on `judge_findings` of `roadmap_refine_proposal.md` in the same way.
- No new check and no new code path. The failure text is observable, so the change carries a delta.

The change fits one pull request.

## Capabilities
- `roadmap-refine/proposal`: ADDED requirement "The unknown_path failure says how to clear it".

## Impact
- The failure of a round with `unknown_path` holds the remedy, and the next request gives it to the model in `judge_findings`. The failure line in the inbox and in the event line grows by one sentence.
- `docs/roadmap/refine.md` line of `unknown_path` stays true: the mark `*(target)*` or `*(example)*` already exempts a path.

## Feasibility
- `missing_paths_in_text` (`src/devops_cli/docs/path_collector.py`) skips a path in a span that a target or example mark follows, so the mark clears the stop with no code change. `form_check_details` on a criterion with `src/new_file.py` `*(target)*` returns no detail (`tests/roadmap/refine/test_roadmap_refine_fact_checks.py`).
- The stored failures of the measurement hold 3 `unknown_path` items: #1339, #8871 and #9554, each with the text "The tree at this commit holds no path: ... " and no remedy.

## Existing Tool Considered
No tool covers a sentence of a prompt: the need is text in the task files and the message table of the project. Build cost: 3 sentences and 1 test, under 20k tokens. The change deletes no internal code.
