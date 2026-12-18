# Design

## Decisions
Delete the option and all code that only it used: the poll of the head SHA, the dispatch call, 5 messages and the constants `DEFAULT_PR_UPDATE_HEAD_POLL_ATTEMPTS` and `DEFAULT_PR_UPDATE_HEAD_POLL_INTERVAL_SECONDS`. Keep `CONST_CI_WORKFLOW_FILE`, which other modules use.

## Rejected alternatives
Keep the option for a future caller: rejected, a caller can add it when it exists.
