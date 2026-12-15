# Spec Delta

## ADDED Requirements

### Requirement: The start gate line names the condition that opened it

The start gate of a pod with a store SHALL log one message for the Lease condition and one message for the sentinel condition, and each message SHALL name only the condition that opened the gate. Each message SHALL start with `The start gate of the Service opened`.

#### Scenario: The sentinel read opens the gate

- **WHEN** a test opens the gate of a standby pod with a store that holds the sentinel
- **THEN** the pod logs one line with the prefix `The start gate of the Service opened`, that line holds `roadmap:v1:sentinel` and `EXISTS`, and that line holds neither `roadmap-service-rows` nor the word `Lease`

#### Scenario: The Lease opens the gate

- **WHEN** a test opens the gate of a standby pod when the other pod gives the Lease back and the store holds no sentinel
- **THEN** the pod logs one line with the prefix `The start gate of the Service opened`, that line holds `roadmap-service-rows` and says that the pod did not read the sentinel, and that line holds no `roadmap:v1:sentinel`

#### Scenario: The line of the new pod of the next rollout

- **WHEN** an agent runs the Loki query `{namespace="devops"} |= "start gate of the Service opened"` and selects the line of the new pod
- **THEN** the line names `roadmap-service-rows` or `roadmap:v1:sentinel`, and not both

### Requirement: The valkey-roadmap section says what a missing sentinel after a rollout means

The `A missing sentinel` bullet of the `valkey-roadmap` section of `docs/CLUSTER.md` SHALL state that a missing sentinel right after a rollout means that nobody set up the store, and that the key never existed. It SHALL give the same case as the row of `ValkeyRoadmapSentinelMissing` in `k8s/README.md`.

#### Scenario: The sentence of the runbook

- **WHEN** an agent runs `git grep -n "missing sentinel right after a rollout" -- docs/CLUSTER.md`
- **THEN** the command prints one line, and that line is the `A missing sentinel` bullet of the `valkey-roadmap` section
