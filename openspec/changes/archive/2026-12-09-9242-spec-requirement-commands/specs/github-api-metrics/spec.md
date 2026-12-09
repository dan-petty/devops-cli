## REMOVED Requirements

### Requirement: A paginated devops gh api read of a REST GET counts each page
**Reason**: `devops gh api` hands `--paginate`, `--jq` and every other flag to `gh`, and `gh` walks the pages (#7818 removed the page walk of the GitHub session). The ledger counts one request for the call with the status `none` (`tests/commands/test_gh_cmd.py`, `test_gh_api_paginate_counts_one_request_for_the_call`). The check of the commands in the requirement lines (#9242) found the requirement.
**Migration**: None.
