# Design

## Decisions
- Reuse `publish_branch` and `HeadMovedError` merged in `#11068`.
- Pass `default_branch` from GitHub status (`facts.status.default_branch or facts.status.base_ref`) into `Publisher` so `publish` never reads git config from the agent clone.
- Keep `message` in `Publisher` so the single-line hostile check name test stays verified.

## Rejected alternatives
- Read `default_branch` directly from the agent clone inside `publish`: risks executing agent-written git config with the App token.
