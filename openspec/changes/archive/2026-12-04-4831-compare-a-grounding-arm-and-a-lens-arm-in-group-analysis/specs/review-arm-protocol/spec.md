## ADDED Requirements

### Requirement: Group-analysis arm protocol in the loop document
`docs/SELF_IMPROVEMENT.md` SHALL hold a `#### Group-analysis arm comparison (#4831)` subsection under `### Prompt Benchmarking` naming the baseline set, A/A set, arm G (producer grounding), arm L (lens section of `#4830`), `k = 3`, shared `DEVOPS_CLI_CONFIG` model pinning (`not model-pinned` on multi-model pools), `devops ai runs baseline set`, `devops ai runs compare`, the three-part keep-or-delete rule (`mypy`, `semgrep`, no producer drop, at most 10 % more prompt tokens per accepted group), and deletion of any losing section, without naming `devops ai runs baseline compare`.

#### Scenario: Protocol section and thresholds guard
- **WHEN** `tests/ai/review/test_docs_review_loop.py` checks `docs/SELF_IMPROVEMENT.md`
- **THEN** all protocol phrases are present, `devops ai runs baseline compare` is absent, and removing any phrase causes the check to fail naming it

### Requirement: Check that parses the protocol commands
`tests/ai/review/test_docs_review_loop.py` SHALL parse all `devops ai runs` command examples in documentation using `resolve_devops_argv`.

#### Scenario: Invalid ai runs subcommand fails check
- **WHEN** a document contains `devops ai runs baseline compare`
- **THEN** the command check fails naming the refused token
