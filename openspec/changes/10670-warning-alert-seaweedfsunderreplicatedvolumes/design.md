# Design

## Context

The alert counts what the SeaweedFS master itself counts. On the leader, `CollectDeadNodeAndFullVolumes`
iterates the data nodes and, for each volume a data node reports, computes
`copyCount := v.ReplicaPlacement.GetCopyCount()` and sets the series
`SeaweedFS_master_replica_placement_mismatch{collection, id}` to 1 when
`copyCount > len(topo.Lookup(v.Collection, v.Id))`
(seaweedfs/seaweedfs@master `weed/topology/node.go:620-627`; same code at tag 3.90
`weed/topology/node.go:292-297`). A volume with an extra copy does not set that series (the count
is compared in one direction only), so the issue's own words "or an extra copy" are wider than the
series; the check reports both directions.

The master answers its own volume map over HTTP. `GET /vol/status` and `GET /dir/status` both pass
through `ms.proxyToLeader` (seaweedfs/seaweedfs@master `weed/server/master_server.go:269,272`), so
a request to any master reaches the leading master. `volumeStatusHandler`
(`weed/server/master_server_handlers_admin.go:146-151`) answers
`{"Version": ..., "Volumes": ms.Topo.ToVolumeMap()}`, and `ToVolumeMap`
(`weed/topology/topology_info.go:63-89`) answers `Volumes` as
`{"Max", "Free", "DataCenters": {<data center id>: {<rack id>: {<data node id>: [VolumeInfo...]}}}}`.
`VolumeInfo` (`weed/storage/volume_info.go:16-42`) has no JSON tags, so its keys are the Go field
names `Id`, `Collection`, `ReplicaPlacement`; `ReplicaPlacement`
(`weed/storage/super_block/replica_placement.go:9-13`) marshals to
`{"node": N, "rack": N, "dc": N}` with `omitempty`, and `GetCopyCount` (`:103-105`) returns
`dc + rack + node + 1`. All of this holds at tags 3.80, 3.90 and master.

The object store itself is not in this tree: `devops k8s deploy-stack` installs the chart release
`object-store` into namespace `object-store` (`src/devops_cli/commands/k8s/stack_lifecycle.py:185`),
and the manifests, the operator values and the alert rule live in `k8s/` of dan-petty/homelab. The
master Service name is therefore a value of the environment, not of this repository.

Two existing checks do the same kind of work and fix the shape of this one:
`src/devops_cli/k8s/mcp_server_check.py:90-118` (`plan_check` over `forward_argv`, `PlannedRequest`)
and `src/devops_cli/commands/k8s/searxng_check.py` (forward through `forward_service`, report of
rows, `ServiceProbeError` on a failed row, `print_success` when it passes). The process and HTTP
fakes of `tests/support/fakes/` double the two edges, so the tests reach no cluster and no
network.

Sample source: `kubectl -n object-store port-forward svc/<master-service> 19333:9333` and then
`curl -s http://127.0.0.1:19333/vol/status` (schema:
https://github.com/seaweedfs/seaweedfs/blob/master/weed/topology/topology_info.go,
https://github.com/seaweedfs/seaweedfs/blob/master/weed/storage/volume_info.go,
https://github.com/seaweedfs/seaweedfs/blob/master/weed/storage/super_block/replica_placement.go).
The body of `GET /vol/status` that the first test of `tests/k8s/test_seaweedfs_check.py` uses is
`VOLUME_STATUS_SAMPLE`, built from that schema because the implement pod holds no cluster
credential (`k8s/devops/workflowtemplate-roadmap-implement.yaml` sets
`automountServiceAccountToken: false`):

```json
{
  "Version": "3.90",
  "Volumes": {
    "Max": 100,
    "Free": 90,
    "DataCenters": {
      "dc1": {
        "DefaultRack": {
          "192.0.2.11:8444": [
            {"Id": 7, "Collection": "pyroscope", "Size": 1024, "FileCount": 3, "ReplicaPlacement": {"node": 1}, "ReadOnly": false},
            {"Id": 8, "Collection": "pyroscope", "Size": 2048, "FileCount": 4, "ReplicaPlacement": {"node": 1}, "ReadOnly": false}
          ],
          "192.0.2.12:8444": [
            {"Id": 8, "Collection": "pyroscope", "Size": 2048, "FileCount": 4, "ReplicaPlacement": {"node": 1}, "ReadOnly": false}
          ]
        }
      }
    }
  }
}
```

With that body, volume 7 has expected 2 and actual 1 (one row, fewer copies), volume 8 has
expected 2 and actual 2 (no row). Every field of the sample beyond `Id`, `Collection` and
`ReplicaPlacement` is not read.

## Goals / Non-Goals

**Goals:**

- One read-only command that answers, for the object store of the cluster, which volumes have a
  copy count that differs from their replication, and which volume server is down.
- Numbers that agree with the master's own count: the copy count of the `ReplicaPlacement` and the
  number of data nodes that report the volume in `/vol/status`.
- A report that holds no private address: volume ids, collections, counts and pod names only.
- Tests that run with the process and HTTP fakes and never reach a cluster.

**Non-Goals:**

- The command repairs nothing: it sends no `volume.fix.replication`, no `volume.balance` and no
  write request of any kind. The agent step of the tasks runs the SeaweedFS worker.
- No filter by collection, no EC shard report, no report of garbage or vacuum state.
- No change of an alert rule, of a threshold, of a manifest of `k8s/devops/` or of the environment
  tree, and no new dependency.
- No report of a data node address: a data node id is an address, so it stays out of the output.

## Decisions

- **Data source.** The check reads `GET /vol/status` for the data and `GET /dir/status` as the
  health path of the forward, both through `forward_service`. `/vol/status` names each data node
  and each volume that it reports, which gives both numbers of the comparison in one answer, and
  the master proxies the route to the leader, so the answer is the leader's.
- **Expected copy count.** `copy_count(placement)` returns
  `placement.get("node", 0) + placement.get("rack", 0) + placement.get("dc", 0) + 1`. A row is
  keyed by `(collection, volume id)`; when the data nodes of one key report different placements,
  the expected count is the largest of the copy counts, because a replication change rolls through
  the nodes one at a time and the same volume reports the old and the new placement while it
  settles (seaweedfs/seaweedfs@master `weed/topology/topology.go:1603-1606`).
- **Actual copy count.** The number of data nodes of `Volumes.DataCenters[*][*]` whose list holds
  an entry with that `Id` and `Collection`. The data node ids stay internal and never reach the
  output.
- **The down volume server.** The check reads the pods of the namespace with `kubectl get pods -n
  <namespace> -l app.kubernetes.io/component=volume -o json` and names each pod whose
  `status.phase` is not `Running` or whose `status.conditions` entry of type `Ready` is not
  `True`. The names go into the down volume server column of each row whose actual count is below
  the expected count; the column holds `-` on a row with an extra copy. The master's answer carries
  no node that left its topology (`ToVolumeMap` walks `t.Children()` only), so the pods are the
  only source of the name; the runbook of the alert reads the same pods as its first step.
- **Master Service selection.** The master Service name is a value of the environment, so the
  command selects the one Service of the namespace that publishes the master HTTP port
  (`--port`, default `9333`), through `kubectl get service -n <namespace> -o json`, and reads
  `spec.ports[*].port`. `--service` overrides the selection and saves that call. No Service or more
  than one Service stops the command with reason naming `--service`.
- **Exit codes.** 1 when the command prints at least one row, through `ServiceProbeError`, as
  `devops k8s searxng-check` does (`src/devops_cli/commands/k8s/searxng_check.py:116`); 0 when it
  prints no row; 2 only for a usage error of the option parser.
- **Defaults.** `DEFAULT_SEAWEEDFS_CHECK_NAMESPACE = "object-store"` and
  `DEFAULT_SEAWEEDFS_CHECK_LOCAL_PORT = 18002` in `src/devops_cli/config/defaults.py`, beside
  `DEFAULT_SEARXNG_CHECK_LOCAL_PORT` and `DEFAULT_MCP_SERVER_CHECK_LOCAL_PORT`; the master port,
  the two paths and the pod selector are module constants of
  `src/devops_cli/k8s/seaweedfs_check.py`, which is their one reader.
- **Order of the calls.** `kubectl get service` (unless `--service`), `kubectl get pods`,
  `kubectl port-forward`, `GET /dir/status` (health), `GET /vol/status`. A dry run lists the same
  five in that order with `forward_argv(...)` and a `<local port>` placeholder, as
  `mcp_server_check.plan_check` does.
- **Error type.** `ServiceProbeError` of `src/devops_cli/exceptions/k8s.py` covers the failed
  forward, the failed selection and the failed row, and its description gains this command, so the
  row of `docs/ERRORS.md` changes through `uv run devops docs generate`.

## Rejected alternatives

- **Read the master's Prometheus series** (`SeaweedFS_master_replica_placement_mismatch{collection,
  id}`) through Prometheus. Rejected: the series holds a flag per volume and no copy counts, and
  the sample says the master sets it for fewer copies only
  (seaweedfs/seaweedfs@master `weed/topology/node.go:620-627`), so it cannot give the expected and
  actual counts that the issue's acceptance criterion asks for.
- **Run `weed shell` `volume.list` in the master pod** (`kubectl exec`). Rejected: it needs the
  name of a master pod of the environment and parses the text output of a tool that this
  repository does not own, while `GET /vol/status` is a structured, documented route with the
  same numbers.
- **Take the down volume server from the master.** Rejected: no route names a data node that the
  topology no longer holds (`weed/topology/topology_info.go:63-89` walks `t.Children()`), so the
  master's answer cannot say which server is down.
- **Exit 2 on an offending volume, as the acceptance criterion of #10670 says.** Rejected: this
  repository gives 2 to `CONST_EXIT_USAGE` only (`docs/ERRORS.md:14`), and the checks of the
  repository exit 1 on a failed row (`src/devops_cli/commands/k8s/searxng_check.py:116`,
  `docs/ERRORS.md:164`). The proposal records the change of that detail.
- **Let the last data node of the map decide the expected count, as the master's own loop does.**
  Rejected: `CollectDeadNodeAndFullVolumes` sets the series once per reported volume, so the last
  write wins in map order, and the same volume would flip while a replication change settles. The
  largest copy count is deterministic and never hides a short volume.
- **Also write the repair in the command** (`volume.fix.replication`). Rejected: the issue asks for
  a read-only check, and the runbook keeps the repair in the hands of an agent with the cluster.

## Risks / Trade-offs

- [The deployed operator labels its volume server pods with another selector] → the pods query then
  returns nothing and the down volume server column holds `-`; the rows of the offending volumes
  and the counts stay right. The selector is one module constant, and `## Open Questions` names the
  gap.
- [The deployed operator publishes the master on another port or Service] → `--service` and
  `--port` select it; a namespace with no such Service stops the command with a reason that names
  the option.
- [The deployed SeaweedFS answers `/vol/status` with other fields] → the three fields the check
  reads are the same at tags 3.80, 3.90 and master; a body without `Volumes.DataCenters` reads as
  zero volumes and prints the pass line, so the tasks make the empty body a tested case.
- [The check disagrees with the alert on a volume with an extra copy] → the alert's series covers
  fewer copies only (`weed/topology/node.go:622`), so the check may print a row where the series is
  0. The row states its counts, so the operator reads why.
- [The check reads a volume whose placement differs between data nodes] → the largest copy count
  keeps a mid-change volume out of the report.

## Migration Plan

The command arrives with the release that holds this change; no manifest, alert rule or setting of
the cluster changes, so there is no rollback beyond reverting the change. The agent step of the
tasks runs the check and the SeaweedFS worker after the release is deployed.

## Open Questions

- The environment tree of dan-petty/homelab is not in this checkout, so the CR name of the object
  store, the name of its master Service and the exact selector of its volume server pods are
  unverified. The upstream operator labels the volume server pods with
  `app.kubernetes.io/component=volume` (seaweedfs/seaweedfs-operator@master
  `internal/controller/controller_volume.go:589-596`) and publishes the master Service with port
  `seaweedv1.MasterHTTPPort` 9333 (`internal/controller/controller_master_service.go:17`,
  `api/v1/seaweed_types.go:32`), which is what the check uses; `--service` and `--port` cover a
  difference. If the deployed pods carry another selector, the follow-up adds the selector as an
  option.
- The deployed SeaweedFS version of the object store is unverified. The check is written for the
  answer at tags 3.80, 3.90 and master.
