## MODIFIED Requirements

### Requirement: The shared config skips the low rules that need no decision
`.bandit` SHALL skip B404, B603, B110 and B112, and no other rule, for `devops scan report`.

#### Scenario: The skipped rules
- **WHEN** `devops scan report --scanner bandit .` reads `.bandit`
- **THEN** its `skips` are B404, B603, B110 and B112

## REMOVED Requirements

### Requirement: The hooks bandit-src and bandit-tests scan src and tests
**Reason**: Ruff's `S` rules (including the explicit preview import rules `S401`-`S403`, `S405`-`S409`, `S411`-`S413`, and `S415`) replace both hooks at commit time and in CI (#11113).
**Migration**: Run `uv run ruff check --config pyproject.toml .` for commit-time and CI checks, and `uv run devops scan report --scanner bandit .` for Bandit scans.

## ADDED Requirements

### Requirement: Ruff S rules check src and tests at commit time
`pyproject.toml` SHALL enable Ruff rule group `S` and explicit preview import rules `S401`, `S402`, `S403`, `S405`, `S406`, `S407`, `S408`, `S409`, `S411`, `S412`, `S413`, and `S415`, while ignoring `S404` and `S603` repo-wide, `S105` in `src/devops_cli/lang/en/*.py`, and Bandit's low-severity rules (`S101`, `S105`, `S106`, `S107`, `S311`, `S607`) in `tests/**`.

#### Scenario: Shell execution in src fails ruff-check
- **WHEN** Ruff checks a file under `src/` that calls `subprocess.run("echo hi", shell=True, check=False)`
- **THEN** Ruff reports `S602` and exits non-zero
