## ADDED Requirements

### Requirement: The domain hook refuses a staged file
The hook `gitleaks-domain` of the stage `pre-commit` MUST refuse a staged change that names the configured domain in any path, `tests/` included, and MUST show no match of the domain.

#### Scenario: A staged file under tests
- **WHEN** a scratch clone sets `GITLEAKS_DOMAIN_CONFIG` to a gitleaks config whose one rule names `example.com`, stages `tests/a.txt` and `b.txt` that hold `example.com`, and runs `pre-commit run gitleaks-domain`
- **THEN** the hook exits 1, names `tests/a.txt` and `b.txt`, and prints no `example.com`

### Requirement: The domain hook passes a staged file that names no domain
The hook MUST pass a staged change that names no configured domain.

#### Scenario: A clean staged file
- **WHEN** the scratch clone stages `c.txt` that holds `example.org` and runs `pre-commit run gitleaks-domain` with the same config
- **THEN** the hook exits 0

### Requirement: The domain step refuses a pull request range
The step "Run gitleaks on the configured domain in the pull request range" of the job `static` MUST refuse a pull request range of this repository that names the configured domain in any path, `tests/` included, and MUST show no match of the domain.

#### Scenario: A pull request range
- **WHEN** a scratch clone sets `GITLEAKS_CONFIG_TOML` to a gitleaks config whose one rule names `example.com`, commits `tests/a.txt` and `b.txt` that hold `example.com`, and runs `gitleaks git --log-opts="<base>..<head>" --redact --verbose`
- **THEN** the command exits 1, names `tests/a.txt` and `b.txt`, and prints no `example.com`

### Requirement: A missing private config warns
The hook and the step MUST warn when their private config is absent or empty, and MUST NOT pass with no line that names the missing config.

#### Scenario: No config on a fresh clone and on a fork pull request
- **WHEN** a scratch clone runs `pre-commit run gitleaks-domain` with `GITLEAKS_DOMAIN_CONFIG` unset, and runs the command of the step with an empty `GITLEAKS_CONFIG_TOML`
- **THEN** each command exits 0 and prints a warning that names the variable of its config

### Requirement: The repository tracks no private config and no domain
The repository MUST NOT track the private gitleaks config or the configured domain.

#### Scenario: The private config path stays out of git
- **WHEN** the check runs `git check-ignore .data/gitleaks/domain.toml` and `git ls-files .data/gitleaks/`
- **THEN** `git check-ignore` exits 0, and `git ls-files` prints no path
