# Tasks

## 1. Settings of the caps (behavior)

Kind: behavior. Reads: `src/devops_cli/config/settings.py` (`RoadmapBrainConfig`), `tests/roadmap/test_roadmap_limit_classes.py`.
Changes: `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`,
`tests/config/test_roadmap_brain_caps.py`, `tests/roadmap/test_roadmap_limit_classes.py`,
`tests/security/test_config_declarations.py`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`.

- [x] 1.1 Add the failing tests in `tests/config/test_roadmap_brain_caps.py`. They assert that each of the 21 settings
  `roadmap.brain.*` of the caps and the sizes has the default of the budget in decision 4 of #9643, that a value above
  the default is refused (the ceiling equals the default), and that a lower value loads.
  Verification: `$ uv run pytest -n 2 tests/config/test_roadmap_brain_caps.py`
- [x] 1.2 Add the `DEFAULT_ROADMAP_BRAIN_*` constants and the 21 settings fields, give each constant a row in
  `tests/roadmap/test_roadmap_limit_classes.py`, declare the variables in `tests/security/test_config_declarations.py`,
  and regenerate `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`.
  Verification: `$ uv run pytest -n 2 tests/config/test_roadmap_brain_caps.py tests/roadmap/test_roadmap_limit_classes.py tests/security/test_config_declarations.py`

## 2. A watch over several keys, the fake and the contract (behavior)

Kind: behavior. Reads: `src/devops_cli/valkey/client.py`, `tests/support/fakes/valkey.py`,
`tests/support/valkey_scenarios.py`, `tests/support/valkey_recording.py`.
Changes: `src/devops_cli/valkey/client.py`, `tests/support/fakes/valkey.py`, `tests/support/valkey_scenarios.py`,
`tests/support/valkey_recording.py`, `tests/support/fakes/valkey_commands.py` (new), `tests/valkey/test_valkey_contract.py`,
`tests/valkey/test_watch_and_run.py`, `tests/fixtures/valkey/recorded_exchanges.json`.

- [x] 2.1 Add the failing tests: `tests/valkey/test_watch_and_run.py` (a write over 2 hashes in one `MULTI`, a lost
  race that writes nothing, a connection failure that raises) and the 4 scenarios `hsetex_fnx_ex`, `hsetex_keepttl`,
  `hlen` and `memory_usage_samples_0` in `tests/support/valkey_scenarios.py` with their rows in `EXPECTED`.
  Verification: `$ uv run pytest -n 2 tests/valkey/test_watch_and_run.py tests/valkey/test_valkey_contract.py`
- [x] 2.2 Add `ValkeyClient.watch_and_run`. Add `tests/support/fakes/valkey_commands.py`, which lets the
  `valkey` type of fakeredis answer `HSETEX` and `HTTL`, keeps the field TTL on `HSETEX ... KEEPTTL`, and answers
  `INFO` and `MEMORY USAGE`.
  Verification: `$ uv run pytest -n 2 tests/valkey/test_watch_and_run.py tests/valkey`
- [x] 2.3 Start a new empty server from the image `valkey/valkey:9.2.2` on a loopback port with no persistence, record
  the contract again (`uv run pytest -n 0 -m record tests/security/test_scanner_record.py -k "valkey and contract"`),
  stop the server, and add the local container as a third way to the docstring of `tests/support/valkey_recording.py`.
  Verification: `$ uv run pytest -n 2 tests/valkey/test_valkey_contract.py`

## 3. One proposal function (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_gate.py`, `src/devops_cli/roadmap/shared_state.py`,
`src/devops_cli/http/entry.py`. Changes: `src/devops_cli/roadmap/brain_store.py` (new),
`src/devops_cli/exceptions/`, `tests/roadmap/test_brain_store.py` (new).

- [x] 3.1 Add the failing tests of `propose` in `tests/roadmap/test_brain_store.py` on the Valkey fake: the origin class
  comes from the caller; one id for 2 sends; `known:<state>` and no cap charge; the rights table for `ws-1`, a job and a
  curator; the secret refusal that names a rule and no value; the 4 deny reasons and `restore`; the count caps and the
  reason `total`; the 3 variants of a job topic; no TTL on a pending counter key; the check order with `monkeypatch`; a
  failed write raises `BrainStoreError`; and the 2 INFO cases on `serving_valkey` (`store full` at 0.70, `redis_version`
  8.1.0, and the real pair 7.2.4 and 9.2.2).
  Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_store.py -k "propose"`
- [x] 3.2 Add `src/devops_cli/roadmap/brain_store.py` with `Caller`, `ProposalRequest`, `ProposeResult`, the rights
  table, the key builders, the checks of decision 3 of this design, `record_deny`, `lift_deny` and `BrainStoreError`.
  Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_store.py -k "propose or deny"`

## 4. The writer, the accept step and the hygiene (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/roadmap/brain_upkeep.py`.
Changes: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_proposals.py`,
`src/devops_cli/roadmap/brain_upkeep.py`, `tests/roadmap/test_brain_store.py`,
`tests/roadmap/test_brain_proposals.py`, `tests/roadmap/test_roadmap_brain_daily.py`.

- [x] 4.1 Add the failing tests: no TTL on an entry; unknown fields kept; one `MULTI` for a scope change; one
  `HINCRBY` after a batch; a failed write raises; no write of a retire of a decision entry; the 2 link rules on the fake
  HTTP edge; the unsourced refusal and the durable copy of the accept step; the source scan for the callers of the
  writer; stale 61 days is retired, retired 31 days is deleted, a decision entry stays; the canary of `run_repair`;
  and the report of `_merge_insights_by_jaccard`.
  Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_store.py tests/roadmap/test_brain_proposals.py tests/roadmap/test_roadmap_brain_daily.py -k "writer or accept or link or expire or canary or merge or caller"`
- [x] 4.2 Add `write_entries`, `check_links`, `expire_entries` and `write_canary` to `brain_store.py`. Rewrite
  `brain_proposals.py` around the pending and entries hashes (delete the 45-day `EXPIRE`, `propose_entry`, the
  `brain-proposal` and `brain-insight` writes and the old id) and delete
  `CONST_ROADMAP_BRAIN_DECLINED_RETENTION_DAYS`. Rewrite `_delete_stale_keys` and
  `_merge_insights_by_jaccard` on the validity fields, and call `write_canary` from `run_repair`.
  Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_store.py tests/roadmap/test_brain_proposals.py tests/roadmap/test_roadmap_brain_daily.py && ! git grep -n "getpass\|_hash_write\|propose_entry" -- src/devops_cli/roadmap src/devops_cli/commands/brain.py`

## 5. The brain command writes through propose (behavior)

Kind: behavior. Reads: `src/devops_cli/commands/brain.py`, `tests/commands/test_brain_commands.py`.
Changes: `src/devops_cli/commands/brain.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_brain_commands.py`.

- [x] 5.1 Add the failing tests: `devops brain add` and `devops brain update` write one pending field of
  `brain-pending-ws:<scope>` as the author `ws-1`, send the same text twice into one field, print the id and the
  answer `known:pending`, exit nonzero with the rule name for a refusal, exit nonzero for a store that does not
  answer, and take no `--author` option.
  Verification: `$ uv run pytest -n 2 tests/commands/test_brain_commands.py`
- [x] 5.2 Call `propose` from both commands as the client `ws-1`, delete the option `--author` and `getpass`, and
  regenerate the command documents.
  Verification: `$ uv run pytest -n 2 tests/commands/test_brain_commands.py && uv run devops docs generate && uv run devops docs check`

## 6. The ACL users and the Secret table (behavior)

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_secrets.py`, `tests/support/valkey_acl_scenarios.py`.
Changes: `src/devops_cli/k8s/cluster_secrets.py`, `tests/k8s/test_cluster_secret_plan.py`,
`tests/support/valkey_acl_scenarios.py`, `tests/valkey/test_roadmap_state_acl_contract.py`,
`tests/roadmap/stores/test_item_read_model.py`, `tests/roadmap/test_roadmap_state_stores.py`,
`tests/fixtures/valkey/recorded_acl_exchanges.json`.

- [x] 6.1 Add the failing tests: the plan holds 7 `users.acl` lines in order and the key `brainmcp` (43 URL-safe
  characters, 7 keys, all `unchanged` in a second plan); the ACL scenarios of the issue (only `brain` and `brainmcp`
  read `brain-entries:x`; `sweep` gets `NOPERM` on `brain-pending-ws:x` and `brain-limits:ws:x`; `brainmcp` gets `NOPERM`
  on `HSET brain-pending-job:x` and runs `MEMORY USAGE`; `brain` runs `INFO`).
  Verification: `$ uv run pytest -n 2 tests/k8s/test_cluster_secret_plan.py tests/valkey/test_roadmap_state_acl_contract.py`
- [x] 6.2 Change `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` to the 7 users of the capability `roadmap-state/store`, add the
  key `valkey_roadmap_brainmcp` and its entry, and fix the comments of `cluster_secrets.py`. Render the new key in the
  tests that format the template.
  Verification: `$ uv run pytest -n 2 tests/k8s tests/roadmap/stores/test_item_read_model.py tests/roadmap/test_roadmap_state_stores.py -k "cluster_secret or acl or valkey_roadmap or read_model or state_stores"`
- [x] 6.3 Start a new empty server from the image `valkey/valkey:9.2.2` that loads the aclfile of the template with the
  test passwords, record the ACL scenarios again (`uv run pytest -m record tests/security/test_scanner_record.py -k "valkey and acl"`),
  and stop the server.
  Verification: `$ uv run pytest -n 2 tests/valkey/test_roadmap_state_acl_contract.py`

## 7. Documents (docs)

Kind: docs. Changes: `CONTEXT.md`, `docs/CLUSTER.md`, `k8s/README.md`, `src/devops_cli/roadmap/brain_proposals.py`
(docstring), `src/devops_cli/k8s/cluster_secrets.py` (comments), `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`,
`docs/commands/brain.md`, `docs/adr/0072-agents-keep-a-hosted-shared-project-brain-in-valkey-roadmap.md`.

- [x] 7.1 Add the term `durable entry` to `CONTEXT.md`, replace the Users bullet of `docs/CLUSTER.md` with the ACL
  table, update the key table and the rows of `k8s/README.md`, and update the confirmation line of ADR 0072. Regenerate
  the documents that the settings and the command change.
  Verification: `$ uv run devops docs generate && uv run devops docs check && uv run pytest -n 2 tests/docs -q`
- [x] 7.2 Validate the change folder.
  Verification: `$ uv run devops openspec validate 9691-durable-brain-entries --strict`

## 8. Steps before the merge

These steps hold the pull request until they ran (`src/devops_cli/roadmap/pre_merge.py`). Old code reads and writes only
the old kinds, which the new ACL keeps, so the push before the merge does not break a running pod.

- [x] 8.1 Ran on 2026-12-20 (second agent: APPROVE; outputs in the PR comments): run `uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --plan` from the branch on a workstation. The plan shows the key `brainmcp` as new, `users.acl` as changed with 7 lines, and no value. A second agent reads the plan and answers APPROVE or REJECT in one comment on the pull request. After APPROVE, the agent runs the command with no `--plan`, then with `--plan` again (every key reads `unchanged`), and posts the three outputs in one comment.
- [x] 8.2 Ran on 2026-12-20 (count 0, no copy needed): count `roadmap:v1:brain-insight:*` with `SCAN` as the user `brain` in a pod that reads its `secretKeyRef`, and print only the count (expected 0, because `accept_proposals` had no caller). When the count is above 0, copy the keys through `write_entries` in one agent step and post the count in one comment.

## Workflow follow-up

- The accept step applies the ops `add` and `update`. The other ops that `propose` takes (`tombstone`, the feedback ops and the curator ops) and the review verdicts belong to #9640.
- The reads of the entries (`devops brain search`, `devops brain show`, the job digest and the brain server) belong to #9692, #9693 and #9695.

Pending an agent: after the merge and the release, run `uv run devops k8s valkey-roadmap-check --only acl --only sentinel` and post the two rows in one comment on #9691.

Pending an agent: after the first run of `brain-daily` in mode `on`, run `HEXISTS roadmap:v1:brain-entries _canary` as the user `brain` through `kubectl exec` and post the result in one comment on #9691.

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
