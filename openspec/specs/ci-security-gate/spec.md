# ci-security-gate Specification

## Purpose
What the hooks `bandit-src` and `bandit-tests` scan with Bandit, at which severity for each target, which rules the shared `.bandit` skips, and the form that a `# nosec` marker in `src/` takes.

## Requirements

### Requirement: The shared config skips the low rules that need no decision
`.bandit` SHALL skip B404, B603, B110 and B112, and no other rule, for `devops scan report`.

#### Scenario: The skipped rules
- **WHEN** `devops scan report --scanner bandit .` reads `.bandit`
- **THEN** its `skips` are B404, B603, B110 and B112

### Requirement: A nosec marker in src names its rule and a reason
Each `# nosec` marker in a Python file under `src/` SHALL name one or more Bandit rule ids and, after a second `#`, a reason.

#### Scenario: A bare marker
- **WHEN** a file under `src/` holds `x = "a"  # nosec`
- **THEN** the marker check reports that line

#### Scenario: A marker with a rule and a reason
- **WHEN** a file under `src/` holds `x = "a"  # nosec B105 # a label, not a credential`
- **THEN** the marker check reports nothing

### Requirement: Ruff S rules check src and tests at commit time
`pyproject.toml` SHALL enable Ruff rule group `S` and explicit preview import rules `S401`, `S402`, `S403`, `S405`, `S406`, `S407`, `S408`, `S409`, `S411`, `S412`, `S413`, and `S415`, while ignoring `S404` and `S603` repo-wide, `S105` in `src/devops_cli/lang/en/*.py`, and Bandit's low-severity rules (`S101`, `S105`, `S106`, `S107`, `S311`, `S607`) in `tests/**`.

#### Scenario: Shell execution in src fails ruff-check
- **WHEN** Ruff checks a file under `src/` that calls `subprocess.run("echo hi", shell=True, check=False)`
- **THEN** Ruff reports `S602` and exits non-zero
