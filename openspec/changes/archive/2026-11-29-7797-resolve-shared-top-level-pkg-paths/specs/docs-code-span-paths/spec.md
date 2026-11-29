## ADDED Requirements

### Requirement: Shared top-level and package paths resolve against src
When the first segment of a code span matches both a tracked top-level entry and a package in `package_suffixes`, `_missing_concrete_path` and `_missing_placeholder_path` SHALL check `src/devops_cli/<candidate>` if the top-level path does not match, and SHALL report a finding when neither matches.

#### Scenario: Shared top-level github directory resolves package module and reports missing paths
- **WHEN** git tracks `github/repository.yaml` and `src/devops_cli/github/merge_readiness.py`
- **THEN** `github/merge_readiness.py` passes with zero findings while `github/absent.py` and `github/absent.yaml` each report one finding
