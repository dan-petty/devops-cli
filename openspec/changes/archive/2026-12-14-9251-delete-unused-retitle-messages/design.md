# Design: Delete unused retitle messages and stale spec requirements (#9251)

## Decisions

- Delete all nine unreferenced `retitle_*` message fields from `src/devops_cli/lang/en/messages.py`.
- Keep `CONST_ROADMAP_RETITLE_COMMENT_MARKER` in `constants.py` and `comment_registry.py` so existing issue history remains parseable.
- Remove every requirement in `roadmap-retitle` that describes the removed `devops roadmap retitle` command or its posted comments while keeping all active `step retitle` and `intake` requirements.
