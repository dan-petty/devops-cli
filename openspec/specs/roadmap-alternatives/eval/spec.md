# roadmap-alternatives Specification

## Purpose

Define the alternatives check evaluation cases and the `devops roadmap eval alternatives` command that verifies the alternatives check against expected verdicts and tools.

## Requirements

### Requirement: Alternatives evaluation set and CLI subcommand
`src/devops_cli/roadmap/evals/alternatives/8002-cpu-quota.yaml` SHALL define the `#8002` cgroup CPU-quota case expecting verdict `in-use` and tool `loky`. `devops roadmap eval alternatives` SHALL evaluate the YAML cases through `plan_alternatives` with `pydantic-evals` (`EqualsExpected`), report pass or fail with expected and actual verdict and tool per case, and exit 0 only when every case passes.

#### Scenario: The 8002 case passes when covers maps to in-use loky
- **WHEN** `devops roadmap eval alternatives` runs with doubled model, web search, and deps.dev edges returning `covers` with `loky` against a checkout whose `pyproject.toml` declares `loky`
- **THEN** the report marks `8002-cpu-quota` as `pass` and the command exits 0

#### Scenario: Pre-rule none or wrong tool fails the case
- **WHEN** `devops roadmap eval alternatives` runs with doubled edges returning `none` or returning `covers` with tool `custom`
- **THEN** the report marks `8002-cpu-quota` as `fail` showing expected and actual verdict and tool, and the command exits non-zero
