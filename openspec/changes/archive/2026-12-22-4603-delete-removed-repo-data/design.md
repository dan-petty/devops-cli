# Design

## Decisions
- Use `roadmap:v1:absent:<sha256(casefolded owner/name)>` so waiting keys contain no `/` and cannot be matched by `RepoRef.valkey_patterns`.
- Collect `SCAN MATCH` hits into a Python `set` before calling `UNLINK` so duplicate cursor entries are deleted and counted once.
- Remove `off_repos` / `_delete_off_repo_keys` / `deleted_off_repo` from `brain_upkeep.py` and `brain_audit.py` so the reconcile sweep is the single owner of absent-repository cleanup.
- Leave `valkey-devops` keys untouched because they expire by TTL.

## Rejected alternatives
- In-memory sweep absence counters: lost across restarts or multiple sweep pods.
- Immediate deletion without a 7-day wait: a config typo would drop plan records.
- Per-key TTLs on `valkey-roadmap` state: could delete active data and does not cover clone folders.
