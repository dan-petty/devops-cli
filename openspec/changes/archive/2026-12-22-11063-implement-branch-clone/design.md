# Design

## Decisions
- Reuse `publish_branch` merged in `#11068`.
- Pass `default_branch=state.default` into `publish_branch`.
- Keep all claim checks, draft PR metadata updates, and `#3700` isolation intact.

## Rejected alternatives
- Keep `publish_patch` with SHA-pinned lease: rejects moved branches and pushes onto stale bases.
