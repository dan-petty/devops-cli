# Design

## Decisions
- Keep the packages that pin each other in one group (`pydantic-ai`, `pydantic-ai-slim`, `pydantic-ai-harness`): each alone fails to lock.
- Keep the package that another package caps (`fastmcp`) out of the group: a cap is a reason to wait, and the wait of one package must not hold the others.

## Rejected alternatives
- Keep `fastmcp` in the group and rely on `status-success`. The group branch stays unlockable while the cap holds, so the pins of `pydantic-ai` stay old.
- A skip rule `allowedVersions: "!=4.2.9"`. Rejected by #9574: it needs one more clause for each release.
