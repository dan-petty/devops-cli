# Tasks

## 1. Resolve reads each repository of the Service and clones its sources

- [x] 1.1 Write the failing tests in `tests/roadmap/test_roadmap_resolve.py`, beside `test_resolve_plan_mode_writes_nothing` at line 174: a run of `devops roadmap resolve --plan --limit 2` with no `--repo` and no `--source` from a folder that is not a checkout (`monkeypatch.chdir(tmp_path)`) with `DEVOPS_CLI_SERVICE_REPOS='["acme/one", "acme/two"]'` and the `roadmap_store` and `git_fake` fixtures, which asserts `roadmap_store_repos == ["acme/one", "acme/two"]` and at most 2 planned items over both; the same run with an eligible item in one repository only, which asserts one `git clone` call in `git_fake.calls` holding `--depth 1` and the repository that holds the item; the same run with `--source <checkout>` and a fake `clone_repo`, which asserts no clone; a run with `--item 3` and no `--repo` from a checkout whose origin is `acme/one` and two repositories in `DEVOPS_CLI_SERVICE_REPOS`, which asserts that the run reads `acme/one` only; the same clone run, which asserts that the clone folder is gone after the run; a run with no `--limit` and `roadmap.resolve.limit` set to 1, which asserts one item over both repositories; and a run with `DEVOPS_CLI_SERVICE_REPOS='[]'` and the `github_api` fixture, which asserts exit 0, the message, `roadmap_store_repos == []`, `git_fake.calls == []` and no request in `github_api.calls`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve.py -k "repos or clone or source or empty"`

- [x] 1.2 Add `folder: Path | None = None` to `_target` and the helper `_row_targets(repo, source=None, item=None)` in `src/devops_cli/commands/roadmap_shared.py`, as decision 1 of design.md writes them.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_split.py -k shared`

- [x] 1.3 Fan out `resolve_cmd` over the targets, add the context manager `_checkout_of(target, source)` to `src/devops_cli/commands/roadmap_jobs.py`, keep the default limit of `roadmap.resolve.limit`, make `--source` a `Path | None = None`, and write the four messages in `src/devops_cli/lang/en/messages.py` and the `resolve_source` help in `src/devops_cli/lang/en/help.py`, as decisions 2 and 5 of design.md write them.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve.py -k "repos or clone or source or empty"`

- [x] 1.4 Make `run_resolve` take `candidates` in place of `repo`, `item_number` and `limit` in `src/devops_cli/roadmap/resolve.py`, and pass `candidates=select_resolve_candidates(...)` at the 13 call sites in `tests/roadmap/test_roadmap_resolve.py` (3) and `tests/roadmap/test_roadmap_resolve_answer.py` (10), as decision 3 of design.md writes it.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_resolve.py tests/roadmap/test_roadmap_resolve_answer.py`

- [x] 1.5 Regenerate the generated documentation for the changed command, option and messages.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. Split reads each repository of the Service

- [x] 2.1 Write the failing tests in `tests/roadmap/split/test_roadmap_split.py`: a run of `devops roadmap split --plan --limit 2` with no `--repo` from a folder that is not a checkout with two repositories in `DEVOPS_CLI_SERVICE_REPOS` and the `roadmap_store` fixture, which asserts `roadmap_store_repos` holds both repositories and the run takes at most 2 items; the same run with no `--limit` and 2 due items in each repository, which asserts that the run takes 2 items over both and not 4; a run with `--item 3` and no `--repo` from a checkout whose origin is `acme/one`, which asserts that only `acme/one` is read; and a run with `DEVOPS_CLI_SERVICE_REPOS='[]'`, which asserts exit 0, the message, no store opened and no request in `github_api.calls`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py -k "repos or empty"`

- [x] 2.2 Fan out `split_cmd` over `_row_targets(repo, item=item)` with one budget of `--limit` items over all repositories (`MAX_ITEMS_PER_RUN`, made public in `src/devops_cli/roadmap/split/split.py`, when `--limit` is absent), and write `split_no_repos` and `split_repo_heading` in `src/devops_cli/lang/en/messages.py`, as decision 4 of design.md writes them.
  Verification: `$ uv run pytest -n 4 tests/roadmap/split/test_roadmap_split.py`

- [x] 2.3 Regenerate the generated documentation for the changed messages.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 3. The settings hold one repository list and name the token file

- [x] 3.1 Write the failing tests in `tests/config/test_roadmap_resolve_settings.py`: a `Settings(roadmap={"resolve": {"repos": ["acme/one"]}})` loads and `RoadmapResolveConfig` holds no `repos` field, and a config file that sets `roadmap.resolve.github_token_file` loads that path into `roadmap.resolve.github_token_file`.
  Verification: `$ uv run pytest -n 4 tests/config/test_roadmap_resolve_settings.py`

- [x] 3.2 Remove the `repos` field from `RoadmapResolveConfig`, add the `github_token_file` field after `limit`, and remove the `resolve["repos"]` write from `src/devops_cli/k8s/configmap.py:153-157`, as decisions 7 and 8 of design.md write them.
  Verification: `$ uv run pytest -n 4 tests/config/test_roadmap_resolve_settings.py tests/k8s/test_k8s_configmap.py`

- [x] 3.3 Remove `repos: []` under `roadmap.resolve` from `k8s/devops/configmap.yaml:278` and `k8s/devops/configmap-sandbox.yaml:276`, and move the variable entry in `tests/security/test_config_declarations.py:401` from `DEVOPS_CLI_ROADMAP_RESOLVE_REPOS` to `DEVOPS_CLI_ROADMAP_RESOLVE_GITHUB_TOKEN_FILE`.
  Verification: `$ uv run python -c "import yaml, sys; paths=('k8s/devops/configmap.yaml','k8s/devops/configmap-sandbox.yaml'); c=[yaml.safe_load(yaml.safe_load(open(p))['data']['devops-cli.yaml'])['roadmap']['resolve'] for p in paths]; print([(x['mode'], x['limit'], 'repos' in x) for x in c]); sys.exit(0 if all(x['mode']=='plan' and x['limit']==5 and 'repos' not in x for x in c) else 1)"`

- [x] 3.4 Regenerate the generated documentation for the changed settings.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 4. The process gives the token file to its children

- [x] 4.1 Write the failing test in `tests/core/test_process.py`, beside the `pin_github_session` cases: with `DEVOPS_CLI_ROADMAP_RESOLVE_GITHUB_TOKEN_FILE` naming a file that holds a token, `github_token()` returns that token, a `gh` child gets it as `GH_TOKEN`, and no `gh auth token` child starts; with the setting unset, the lookup runs `gh auth token` as before.
  Verification: `$ uv run pytest -n 4 tests/core/test_process.py -k "token_file"`

- [x] 4.2 Read the file first in `_lookup_github_token` through `_token_from_file()`, and update its docstring, as decision 7 of design.md writes it.
  Verification: `$ uv run pytest -n 4 tests/core/test_process.py`

## 5. The Service App choice mints the read-only token

- [x] 5.1 Write the failing tests in `tests/commands/test_gh_app_token.py`: `devops gh app-token --app service --write <path> --dry-run` with `service.github_app` set, which asserts exit 0, a body holding only the permissions of `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`, no request in `github_api.calls` and no `<path>`; and the same command without `--dry-run` with a GitHub answer, which asserts one request with that body and the token written with mode 0600; the same command with `service.github_app.drift_check` true, which asserts that the body still names only the read permissions; and the same command with two owners in `service.github_app.installation_ids`, which asserts the `github_app_owner_ambiguous` error and no request.
  Verification: `$ uv run pytest -n 4 tests/commands/test_gh_app_token.py -k "service"`

- [x] 5.2 Add `SERVICE` to `TokenApp`, add `_service_app` on `configured_app`, and make `app_token_plan` read the permissions and the key source of the App, as decision 6 of design.md writes them; update the `app_token` help in `src/devops_cli/lang/en/help.py`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_gh_app_token.py`

- [x] 5.3 Regenerate the generated documentation for the changed option and help.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 6. The split row leaves the Service lanes

- [x] 6.1 Write the failing test in `tests/roadmap/test_roadmap_run_lanes.py`: `service_lanes()` returns no lane that holds a row named `split`, and `MODEL_ROWS` holds no row named `split`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_lanes.py -k split`

- [x] 6.2 Remove `_run_split_adapter` and its `run_split` import from `src/devops_cli/roadmap/run.py`, and remove the `split` row from `MODEL_ROWS`, as decision 10 of design.md writes them.
  Verification: `$ ! git grep -n _run_split_adapter src/`

- [x] 6.3 Delete the tests that named the row or the adapter, as decision 10 of design.md names them: `tests/roadmap/test_roadmap_run_checkout.py:29,346`, `tests/roadmap/test_roadmap_run_lanes.py:446,480`, `tests/roadmap/test_roadmap_run_due_table.py:474` and `tests/roadmap/split/test_roadmap_split.py:348,423`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_lanes.py tests/roadmap/test_roadmap_run_checkout.py tests/roadmap/test_roadmap_run_due_table.py tests/roadmap/split/test_roadmap_split.py`

## 7. The resolve template writes and reads the token

- [x] 7.1 Add the `app-token` init container, the `token` `emptyDir`, the read-only `token` mount and the `DEVOPS_CLI_ROADMAP_RESOLVE_GITHUB_TOKEN_FILE` variable to `k8s/devops/workflowtemplate-roadmap-resolve.yaml`, and update its header comment and the comment of the main container's env, as decision 9 of design.md writes them.
  Verification: `$ argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml && argo lint --offline k8s/devops/workflowtemplate-roadmap-split.yaml`

- [x] 7.2 Validate the rendered stack and the two WorkflowTemplates against the cluster rules of the repository.
  Verification: `$ uv run devops k8s lint k8s/devops && uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 8. The Purposes of the two capabilities name what they cover

- [x] 8.1 Edit the Purpose of `openspec/specs/roadmap-split/spec.md:5` to name the command only, and the Purpose of `openspec/specs/renovate-app-token/spec.md:4` to name both App choices, as decision 11 of design.md writes them.
  Verification: `$ uv run pre-commit run openspec-validate --all-files && ! git grep -n -F 'Service row' openspec/specs/roadmap-split/spec.md`

## 9. The documents name the resolve pod and the rows that call a model

- [x] 9.1 Change `docs/CLUSTER.md:60` to name the rows that call a model as `refine` and `alternatives`, and `docs/CLUSTER.md:322` to drop the stale `--limit 5` and to name the init container that holds the App key and the read-only token file that the main container reads, as decision 12 of design.md writes them.
  Verification: `$ uv run pre-commit run rumdl-check --files docs/CLUSTER.md`

## 10. The whole change passes the checks of the repository

- [x] 10.1 Run the checks that the repository runs over every file, and the tests of the packages that the change touches.
  Verification: `$ make lint`
  Verification: `$ uv run pytest -n 4 tests/roadmap tests/config tests/core/test_process.py tests/commands/test_gh_app_token.py tests/k8s/test_k8s_configmap.py tests/security/test_config_declarations.py`

## Workflow follow-up

- Pending a person: merge the pull request, so that the next release and its Renovate tag move in `dan-petty/homelab` let Argo CD sync the new WorkflowTemplate and the two ConfigMaps. The Application `devops` reads `k8s/devops` at a release tag, not at `main`.
- Pending an agent: run `kubectl get cronworkflow -n devops roadmap-resolve roadmap-split -o custom-columns=NAME:.metadata.name,OK:.status.succeeded` at the first scheduled run after the release, and post the `OK` column of both rows in one comment on the issue.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
