# Design

## Context

See `proposal.md` - Why. The runner CronJob runs three containers on one run folder (#3700, ADR 0061). `build_job` gives each container the args of its row and `--phase <name> --work /run/roadmap` (`src/devops_cli/k8s/cluster_job.py:270-292`). The run folder is `state/`, `work/` and `out/` (`src/devops_cli/roadmap/phases/files.py`). The admission policy refuses any other shape and pins the volumes, the mounts and the plain env values (`k8s/devops/roadmap-service/admissionpolicy.yaml`).

The infra steps differ from docs-audit in three ways:

- `run_plan` fetches `origin` and exports the commit (`src/devops_cli/infra/plan.py:615`, `src/devops_cli/infra/repo_tree.py:135-153`). `apply_saved_plan` checks `origin` again (`src/devops_cli/infra/apply.py:261`) and exports the commit (`src/devops_cli/infra/apply.py:494`).
- Both read the SSH key with `find_newest_key(settings.ssh.key_dir, ...)` (`plan.py:668`, `apply.py:547`).
- The apply runs `kubectl` for the health gate and the node steps (`src/devops_cli/infra/nodes.py`).

Secret `devops/infra-ssh-key` and the managed credential `infra.ssh_private_key` already exist for the infra-drift Workflow (`k8s/devops/workflowtemplate-infra-drift.yaml:80-125`, `k8s/README.md:368`). That Workflow mounts the Secret at `/secrets/ssh` and sets `ANSIBLE_SSH_PRIVATE_KEY_FILE`, but the infra code reads only `ssh.key_dir`.

## Goals / Non-Goals

**Goals:**

- Each container of the `infra-plan` and `infra-apply` Jobs parses its args and has the checkout and the SSH key that its phase needs.
- The `agent` container holds the SSH key and no App key, as ADR 0061 requires.
- The phased run gives the result of one run.
- The `publish` phase writes the `infra_apply` result line that `RESULT_LINE_SELECTOR` reads.

**Non-Goals:**

- A kubeconfig for the apply health gate. No runner volume holds one today. The issue's acceptance criteria do not include it; follow-up #9618 covers it.
- A GitHub credential in `agent` for a private Ansible collection. The agent makes no GitHub request. A repository that pins such a collection needs its own decision (follow-up #9619).
- The infra-drift Workflow. The shared `run_plan` change makes its `ANSIBLE_SSH_PRIVATE_KEY_FILE` effective, but the Workflow is not part of this item.

## Decisions

1. **Reuse the shared runner CronJob.** `build_job` already gives each container its phase (`cluster_job.py:270-294`), and one template keeps the pod hardening, the egress and the telemetry in one place. A second template would duplicate those and need a second admission rule. Evidence: `k8s/devops/roadmap-service/admissionpolicy.yaml:85-95` pins the three containers of a runner Job, and `k8s/devops/networkpolicy*.yaml` selects the pod label.
2. **Reuse Secret `devops/infra-ssh-key`.** The Secret and the keyring entry already exist, and `devops k8s push-secrets` already writes them (`src/devops_cli/k8s/cluster_secrets.py:708`, `k8s/README.md:368`). The runner CronJob mounts the Secret at `/home/devops/.ssh` with `defaultMode: 0400` and `optional: true`, and sets `ANSIBLE_SSH_PRIVATE_KEY_FILE=/home/devops/.ssh/id_ed25519` on `agent` only. The optional flag keeps a docs-audit or fix-checks Job alive when the Secret is absent.
3. **The infra commands read `ANSIBLE_SSH_PRIVATE_KEY_FILE` first.** Add one helper in `src/devops_cli/infra/keys.py` (or `src/devops_cli/crypto/ssh_keys.py`) that returns the file of `ANSIBLE_SSH_PRIVATE_KEY_FILE` when it is set and is a file, else `find_newest_key(settings.ssh.key_dir, prefix=...)`. Use it in `run_plan`, `apply_saved_plan`, `status` and `node_run`. The onboarding key row (`src/devops_cli/infra/onboard.py:518`) keeps `find_newest_key`: it checks that `devops ssh` made a key on the workstation, its texts say "A devops ssh key of the prefix {prefix} exists" and name `ssh.key_dir`, and the live `infra-onboard` requirement "One row for each check" lists "the `devops ssh` key" as a cause of `missing`. A change to that row would make the row texts and that requirement false, and the plan has no `infra-onboard` delta. The helper makes the existing infra-drift Workflow env effective, and it gives the runner `agent` a key whose file name is `id_ed25519`, which `find_newest_key` does not match. Evidence: `src/devops_cli/crypto/ssh_keys.py:259-293` matches only `[prefix-]id_ed25519-YYYYMMDD`.
4. **`prepare` holds the App key and clones.** It clones the infra repository at the ref or commit that `--head`/`--commit` names into `work/infra` with a full clone, fetches the ref, checks the commit out detached, and writes `work/infra-state.json` with the repo, the ref as the plan records it and the commit. For `infra-apply` it also checks the origin hold and writes it. It runs no playbook. A full clone is necessary for `origin_holds` (`git merge-base --is-ancestor`) and for `git archive`.
5. **`prepare` resolves a SHA as a commit.** The webhook passes `pr.head.sha` and `merge_commit_sha` (`src/devops_cli/server/routes/webhooks.py:210`, `:236`). Add `resolve_ref`/`fetch_ref` to `src/devops_cli/infra/repo_tree.py` that accepts a branch, `pull/<n>/head` or a 40-hex commit. A commit is fetched with `git fetch origin <sha>` and verified with `git cat-file -e <sha>^{commit}`. `export_commit` and `prepare` use the same resolver, so the one-run form and the phased form handle the webhook input.
6. **`agent` holds the SSH key and the model key, and no App key.** It reads `work/infra-state.json`, calls `deny_environment_reads` and `require_agent_runner`, and runs `run_plan` with `commit=<sha>` and `apply_saved_plan` with the origin hold. Both use `export_tree` on the clone and make no fetch. The apply's `check_commit` is skipped in the phased form because `prepare` already checked the hold; the hold is an input of the agent. The CLI form and the one-run form keep `check_commit`, and the spec delta modifies the requirement "Origin holds the commit of the plan" to say so. The agent writes `out/infra-plan.json` or `out/infra-apply.json`.
7. **`publish` holds the App key and writes the result.** It reads the output with `read_output` and a new limit, validates the Pydantic model with `extra="forbid"`, and posts the comment, the failure issue and the `infra_apply` line. `apply_saved_plan` takes `record` with the default `True`, and `agent` passes `record=False`; `publish` calls `record_apply` with the report and the counts, so in each form the audit record, the metric and the line have one writer and the selector reads the line. The spec delta modifies the requirements "Each apply writes an audit record" and "Emit one infra_apply result line per apply" to say so.
8. **The one-run form stays.** `run_infra_plan` and `run_infra_apply` keep their signatures and call the same parts in one process. A run with no `--phase` therefore gives the same result as the three phases.
9. **The phase output is data.** Add `InfraPhaseInput` (`repo`, `ref`, `commit`, `origin_hold`) and `InfraPlanOutput`/`InfraApplyOutput` (`plan`, `read`, and for the apply `report`, `changed`, `retries`). Write them with mode 0600, read them with `read_run_file`/`read_output` and a new limit (16 MiB, as the docs-audit groups). The plan record can hold many hosts and tasks.
10. **The statement about the result lines changes in three places.** The `publish` line makes the current text false. Update the spec delta, `docs/roadmap/job-success.md` and the comment above `RESULT_LINE_SELECTOR` in `src/devops_cli/roadmap/job_grade_report.py:310-321`.

11. **The pod of an infra row gets the SSH egress.** Policy `infra-ssh-egress` selects the pod label `app.kubernetes.io/component: infra` (`k8s/devops/networkpolicy-infra.yaml`), and the default perimeter allows no TCP 22 (`k8s/devops/networkpolicy.yaml`). The runner pod carries the component of the runner (`runner_job_labels`, `src/devops_cli/k8s/cluster_job.py:135`), so `agent` cannot reach a node even with the key. `runner_job` sets the pod label `roadmap.devops-cli/egress: infra-ssh` on the rows `infra-plan` and `infra-apply` only. A new policy `runner-infra-ssh-egress` selects that label and has the destination and port of `infra-ssh-egress`, and the admission policy admits the label only on those rows. The component `infra` stays for the infra-drift Workflow: a runner pod with that component would break the component rule of the admission policy and would give the egress to every runner row. Egress belongs to the pod, so `prepare` and `publish` share it; they hold no SSH key and no Ansible tool.

12. **Two live runner requirements stay true.** "The runner Job knows it is a runner and holds a home volume" says that each container sets `DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER`, mounts the config and its own home, uses no `envFrom`, and that only `prepare` and `publish` take the App key and only `agent` takes the model key. The Secret mount and the plain env value `ANSIBLE_SSH_PRIVATE_KEY_FILE` break none of these statements, and a Secret volume uses no `ephemeral-storage`, so the limit of `agent` stays correct. "The policy pins the phase and the environment of the three containers" refuses a plain `env` value that the template and the Service do not set, and the template now sets the new value, so that statement stays true too. The new admission rules for the value are ADDED requirements. Neither requirement is in the spec delta, on purpose.

13. **The key source changes in two live statements.** "The plan runs the playbook in check mode" (`infra-plan`) and "The SSH check" (`infra-status`) say "the key of `devops ssh`". With decision 3 the key is the file of `ANSIBLE_SSH_PRIVATE_KEY_FILE` when it names a file, else the newest key of `ssh.key_dir`. The spec delta modifies both requirements. The sentence about the SSH key in `SECURITY.md` (Infra Repos) changes in task 3.2.

## Rejected alternatives

- **The `agent` container holds the App key too.** Rejected. ADR 0061 and `require_agent_runner` keep the GitHub credential out of the container that runs repository code (`src/devops_cli/roadmap/phases/guard.py:38-53`). The `agent` runs the playbooks of the infra repository, so it is repository code.
- **`agent` fetches `origin` itself.** Rejected. The fetch needs the App key (`src/devops_cli/core/process.py:717-744` pins the App token to the git child). `prepare` does the fetch and writes the commit; `agent` uses `export_tree` (`src/devops_cli/infra/repo_tree.py:156-170`), which reads the local clone.
- **Run the apply in `publish`.** Rejected. `publish` mounts `run` read-only (`k8s/devops/cronjob-runner.yaml:290-296`), holds no SSH key and no Ansible tool row. The apply also writes runner artifacts under the data folder (`src/devops_cli/infra/apply.py:376-470`).
- **Give the runner pod the component `infra`.** Rejected. The admission policy pins the component of a runner pod, and the label would give the SSH egress to every runner row.
- **A template of its own for the infra rows.** Rejected. It duplicates the pod hardening, the egress and the telemetry, and the policy pins one three-container shape (`k8s/devops/roadmap-service/admissionpolicy.yaml:85-95`). The cost to keep two templates and two admission rules is higher than the one volume and one mount.
- **A new Secret for the runner.** Rejected. Secret `devops/infra-ssh-key` and the keyring entry `infra_ssh_private_key` already exist and have a push path (`k8s/README.md:368`). A second Secret would duplicate the key and the rotation.
- **Mount the key in all three containers.** Rejected. The acceptance criterion says the container that holds the SSH key holds no App key, and `prepare` and `publish` hold the App key. The policy would also have to admit the key next to the GitHub credential.
- **Make the Secret required (`optional: false`).** Rejected. The CronJob is shared by docs-audit, fix-checks and implement. A missing Secret would stop every runner Job. `optional: true` lets the infra `agent` fail with a clear error and the other rows run.

## Risks / Trade-offs

- **No kubeconfig in `agent`.** The apply health gate and the node steps run `kubectl`, and no runner volume holds a kubeconfig. The plan and the `infra-plan` Job work; an `infra-apply` Job plans and then fails at the health gate. The issue's acceptance criteria do not include a kubeconfig. Follow-up #9618 gives the apply phase a kubeconfig or a cluster role. This change does not compensate with a guard that skips the health gate.
- **A private Ansible collection.** `install_collections` runs `ansible-galaxy` in `agent` with no GitHub credential (`src/devops_cli/infra/plan.py:489-509`). A repository that pins a private collection fails. The issue names the Ansible tool and the SSH key, not a GitHub token. Follow-up #9619 covers the decision if such a repository is onboarded.
- **The Secret is absent.** With `optional: true`, the volume is absent and `find_newest_key` returns none. The agent fails with a message that names `ssh.key_dir` and Secret `devops/infra-ssh-key`. The person step and the `push-secrets` step are in the tasks.
- **A failed phase writes no counted line.** An init container that fails stops `publish`. The `agent` writes no line that the selector reads, as #9542 records for docs-audit. The Service reports the Job end. The normal apply line comes from `publish`.
- **The plan record is large.** The new output limit is 16 MiB, as the docs-audit groups. A plan larger than that stops `publish` with a `PhaseOutputError` that names the file.

## Migration Plan

1. Merge the pull request. Argo CD applies the policy and its binding in sync wave `-1`, before the CronJob, as it does now (`k8s/devops/roadmap-service/admissionpolicy.yaml:47-50`).
2. The release publishes the runner image with the new commands. Image Updater moves the tag in CronJob `devops-cli-runner`.
3. A person stores the infra SSH private key in the keyring when the entry is absent. An agent runs `devops k8s push-secrets --only devops/infra-ssh-key --plan`, then `devops k8s push-secrets --only devops/infra-ssh-key`.
4. An operator sets `infra.repos` in the live ConfigMap. The first `infra-plan` Job then runs the three phases, and `agent` reaches the nodes through the egress of decision 11. The `infra-apply` Job plans and applies, subject to follow-up #9618 (the kubeconfig).
5. Rollback: revert the pull request. The old CronJob and policy take the old shape. The Secret is harmless to the other rows because the volume is optional and the env is only on `agent`.

## Open Questions

- **The kubeconfig of the apply.** No runner volume holds a kubeconfig, and the apply health gate needs one. This change does not add it; follow-up #9618 does. The plan is complete against the acceptance criteria of #9286, which name the checkout and the SSH key only.
- **The private collection.** A repository that pins a collection from a private Git remote needs a GitHub credential in `agent`, which ADR 0061 forbids. Follow-up #9619 covers such a repository. The current live `infra.repos` is empty.
