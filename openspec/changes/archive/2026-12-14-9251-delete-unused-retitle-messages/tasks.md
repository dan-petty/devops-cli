## Tasks

- [x] 1. Verify zero callers for all nine unused `retitle_*` message fields and confirm `CONST_ROADMAP_RETITLE_COMMENT_MARKER` is still read by `comment_registry.py`.
- [x] 2. Delete the nine unused message fields from `src/devops_cli/lang/en/messages.py`.
- [x] 3. Remove stale retitle-comment requirements from `openspec/specs/roadmap-retitle/spec.md` via OpenSpec delta.
- [x] 4. Add `tests/lang/test_retitle_messages_removed.py` and verify `test_roadmap_repair.py`, `devops docs check`, and `devops openspec validate --all`.
