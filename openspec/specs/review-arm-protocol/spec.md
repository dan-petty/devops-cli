# review-arm-protocol Specification

## Purpose

Documented group-analysis arm comparison protocol in `docs/SELF_IMPROVEMENT.md` and automated command/threshold guards in `tests/ai/review/test_docs_review_loop.py`.

## Requirements

### Requirement: Group-analysis arm protocol in the loop document
`docs/SELF_IMPROVEMENT.md` SHALL hold a `#### Group-analysis arm comparison (#4831)` subsection under `### Prompt Benchmarking` with the A/A noise floor, arm G, arm L (#4830), `k = 3`, shared `DEVOPS_CLI_CONFIG` model pinning (`not model-pinned`), `devops ai runs baseline set`, `devops ai runs compare`, and the keep-or-delete rule (`G10 accept rate`, `mypy`, `semgrep`, `10 %`, and losing-arm deletion).

#### Scenario: Protocol section and thresholds guard
- **WHEN** `tests/ai/review/test_docs_review_loop.py` checks `docs/SELF_IMPROVEMENT.md`
- **THEN** all protocol phrases are present, `devops ai runs baseline compare` *(example)* is absent, and removing any phrase causes the check to fail naming it

### Requirement: Check that parses the protocol commands
`tests/ai/review/test_docs_review_loop.py` SHALL parse all `devops ai runs` command examples in documentation using `resolve_devops_argv`.

#### Scenario: Invalid ai runs subcommand fails check
- **WHEN** a document contains `devops ai runs baseline compare` *(example)*
- **THEN** the command check fails naming the refused token
