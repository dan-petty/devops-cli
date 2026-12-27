## ADDED Requirements

### Requirement: The CPU throttling fact counts a pod under gVisor
For the pods whose CPU periods the kernel counts on the series of the pod only, the shipped fact `prometheus.cpu_throttling` SHALL give one row for each value of the label `app.kubernetes.io/component`, or the name of the pod when it has none, in the label `workload`. A pod whose containers count periods SHALL have its rows by container name only. The base of the fact SHALL read the series of the pods and of the containers.

#### Scenario: A pod under gVisor has one row
- **WHEN** a pod has 100 periods in a minute with 40 throttled on the series of the pod, the counters of its containers stay at 4, and the pod has no component label
- **THEN** the fact has one row with the name of the pod and the ratio 0.4

#### Scenario: The pods of one component have one row
- **WHEN** two such pods have the component `roadmap-stage`, with 40 and 60 throttled of 100 periods in a minute, and the labels of one pod change in the window
- **THEN** the fact has one row with the workload `roadmap-stage` and the ratio 0.5

#### Scenario: A pod whose containers count periods has no row of the pod
- **WHEN** two containers of a pod are throttled in 45 % and 30 % of their periods, and the series of the pod holds the sum of both
- **THEN** the fact has one row for each container and no other row

#### Scenario: One component with and without gVisor
- **WHEN** one pod of the component `api` counts its periods on its containers, and a second pod of it runs under gVisor and is throttled in 60 % of its periods
- **THEN** the row of the workload `api` has the ratio 0.6

#### Scenario: A container with one sample in the window
- **WHEN** the counter of the container of a short job has one sample of 900 periods, and the series of its pod has an increase
- **THEN** the fact has no row for the pod
