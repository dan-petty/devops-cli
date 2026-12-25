# Design

## Decisions

- **The runner pod is the only input of the executor choice.** `review_tool_executor(in_runner=True)` gives `RunnerPodRefusedToolExecutor`, which raises before it starts a program. Each other call gives `SandboxToolExecutor`. `DirectToolExecutor` stays for `devops scan` and the agent tools, which are not reviews (`src/devops_cli/security/base.py`).
- **The policy gets no wider.** The change removes each alternative that asked for the scan label, and keeps each rule of the runner Job. It also removes the volumes `tmp` and `home` from the list of a Job, because only the scan Job had them. Proof: a script applied 1 to 3 random edits to a runner Job or to the scan Job. It evaluated the old and the new policy on each result. The new policy admitted no Job that the old policy refused.
- **The rule of the variable `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB` leaves.** No code reads the variable any more. On a runner Job, the list of admitted variables still refuses it. On a WorkflowTemplate, the name has no effect.
- **`get` on `pods/log` stays in the Role.** The implement, stage and fix-checks rows read a pod log with `ClusterJobs.log_tail` (`src/devops_cli/roadmap/fix_checks_row.py`, `src/devops_cli/roadmap/stage/stage_submit.py`).
- **ConfigMap `devops-cli-config-sandbox` stays.** `devops k8s deploy-stack` renders it, and a cluster repository names it. Its removal is a change of that command, and this change removes only the scan Job.
- **Four scanners move to `NOT_IN_RUNNER`.** `RUNNER_TOOLS` holds the programs that a Job needs, and no step of a Job starts Bandit, Semgrep, Pluto or golangci-lint now. The devtools image still holds them.

## Rejected alternatives

- **Start the scan Job from the review pod.** Rejected: two reviews of that plan found three defects. No NetworkPolicy lets the pod reach the Kubernetes API. The pod runs as user 10001, and the clones belong to user 1000. The policy does not check the Jobs of the new account.
- **Start the scan Job from the watch round of the Service.** Rejected: the pod of the round has the claim, the account and the network path. But the second Job shape, the data Workflow and the wait stay, for the three scanners that no check runs.
- **Keep the parts and start nothing.** Rejected: the policy, the Role and the perimeter hold exceptions for a pod that never exists.
- **Add a check for Semgrep, Pluto and golangci-lint.** Rejected here: ADR 0081 accepts the gap, and a new check is its own decision.
