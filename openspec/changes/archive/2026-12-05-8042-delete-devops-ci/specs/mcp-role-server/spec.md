## ADDED Requirements

### Requirement: The tools that keep a writing option are not read-only
The tools `pr_check_readiness`, `roadmap_refine` and `roadmap_run` SHALL be marked not read-only. They SHALL publish the options `auto_resolve`, `confirm` and `confirm` respectively. The command `devops pr check-readiness` SHALL keep the option `--auto-resolve`.

#### Scenario: The readiness tool
- **WHEN** A test reads the published tool `pr_check_readiness`
- **THEN** Its read-only flag is false, and its schema holds `auto_resolve`.

#### Scenario: The refine and run tools
- **WHEN** A test reads the published tools `roadmap_refine` and `roadmap_run`
- **THEN** Both read-only flags are false, and the schemas hold `confirm` and `confirm`.

#### Scenario: The readiness command
- **WHEN** A test reads the options of `devops pr check-readiness`
- **THEN** The options include `--auto-resolve`.

## REMOVED Requirements

### Requirement: A tool that keeps a writing option is not read-only
**Reason**: The requirement is rewritten for the hooks and targets that replace `devops ci` (#8042), and its scenarios change with it.
**Migration**: See the added requirement "The tools that keep a writing option are not read-only".
