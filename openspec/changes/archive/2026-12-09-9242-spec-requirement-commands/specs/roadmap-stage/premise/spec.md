## REMOVED Requirements

### Requirement: The job probes a claimed missing check in a helper of its call site
**Reason**: No code reads the body of a call site that a plan text names. `src/devops_cli/roadmap/stage/stage_probe.py` holds the probes of bare names, cited fields and called functions only, and nothing creates the premise kind `MISSING_CHECK`. The check of the commands in the requirement lines (#9242) led to the audit of the stage specs.
**Migration**: None.

### Requirement: The job searches the base tree for a claimed missing check
**Reason**: Same as the requirement above: no code searches the base tree for a named check that a plan text calls missing.
**Migration**: None.
