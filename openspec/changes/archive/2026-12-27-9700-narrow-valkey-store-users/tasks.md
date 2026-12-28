# Tasks

## 1. Premise

- [x] 1.1 Search the running release and `main` for each old brain kind and for the user that reads or writes it, with the keys that a variable or a scan builds.
  - Verification: `$ git grep -nE "brain-(item|tool|ref|sync|events|proposal|insight|judged|run)" v0.449.2 -- src k8s`
- [x] 1.2 Show that the live Service pod writes no brain key.
  - Verification: `$ uv run devops prometheus query 'max by (job) (max_over_time(timestamp(devops_cli_brain_entries)[7d:5m]))'`

## 2. Rights

- [x] 2.1 Write the ACL scenarios of the three users and the lines of the plan test. Against a server with the old aclfile, the three scenarios of a refusal fail.
  - Verification: `$ uv run pytest tests/valkey tests/k8s/test_cluster_secret_plan.py -q`
- [x] 2.2 Take the old kinds out of the lines of `agent`, `router` and `sweep`, and record the replies again from a new, empty `valkey-server` 9.2.2 on a loopback port.
  - Verification: `$ uv run pytest tests/valkey/test_roadmap_state_acl_contract.py -q`
- [x] 2.3 Run the ACL scenarios of the code of v0.449.2 against a server with the new aclfile. Only its scenario that reads `brain-item` as `agent` gets a refusal.
  - Verification: the run of 2026-12-27, 20 of 21 scenarios with the same result as before
- [x] 2.4 Name the users that hold a brain key in `docs/CLUSTER.md`, `docs/roadmap/alternatives.md` and the comments of `k8s/devops`.
  - Verification: `$ uv run devops docs check`

## 3. Before the merge

- [x] 3.1 Ran on 2026-12-27 at 23:53 UTC, after a second agent had read the diff and the plan. The push with `--rotate` changed only `users.acl`, and the next plan names each of the 7 keys as `unchanged`. The running store holds the new file: `grep -c brain-judged /etc/valkey/users.acl` in its pod gives 0. The rows `acl` and `sentinel` of `valkey-roadmap-check` passed. After the push, full rounds of `roadmap-sweep`, one run of `roadmap-alternatives`, one stage run and one run of `project-review` succeeded. The logs hold no refusal, and the store refused only the `set` and the `persist` of the check. The way back is the same push from a checkout with the old lines.
  - Verification: `$ uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --plan`
