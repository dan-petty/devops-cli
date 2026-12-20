## ADDED Requirements

### Requirement: Volumes whose copy count differs from their replication
`devops k8s seaweedfs-check` SHALL read the body of `GET /vol/status` of a SeaweedFS master and
SHALL print one row for each volume whose copy count differs from the copy count of its
replication. A row SHALL hold the volume id, the collection, the expected copy count, the actual
copy count and the down volume server. The command SHALL exit 1 when it prints at least one row,
and an option that the parser refuses SHALL exit 2.

#### Scenario: A volume with fewer copies than its replication
- **WHEN** a test runs `uv run devops k8s seaweedfs-check` with the process and `WebFake` fakes, and the fake master answers `/vol/status` with volume `7` of collection `pyroscope`, whose `ReplicaPlacement` is `{"node":1}`, reported by one data node
- **THEN** the command exits 1 and the output holds a row with volume `7`, collection `pyroscope`, expected copy count `2` and actual copy count `1`.

#### Scenario: A volume with an extra copy
- **WHEN** the fake master reports volume `8` of collection `pyroscope`, whose `ReplicaPlacement` is `{"node":1}`, from three data nodes
- **THEN** the command exits 1 and the row holds expected copy count `2`, actual copy count `3` and `-` in the down volume server column.

### Requirement: The copy counts of a row
The expected copy count of a volume SHALL be `node` + `rack` + `dc` + 1 of the `ReplicaPlacement`
that its data nodes report, and the actual copy count SHALL be the number of data nodes that report
the volume in the body of `GET /vol/status`. When the data nodes report more than one placement for
one volume, the expected count SHALL be the largest copy count of them.

#### Scenario: A volume whose data nodes report two placements
- **WHEN** two data nodes report volume `9` with `ReplicaPlacement` `{"node":1}` and one data node reports it with `{"node":2}`
- **THEN** volume `9` holds expected copy count `3` and actual copy count `3`, so the command prints no row for it.

#### Scenario: A volume with a replication of one copy
- **WHEN** the fake master reports a volume whose `ReplicaPlacement` has no `node`, `rack` or `dc` count, from one data node
- **THEN** the command prints no row for that volume.

### Requirement: The check passes when every volume has its replication count
The command SHALL print the pass line and exit 0 when no volume has a copy count that differs
from its replication, and it MUST print no offending row then.

#### Scenario: All volumes replicated
- **WHEN** a test runs `uv run devops k8s seaweedfs-check` against a fake master that reports every volume with its replication count
- **THEN** the command exits 0 and the output holds no offending row.

#### Scenario: Master with no volume
- **WHEN** the fake master answers `/vol/status` with `Volumes` that holds no data center
- **THEN** the command exits 0 and prints the pass line naming `0` volumes.

### Requirement: The down volume server
The command SHALL read the pods of the namespace with the label selector
`app.kubernetes.io/component=volume`, and SHALL name in the down volume server column of each row
whose actual copy count is below the expected copy count each pod whose `status.phase` is not
`Running` or whose `Ready` condition is not `True`. It MUST NOT name a data node address, a
ClusterIP or a host name in its output.

#### Scenario: One volume server pod is not ready
- **WHEN** the pod list holds three volume server pods, of which `object-store-volume-1` has phase `Pending`
- **THEN** the row of each volume with fewer copies than its replication names `object-store-volume-1`, and no row holds a data node address of the sample.

#### Scenario: Every volume server pod is ready
- **WHEN** every pod of the pod list is `Running` with the `Ready` condition `True`
- **THEN** the down volume server column of each row with fewer copies holds `-`.

#### Scenario: No private address in the output
- **WHEN** the sample data node ids are addresses such as `192.0.2.11:8444` and `192.0.2.12:8444`
- **THEN** the output of the command holds no part of those addresses.

### Requirement: The check is read-only
The command SHALL make only `GET` requests to the master HTTP port, and SHALL call `kubectl` only
with `get`, `port-forward` and no verb that writes. It SHALL forward the master port of the
namespace with `forward_service` of `src/devops_cli/k8s/service_probe.py` and MUST define no
second copy of the forward. With `--dry-run` it SHALL print each call that it would make and MUST
make no request and start no process.

#### Scenario: Dry run
- **WHEN** a test runs `uv run devops k8s seaweedfs-check --dry-run` with the process and HTTP fakes installed
- **THEN** the command exits 0, the output lists the `kubectl get` of the Services, the `kubectl get` of the pods, the port-forward and the two `GET` requests `"/dir/status"` and `"/vol/status"` of the master, and the process fake and the HTTP fake record no call.

#### Scenario: Read requests only
- **WHEN** the command runs against a fake master and a fake pod list
- **THEN** every request that the HTTP fake records is a `GET` to the local forward, and every `kubectl` call that the process fake records has the verb `get` or `port-forward`.

### Requirement: The master Service of the namespace
The command SHALL select the one Service of the namespace that publishes the master HTTP port, and
SHALL use the name of `--service` instead when the option is given. It MUST stop with a stated
reason when no Service publishes the port or when more than one Service does.

#### Scenario: One Service with the master port
- **WHEN** the fake `kubectl get service` answer holds one Service with a port `9333` and one Service with a port `8080`
- **THEN** the port-forward names the Service with port `9333` and no other Service.

#### Scenario: Two Services with the master port
- **WHEN** the fake answer holds two Services with a port `9333`
- **THEN** the command exits 1 with a reason that names the option `--service`, and it makes no HTTP request.

#### Scenario: Service option
- **WHEN** a test runs the command with `--service master`
- **THEN** the port-forward names `svc/master` and the command makes no `kubectl get service` call.

### Requirement: Forward to the master
The command SHALL wait for `/dir/status` on the forward before it reads `/vol/status`, SHALL stop
the forward when it ends, and MUST stop with a stated reason, sending no `/vol/status` request,
when the forward ends at once or `/dir/status` gives no answer.

#### Scenario: The forward ends at once
- **WHEN** the process fake answers the forward with a child that has ended
- **THEN** the command exits 1 with a stated reason and the HTTP fake records no `/vol/status` request.

#### Scenario: Health gives no answer
- **WHEN** `/dir/status` gives no answer
- **THEN** the command exits 1, reads no `/vol/status` and stops the forward.

### Requirement: The command is registered
The `devops k8s` command group SHALL register the command `seaweedfs-check`, which SHALL take the
options `--namespace`, `--service`, `--port`, `--local-port`, `--context` and `--dry-run`, and the
command SHALL declare the dry-run class `request-plan`.

#### Scenario: Help lists the command
- **WHEN** a test runs `uv run devops k8s --help`
- **THEN** the output lists `seaweedfs-check`.

#### Scenario: Options of the command
- **WHEN** a test runs `uv run devops k8s seaweedfs-check --help`
- **THEN** the output lists `--namespace`, `--service`, `--port`, `--local-port`, `--context` and `--dry-run`.

### Requirement: Context
The command SHALL pass `--context` to every `kubectl` call.

#### Scenario: Context option
- **WHEN** a test runs the command with `--context test-ctx`
- **THEN** every recorded `kubectl` call names the context `test-ctx`.

### Requirement: Hermetic tests
The tests of the module and of the command MUST run with the process and HTTP fakes and MUST NOT
skip on the state of the host.

#### Scenario: No cluster
- **WHEN** the suite runs on a host with no cluster
- **THEN** each test of the module and of the command runs to a pass or a fail, none skips, and no test opens a socket.
