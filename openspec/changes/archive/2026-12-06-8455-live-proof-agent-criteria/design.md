# Design

## Decisions
- Place the post-merge/post-release classification in `src/devops_cli/roadmap/post_merge_step.py`, imported by both `refine.py` and `resolve_answer.py`, so both enforce one rule (`Pending an agent after the release` vs `Pending a person after the merge`).
- Add `agent_command: str = ""` on `CannotBuild` and `NextStep.AGENT = "agent"`; when non-empty, record `refine.next_step=agent`, `refine.agent_command`, and `refine.agent_latest_start` while leaving `refine.cannot_build` unset.
- Add `InboxKind.AGENT = "agent"` (outside `COUNTED_KINDS`) in `inbox_kind.py`; scan `archive_dir` for `Pending an agent:` bullets within `CONST_ROADMAP_AGENT_RETENTION_DAYS` (30 days) and fetch `store.comments_on` only for those matched archived items, skipping any with `CONST_ROADMAP_AGENT_RESULT_MARKER`.
- Pass local `archive_dir` from `roadmap_items.py` only when the target repo matches the local checkout's origin so multi-repo inbox calls against unrelated stores do not read local archives.

## Rejected alternatives
- Duplicate the post-merge heuristic in `src/devops_cli/roadmap/refine/refine.py` and `src/devops_cli/roadmap/resolve_answer.py` (causes rule drift).
- Move live proofs into deferred issues or use `cannot_build` without `agent_command` (leaves items stuck waiting for a person while 30-day Prometheus/Loki and 7-day Tempo retention windows expire; see `#3866` and `#6305`).
- Add `agent` to `COUNTED_KINDS` in `src/devops_cli/roadmap/inbox_kind.py` (would alter the fixed 56-series OTLP metric cardinality).
