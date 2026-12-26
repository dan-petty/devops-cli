# Tasks

## 1. Read only the keys of the user sweep

Kind: behavior.

Reads: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/k8s/cluster_secrets.py`, `tests/roadmap/test_brain_store.py`, `tests/support/fakes/valkey.py`.

Changes: `src/devops_cli/roadmap/brain_store.py`, `tests/roadmap/test_brain_store.py`.

- [ ] 1.1 Add `test_a_job_proposal_reads_only_the_keys_of_the_sweep_user` to `tests/roadmap/test_brain_store.py`. It builds a client of `valkey_client_on` with `after_command` and `transactions`, records each command of the client, its `pipeline` and its windows of `limits`, runs `propose` with origin `job` for one lesson, one `wrong` flag and one proposal of a repository that `service.repos` does not list, and asserts that each argument that starts with `roadmap:` matches a `~` or `%R~` selector of the `sweep` line of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` and that none starts with `roadmap:v1:brain-entries`. On the base the test fails and names `roadmap:v1:brain-entries`, `roadmap:v1:brain-pending-ws` and `roadmap:v1:brain-pending-curator`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_store.py -k job_proposal_reads_only_the_keys`
- [ ] 1.2 Add `test_a_job_wrong_flag_for_an_accepted_entry_is_pending`: accept a workstation entry, send a job proposal of the op `wrong` with the identifier of that entry and its body, and assert the answer `pending`, the flag in `roadmap:v1:brain-pending-job:<repo>`, and no recorded key under `roadmap:v1:brain-entries`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_store.py -k job_wrong_flag_for_an_accepted_entry`
- [ ] 1.3 In `src/devops_cli/roadmap/brain_store.py`, give `_known` and `_measure` the origin of the draft: for origin `job`, `_known` sends one `HEXISTS` on `pending_key(GateOrigin.JOB, scope)` and no `HGET` on the entries hash, and `_measure` measures only `pending_key(GateOrigin.JOB, scope)`, `deny_key(scope)` and, for a repository scope, `RepoRef(scope).valkey_key("brain-jobdigest")`. `measure_hashes` keeps the full set. `_check_caps` measures the tuple `dict.fromkeys([scope, *known_scopes()])` with the origin of the draft.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_store.py tests/roadmap/test_brain_state_metrics.py`

## 2. The cap of the wrong flags of one run

Kind: behavior.

Reads: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`, `tests/config/test_roadmap_brain_caps.py`, `tests/roadmap/test_roadmap_limit_classes.py`.

Changes: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`, `tests/roadmap/test_brain_store.py`, `tests/config/test_roadmap_brain_caps.py`, `tests/roadmap/test_roadmap_limit_classes.py`.

- [ ] 2.1 Add `test_the_wrong_flags_of_a_job_run_have_their_own_cap_of_five`, `test_the_wrong_flags_of_a_job_run_do_not_consume_the_lesson_cap` and `test_a_lower_cap_of_the_wrong_flags_refuses_the_next_flag` to `tests/roadmap/test_brain_store.py`: 1 lesson and 5 `wrong` flags of one run give 6 `pending` results and a 6th flag gives `refused_cap` with the rule `rate`; 5 `wrong` flags and then 1 lesson give 6 `pending` results; with `DEVOPS_CLI_ROADMAP_BRAIN_JOB_WRONG_PER_RUN` of 2, the third flag gives `refused_cap` with the rule `rate` and a lesson of that run is `pending`. On the base the first test fails on the second `wrong` flag.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_store.py -k wrong_flags`
- [ ] 2.2 Add `DEFAULT_ROADMAP_BRAIN_JOB_WRONG_PER_RUN = 5` to `src/devops_cli/config/defaults.py`, the field `job_wrong_per_run` built by `_brain_cap` to `RoadmapBrainConfig` in `src/devops_cli/config/settings.py`, and to `_windows` of `src/devops_cli/roadmap/brain_store.py` a window of `RateLimitItemPerDay(config.job_wrong_per_run)` with the names `("wrong", "run", caller.run)` for the op `wrong`; the lesson keeps `("run", caller.run)` with `job_per_run` and both keep the repository window `job_per_day`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_store.py tests/config/test_roadmap_brain_caps.py tests/roadmap/test_roadmap_limit_classes.py`
- [ ] 2.3 Add `job_wrong_per_run` with the default 5 to `CAPS` of `tests/config/test_roadmap_brain_caps.py`, which holds 20 caps, and the row of `DEFAULT_ROADMAP_BRAIN_JOB_WRONG_PER_RUN` with the class `setting` to the table of `tests/roadmap/test_roadmap_limit_classes.py`.
  - Verification: `$ uv run pytest -n 0 tests/config/test_roadmap_brain_caps.py tests/roadmap/test_roadmap_limit_classes.py`

## 3. The sweep job flow in the ACL contract

Kind: behavior.

Reads: `tests/support/valkey_acl_scenarios.py`, `tests/support/valkey_recording.py`, `tests/valkey/test_roadmap_state_acl_contract.py`, `src/devops_cli/roadmap/brain_store.py`.

Changes: `tests/support/valkey_acl_scenarios.py`, `tests/valkey/test_roadmap_state_acl_contract.py`, `tests/fixtures/valkey/recorded_acl_exchanges.json`.

- [ ] 3.1 Add the scenario `sweep_sends_a_job_proposal` to `tests/support/valkey_acl_scenarios.py` and its row to `EXPECTED` of `tests/valkey/test_roadmap_state_acl_contract.py`. As `sweep`, it installs the roadmap state tier over `_product(client)` and runs `propose` with origin `job` and a fixed `now` for one lesson of `example/app`, for 5 `wrong` flags of one run and for a 6th one, then reads the size of the job digest hash with `MEMORY USAGE`. It writes one field into the deny hash and the job digest hash of `example/app` as `brain`, and it deletes those two keys as `brain` and the pending job hash and the 3 limits windows (`LIMITER/example/app/10/1/day`, `LIMITER/run/run-1/1/1/day` and `LIMITER/wrong/run/run-1/5/1/day` under `roadmap:v1:brain-limits:job:`) as `sweep` at the end, so the next scenario starts on an empty store. The row of `EXPECTED` holds the 6 `pending` answers, the `refused_cap:rate` of the 6th flag and a size above 0.
  - Verification: `$ uv run pytest -n 0 tests/valkey/test_roadmap_state_acl_contract.py`
- [ ] 3.2 Record the ACL exchanges again from a new `valkey-server` 9.2.2 on `127.0.0.1:6391`: write `acl_file()` of `tests/support/valkey_acl_scenarios.py` to a scratch directory as `users.acl`, start the server with `--aclfile <dir>/users.acl --port 6391 --bind 127.0.0.1 --save '' --appendonly no --protected-mode no`, run `$ uv run pytest -m record tests/security/test_scanner_record.py -k "valkey and acl"`, then stop the server. `valkey-server` 9.2.2 runs from the Debian packages `valkey-tools_9.2.2-1_amd64.deb`, `libjemalloc2_5.3.1-2_amd64.deb` and `liblzf1_3.6-4+b4_amd64.deb` over public HTTPS, extracted with `dpkg-deb -x` and started through a `valkey-server` symlink to `valkey-check-rdb` with `LD_LIBRARY_PATH`, or from the image `valkey/valkey:9.2.2-alpine` where a Docker daemon is present. The record keeps the SHA-256 of the unchanged template and adds the exchanges of the scenario.
  - Verification: `$ uv run pytest -n 0 tests/valkey/test_roadmap_state_acl_contract.py`

## 4. Documents

Kind: documents.

Reads: `src/devops_cli/config/settings.py`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`.

Changes: `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`.

- [ ] 4.1 Write the rows of `roadmap.brain.job_wrong_per_run` into `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` with the generator.
  - Verification: `$ uv run devops docs generate`
- [ ] 4.2 Check that the documents name each setting and each command of the tree.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 0 tests/valkey/test_roadmap_state_acl_contract.py tests/roadmap/test_brain_store.py tests/config/test_roadmap_brain_caps.py` on the default branch and post the result on #11727.
- Pending an agent: after the first run of the job of #9695 (open), run `uv run devops prometheus query 'sum by (cmd) (increase(redis_commands_rejected_calls_total{cmd=~"hget|hexists|hlen|memory|evalsha"}[24h]))'` and post the result on #11727; the result is 0 for each command.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
