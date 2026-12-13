# Tasks

## 1. Census of the value pins

Kind: other. Reads: `k8s/devops/roadmap-service/admissionpolicy.yaml`. Changes: none.

- [ ] 1.1 Run the census and record the set. The output has 3 `c.env.exists` lines and 3
  `c.env.all` lines. The `exists` lines are the token repository pin (line 231), the stage
  `agent` worker count (line 438) and the runner `agent` worker count (line 449). The `all`
  lines are the runner plain env (line 143), the `valueFrom` rule (line 191) and the stage plain
  env (line 233). No other value pin uses `exists()` alone. The count is 3, the set that the
  issue names.
  - Verification: `$ grep -n "c.env.exists\|c.env.all" k8s/devops/roadmap-service/admissionpolicy.yaml`

## 2. Pin every entry of the pinned names

Kind: manifests. Reads: `k8s/devops/roadmap-service/admissionpolicy.yaml`. Changes: the same
file.

- [ ] 2.1 In the stage rule, keep `c.env.exists` at lines 230-231 and add to the existing
  `c.env.all(e, ...)` at line 233, next to the `DEVOPS_CLI_CONFIG_OVERRIDE` pin, the clause
  `(e.name != "DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY" || (has(e.value) && has(c.args) &&
  size(c.args) > 3 && e.value == c.args[3])) &&`.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [ ] 2.2 In the resources rule, add `c.env.all(e, e.name != "PYTEST_XDIST_AUTO_NUM_WORKERS" ||
  (has(e.value) && e.value == c.resources.limits.cpu))` after the stage `agent` `c.env.exists`
  at lines 438-439 and after the runner `agent` `c.env.exists` at lines 449-450. Keep the closing
  parentheses of the surrounding ternaries.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 3. Checks

Kind: other. Reads: the policy, the two spec deltas and `docs/CLUSTER.md` line 112. Changes:
none.

- [ ] 3.1 Validate the change strictly.
  - Verification: `$ openspec validate 9514-pin-every-entry-of-a-pinned --strict`
- [ ] 3.2 Run the repository lint target.
  - Verification: `$ make lint`
- [ ] 3.3 Read the policy header (lines 34-35) and `docs/CLUSTER.md` line 112. Both say that the
  stage rule pins the token repository and the resources rule pins the worker count of `agent`.
  The fix makes each statement true for every entry. Change no document.
  - Verification: a manual read of `k8s/devops/roadmap-service/admissionpolicy.yaml` lines 34-35
    and `docs/CLUSTER.md` line 112.

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 9514-pin-every-entry-of-a-pinned`.
- Pending an agent: after the release and the Argo CD sync of Application `devops`, run
  `kubectl create --dry-run=server --as=system:serviceaccount:devops:roadmap-service -f <job>`
  for the duplicate and base Jobs of the issue (`.data/agent/scratch/job-dup-token.yaml`,
  `.data/agent/scratch/job-dup-xdist.yaml`, `.data/agent/scratch/runner-dup-xdist.yaml` and the
  three base Jobs) and post in one comment on #9514 that each duplicate Job gets `Forbidden` from
  the stage or resources rule and each base Job is admitted.
- Pending an agent: after the same sync, check that the gauge `devops_cli_service_job_create_refused`
  of the Service probe (#9598) is 0 for each row. It is the check of the base Jobs, and it sends no
  duplicate Job.
- Pending a person: the owner reviews and merges the draft pull request, because the change
  alters a security check.
