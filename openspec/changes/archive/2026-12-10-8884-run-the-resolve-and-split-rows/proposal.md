# Proposal

## Why

Every scheduled run of `roadmap-resolve` and `roadmap-split` fails in its pod, and the split row also files parts from a lane of the Service that starts in mode `on`.

The triage of 2026-12-06 ran `kubectl get cronworkflow -n devops roadmap-resolve roadmap-split` and read 0 succeeded and 14 failed runs of `roadmap-resolve` since 2026-12-04T12:32Z, and 0 succeeded and 4 failed runs of `roadmap-split` since 2026-12-05T18:28Z. The Argo controller log gives `main: Error (exit code 1)` for each run. The four causes:

- **No repository.** Both WorkflowTemplates pass no `--repo` (`k8s/devops/workflowtemplate-roadmap-resolve.yaml:65`, `k8s/devops/workflowtemplate-roadmap-split.yaml:63`). Without it, `_target` reads the origin of a git checkout in the working folder (`src/devops_cli/commands/roadmap_shared.py:34-40`), and the pods hold no checkout. A probe of this plan ran both commands in a folder that is not a checkout: each exits 1 with `Cannot resolve the repository; pass --repo owner/name.`
- **No sources to answer from.** `resolve_cmd` checks the origin of `--source`, which defaults to `.` (`src/devops_cli/commands/roadmap_jobs.py:353`), with `inspect_checkout` (`src/devops_cli/roadmap/refine/refine.py:1024`), and the answer step reads the sources of its answers from that folder (`CheckoutSources`, `src/devops_cli/roadmap/resolve_answer.py:653`). Split reads no `--source` (`src/devops_cli/roadmap/split/split.py:624`).
- **No GitHub credential in the resolve pod.** The main container of `workflowtemplate-roadmap-resolve.yaml` names 8 environment variables and no GitHub App key or token, so a `gh` child fails before it runs (`_github_pin`, `src/devops_cli/core/process.py:700-733`). The split pod holds the App key (`workflowtemplate-roadmap-split.yaml:77-81`).
- **A second schedule for the split row.** `service_lanes()` returns 19 lanes, and one of them holds the row `split`; its interval is `6:00:00`. `_run_split_adapter` calls `run_split` with no plan flag, and `plan_only` defaults to `False` (`split.py:619`), so the lane files parts in each repository of the live `service.repos`, which the triage of 2026-12-06 counts as 9. ADR 0021 section 8 starts the split row in mode `plan` (rule 5) and runs it as a CronWorkflow that is not a unit (rule 8). CronWorkflow `roadmap-split` (#8647) is that schedule. The row therefore has two schedules, and the lane skips the plan start.

`roadmap.resolve.repos` holds the same list as `service.repos`, and no code reads it: 0 lines of `src/` name the dotted key, while `src/devops_cli/config/settings.py:2301` declares the field, `src/devops_cli/k8s/configmap.py:157` writes it, the two ConfigMaps hold it, and 5 files name it in documents.

## What Changes

1. `devops roadmap resolve` and `devops roadmap split` read each repository of `service.repos` when `--repo` is absent, and so is `--item` (an item number names one repository, so an `--item` run keeps the repository of the working folder). One run takes at most `--limit` items over all repositories, and an empty list exits 0 with a message and sends no request.
2. The setting `roadmap.resolve.repos` and its two ConfigMap keys leave. `service.repos` is the one repository list, and `RoadmapResolveConfig` ignores an unknown key (`extra="ignore"`, `src/devops_cli/config/settings.py:2295`), so an override that still holds the key loads.
3. When `--source` is absent, `devops roadmap resolve` makes a shallow clone (`git clone --depth 1`) of each repository that has an eligible item, in the temporary folder of the pod, reads its sources there, and removes the clone when the repository is done. `--source` stays for a local run.
4. The resolve pod gets a read-only GitHub token. An init container of the WorkflowTemplate holds the App key and runs `devops gh app-token --app service --write <path>` for `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` (`src/devops_cli/config/constants.py:1690`, ADR 0059) into a shared `emptyDir`. `devops gh app-token` gains the Service App choice (`src/devops_cli/commands/gh.py:2214`, `src/devops_cli/github/app_token.py:40-43`), which builds on `configured_app` and always asks for the read set. One new setting, `roadmap.resolve.github_token_file`, names that file, and the process gives its token to its `gh` and `git` children. The main container holds no App key, as `openspec/specs/roadmap-resolve-schedule/spec.md` requires. #7280 later replaces the init container with its `prepare` phase.
5. The row `split` leaves `MODEL_ROWS` (`src/devops_cli/roadmap/run.py:1449-1456`) and `_run_split_adapter` leaves (`run.py:916-924`). CronWorkflow `roadmap-split` stays the only schedule of the row, and the Service primes no split series (`src/devops_cli/server/counter_series.py:87,151-170`).
6. Both WorkflowTemplates keep `--plan`, and the split template keeps `--limit 2`. #7280 lets the resolve command read `roadmap.resolve.mode`, and #8629 adds `roadmap.split.mode`. The sub-issue #8885 has merged: the resolve template passes no `--limit`, and the command applies `roadmap.resolve.limit` when `--limit` is absent, which the fan-out keeps.

Rejected: `--repo` in each WorkflowTemplate, because the product base names no repository and a row serves more than one repository. Rejected: the App key in the resolve main container, as in the split pod, because the resolve spec refuses it while the main container runs the model. Rejected: waiting for #7280, because each run fails until then and #7280 waits on #5506. Rejected: an Argo `git` input artifact, because it names one repository in the template while the list comes from a setting. Rejected: keeping the split lane of the Service and deleting the CronWorkflow, because ADR 0021 section 8 rule 8 runs the split row as a CronWorkflow and the lane reads no mode.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-resolve`: `--source` becomes optional, and a run reads each repository of `service.repos` and clones the ones that have an eligible item.
- `roadmap-split`: a run reads each repository of `service.repos`, and the row leaves `DEFAULT_DUE_TABLE`.
- `roadmap-resolve-schedule`: the resolve pod gains the init container, the token file variable and the plan keys without `resolve.repos`.
- `roadmap-split-schedule`: the split run covers each repository of the Service with no `--repo`.
- `roadmap-service-lanes`: the `split` row leaves the lanes and declares no clone.
- `devops-configmap-layering`: the base ConfigMaps set one repository list, `service.repos`.
- `renovate-app-token`: `devops gh app-token` gains the Service App choice and its read-only token set.

## Impact

- `src/devops_cli/commands/roadmap_shared.py`, `src/devops_cli/commands/roadmap_jobs.py`: the repository list of a row run, the shallow clone, the fan-out of both commands, and their messages.
- `src/devops_cli/roadmap/resolve.py`: `run_resolve` takes the candidates that the command selects, so the command clones only a repository that has an eligible item.
- `src/devops_cli/roadmap/run.py`: the `split` row leaves `MODEL_ROWS`, and `_run_split_adapter` and its `run_split` import leave.
- `src/devops_cli/config/settings.py`: `roadmap.resolve.repos` leaves and `roadmap.resolve.github_token_file` arrives; `src/devops_cli/k8s/configmap.py` stops writing the removed key.
- `src/devops_cli/core/process.py`: the token file of the resolve pod is the token of the process's `gh` and `git` children.
- `src/devops_cli/github/app_token.py`, `src/devops_cli/commands/gh.py`: the Service App choice and the read-only token set.
- `k8s/devops/workflowtemplate-roadmap-resolve.yaml`: the init container, the `token` `emptyDir`, and the token file variable of the main container. `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`: the removed key.
- `src/devops_cli/lang/en/messages.py`, `src/devops_cli/lang/en/help.py`, and the generated `docs/CLI_REFERENCE.md`, `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`.
- `docs/CLUSTER.md`: the resolve pod's credential, the stale `--limit 5` of the resolve Workflow, and the list of the rows that call a model.
- `tests/`: the two commands, the settings, the token file, the app token, the lanes, the checkout and the ConfigMap render.
- The split row loses its Service job series, so the sub-issue #8886 takes the split alert.

## Open Questions

- **The read-only token cannot answer in mode `on`.** `devops roadmap resolve` writes its answers as comments, and `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` grants `issues: read` only. The scheduled template runs `--plan`, so the row writes nothing today; a run in mode `on`, which #7280 lets the command reach, needs a write token that this change does not add, because the resolve spec refuses the App key in the main container. Undecided: whether #7280's `prepare` phase mints the write token, or the read set grows.
- **A `--limit` of 5 spent in the order of `service.repos`.** A repository late in the list gets no item when the earlier ones hold 5 eligible items in every run; the triage of 2026-12-06 counts 9 repositories in the live list. Undecided: whether the row rotates its start repository, or `--limit` rises. This change keeps the order of the setting and the bound of the issue.

- **The read set is wider than the row needs.** The issue names `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS`, which holds `administration: read` and `secrets: read`, and `ROW_TOKEN_PERMISSIONS[ServiceRow.RESOLVE]` (`src/devops_cli/github/app_installation.py:83`) holds neither, while ADR 0049 gives a pod the token of its row. The main container runs the model, which has no shell but reaches public HTTPS. This change follows the acceptance criterion of the issue. Undecided: whether a later item narrows the Service choice to the permissions of the row.

## Feasibility

Each premise of the issue holds in the tree of this plan:

- Both templates pass no `--repo` and no `--source`: the args of the two templates are `roadmap resolve --plan` (the limit is `roadmap.resolve.limit` since #8885) and `roadmap split --plan --limit 2`, each with 0 init containers.
- `_target` reads the origin of the working folder (`roadmap_shared.py:34-40`), and a run in a folder that is not a checkout exits 1 with `Cannot resolve the repository; pass --repo owner/name.` for both commands.
- `resolve_cmd` reads the checkout at `--source` (`roadmap_jobs.py:353`), `CheckoutSources` reads the sources there (`resolve_answer.py:653`), and `split.py:624` reads no source.
- The resolve main container names 8 environment variables and no GitHub App key or token; the split main container names `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`.
- 0 lines of `src/` read `roadmap.resolve.repos`. 1 settings field, 1 render line, 2 ConfigMap keys, 1 variable entry in `tests/security/test_config_declarations.py:401` and 5 files that name the dotted key hold the rest.
- `service_lanes()` returns 19 lanes and 1 of them holds `split`; `MODEL_ROWS` holds 3 rows; the split row sets `interval=6:00:00` and `needs_clone=True`.
- The default perimeter egress of `k8s/devops/networkpolicy.yaml` allows public HTTPS 443, so the pod reaches `github.com` for the clone and the token exchange.
- The image configures the `gh auth git-credential` helper system-wide (`Dockerfile`), so a git child clones with the `GH_TOKEN` of the process.
- `k8s/devops/admissionpolicy-workflowtemplate.yaml` requires `activeDeadlineSeconds`, `podGC` and `ttlStrategy` only, so an init container passes it.
- The token of the init container outlives the run: the init container starts before the main container and both count inside the same `activeDeadlineSeconds: 3600`, so a token minted in the init container expires after the deadline.
- #8467 has merged: both ConfigMaps hold `roadmap.resolve.repos: []` today, so this change removes an empty key.

## Existing Tool Considered

The alternatives check of 2026-12-07 records the verdict `none`: its 5 searches found no open, maintained tool or library that covers the need. The change is own code on the tools that the project already uses: Argo Workflows `initContainers` and `emptyDir` volumes, `git clone --depth 1` through `src/devops_cli/git/operations.py`, and GitHub App installation tokens with `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` (ADR 0059).

Cost to build: about 1M tokens and half a working day, the figure of the issue. Cost to keep: the fan-out, the clone and the token file are three short helpers on interfaces that already exist, so the upkeep is the review of a change of those interfaces.

Internal code that the change deletes: the setting `roadmap.resolve.repos` with its two ConfigMap keys and its variable entry, the render line `resolve["repos"] = list(repos)`, the row `split` of `MODEL_ROWS`, `_run_split_adapter`, and the `run_split` import of `src/devops_cli/roadmap/run.py`.

## Workflow

- Pending a person: merge the pull request, so that the next release and its Renovate tag move in `dan-petty/homelab` let Argo CD sync the new WorkflowTemplate and the two ConfigMaps. The Application `devops` reads `k8s/devops` at a release tag, not at `main`. SECURITY.md Agent Steps leaves the release steps with a person.
- Pending an agent: run `kubectl get cronworkflow -n devops roadmap-resolve roadmap-split -o custom-columns=NAME:.metadata.name,OK:.status.succeeded` at the first scheduled run after the release, and post the `OK` column of both rows in one comment on the issue.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), because the change alters paths under `src/`.

## Dependencies

None. #8629 changes `split_cmd` and the split WorkflowTemplate. #8467 has merged, and this change removes the empty key that it set. #7280 later replaces the init container of item 4. Step 5 removes the job series that #8382 reads, so the sub-issue #8886 takes the split alert. ADR 0058 lets one pull request close related items that change the same files.

## Acceptance Criteria

- After the release reaches the cluster, each of `roadmap-resolve` and `roadmap-split` shows 1 or more in the `OK` column of `kubectl get cronworkflow -n devops roadmap-resolve roadmap-split -o custom-columns=NAME:.metadata.name,OK:.status.succeeded`.
