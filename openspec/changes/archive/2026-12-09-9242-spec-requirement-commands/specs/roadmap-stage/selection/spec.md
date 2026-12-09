## REMOVED Requirements

### Requirement: The plan lists the items that matched no filter when asked
**Reason**: `devops roadmap stage` has no `--plan` and no `--why` now: the command runs one phase of the stage Job of one issue (`devops roadmap stage --help`), and no caller passes `why` to the round read.
**Migration**: None. `devops roadmap explain <n>` names the reason of one item.
