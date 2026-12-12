# Proposal: Measure the Group-Analysis Grounding and Lens Arms Against the A/A Floor (#5820)

## Why

Group analysis rejects most finding groups for quote grounding. The project had no A/A noise floor and no arm scorer, so no prompt section could be read against the generic prompt.

## What Changes

- Add `src/devops_cli/ai/review/prompt_benchmark.py`: the four arm names with `k = 3`, the per-producer G10 accept rate, the A/A floor, the prompt tokens per accepted group, the keep-or-delete rule (evaluated with `pydantic-evals`) and the Markdown report.
- Run the four arms live (12 reviews, one corpus, one pinned model), have a second agent check the counts, and record the table in `docs/SELF_IMPROVEMENT.md`.
- Delete the section of each losing arm. Arm G (producer grounding) and arm L (persona lens) both lose, so neither reaches the repository.
- Remove the phrase test of the loop document (`_ARM_PROTOCOL_PHRASES`, `_arm_protocol_section`, `_missing_arm_protocol_phrases` and the test that reads `docs/SELF_IMPROVEMENT.md`) and its requirement in `review-arm-protocol`.

## Impact

- `src/devops_cli/ai/review/prompt_benchmark.py` (new)
- `docs/SELF_IMPROVEMENT.md`
- `tests/ai/review/test_prompt_benchmark.py` (new), `tests/ai/review/test_docs_review_loop.py`
- `openspec/specs/review-arm-protocol/spec.md`, `openspec/specs/review-prompt-benchmark/spec.md`
