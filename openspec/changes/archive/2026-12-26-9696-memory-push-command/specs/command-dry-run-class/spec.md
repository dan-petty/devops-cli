## ADDED Requirements

### Requirement: A dry run reads the origin of the checkout
With the global `--dry-run`, a command that takes its repository from the origin of the checkout SHALL read the origin, because the read is local and changes nothing.

#### Scenario: Command with no repository option
- **WHEN** a test runs `devops --dry-run brain memory push --json` in a checkout with an origin
- **THEN** the command prints its plan and exits 0
