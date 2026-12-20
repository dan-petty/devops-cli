# Proposal

## Why

Warning alert `SeaweedFSUnderReplicatedVolumes` of the homelab cluster fired for 5 volumes of
collection `pyroscope`: the leading master counted volumes of that collection whose number of
copies differs from their replication for 15 minutes or more (#10670). The alert description
tells the operator to find the volume server that is down for a volume with fewer copies, and to
let the SeaweedFS worker balance the volumes; for a volume with an extra copy it points at the
section "Volume with an extra copy" of `k8s/README.md` of dan-petty/homelab. The runbook is the
Alerting section of that same document. devops-cli holds no read-only command that reads the
master's volume status and names the offending volumes and the down volume server, so the
operator reads the master by hand on each firing.

Cause: the volumes of collection `pyroscope` in the object store of the cluster hold fewer copies
than their replication (the alert reports that the leading master counted them for 15 minutes or
more, and its runbook names the volume server that is down as the step that finds the lost copy),
and the master balances no volume until the SeaweedFS worker runs on it. The change adds the
read-only check that names each volume whose copy count differs from its replication and the
volume server that is down; the agent step after the release runs the check and then the
SeaweedFS worker (`volume.fix.replication`, and `volume.balance -collection pyroscope`) on the
volumes that it names. The change changes no alert rule, threshold, severity or `for` value.

## What Changes

- New module `src/devops_cli/k8s/seaweedfs_check.py`. It reads the body of `GET /vol/status` of a
  SeaweedFS master, counts for each volume the data nodes that report it in that body, compares
  that count with the copy count of the volume's `ReplicaPlacement` (`node` + `rack` + `dc` + 1),
  and keeps the rows whose two counts differ. It reads the pods of the namespace with the selector
  `app.kubernetes.io/component=volume` and names the pods whose phase is not `Running` or whose
  `Ready` condition is not `True` as the down volume server of the rows with fewer copies.
- New command `devops k8s seaweedfs-check` in `src/devops_cli/commands/k8s/seaweedfs_check.py`,
  registered in the `k8s` group. Its options are `--namespace` (default `object-store`),
  `--service`, `--port` (default `9333`, the master HTTP port), `--local-port` (default `18002`),
  `--context` and `--dry-run`. It forwards the master port with `forward_service`, reads
  `GET /vol/status` through the forward, prints one row for each offending volume with the volume
  id, the collection, the expected copy count, the actual copy count and the down volume server,
  and exits 1. It prints the pass line and exits 0 when every volume has its replication count.
  `--dry-run` prints the planned calls and makes none.
- New test files `tests/k8s/test_seaweedfs_check.py` for the module and
  `tests/commands/k8s/test_k8s_seaweedfs_check.py` for the command, both with the process and HTTP
  fakes of `tests/support/fakes/`.
- The generated documents `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md` and `docs/ERRORS.md`
  change through `uv run devops docs generate`, because the command, its help text and the
  `ServiceProbeError` description change.
- `k8s/README.md` holds a new section "Object store check" that names the command, its rows and
  its exit codes. The Alerting table of that document keeps no row for the alert: its rule is in
  the environment tree.
- The command and its messages are observable behavior, so the change carries a spec delta that
  creates the capability `k8s-seaweedfs-check`. The change fits one pull request.

## Capabilities

### New Capabilities

- `k8s-seaweedfs-check`: the read-only report of the SeaweedFS volumes whose copy count differs
  from their replication, and of the volume server that is down, through
  `devops k8s seaweedfs-check`.

### Modified Capabilities

None.

## Impact

- New code: `src/devops_cli/k8s/seaweedfs_check.py`,
  `src/devops_cli/commands/k8s/seaweedfs_check.py`.
- Changed code: `src/devops_cli/commands/k8s/__init__.py` (the registration),
  `src/devops_cli/config/defaults.py` (the local port default),
  `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`,
  `src/devops_cli/lang/en/errors.py` (the strings),
  `src/devops_cli/exceptions/k8s.py` (the `ServiceProbeError` description).
- New tests: `tests/k8s/test_seaweedfs_check.py`,
  `tests/commands/k8s/test_k8s_seaweedfs_check.py`.
- Changed documents: `k8s/README.md`, and the generated `docs/CLI_REFERENCE.md`,
  `docs/commands/k8s.md`, `docs/ERRORS.md`.
- New capability: `k8s-seaweedfs-check`.
- No change to any manifest of `k8s/devops/`, to any chart value, to any alert rule, to the
  SeaweedFS cluster in dan-petty/homelab, or to a dependency. The SeaweedFS master reads the check
  only with `GET /vol/status` and `GET /dir/status`, and Kubernetes with `kubectl get` and
  `kubectl port-forward`.

## Feasibility

**Premise verdict:** holds

- The alert is a cluster-side signal of dan-petty/homelab, and #10670 is open in the snapshot of
  the open items with `status/ready`; the issue data records that no merged change names the
  alert, and `git grep -l SeaweedFSUnderReplicatedVolumes` on this tree prints nothing. The alert
  therefore still fires for the cluster, and no code of this tree changes its cause today.
- The volume data that the alert counts is the master's own count of the data nodes that hold a
  volume. In seaweedfs/seaweedfs@master, `weed/topology/node.go:620-627` sets the metric
  `MasterReplicaPlacementMismatch{collection, id}` to 1 when
  `copyCount > len(topo.Lookup(v.Collection, v.Id))`, with `copyCount =
  v.ReplicaPlacement.GetCopyCount()`; the same code is at tag 3.90
  `weed/topology/node.go:292-297`.
- The master serves that data as JSON on a read-only route: `weed/server/master_server.go:272`
  routes `GET /vol/status` through `ms.proxyToLeader`, so a request to any master reaches the
  leading master, and the handler at `weed/server/master_server_handlers_admin.go:146-151` answers
  `{"Version": ..., "Volumes": ms.Topo.ToVolumeMap()}`. `ToVolumeMap`
  (`weed/topology/topology_info.go:63-89`) answers `Volumes` as `{"Max", "Free", "DataCenters":
  {<data center id>: {<rack id>: {<data node id>: [VolumeInfo, ...]}}}}`; the same shape is at
  tags 3.80 (`weed/topology/topology_info.go:61-86`) and 3.90. `GET /dir/status`
  (`weed/server/master_server_handlers_admin.go:83-90`) is the second read-only route, used as the
  health path of the forward.
- `VolumeInfo` (`weed/storage/volume_info.go:16-42`) carries `Id`, `Collection` and
  `ReplicaPlacement`, and its JSON keys are the Go field names. `ReplicaPlacement`
  (`weed/storage/super_block/replica_placement.go:9-13`) marshals to
  `{"node": N, "rack": N, "dc": N}` with `omitempty`, and `GetCopyCount` (`:103-105`) returns
  `DiffDataCenterCount + DiffRackCount + SameRackCount + 1`.
- The check reaches the master the same way as the two checks of this repository:
  `src/devops_cli/k8s/service_probe.py:735` (`forward_service`), `:707` (`forward_argv`) and
  `src/devops_cli/dry_run/requests.py:15` (`PlannedRequest`), as `mcp_server_check.py:90-118` and
  `searxng_check.py` use them.
- Exit code: the issue's acceptance criterion says the command exits 2 on an offending volume.
  This repository maps 2 to `CONST_EXIT_USAGE` (`docs/ERRORS.md:14`) and every check exits 1 on a
  failed row (`src/devops_cli/commands/k8s/searxng_check.py:116`, and the
  `ServiceProbeError` row of `docs/ERRORS.md:164`). The plan uses exit 1 and keeps 2 for a usage
  error.
- The volume server that is down is not in the master's answer: `ToVolumeMap`
  (`weed/topology/topology_info.go:63-89`) walks only the data nodes that the topology holds, and
  no route names a node that left it. The plan reads the volume server pods from Kubernetes, as
  step 1 of the runbook of the alert does (`kubectl -n object-store get pods`), and states the
  operator's pods labels as an open question.
- `uv run devops docs check` printed `✓ All documentation files are up to date.` on this tree.
  `ls openspec/changes/*/specs/k8s-seaweedfs-check/spec.md` gives 0 files, so no other active
  change holds a delta of this capability.

## Existing Tool Considered

The alternatives check of 2026-12-19 in the body of #10670 gives verdict `covers` for SeaweedFS
(Apache-2.0, last activity 2026-12-19): its master and its worker maintain the replica count and
balance volumes with missing or extra copies. The change adopts that tool and builds no balancer:
it adds one read-only check that reads the master's own answer over the master's HTTP API and the
pods of the cluster, and it adds no dependency and no new tool to keep. The check is the step that
SeaweedFS does not offer, because the master's answer names volumes and copy counts and no
down volume server. Internal code deleted: none; the check reuses `forward_service`,
`kubectl_argv`, `read_capped` and `render_request_plan` of the existing modules. Written cost of
the build, keep and fix: about 2,000 tokens to build, about 500 tokens to keep and fix, and about
1 hour of elapsed time.
