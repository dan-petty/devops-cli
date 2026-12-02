## REMOVED Requirements

### Requirement: No new test reads a committed manifest or config file
**Reason**: The check that the requirement describes ran from `tests/gate/` or as a row of `devops ci`, and #8041 deleted it.
**Migration**: No replacement: no standard tool expresses the rule. The change lists the rule in `design.md`, "Dropped rules".
