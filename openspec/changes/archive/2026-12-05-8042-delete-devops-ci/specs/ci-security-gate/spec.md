## ADDED Requirements

### Requirement: The hooks bandit-src and bandit-tests scan src and tests
The hooks `bandit-src` and `bandit-tests` SHALL run Bandit with `--ini .bandit` over `src/` at low severity and above, and over `tests/` at medium severity and above. The two targets SHALL be the targets that `.bandit` names.

#### Scenario: The hooks run Bandit
- **WHEN** the hooks `bandit-src` and `bandit-tests` run
- **THEN** Bandit scans `src` with `--severity-level low`, then `tests` with `--severity-level medium`, each under `nice` with `--ini .bandit`

#### Scenario: The targets follow the config
- **WHEN** `.bandit` is read
- **THEN** its `targets` are the two targets of the hooks

## REMOVED Requirements

### Requirement: The security row scans src at low and tests at the chosen threshold
**Reason**: The requirement is rewritten for the hooks and targets that replace `devops ci` (#8042), and its scenarios change with it.
**Migration**: See the added requirement "The hooks bandit-src and bandit-tests scan src and tests".
