# Proposal: #4831

## Why

Group analysis rejected 415 of 646 groups, with 535 of 543 rejection reasons citing quote grounding, so a persona lens alone may not help. Before making a grounding or lens section default, the repository needs a documented arm comparison protocol and keep-or-delete rule under Prompt Benchmarking in `docs/SELF_IMPROVEMENT.md`, guarded by tests.

## What Changes

- Add the `#### Group-analysis arm comparison (#4831)` section under `### Prompt Benchmarking` in `docs/SELF_IMPROVEMENT.md` specifying the baseline, A/A noise floor, arm G (producer grounding), arm L (persona lens of #4830), `k = 3`, shared `DEVOPS_CLI_CONFIG` single-model pinning, keep-or-delete thresholds, and valid `devops ai runs` commands.
- Extend `tests/ai/review/test_docs_review_loop.py` to parse `devops ai runs` examples via the Typer app and guard the arm comparison protocol and thresholds against accidental removal or invalid commands.

## Capabilities

- `review-arm-protocol`: Documented group-analysis arm comparison protocol and automated document/command guards in `tests/ai/review/test_docs_review_loop.py`.

## Impact

- Modified docs: `docs/SELF_IMPROVEMENT.md`.
- Modified tests: `tests/ai/review/test_docs_review_loop.py`.
- Model execution of the 12 runs and the question-resolver comparison remain deferred (#5820, #5821).

## Feasibility

Verified against `origin/main`: `docs/SELF_IMPROVEMENT.md` holds `### Prompt Benchmarking` with `devops ai runs baseline set` and `devops ai runs compare`, `#4830` (`src/devops_cli/ai/personas/lens.py`) is merged, `src/devops_cli/review/analysis.py` enforces G10 checks, and `tests/ai/review/test_docs_review_loop.py` parses documented commands with `resolve_devops_argv`.

## Existing Tool Considered

Uses the existing run store baseline and comparison commands (`devops ai runs baseline set`, `devops ai runs compare`) and `tests/ai/review/test_docs_review_loop.py`. Cost to build: about 60,000 tokens and 2 hours.
