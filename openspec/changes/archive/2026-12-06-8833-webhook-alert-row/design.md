# Design

## Decisions
- **One pull request for both causes.** Both break the same gate on main, and each fix is one line. A second pull request would leave main red for longer.

## Rejected alternatives
- **Wait for the Service to build #8833.** Main stays red for every open pull request while it waits.
