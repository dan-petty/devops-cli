# Proposal: Delete unused messages of the removed retitle command (#9251)

## Why

The standalone `devops roadmap retitle` command was removed, and `devops roadmap step retitle` only writes `retitle.fault`, `retitle.checked`, and `retitle.skipped` marks without posting comments. Nine unused message entries remain in `src/devops_cli/lang/en/messages.py`, and stale requirements in `openspec/specs/roadmap-retitle/spec.md` still describe retitle comments that no code posts.

## What Changes

- Delete the nine unused `retitle_*` message entries from `src/devops_cli/lang/en/messages.py`.
- Keep `CONST_ROADMAP_RETITLE_COMMENT_MARKER` because `comment_registry.py` and `test_roadmap_repair.py` still read legacy comments.
- Remove stale retitle-comment requirements from `openspec/specs/roadmap-retitle/spec.md`.
- Add `tests/lang/test_retitle_messages_removed.py`.
