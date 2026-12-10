# Tasks

## 1. Census of the nodes that cannot attach the new class

Kind: data. Reads: none. Changes: none.

- [ ] 1.1 Run the census of the nodes whose CSINode does not list `driver.longhorn.io`, and write the count only into the pull request, with no node name. The count of this plan is unverified: no kube context reaches a cluster in the plan run (`kubectl config current-context` prints `error: current-context is not set`), and #9352 reports 2 of 5 CSINodes without the driver and 1 workload of a scratch move whose pod template had no placement rule. Each node that the census names is restricted: the plan refuses a pod template that can match it, and the move then needs a node constraint in git. No member is removed or allowlisted. When the command prints nothing, record the count as unverified and go on
  - Verification: `$ kubectl get csinodes -o json 2>/dev/null | jq -r '[.items[]? | select([.spec.drivers[].name] | index("driver.longhorn.io") | not)] | length'`

## 2. Refuse a pod template that can start on a node without the driver

Kind: behavior. Reads: `src/devops_cli/k8s/volume_move.py`, `src/devops_cli/lang/en/messages.py`, `tests/k8s/test_k8s_volume_move.py`. Changes: `src/devops_cli/k8s/volume_move.py`, `src/devops_cli/lang/en/messages.py`, `tests/k8s/test_k8s_volume_move.py`.

- [ ] 2.1 Write the failing tests in `tests/k8s/test_k8s_volume_move.py`, with the fixture of design.md (Decisions 7): the labels and the taints of each node, the required node affinity of the default pod template, and `preventPodSchedulingIfMissing` on the CSIDriver. The cases: the existing class-change tests keep their results; a template with no constraint is refused with a problem that names `deployment/grafana`, `driver.longhorn.io`, `worker-b`, the nodes that list the driver and the required node affinity or `nodeSelector` fix; a `kubernetes.io/os: linux` `nodeSelector` is refused; a required node affinity with `In`, `NotIn`, `Exists` and `DoesNotExist`, a `nodeSelector` on `node.longhorn.io/create-default-disk`, and an untolerated `NoSchedule` and `NoExecute` taint on each node without the driver are accepted, while a taint that the pod tolerates keeps the node in the check; a node without the driver that is not Ready or that is cordoned is accepted; a class whose provisioner has no CSIDriver runs no check; a term with `Gt`, `Lt` or `matchFields` is refused with a problem that names it; `preventPodSchedulingIfMissing: true` does not change a refusal; the exact request list of the dry run of a class change stays the same; the `--plan` command prints the problem and exits 1 with no change; and `_move` refuses before step 1, with `cluster.changes == []`
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_volume_move.py`
- [ ] 2.2 Add the fields of `_Node` and `_WorkloadState`, fill them in `_node_of` and `_read_workload`, add `_placement_problems` with the helpers and the two tables of design.md (Decisions 3), add the two messages, call the check from `plan_volume_move` (Decision 1), and name the check in the module docstring and in the comment of `start_workloads`
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_volume_move.py`
- [ ] 2.3 Regenerate the command reference after the change of `src/devops_cli/lang/en/messages.py`. The step texts are not part of the help of a command, so the command writes the same pages, and the group runs it as the rules of the repository ask
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 3. Documents

Kind: documents. Reads: `k8s/README.md`. Changes: `k8s/README.md`.

- [ ] 3.1 Update `k8s/README.md`: in step 8 (`:168`), say that after a class change each pod runs on a node that lists the driver of the class, and in Change the class of a volume (`:182`) add the refusal: before step 1 the plan compares the pod template of each workload with the nodes whose CSINode does not list the driver, obeys the `nodeSelector`, the required node affinity and the taints, refuses with the workload, the driver, the nodes that list it and the fix in git, and does not accept `preventPodSchedulingIfMissing` in place of the check. Name the operators that the plan refuses (`Gt`, `Lt`) and `matchFields`
  - Verification: `$ uv run devops docs check && uv run pre-commit run rumdl-check --hook-stage manual --files k8s/README.md`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9352-volume-move-can-start-pods-on`.
- Pending an agent: run `uv run devops k8s volume move <namespace>/<claim> --storage-class longhorn --plan --context <context>` on a claim whose pod template has no `nodeSelector` and no required node affinity, and post the exit status and the printed problem in one comment on #9352. The command must exit 1, the problem must name the workload, `driver.longhorn.io`, the nodes that list the driver and the required node affinity or `nodeSelector` fix, and the cluster must get no request that changes it.
- Pending an agent: run `kubectl get csinodes -o json | jq -r '[.items[]? | select([.spec.drivers[].name] | index("driver.longhorn.io") | not)] | length'` and post the count in the same comment on #9352, with no node name.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), because the change alters paths under `src/`.
