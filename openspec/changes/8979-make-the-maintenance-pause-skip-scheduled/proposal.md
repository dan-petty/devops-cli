# Proposal

## Why

The maintenance pause of `devops roadmap pause` gates only the Jobs that the Service starts in a poll round: `is_service_poll_paused()` returns `False` when the thread is not in `service_poll_context` (`src/devops_cli/roadmap/pause.py:124-130`), and only the Service enters that context (`src/devops_cli/server/service.py:728`). Six CronWorkflows in namespace `devops` now start roadmap pods on their own schedule, and none of their templates reads the pause key: `git grep -n -i -E 'pause|suspend' -- 'k8s/devops/cronworkflow-*.yaml' 'k8s/devops/workflowtemplate-roadmap-*.yaml'` finds no line. A scheduled `roadmap resolve --plan` answers questions with a model (`src/devops_cli/roadmap/resolve_answer.py:649`), so a maintenance window is not free of model calls (#8979).

## What Changes

- Add a strict read of `roadmap:pause` to `src/devops_cli/roadmap/pause.py`. It reads the key with `get_with_ttl()`, gives the end time of a pause in force, and gives no pause for a missing key. It raises `SharedStateUnavailableError` (exit 75, the message names `roadmap.state`) when the process holds no `roadmap.state` tier or the read gives no reply. `read_maintenance_pause()` keeps its soft read for the Service gate.
- Add the option `--skip-if-paused` to `roadmap resolve`, `roadmap split`, `roadmap step docs-audit`, `roadmap step pages-health`, `roadmap step usage-errors` and `roadmap brain daily`. With the option, a command reads the pause before it sends a GitHub request or calls a model; while a pause is in force it prints the end time and exits 0, so the Argo step ends `Succeeded`. A command without the option runs as it does today, so a manual run stays unblocked.
- Pass `--skip-if-paused` in the five WorkflowTemplates that a CronWorkflow starts: `roadmap-resolve`, `roadmap-split`, `roadmap-docs`, `roadmap-brain` and `roadmap-usage-errors`. Give the four that lack it the pod label `valkey-client: "true"`, `DEVOPS_CLI_ROADMAP_STATE_USER: agent` and `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` from key `agent` of Secret `valkey-roadmap-auth`; `roadmap-brain` keeps the label, the user `brain` and key `brain`. The existing NetworkPolicy `valkey-roadmap-client-egress` selects the label and gives TCP 6379 to the store, so the change adds no NetworkPolicy.
- Give the users `agent` and `brain` the read pattern `%R~roadmap:pause` in `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` (`src/devops_cli/k8s/cluster_secrets.py`), and record the ACL contract again, because the record holds the SHA-256 of the template.
- Name the option in the help of `devops roadmap pause` and `devops roadmap resume`, name the five scheduled templates as clients in `docs/CLUSTER.md`, `k8s/README.md` and the `state` comment of `k8s/devops/configmap.yaml`, and regenerate the command documents.
- Push the changed `users.acl` with `devops k8s push-secrets` before the merge, because Valkey reads the aclfile only at its start.

## Capabilities

### New Capabilities

- `roadmap-maintenance-pause`: the maintenance pause of `valkey-roadmap` as a gate over the runs that a schedule starts: the strict read of `roadmap:pause`, the opt-in option of the six scheduled commands, and the wiring of the five scheduled WorkflowTemplates to the store.

### Modified Capabilities

- `roadmap-state/store`: the users `agent` and `brain` read the maintenance pause key, so a scheduled pod reads the pause as its own user.
- `roadmap-split-schedule`: the args and the secret keys of `WorkflowTemplate/roadmap-split` gain the pause option, the state user and the state password.

## Impact

- Behavior: `src/devops_cli/roadmap/pause.py`, `src/devops_cli/commands/roadmap_shared.py`, `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/commands/roadmap_brain.py`, `src/devops_cli/commands/roadmap_step_docs_audit.py`, `src/devops_cli/commands/roadmap_step_pages_health.py`, `src/devops_cli/commands/roadmap_step_usage_errors.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`.
- Cluster: `src/devops_cli/k8s/cluster_secrets.py`, `k8s/devops/workflowtemplate-roadmap-{resolve,split,docs,brain,usage-errors}.yaml`, `k8s/devops/configmap.yaml`, and a push of `devops/valkey-roadmap-auth` that restarts `deployment/valkey-roadmap` and `deployment/roadmap-service`.
- Tests: `tests/roadmap/test_roadmap_pause.py`, a new `tests/commands/test_roadmap_pause_skip.py`, `tests/k8s/test_cluster_secret_plan.py`, `tests/support/valkey_acl_scenarios.py`, `tests/valkey/test_roadmap_state_acl_contract.py` and the record `tests/fixtures/valkey/recorded_acl_exchanges.json`.
- Documents: `docs/CLUSTER.md`, `k8s/README.md`, and the generated `docs/commands/`.
- No new dependency, no new state and no new key: the pause key, its TTL and `devops roadmap resume` stay as #7454 left them.

## Feasibility

The premise was confirmed against the branch, which holds the default branch `52ec4ab29` plus the scaffold commit of this change (`2992cb4b9`), with these commands of the plan run.

- `git grep -n -i -E 'pause|suspend' -- 'k8s/devops/cronworkflow-*.yaml' 'k8s/devops/workflowtemplate-roadmap-*.yaml'` exits 1 with no line: no scheduled manifest reads the pause.
- `git grep -n service_poll_context -- src/` prints `src/devops_cli/roadmap/pause.py` and `src/devops_cli/server/service.py:728` only, so a scheduled pod is never in a poll round.
- `git grep -n 'schedules' -A3 k8s/devops/cronworkflow-*.yaml` gives the six schedules: `roadmap-resolve` `15 */4 * * *`, `roadmap-split` `30 */6 * * *`, `roadmap-docs-audit` `0 4 * * 0`, `roadmap-pages-health` `0 5 * * *`, `roadmap-usage-errors` `30 5 * * *` and `brain-daily` `30 2 * * *`. The issue names five; the refine of the issue adds `roadmap-usage-errors`, and this change covers all six.
- `git grep -L 'valkey-client: "true"' -- 'k8s/devops/workflowtemplate-roadmap-*.yaml'` prints five files of the six in the glob: `workflowtemplate-roadmap-resolve.yaml`, `-split`, `-docs`, `-usage-errors` and `-funnel`. `workflowtemplate-roadmap-brain.yaml` holds the label already. Four of the five are scheduled and get the label; `workflowtemplate-roadmap-funnel.yaml` is the fifth. No CronWorkflow starts `roadmap-funnel` (`git grep -n 'roadmap-funnel' -- k8s/devops/cronworkflow-*.yaml` prints nothing) and it runs `roadmap eval funnel` (`workflowtemplate-roadmap-funnel.yaml:55-63`), so it reads no pause and keeps no label. The checks of this change name the five scheduled files, not the glob, so the acceptance criterion of the issue narrows from "the glob prints no file" to "the five scheduled files hold the label".
- `src/devops_cli/k8s/cluster_secrets.py:94-95` gives `brain` the pattern `~roadmap:v1:brain-*` and `agent` the pattern `%R~roadmap:v1:brain-*`, and neither holds `roadmap:pause`; `src/devops_cli/valkey/cache.py:135-146` returns `None` for a failed read and `(None, -2)` for a missing key, so a strict read can tell the two apart.
- `git grep -n 'valkey-client: "true"' -- k8s/devops/networkpolicy.yaml` gives `valkey-roadmap-client-egress` at `k8s/devops/networkpolicy.yaml:161`, which admits egress to the store on TCP 6379 for each pod with the label: the label is the whole change, and no policy is added.
- `git grep -n 'user agent on' -- tests/k8s/test_cluster_secret_plan.py` prints `tests/k8s/test_cluster_secret_plan.py:855`, and `tests/valkey/test_roadmap_state_acl_contract.py:68-75` fails when the record's `acl_template_sha256` differs from the template, so the ACL change needs the record again from a real `valkey-server` (`tests/support/valkey_recording.py:43-53`).
- The dependency of the issue is met: `openspec/changes/archive/` holds the archived changes of #8884 and #8889, which change the same WorkflowTemplates, so this change builds on them. The Service submit path of #7820 is a different path that does not exist yet, and it is not part of this change.
- `uv sync --all-groups --all-extras` completes, and `kubectl`, `kubeconform`, `kube-linter` and `argo` are on `PATH`, so `uv run devops k8s lint k8s/devops` and the manual hooks can run. `valkey-server` is not on `PATH`; the re-record starts a new empty server as `tests/support/valkey_recording.py:43-49` tells.

The change fits one pull request.

## Existing Tool Considered

Argo Workflows (`https://github.com/argoproj/argo-workflows`), verdict `in-use`: it already starts and retries the six scheduled runs, and its own knobs do not cover the need. `spec.suspend` holds no end time and needs a git or live config change for each window, and `when` sees only Argo variables, not a Valkey key (`https://argo-workflows.readthedocs.io/en/latest/cron-workflows/`). Kueue `ClusterQueue` was already rejected by the design of #7454.

The own code costs about 50k tokens and half a day: one read function of about 20 lines, one option alias, one guard of about 10 lines, six call sites, five manifests, one ACL pattern and one record again. The change deletes no internal code; `read_maintenance_pause()` stays the soft read of the Service gate, which a store outage must not stop.
