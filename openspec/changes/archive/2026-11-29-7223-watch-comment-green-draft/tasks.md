# Tasks: Comment when watch row leaves a green draft

- [x] Add failing tests in `tests/roadmap/test_roadmap_watch_row.py` for posting one marked reason comment on a refused green draft, staying silent on a second round for the same head, replacing the comment on a new refused head, and posting nothing when ready.
- [x] Add `watch_draft_readiness_comment` to `src/devops_cli/lang/en/messages.py`.
- [x] Update `_ready_plan` in `src/devops_cli/roadmap/watch_row.py` to post/update the marked comment when leaving a green plan draft as a draft.
- [x] Run `tests/roadmap/test_roadmap_watch_row.py`, `devops ci --check`, and `devops ci fail-to-pass --base origin/main`.
