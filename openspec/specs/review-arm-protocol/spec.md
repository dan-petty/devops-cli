# review-arm-protocol Specification

## Purpose

Documented group-analysis arm comparison protocol in `docs/SELF_IMPROVEMENT.md` and automated command/threshold guards in `tests/ai/review/test_docs_review_loop.py`.

## Requirements

### Requirement: Check that parses the protocol commands
`tests/ai/review/test_docs_review_loop.py` SHALL parse all `devops ai runs` command examples in documentation using `resolve_devops_argv`.

#### Scenario: Invalid ai runs subcommand fails check
- **WHEN** a document contains `devops ai runs baseline compare` *(example)*
- **THEN** the command check fails naming the refused token
