# Proposal

## Why

Issue #9286. Each runner Job of the rows `infra-plan` and `infra-apply` fails in its first container. CronJob `devops-cli-runner` runs the init containers `prepare` and `agent` and the container `publish` (#3700, ADR 0061), and `build_job` adds `--phase <phase> --work /run/roadmap` to the args of each container (`build_job` in `src/devops_cli/k8s/cluster_job.py:294`). `devops roadmap step infra-plan` and `devops roadmap step infra-apply` take no `--phase` (`src/devops_cli/commands/roadmap_step_infra_plan.py:15-24`, `src/devops_cli/commands/roadmap_step_infra_apply.py:15-24`), so `prepare` exits 2 with `No such option: --phase` and the Job fails before `agent` starts. #9270 fixed docs-audit only. This item holds the infra part.

A `--phase` option alone does not fix the rows. The plan (`run_plan`, `src/devops_cli/infra/plan.py:593-668`) and the apply (`src/devops_cli/infra/apply.py:547`) need a local checkout of the infra repository (`resolve_target`, `src/devops_cli/infra/onboard.py:105-122`), the Ansible tool and an SSH key from `ssh.key_dir`. No container of the runner CronJob mounts an SSH key, and the admission policy `roadmap-service-jobs` admits no such volume or mount (`k8s/devops/roadmap-service/admissionpolicy.yaml:184-196`, `:229-245`).

## What Changes

- `devops roadmap step infra-plan` and `devops roadmap step infra-apply` get `--phase prepare|agent|publish` and `--work <folder>`. `--phase` has no value `all`. With no `--phase`, one process runs the plan or apply on the configured local checkout of the infra repository (`resolve_target`, which fetches `origin` there) and posts the comment, as it does now. That form makes no clone. Only `prepare` clones, into `work/infra`.
- Each step splits into three phases:
  - `prepare` holds the App key. It clones the infra repository at the ref or commit that the command names, which may be a branch, a pull request head or a commit SHA, into `work/infra` of the run folder. It resolves the commit and, for an apply, the origin hold, and writes them to `work/infra-state.json`. It runs no playbook.
  - `agent` holds the SSH key and the model key, and no App key. It refuses to start with the App key or a GitHub token in its environment. It runs the plan, and for `infra-apply` the apply, on the clone with the SSH key and no GitHub request. It writes the plan, the commit that it read and, for an apply, the report and its counts to `out/`.
  - `publish` holds the App key. It reads the output as data with a size limit, posts or updates the marked comment, creates or updates the apply failure issue as one run does, and writes the `infra_apply` result line.
- `run_plan` and `apply_saved_plan` take the prepared commit and origin hold, so the `agent` phase exports the commit and applies it with no fetch of `origin`.
- The runner pod of an infra row gets the SSH egress. Policy `infra-ssh-egress` (`k8s/devops/networkpolicy-infra.yaml`) selects the pod label `app.kubernetes.io/component: infra`, which the runner pod of an infra row does not carry (it carries `roadmap-infra-plan` or `roadmap-infra-apply`), and the default perimeter allows no TCP 22. `runner_job` sets the pod label `roadmap.devops-cli/egress: infra-ssh` on the infra rows only, a new NetworkPolicy `runner-infra-ssh-egress` selects that label alone, and the admission policy admits it only on those rows.
- The runner CronJob reuses Secret `devops/infra-ssh-key`, which the infra-drift Workflow already mounts, and mounts it read-only at `/home/devops/.ssh` in `agent` only. It sets `ANSIBLE_SSH_PRIVATE_KEY_FILE` on `agent` only. The infra commands read that variable before `ssh.key_dir`. The Secret is optional, so another runner row starts when the Secret is absent.
- The admission policy admits the Secret volume and the `agent` mount, and refuses them on `prepare` and `publish`. It admits the `ANSIBLE_SSH_PRIVATE_KEY_FILE` plain value only on `agent`, at the mounted path.
- The statement that only the docs-audit runner Job writes a result line becomes false when the `publish` phase writes the `infra_apply` line. The change corrects it in the spec delta, `docs/roadmap/job-success.md` and the comment above `RESULT_LINE_SELECTOR`.
- The change adds options to commands and changes a manifest and a policy, which a consumer observes, so it has a spec delta.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `infra-plan`: ADDED requirements for the phase options and for the split of the clone, the plan and the comment. MODIFIED requirement "The plan runs the playbook in check mode", with scenarios for the key of `ANSIBLE_SSH_PRIVATE_KEY_FILE` and the key of `ssh.key_dir`.
- `infra-status`: MODIFIED requirement "The SSH check", for the same key source.
- `infra-drift`: MODIFIED requirement "Drift egress is SSH to node CIDRs only", so `infra-ssh-egress` names the drift pods and `runner-infra-ssh-egress` names the runner pods of the infra rows.
- `infra-apply`: ADDED requirements for the phase options and for the split of the clone, the plan, the apply, the comment and the `infra_apply` result line. MODIFIED requirements "Origin holds the commit of the plan", "Each apply writes an audit record" and "Emit one infra_apply result line per apply", so each says which phase does the check, the record and the line in the phased form, and that `apply_saved_plan` keeps them in the CLI form and the one-run form.
- `roadmap-stage/job`: MODIFIED requirement "The grades and the counter read the stage Jobs", so its scenario names the `infra_apply` line from `publish`.
- `roadmap-implement-runner`: MODIFIED requirements "The policy pins the secrets, the volumes and the host of a Job of the Service" and "The policy keeps the three containers of a runner Job apart", so the infra SSH key Secret is admitted in `agent` only. ADDED requirements for the Secret mount, the policy rules for the volume and the key path, and the SSH egress of the pod of an infra row. The live requirements "The runner Job knows it is a runner and holds a home volume" and "The policy pins the phase and the environment of the three containers" stay true and have no delta (design decision 12).

## Impact

- Code: `src/devops_cli/commands/roadmap_step_infra_plan.py`, `src/devops_cli/commands/roadmap_step_infra_apply.py`, `src/devops_cli/roadmap/steps/infra_plan.py`, `src/devops_cli/roadmap/steps/infra_apply.py`, `src/devops_cli/infra/plan.py`, `src/devops_cli/infra/apply.py`, `src/devops_cli/infra/repo_tree.py`, `src/devops_cli/infra/status.py`, `src/devops_cli/infra/node_run.py`, `src/devops_cli/crypto/ssh_keys.py` or a new infra key helper, `src/devops_cli/roadmap/phases/names.py`, `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/k8s/cluster_secrets.py` (a comment), `src/devops_cli/config/env.py` (the text of the credential `infra.ssh_private_key`), `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, and the comment in `src/devops_cli/roadmap/job_grade_report.py`.
- Manifests: `k8s/devops/cronjob-runner.yaml`, `k8s/devops/networkpolicy-infra.yaml` (with its header comment) and `k8s/devops/roadmap-service/admissionpolicy.yaml`.
- Documents: `docs/roadmap/job-success.md`, `docs/ROUTINE_TASKS.md`, `SECURITY.md`, `docs/CLUSTER.md`, `k8s/README.md`, and the generated `docs/commands/roadmap.md` and `docs/ENV_VARS.md`.
- Tests: `tests/roadmap/test_runner_unit_args.py`, new `tests/commands/test_roadmap_step_infra_plan.py` and `tests/commands/test_roadmap_step_infra_apply.py`, `tests/roadmap/steps/test_roadmap_step_infra_plan.py`, `tests/roadmap/steps/test_roadmap_step_infra_apply.py`, `tests/infra/test_plan.py`, `tests/infra/test_apply.py`, `tests/infra/test_repo_tree.py`, new `tests/infra/test_keys.py`, `tests/infra/test_status.py`, `tests/infra/test_nodes.py` and `tests/k8s/test_k8s_cluster_job.py`.
- A person stores the infra SSH private key in the keyring when it is absent. An agent pushes Secret `devops/infra-ssh-key` with `devops k8s push-secrets`, as the infra-drift Workflow already requires.

## Feasibility

- Read at the branch base: `build_job` in `src/devops_cli/k8s/cluster_job.py:294` adds `--phase` and `--work` to each container. `src/devops_cli/commands/roadmap_step_infra_plan.py:15-24` and `src/devops_cli/commands/roadmap_step_infra_apply.py:15-24` declare no such options.
- Command output, 2026-12-12: `uv run devops roadmap step infra-plan --repo example/infra --pull 1 --head main --phase prepare --work /tmp/run` exits 2 with `No such option: --phase (Possible options: --head)`. `uv run devops roadmap step infra-apply --repo example/infra --pull 1 --commit deadbeef --phase prepare --work /tmp/run` exits 2 with `No such option: --phase`.
- `run_plan` calls `export_commit` (`src/devops_cli/infra/plan.py:615`), which fetches `origin` (`src/devops_cli/infra/repo_tree.py:145`). `apply_saved_plan` calls `check_commit`, which calls `origin_holds` and fetches `origin` (`src/devops_cli/infra/apply.py:261`). Both pass `find_newest_key(settings.ssh.key_dir, ...)` to the run (`plan.py:668`, `apply.py:547`).
- The webhook passes a commit SHA as `--head` and as `--commit` (`src/devops_cli/server/routes/webhooks.py:210` for the head SHA, `:228` and `:238` for the merge commit SHA). `export_commit` treats a non-pull ref as a branch name (`src/devops_cli/infra/repo_tree.py:74-87`, `:237-257`), so the one-run form and the phase form must resolve a SHA as a commit.
- The runner CronJob has no SSH key volume and no `ANSIBLE_SSH_PRIVATE_KEY_FILE` (`k8s/devops/cronjob-runner.yaml:1-420`). The admission policy admits only the emptyDir and config volumes and the App, model and Valkey password keys (`k8s/devops/roadmap-service/admissionpolicy.yaml:184-196`, `:229-245`).
- Secret `devops/infra-ssh-key`, key `id_ed25519`, already exists for the infra-drift Workflow, which mounts it at `/secrets/ssh` and sets `ANSIBLE_SSH_PRIVATE_KEY_FILE` (`k8s/devops/workflowtemplate-infra-drift.yaml:86`, `:120`; `docs/CLUSTER.md:332`; `k8s/README.md:368`). The infra code reads `ssh.key_dir` and does not read that variable now.
- `infra.repos` is empty by default (`src/devops_cli/config/settings.py:2923-2926`), so no infra Job runs now. The first Job fails when an operator sets it.
- Host key checks stay on (`src/devops_cli/infra/ansible_facts.py:65-75`, `src/devops_cli/infra/apply.py:525-528`), and the `agent` pod has no `known_hosts` file for the nodes: the Secret holds only `id_ed25519`, and the rest of the home folder is an empty `emptyDir` (`k8s/devops/cronjob-runner.yaml:205-217`). The acceptance criteria of #9286 name the checkout and the SSH key, not the host keys. The design records the gap and the follow-up #9624; this change adds no `known_hosts` file and turns no host key check off.
- The apply health gate and the node steps run `kubectl` (`src/devops_cli/infra/nodes.py:359-434`), and no runner volume holds a kubeconfig. The acceptance criteria of #9286 name the checkout and the SSH key, not a kubeconfig. The design records the gap and the follow-up #9618; this change adds no kubeconfig.
- The premise holds. The change fits one pull request.

## Existing Tool Considered

- The alternatives check of 2026-12-12 in the issue body found no open tool that covers the need. It searched for a multi-container phased Job with SSH key isolation, an agent sandbox controller, the `kubernetes-sigs` agent-sandbox CRD, and GitHub Actions steps. It found no library for the phase split of one roadmap step; Atlantis and Argo Workflows automate plan and apply only. The change builds the phase split and the key mount itself.
- The written cost to build, keep and fix the phase routing is about 60k tokens and about 8 hours of elapsed time, as the refine of #9286 estimates.
- The change uses the project phase framework: `RunFolders`, `read_run_file`/`read_output` and `PhaseOutputError` (`src/devops_cli/roadmap/phases/files.py`), `require_agent_runner` (`src/devops_cli/roadmap/phases/guard.py`) and `deny_environment_reads` (`src/devops_cli/core/process_hardening.py`), and the existing `StagePhase` enum (`src/devops_cli/roadmap/phases/names.py`).
- Pydantic models write and validate the phase input and outputs with `extra="forbid"`. Click `make_context` parses the args of each container in the test, as the CLI does.
- The change deletes no internal code. In the phased form it moves the audit record, the metric and the `infra_apply` result line of an apply from `apply_saved_plan` (`record=False` in `agent`) to the `publish` phase, so one writer writes them in each form. `apply_saved_plan` keeps `record=True` by default, so the CLI form and the one-run form keep their record and line.
