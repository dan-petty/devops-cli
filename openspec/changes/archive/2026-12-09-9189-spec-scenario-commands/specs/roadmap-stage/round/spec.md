## REMOVED Requirements

### Requirement: A dry run makes no request
**Reason**: `devops roadmap stage` has no such option now: the command runs one phase of the stage Job of one issue (`devops roadmap stage --help`). The check of the scenario commands (#9189) found the scenario.
**Migration**: None. The stage Job plans one issue (`--job-item`) and the Service starts it.

### Requirement: A stage plan makes no GitHub write
**Reason**: `devops roadmap stage` has no such option now: the command runs one phase of the stage Job of one issue (`devops roadmap stage --help`). The check of the scenario commands (#9189) found the scenario.
**Migration**: None. The stage Job plans one issue (`--job-item`) and the Service starts it.
