# Design: Valkey item read model (#4582)

## Architecture
- `item_read_model.py` builds every key through `RepoRef.valkey_key`:
  - `item_key(repo, number)` -> `roadmap:v1:item:<owner>/<name>:<number>`
  - `open_items_key(repo)` -> `roadmap:v1:items:<owner>/<name>`
  - `temp_open_items_key(repo)` -> `roadmap:v1:items:<owner>/<name>:tmp-<token>`
- `write_listing_read_model` runs through `roadmap_state_tier()` after `IncrementalListing.read` (and full reads in `GitHubRoadmapStore._every_issue`). It pipelines `HSET` + `EXPIRE 86400` for each open non-PR issue and `SADD` + `RENAME` for the open-number set (or `UNLINK` when empty). No `DEL` is sent for the set key.
- `update_item_from_webhook` updates one item hash and open-set membership on signed `issues` webhook deliveries (`_keep_delivery_issue` and `_remember_own_delivery_issue`) with zero GitHub requests, merging `payload.label.name` on `labeled`/`unlabeled` and stripping body text while preserving decoded `job_record` marks.
- Any `ValkeyError` logs one `WARNING` line and returns `False`, keeping GitHub as the source of truth (ADR 0047).
- `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` grants `router` key patterns `~roadmap:v1:item:*` and `~roadmap:v1:items:*` plus `+rename` after `+@all -@dangerous`, proven against real Valkey 9.2.1 in `tests/valkey/test_roadmap_state_acl_contract.py`.
