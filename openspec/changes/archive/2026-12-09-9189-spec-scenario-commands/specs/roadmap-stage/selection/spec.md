## REMOVED Requirements

### Requirement: The options replace the settings for one run
**Reason**: `devops roadmap stage` has no such option now: the command runs one phase of the stage Job of one issue (`devops roadmap stage --help`). The check of the scenario commands (#9189) found the scenario.
**Migration**: None. The stage Job plans one issue (`--job-item`) and the Service starts it.
