## ADDED Requirements

### Requirement: A failed node read stops an agent apply at drain check
An agent apply SHALL read the node of a disruptive host before it judges the agent guards. When that read has a problem, the apply SHALL stop the host at its first change step, `drain check`, or `cordon` for a host with no drain, with the read problem as the reason, and SHALL change no node.

#### Scenario: The first node read fails and the next read would succeed
- **WHEN** an offline test gives the cluster a fake whose first read of the node of the host has a problem and whose next read returns that node, and an agent at `full` applies a plan with a `reboot` on that node
- **THEN** the apply exits 1, the host stops at the step `drain check` with the read problem as the reason, and the fake records no cordon, no drain, no drain check and no run of the host

#### Scenario: The node read of a host with no drain fails
- **WHEN** an agent at `full` applies a plan of a host whose disruptive class is `service-restart-nodrain:demo`, and the first read of the node of the host has a problem
- **THEN** the apply exits 1, the host stops at the step `cordon` with the read problem as the reason, and the fake records no cordon

### Requirement: One node read feeds the control-plane guard
An agent apply SHALL read the node of a disruptive host one time before the agent guards and SHALL judge the control-plane role from the document of that read. The apply SHALL make no other read of that node before its first change step.

#### Scenario: The control-plane guard uses the document of the single read
- **WHEN** an offline test gives the cluster a fake that counts the reads of the node of the host and returns a document of a control-plane node, and an agent at `full` applies a plan with a `reboot` on that node
- **THEN** the apply exits 1, the host stops at the step `drain check` with the control-plane reason, and the fake records one read of that node and no cordon

### Requirement: A failed pod read stops an agent apply
An agent apply SHALL stop a host when the read of the pod of the process has a problem, and SHALL report that problem as the reason. That answer SHALL be different from the answer that the process runs in no pod.

#### Scenario: The pod read has a problem
- **WHEN** an offline test gives the cluster a fake whose read of the pod has a problem other than `pods "<name>" not found` for that pod, and an agent at `full` applies a plan of a disruptive host that is not a control-plane node
- **THEN** the apply exits 1, the host stops at the step of its first change with the problem of the pod read as the reason, and the fake records no cordon, no drain, no drain check and no run of the host

### Requirement: An agent in no pod still applies
An agent apply SHALL pass the own-node guard when the process runs in no pod, and SHALL go on to the drain check of a disruptive host that is not a control-plane node. A read of the pod SHALL answer that the process runs in no pod when the process names no pod and when the cluster holds no pod of that name.

#### Scenario: The process names no pod
- **WHEN** an offline test sets neither `POD_NAME` nor `HOSTNAME`, and an agent at `full` applies a plan of a disruptive host that is not a control-plane node
- **THEN** the apply passes the guards and records the drain check of that node (`kubectl drain --dry-run=server`)

#### Scenario: The cluster holds no pod of the name of the process
- **WHEN** an offline test gives the cluster a fake whose pod read reports `pods "<name>" not found` for that pod, and an agent at `full` applies that plan
- **THEN** the apply passes the guards and records the drain check of that node

#### Scenario: The pod read gives the node of the process
- **WHEN** an offline test gives the cluster a fake whose pod read of the named pod gives the node of the host, and an agent at `full` applies a plan of a disruptive host on that node
- **THEN** the apply exits 1, the host stops at the step of its first change with the own-node reason, and the fake records no cordon and no drain
