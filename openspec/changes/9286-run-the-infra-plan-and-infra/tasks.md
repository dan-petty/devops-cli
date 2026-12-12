# Tasks

## 1. The infra step commands take a phase

Kind: behavior. Reads: `src/devops_cli/roadmap/phases/files.py`, `src/devops_cli/roadmap/phases/guard.py`, `src/devops_cli/infra/plan.py`, `src/devops_cli/infra/apply.py`, `src/devops_cli/infra/repo_tree.py`, `src/devops_cli/crypto/ssh_keys.py`. Changes: `src/devops_cli/commands/roadmap_step_infra_plan.py`, `src/devops_cli/commands/roadmap_step_infra_apply.py`, `src/devops_cli/roadmap/steps/infra_plan.py`, `src/devops_cli/roadmap/steps/infra_apply.py`, `src/devops_cli/infra/plan.py`, `src/devops_cli/infra/apply.py`, `src/devops_cli/infra/repo_tree.py`, `src/devops_cli/infra/keys.py`, `src/devops_cli/roadmap/phases/names.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_runner_unit_args.py`, `tests/commands/test_roadmap_step_infra_plan.py`, `tests/commands/test_roadmap_step_infra_apply.py`, `tests/roadmap/steps/test_roadmap_step_infra_plan.py`, `tests/roadmap/steps/test_roadmap_step_infra_apply.py`, `tests/infra/test_plan.py`, `tests/infra/test_apply.py`, `tests/infra/test_repo_tree.py`, `tests/infra/test_keys.py`, `docs/commands/roadmap.md`.

- [ ] 1.1 Add `infra_plan_unit` and `infra_apply_unit` to `tests/roadmap/test_runner_unit_args.py`. Write `tests/commands/test_roadmap_step_infra_plan.py` and `tests/commands/test_roadmap_step_infra_apply.py` (new files, as `tests/commands/test_roadmap_step_docs_audit.py` is for docs-audit) with the phase tests: each phase on one `--work` folder gives the result of one run, a phase with no `--work` exits 1, the agent phase refuses `GH_TOKEN`, publish refuses an output of another repository, the agent phase fails with a clear message when no key is present, and the `publish` phase writes the `infra_apply` line that `RESULT_LINE_SELECTOR` matches. On the base, the args test fails with `NoSuchOption: No such option: --phase`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_runner_unit_args.py tests/commands/test_roadmap_step_infra_plan.py tests/commands/test_roadmap_step_infra_apply.py`
- [ ] 1.2 Add `--phase` (`StagePhase | None`) and `--work` to both commands, the help texts `step_infra_plan_phase`, `step_infra_plan_work`, `step_infra_apply_phase`, `step_infra_apply_work`, and the messages `infra_plan_phase_needs_work` and `infra_apply_phase_needs_work`. Split each step into `prepare_*`, the agent part and `publish_*` in `src/devops_cli/roadmap/steps/infra_plan.py` and `infra_apply.py`, and keep `run_infra_plan`/`run_infra_apply` as the one-run form that calls the same parts. Add the phase input and output models, the file names and the 16 MiB limit to `src/devops_cli/config/constants.py`. Name both infra commands in the docstring of `StagePhase`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_infra_plan.py tests/commands/test_roadmap_step_infra_apply.py tests/roadmap/steps/test_roadmap_step_infra_plan.py tests/roadmap/steps/test_roadmap_step_infra_apply.py`
- [ ] 1.3 Add `resolve_ref`/`fetch_ref` to `src/devops_cli/infra/repo_tree.py` for a branch, a pull request head and a commit SHA, and use it in `export_commit` and in `prepare`. Add the `commit` argument to `run_plan` and the origin hold plus `record=False` to `apply_saved_plan`, so the agent exports and applies the prepared commit with no fetch of `origin`.
  - Verification: `$ uv run pytest -n 4 tests/infra/test_plan.py tests/infra/test_apply.py tests/infra/test_repo_tree.py tests/infra/test_drift.py`
- [ ] 1.4 Add the key helper in `src/devops_cli/infra/keys.py` that reads `ANSIBLE_SSH_PRIVATE_KEY_FILE` before `find_newest_key(settings.ssh.key_dir, prefix=...)`, and use it in `run_plan`, `apply_saved_plan`, `status`, `node_run` and the onboarding key row. The agent phase fails with a message that names the key folder and Secret `devops/infra-ssh-key` when neither source has a key. Write the test of the helper first in `tests/infra/test_keys.py` (new file).
  - Verification: `$ uv run pytest -n 4 tests/infra/test_keys.py tests/infra/test_plan.py tests/infra/test_apply.py tests/infra/test_status.py tests/infra/test_nodes.py tests/infra/test_onboard.py tests/commands/test_infra_status.py tests/commands/test_infra_node.py tests/commands/test_infra_onboard.py`
- [ ] 1.5 Regenerate the command documentation of the two changed commands.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. The runner Job admits the infra SSH key and the SSH egress

Kind: other. Changes: `k8s/devops/cronjob-runner.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, `k8s/devops/networkpolicy-infra.yaml`, `src/devops_cli/k8s/cluster_job.py`, `tests/k8s/test_k8s_cluster_job.py`, `tests/commands/k8s/test_k8s_run_job.py`.

- [ ] 2.1 Add the volume `infra-ssh-key` to CronJob `devops-cli-runner`: Secret `infra-ssh-key`, `defaultMode` `0400`, `optional: true`. Mount it read-only at `/home/devops/.ssh` in `agent` only, and set `ANSIBLE_SSH_PRIVATE_KEY_FILE=/home/devops/.ssh/id_ed25519` on `agent` only.
  - Verification: `$ uv run devops k8s lint k8s/devops`
- [ ] 2.2 Admit the Secret volume and the `agent` mount in ValidatingAdmissionPolicy `roadmap-service-jobs`, and refuse the volume or the mount on `prepare` and `publish`. Admit `ANSIBLE_SSH_PRIVATE_KEY_FILE` only on `agent` and only with `/home/devops/.ssh/id_ed25519`.
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [ ] 2.3 Give the pod of an infra row the SSH egress. The policy `infra-ssh-egress` selects the pod label `app.kubernetes.io/component: infra`, and a runner Job pod carries the component of the runner, so no policy admits TCP 22 to its pod. Test first in `tests/k8s/test_k8s_cluster_job.py`: `runner_job` sets the pod label `roadmap.devops-cli/egress: infra-ssh` when the args of the row are `roadmap step infra-plan` or `roadmap step infra-apply`, and sets no such label for another row. Then add the label logic to `src/devops_cli/k8s/cluster_job.py` and a NetworkPolicy `runner-infra-ssh-egress` to `k8s/devops/networkpolicy-infra.yaml`. It selects the pods of the runner component with that label, and it has the destination and the TCP port 22 of `infra-ssh-egress`. Egress is a property of the pod, so `prepare` and `publish` share it; they hold no SSH key.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job.py`
  - Verification: `$ uv run devops k8s lint k8s/devops`
- [ ] 2.4 Admit the label in ValidatingAdmissionPolicy `roadmap-service-jobs` only with the value `infra-ssh` and only on a Job whose row is `infra-plan` or `infra-apply`, and refuse it on every other pod.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [ ] 2.5 Prove that the Job builder and the Service Job tests still pass with the new volume and env.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job.py tests/commands/k8s/test_k8s_run_job.py tests/k8s/test_k8s_priority_classes.py`

## 3. Documents

Kind: other. Changes: `docs/roadmap/job-success.md`, `src/devops_cli/roadmap/job_grade_report.py`, `docs/ROUTINE_TASKS.md`, `SECURITY.md`, `docs/CLUSTER.md`, `k8s/README.md`.

- [ ] 3.1 Correct the result-line statement in `docs/roadmap/job-success.md` and in the comment above `RESULT_LINE_SELECTOR` in `src/devops_cli/roadmap/job_grade_report.py`: the docs-audit Job writes a line from `prepare` and `publish`, and the infra-apply Job writes its `infra_apply` line from `publish`. Change the `infra_apply` row of the table to name the `publish` phase.
  - Verification: `$ git grep -n '^| `infra_apply`.*publish' docs/roadmap/job-success.md`
  - Verification: `$ uv run python -c "import re,sys; t=re.sub(r'\s*\n#\s*',' ',open('src/devops_cli/roadmap/job_grade_report.py').read()); sys.exit(0 if re.search(r'Of the runner Jobs,[^.]*infra_apply[^.]*publish',t) else 1)"` (the comment wraps, so the command joins its lines before it matches)
- [ ] 3.2 Name the three phases of the infra rows, the `agent` SSH key mount and the `ANSIBLE_SSH_PRIVATE_KEY_FILE` value in `docs/ROUTINE_TASKS.md` (section 5), `SECURITY.md` (The roadmap Jobs, The risk that stays, Infra Repos), `docs/CLUSTER.md` (Runner Jobs template, table and admission policy, Infra drift) and `k8s/README.md` (the `devops/infra-ssh-key` row). Each of the four documents names the path `/home/devops/.ssh/id_ed25519` on one line. `docs/CLUSTER.md` and `SECURITY.md` also name the SSH egress of the runner pod of an infra row.
  - Verification: `$ for f in docs/ROUTINE_TASKS.md SECURITY.md docs/CLUSTER.md k8s/README.md; do git grep -q -F "/home/devops/.ssh/id_ed25519" -- "$f" || { echo "missing in $f"; exit 1; }; done` (the path is new in each file, so a file that is not edited fails)
- [ ] 3.3 Prove that the documents and the change folder agree.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ openspec validate 9286-run-the-infra-plan-and-infra --strict`

## 4. Integration checks

Kind: other. Changes: none.

- [ ] 4.1 Run the targeted tests of the new behavior on one worker set.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_runner_unit_args.py tests/commands/test_roadmap_step_infra_plan.py tests/commands/test_roadmap_step_infra_apply.py tests/roadmap/steps/test_roadmap_step_infra_plan.py tests/roadmap/steps/test_roadmap_step_infra_apply.py tests/infra/test_keys.py tests/infra/test_plan.py tests/infra/test_apply.py tests/infra/test_repo_tree.py tests/infra/test_drift.py`
- [ ] 4.2 Run the full gate of the repository.
  - Verification: `$ make lint`
  - Verification: `$ make test`

## Workflow follow-up

- Pending a person: if the keyring entry `infra_ssh_private_key` is empty, store the infra SSH private key with `devops config set infra.ssh_private_key --from-file <key-file>`. A secret value stays with a person.
- Pending an agent: run `devops k8s push-secrets --only devops/infra-ssh-key --plan`, then `devops k8s push-secrets --only devops/infra-ssh-key`, and post in one comment on #9286 that Secret `devops/infra-ssh-key` exists with key `id_ed25519`.
- Pending an agent: run `kubectl -n devops get cronjob devops-cli-runner -o jsonpath='{.spec.jobTemplate.spec.template.spec.volumes[?(@.name=="infra-ssh-key")].secret.secretName}'` and `kubectl -n devops get cronjob devops-cli-runner -o jsonpath='{.spec.jobTemplate.spec.template.spec.initContainers[?(@.name=="agent")].volumeMounts[?(@.name=="infra-ssh-key")].mountPath}'`, and post in the same comment that the Secret is `infra-ssh-key` and the mount path is `/home/devops/.ssh` on `agent` only.
- Pending an agent: run `uv run devops k8s lint k8s/devops` and post its exit status 0 in the same comment.
- Pending an agent: after an operator sets `infra.repos` and an infra-plan Job runs, run `kubectl -n devops logs job/<name> -c prepare` and `-c agent`, and post in the same comment that `prepare` has no `No such option: --phase`, and that `agent` names the key and opens an SSH connection to a node. If no infra Job runs in the 7 days after the sync, post that evidence.
- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
- Follow-up #9618: give the `agent` container cluster access for the apply health gate. This change does not add it.
- Follow-up #9619: decide how a private Ansible collection reaches `agent`. This change does not add it.
