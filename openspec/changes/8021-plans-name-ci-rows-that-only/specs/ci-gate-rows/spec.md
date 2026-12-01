## ADDED Requirements

### Requirement: A whole-row gate check is skipped where its module is absent
`devops ci` SHALL show a whole-row gate check as skipped, and SHALL name the gate module file that the checkout does not hold, when the checkout holds no such file.

#### Scenario: k8s row in a checkout without its gate module
- **WHEN** a test invokes `devops ci --check --only k8s --no-cache` with `process_fake`, in a project root that holds no `tests/gate/k8s.py`
- **THEN** the command exits 0, its output holds `[k8s] skipped: tests/gate/k8s.py is not in this repository`, and `process_fake` records no program other than `git`

#### Scenario: k8s row in a checkout with its gate module
- **WHEN** a test invokes `devops ci --check --only k8s --no-cache` with `process_fake`, in a project root that holds `tests/gate/k8s.py`
- **THEN** the last recorded call is `prepare_tool_cmd(get_check_spec("k8s").cmd)`, and the output holds no skipped line for `k8s`

### Requirement: The whole-row gate rows match their check specs
`WHOLE_ROW_GATE_MODULES` SHALL name each `devops ci` row whose whole check is the `main` of a `tests/gate` module, and SHALL name no other row.

#### Scenario: row table and check spec agree
- **WHEN** a test reads each row of `WHOLE_ROW_GATE_MODULES` and the check spec that `get_check_spec` returns for it
- **THEN** the `cmd` of the spec is the `uv run python -c` script that imports the `main` of its module, and `also_cmds` is empty

## MODIFIED Requirements

### Requirement: The domain row is skipped where no domain is configured
When the config sets neither `k8s.domain` nor `cloudflare.domain` and the checkout holds `tests/gate/configured_domain.py`, the `domain` row SHALL start no command, SHALL pass, and SHALL show `skipped: <cause>`.

#### Scenario: No domain is configured
- **WHEN** the config sets neither `k8s.domain` nor `cloudflare.domain`, the checkout holds `tests/gate/configured_domain.py`, and `devops ci --only domain` runs
- **THEN** the row starts no command, the gate exits 0, and the output shows `[domain] skipped: no k8s.domain or cloudflare.domain is configured, so the row read no commit`

#### Scenario: The domain row in a checkout without its gate module
- **WHEN** the config sets a domain, the checkout holds no `tests/gate/configured_domain.py`, and `devops ci --only domain` runs
- **THEN** the row starts no command, the gate exits 0, and the output shows `[domain] skipped: tests/gate/configured_domain.py is not in this repository`
