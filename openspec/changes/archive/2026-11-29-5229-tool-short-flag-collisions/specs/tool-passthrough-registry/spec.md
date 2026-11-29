# Delta Specification: `tool-passthrough-registry`

## ADDED Requirements

### Requirement: Wrapper short flags never conflict with wrapped tool options

Wrapper commands SHALL remove conflicting short flags (`-t` on `devops scan trivy --type`, `-f` on `devops scan trivy --format`, `-c` on `devops test run --changed`, `-s` on `devops test load --summary-export`, `-t` on `devops k8s stream-logs --tail`, and `-l` on `devops gh metrics --limit`) while keeping every long option intact.

#### Scenario: Conflicting short flags are absent from wrapper command help

- **WHEN** `tests/core/test_tool_short_flags.py` inspects the Click parameters and `--help` output of `devops scan trivy`, `devops test run`, `devops test load`, `devops k8s stream-logs`, and `devops gh metrics`
- **THEN** none of the removed short flags appear on those options and every long option remains present

### Requirement: Versioned short-flag registry detects wrapper collisions across the CLI tree

`devops_cli.core.tool_short_flags` SHALL record pinned tool versions and tool short-flag mappings for `trivy`, `pytest`, `k6`, `stern`, and `gh`, and SHALL fail collision checks when a mapped wrapper binds a short flag to a different long option than the tool defines or binds a devops-owned option to a short flag defined by the tool, while passing when a short flag maps to the tool's matching long option.

#### Scenario: Collision checker catches mismatches and allows aligned flags

- **WHEN** `tests/core/test_tool_short_flags.py` runs `find_short_flag_collisions` on the live `devops` CLI tree and on synthetic Click commands with mismatched short flags, conflicting devops-owned short flags, and aligned short flags (`-n` to `--namespace`)
- **THEN** the live CLI tree reports zero collisions, mismatched and devops-owned synthetic cases fail, and aligned short flags pass
