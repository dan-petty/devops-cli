## MODIFIED Requirements

### Requirement: An evicted stage Job is free 3 times on one body
A Job that is gone, or that the kubelet evicted for a reason that is no limit of the pod, SHALL leave its item due at once with no failure mark, 3 times on one body. A later eviction on the same body SHALL record the failure class `ci_infra`. A pod that the kubelet evicted over the storage limit of its own volume SHALL record the failure class `limit_reached` at the first eviction, and SHALL use no free eviction.

#### Scenario: A Job that is gone
- **WHEN** the check-out names a Job that the list does not hold
- **THEN** the item holds the result `evicted`, no failure mark and an eviction count of 1, and the round creates its Job again

#### Scenario: The fourth eviction on one body
- **WHEN** the Job of the item is gone for the fourth time on one body
- **THEN** the item holds the failure class `ci_infra`, waits, and holds no count toward the split

#### Scenario: An eviction over the storage limit
- **WHEN** the pod of the Job has the reason `Evicted` and a message that names a volume over its limit
- **THEN** the item holds the failure class `limit_reached` at the first eviction and no eviction count, and the stage result line logs the class

#### Scenario: An eviction by a node under pressure
- **WHEN** the pod of the Job has the reason `Evicted` and a message that says the node was low on a resource
- **THEN** the item holds the result `evicted`, no failure mark and an eviction count of 1

#### Scenario: An orphan of a recovered item
- **WHEN** the cleanup row removes the orphan of an item that the stage row freed
- **THEN** the item keeps its failure marks, its count and `stage.evictions`, and a later round inside the wait leaves it out as `failed_lately`
