# Tasks

## 1. Behavior: the strict read of the pause

- [ ] 1.1 Add the failing tests of `read_pause_for_scheduled_run()` to `tests/roadmap/test_roadmap_pause.py`: a pause in force gives its end time, `(None, -2)` and an ended pause give no pause, no tier and a failed read raise `SharedStateUnavailableError` with exit status 75 and a message that names `roadmap.state`. Use the `roadmap_state_valkey` fixture for the fake tier and a tier over the disconnected `valkey_server` for the failed read.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_pause.py`
- [ ] 1.2 Implement `read_pause_for_scheduled_run()` in `src/devops_cli/roadmap/pause.py` with `get_with_ttl()`, the shared parse helper that `read_maintenance_pause()` also uses, and the new `MESSAGES.serve.pause_unread` in `src/devops_cli/lang/en/messages.py`; export the function in `__all__`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_pause.py`

## 2. Behavior: the option on the eight commands

- [ ] 2.1 Add the failing tests of the option to a new `tests/commands/test_roadmap_pause_skip.py`: each of the eight commands with `--skip-if-paused` against a fake tier that holds a future `roadmap:pause` exits 0, prints the end time, sends 0 GitHub requests and makes 0 model calls; the same commands without the option reach their normal work; with `(None, -2)` they do their work; with no tier and with a failed read they exit 75 with an error that names `roadmap.state`. Add a test that `HELP.roadmap.pause` and `HELP.roadmap.resume` name `--skip-if-paused`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_pause_skip.py`
- [ ] 2.2 Implement `SkipIfPausedOption` and `_skip_scheduled_run_if_paused()` in `src/devops_cli/commands/roadmap_shared.py`, with the new `HELP.roadmap.skip_if_paused` and `MESSAGES.roadmap.scheduled_run_paused`; the guard prints the end time with `format_utc_iso()` and raises `typer.Exit(0)`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_pause_skip.py`
- [ ] 2.3 Add the option and the guard to `resolve_cmd` and `split_cmd` in `src/devops_cli/commands/roadmap_jobs.py`, after the `--dry-run` branch and before the work.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_pause_skip.py tests/roadmap/test_roadmap_resolve.py tests/commands/test_roadmap_split.py`
- [ ] 2.4 Add the option and the guard to `docs_audit_cmd` in `src/devops_cli/commands/roadmap_step_docs_audit.py` and to `pages_health_cmd` in `src/devops_cli/commands/roadmap_step_pages_health.py`, after the `--dry-run` branch and outside the `try` that maps a `DevOpsCLIError` to exit 1, so the exit 75 reaches the wrapper.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_pause_skip.py tests/commands/test_roadmap_step_docs_audit.py tests/commands/test_roadmap_step_pages_health.py tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/roadmap/steps/test_roadmap_step_pages_health.py`
- [ ] 2.5 Add the option to `usage_errors_cmd` in `src/devops_cli/commands/roadmap_step_usage_errors.py`, to `grade_check_cmd` in `src/devops_cli/commands/roadmap_step_grade_check.py` (the guard runs after the `--dry-run` branch and before the `try` that maps an error to exit 1, so it runs before `run_grade_check()` reads Loki, writes to GitHub or calls the intake model) and to `brain_daily_cmd` in `src/devops_cli/commands/roadmap_brain.py`, which passes it to `_execute_brain_task()`; the guard runs after that function's `--dry-run` branch and before `open_brain_tiers()`.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_pause_skip.py tests/commands/test_roadmap_step_usage_errors.py tests/commands/test_roadmap_step_grade_check.py tests/roadmap/steps/test_roadmap_step_grade_check.py tests/commands/test_roadmap_brain.py tests/roadmap/test_roadmap_brain_daily.py`
- [ ] 2.6 Add the option to `due_cmd` in `src/devops_cli/commands/roadmap_review.py` (`devops roadmap review due`); the guard runs after the `--dry-run` branch and before the `if window:` branch, so it runs before `collect_due_reviews()` reads GitHub and before `execute_due_review()` calls a model, and outside any `try` that maps an error to exit 1.
  Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_pause_skip.py tests/commands/test_roadmap_review.py tests/roadmap/project_review/test_review_due.py`
- [ ] 2.7 Name the option in `HELP.roadmap.pause` and `HELP.roadmap.resume` in `src/devops_cli/lang/en/help.py`, so the help says that a scheduled run stops while the pause is in force when it passes `--skip-if-paused`.
  Verification: `$ COLUMNS=200 uv run devops roadmap pause --help | grep -e '--skip-if-paused'`
- [ ] 2.8 Regenerate the command reference after the new option and the new messages.
  Verification: `$ uv run devops docs generate`

## 3. Manifests: the seven scheduled WorkflowTemplates

- [ ] 3.1 Add `--skip-if-paused` to the command args of `k8s/devops/workflowtemplate-roadmap-resolve.yaml`, `workflowtemplate-roadmap-split.yaml`, `workflowtemplate-roadmap-docs.yaml` (the `run-step` template, which serves both docs-audit and pages-health), `workflowtemplate-roadmap-brain.yaml`, `workflowtemplate-roadmap-usage-errors.yaml`, `workflowtemplate-grade-check.yaml` and the `due-review` template of `workflowtemplate-project-review.yaml`.
  Verification: `$ ! git grep -L -e '--skip-if-paused' -- k8s/devops/workflowtemplate-roadmap-resolve.yaml k8s/devops/workflowtemplate-roadmap-split.yaml k8s/devops/workflowtemplate-roadmap-docs.yaml k8s/devops/workflowtemplate-roadmap-brain.yaml k8s/devops/workflowtemplate-roadmap-usage-errors.yaml k8s/devops/workflowtemplate-grade-check.yaml k8s/devops/workflowtemplate-project-review.yaml`
- [ ] 3.2 Give the pods of `roadmap-resolve`, `roadmap-split`, `roadmap-docs`, `roadmap-usage-errors`, `grade-check` and `project-review` the label `valkey-client: "true"` in `spec.podMetadata.labels` and in the labels of the template that runs the command, as `workflowtemplate-roadmap-brain.yaml` does; in `workflowtemplate-project-review.yaml` only in the labels of the `due-review` template; `roadmap-brain` keeps its label.
  Verification: `$ ! git grep -L -e 'valkey-client: "true"' -- k8s/devops/workflowtemplate-roadmap-resolve.yaml k8s/devops/workflowtemplate-roadmap-split.yaml k8s/devops/workflowtemplate-roadmap-docs.yaml k8s/devops/workflowtemplate-roadmap-brain.yaml k8s/devops/workflowtemplate-roadmap-usage-errors.yaml k8s/devops/workflowtemplate-grade-check.yaml k8s/devops/workflowtemplate-project-review.yaml`
- [ ] 3.3 Set `DEVOPS_CLI_ROADMAP_STATE_USER: agent` and `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` from key `agent` of Secret `valkey-roadmap-auth` in the containers of the six templates that run the paused commands (in `project-review`, the container of `due-review`), and update the header comment of each of the six files (`workflowtemplate-grade-check.yaml` has none, so add one). Give `due-review` and the `grade-check` template the `retryStrategy` of the other templates: limit 3 on `asInt(lastRetry.exitCode) == 75`.
  Verification: `$ ! git grep -L -e 'DEVOPS_CLI_ROADMAP_STATE_USER' -- k8s/devops/workflowtemplate-roadmap-resolve.yaml k8s/devops/workflowtemplate-roadmap-split.yaml k8s/devops/workflowtemplate-roadmap-docs.yaml k8s/devops/workflowtemplate-roadmap-brain.yaml k8s/devops/workflowtemplate-roadmap-usage-errors.yaml k8s/devops/workflowtemplate-grade-check.yaml k8s/devops/workflowtemplate-project-review.yaml`
- [ ] 3.4 Update the split template assertions of `tests/commands/k8s/test_k8s_devops_stack.py` to the new args, the pod labels (the four labels that the test compares with an exact mapping at `spec["podMetadata"]["labels"]`, and `valkey-client: "true"`), the state user and the third secret key. The tests of the other changed templates assert none of these fields, so the change adds no new manifest value test.
  Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py`
- [ ] 3.5 Run the manifest validators of the repository over the changed folder.
  Verification: `$ uv run devops k8s lint k8s/devops`
- [ ] 3.6 Run the manual hooks that read the workflow objects.
  Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [ ] 3.7 Run the linter of the manifests.
  Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [ ] 3.8 Run the Argo lint of the workflow objects.
  Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`

## 4. Manifests: the ACL of the store and its record

- [ ] 4.1 Give `agent` and `brain` the read selector `%R~roadmap:pause` in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` (`src/devops_cli/k8s/cluster_secrets.py`), update the comment above it, and update the expected lines of `tests/k8s/test_cluster_secret_plan.py`.
  Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_plan.py`
- [ ] 4.2 Add the `agent_reads_the_pause` scenario to `tests/support/valkey_acl_scenarios.py`: it writes the key as `router`, reads the value and the TTL as `agent`, is refused `SET roadmap:pause x` as `agent`, and deletes the key as `router`; add it to `ACL_SCENARIOS`, its replayed test and its `EXPECTED` entry in `tests/valkey/test_roadmap_state_acl_contract.py`, then record the ACL exchanges again from a new, empty `valkey-server` that loads the new aclfile, following the steps of the docstring of `tests/support/valkey_recording.py` for the ACL server (write `acl_file()` as `users.acl`, start the server with `--aclfile` on loopback port 6391, then stop it).
  Verification: `$ uv run pytest -m record tests/security/test_scanner_record.py -k "valkey and acl"`
- [ ] 4.3 Replay the new record offline.
  Verification: `$ uv run pytest -n 4 tests/valkey/test_roadmap_state_acl_contract.py`
- [ ] 4.4 Confirm that the line of `agent` in the template holds the read selector.
  Verification: `$ git grep -n -e 'user agent on .*%R~roadmap:pause' -- src/devops_cli/k8s/cluster_secrets.py`

## 5. Data: the ACL push before the merge

- [ ] 5.1 Plan the push with the same `--rotate` option and read the state of each key; `users.acl` reads `would rotate`, and no line holds a value.
  Verification: `$ uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --plan --rotate`
- [ ] 5.2 Push the changed ACL with `--rotate`, because `users.acl` is a derived row whose live value differs and no typed value is involved.
  Verification: `$ uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --rotate`
- [ ] 5.3 Confirm that a new plan reads `unchanged` for each key.
  Verification: `$ uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --plan`
- [ ] 5.4 Wait for the rollout of the store, which reads the aclfile only at its start.
  Verification: `$ kubectl -n devops rollout status deployment/valkey-roadmap`
- [ ] 5.5 Wait for the rollout of the Service pod, which reads its password at its start.
  Verification: `$ kubectl -n devops rollout status deployment/roadmap-service`

## 6. Documents

- [ ] 6.1 Name the seven scheduled WorkflowTemplates as clients in the valkey-roadmap section of `docs/CLUSTER.md` (the introduction, **Users**, **A client** and **Network**), in the valkey-roadmap paragraph of `k8s/README.md` (it says "Two pods are clients") and in its Cluster Secrets entry for `devops/valkey-roadmap-auth` (about line 365: the readers of key `agent` are the six templates `roadmap-resolve`, `roadmap-split`, `roadmap-docs`, `roadmap-usage-errors`, `grade-check` and `project-review`, and `roadmap-brain` keeps key `brain`; write "read key `agent`" for the six), and in the `state` comment of `k8s/devops/configmap.yaml`, with the pause option and the users `agent` and `brain`. In the **Users** paragraph of `docs/CLUSTER.md`, the sentence "`agent` reads the same keys with read commands only, and writes no key" gains the read of `roadmap:pause`: write "`agent` reads the same keys and the key `roadmap:pause` with read commands only, and writes no key". In the **A client** paragraph, the sentence "while `agent` gets no password" stays true for the container `agent` of the two CronJobs, but it now reads as the user `agent`, which six templates use with a password. Write "while the container `agent` gets no password", and add one sentence that names the six templates, the user `agent` and the key `agent` of Secret `valkey-roadmap-auth`. Correct the two texts that list the pods with the label or the pods that hold the variable: the comment above `valkey-roadmap-client-egress` in `k8s/devops/networkpolicy.yaml` and the `state` comment of `k8s/devops/configmap-sandbox.yaml` ("Only the Service pod has that variable"). Edit the four paragraphs of `docs/CLUSTER.md` that give the command line of a changed template: grade-check (`devops roadmap step grade-check --all --confirm`), project-review (`devops roadmap review due --run`), Question resolver (`devops roadmap resolve --plan`) and roadmap-split (`devops roadmap split --plan --limit 2`). Each gets `--skip-if-paused` in its command line, the label `valkey-client: "true"` and the key `agent` of Secret `valkey-roadmap-auth` with the user `agent`. The roadmap-split paragraph says that the Workflow mounts `DEVOPS_CLI_AI_API_KEY` and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` only: remove the word `only` and add the key `agent`. In `docs/roadmap/job-success.md`, add a bullet to the list "Some attempts write no line:" for a scheduled run of a step that passes `--skip-if-paused` while a pause is in force: it exits 0 before it does any work, so it writes no line and the grade does not count it. Add the same skip case to the rows `grade_check`, `docs_audit` and `pages_health` of the table, next to "mode `off` writes no line".
  Verification: `$ uv run python -c "import sys; from pathlib import Path; q=chr(96); r=lambda f: Path(f).read_text(); need={'docs/CLUSTER.md':['--skip-if-paused','roadmap:pause','while the container '+q+'agent'+q+' gets no password','agent'+q+' reads the same keys and the key '+q+'roadmap:pause'],'k8s/README.md':['roadmap:pause','read key '+q+'agent'+q],'k8s/devops/networkpolicy.yaml':['roadmap:pause'],'k8s/devops/configmap-sandbox.yaml':['roadmap:pause'],'k8s/devops/configmap.yaml':['roadmap:pause'],'docs/roadmap/job-success.md':['--skip-if-paused']}; gone={'docs/CLUSTER.md':['while '+q+'agent'+q+' gets no password','APP_PRIVATE_KEY'+q+' only','is the second client'],'k8s/README.md':['Two pods are clients'],'k8s/devops/networkpolicy.yaml':['stage/runner Jobs and roadmap-brain)'],'k8s/devops/configmap-sandbox.yaml':['Only the Service pod has']}; bad=[f+' lacks '+s for f,l in need.items() for s in l if s not in r(f)]+[f+' keeps '+s for f,l in gone.items() for s in l if s in r(f)]; bad+=['docs/CLUSTER.md count'] if r('docs/CLUSTER.md').count('--skip-if-paused')<5 else []; print(bad); sys.exit(1 if bad else 0)"`
- [ ] 6.2 Check the documents against the live command tree and the paths.
  Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: take the release steps, so the new image and the new WorkflowTemplates deploy.
- Pending a person: set a 10-minute maintenance pause with `devops roadmap pause --until <UTC time>` from a process that sends the user `router`, and comment its end time on the item.
- Pending an agent: from 1 minute to 24 hours after the release, run `argo -n devops submit --from cronwf/roadmap-resolve` with no pause in force, and post in one comment that `argo -n devops logs` shows no pause-check error and that the step did not exit 75.
- Pending an agent: from 1 to 9 minutes after the person set the 10-minute pause, run `argo -n devops submit --from cronwf/roadmap-resolve`, and post in one comment that the Workflow ended `Succeeded` in less than 60 s and that its log names the pause end time.
- The Service submit path of #6594 keeps its own gate in #7820, which this change does not cover.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
