# ci-security-gate Specification

## Purpose
What the hooks `bandit-src` and `bandit-tests` scan with Bandit, at which severity for each target, which rules the shared `.bandit` skips, and the form that a `# nosec` marker in `src/` takes.

## Requirements

### Requirement: The shared config skips the low rules that need no decision
`.bandit` SHALL skip B404, B603, B110 and B112, and no other rule.

#### Scenario: The skipped rules
- **WHEN** `uv run pre-commit run bandit-src --all-files --hook-stage manual` runs
- **THEN** its `skips` are B404, B603, B110 and B112

### Requirement: A nosec marker in src names its rule and a reason
Each `# nosec` marker in a Python file under `src/` SHALL name one or more Bandit rule ids and, after a second `#`, a reason.

#### Scenario: A bare marker
- **WHEN** a file under `src/` holds `x = "a"  # nosec`
- **THEN** the marker check reports that line

#### Scenario: A marker with a rule and a reason
- **WHEN** a file under `src/` holds `x = "a"  # nosec B105 # a label, not a credential`
- **THEN** the marker check reports nothing

### Requirement: The hooks bandit-src and bandit-tests scan src and tests
The hooks `bandit-src` and `bandit-tests` SHALL run Bandit with `--ini .bandit` over `src/` at low severity and above, and over `tests/` at medium severity and above. The two targets SHALL be the targets that `.bandit` names.

#### Scenario: The hooks run Bandit
- **WHEN** the hooks `bandit-src` and `bandit-tests` run
- **THEN** Bandit scans `src` with `--severity-level low`, then `tests` with `--severity-level medium`, each under `nice` with `--ini .bandit`

#### Scenario: The targets follow the config
- **WHEN** `uv run pre-commit run bandit-src --all-files --hook-stage manual` and `uv run pre-commit run bandit-tests --all-files --hook-stage manual` run
- **THEN** its `targets` are the two targets of the hooks
