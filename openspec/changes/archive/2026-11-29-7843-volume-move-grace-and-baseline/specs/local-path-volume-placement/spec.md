## ADDED Requirements

### Requirement: Grace-period pod deletion wait in volume move

`devops k8s volume move` SHALL read each mounting workload's `terminationGracePeriodSeconds` (default `30`) and wait at least `max(300, max_grace + 30)` seconds for pods to delete during workload stop.

#### Scenario: Slow termination grace period exceeds default wait

- **WHEN** a mounting Deployment defines `terminationGracePeriodSeconds: 660`
- **THEN** `stop_workloads` waits `690` seconds for each pod deletion and completes without timing out at `300` seconds.

### Requirement: Explicit `--allow-baseline` Pod Security window

`devops k8s volume move` SHALL accept `--allow-baseline` (default off) to temporarily label a `restricted` namespace to `baseline` after pausing and settling Argo CD, run `pv-migrate` as root, and restore `restricted` before resuming Argo CD or on rollback.

#### Scenario: Move succeeds or rolls back with `--allow-baseline` on a restricted namespace

- **WHEN** the operator passes `--allow-baseline` on a namespace enforcing Pod Security `restricted`
- **THEN** the namespace switches to `baseline` only after Argo CD pauses, `pv-migrate` runs without `--non-root`, and `restricted` is restored before Argo CD unpauses.

#### Scenario: Non-restricted namespace ignores `--allow-baseline`

- **WHEN** the operator passes `--allow-baseline` on a namespace not enforcing Pod Security `restricted`
- **THEN** no Pod Security namespace label changes occur during the move.
