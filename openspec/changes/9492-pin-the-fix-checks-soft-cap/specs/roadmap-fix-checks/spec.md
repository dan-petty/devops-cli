# Spec Delta

## ADDED Requirements

### Requirement: The cluster ConfigMap names the soft cap setting
The comment of `roadmap.fix_checks` in `k8s/devops/configmap.yaml` SHALL name `roadmap.fix_checks.soft_cap_rounds`, its default of 3 and its hard cap of 5, and the file SHALL set no value for it.

#### Scenario: The ConfigMap renders with the comment
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs, and `git grep -n -F 'roadmap.fix_checks.soft_cap_rounds' -- k8s/devops/configmap.yaml` runs
- **THEN** the hook exits 0 with `kubeconform (rendered product base k8s/devops)` passed, and the grep prints one line, the comment of the block `fix_checks`

## MODIFIED Requirements

### Requirement: The step admits only bot pull requests and enforces bounds
The step `fix-checks` SHALL judge only open bot pull requests. It SHALL stop on an `owner/*` label of the pull request or the item, but not on the Service's own `owner/service`. When an expected head is given, the step SHALL skip when the remote head differs. It SHALL enforce a soft cap of `roadmap.fix_checks.soft_cap_rounds` rounds (3 by default, more while the errors fall), a hard cap of 5 rounds, and at most 3 heads with a failed check per pull request.

#### Scenario: A pull request with an owner label stops
- **WHEN** `fix-checks` runs on a pull request with an `owner/human` or `owner/agent` label
- **THEN** the step stops and makes no changes

#### Scenario: The claim of the Service does not stop the step
- **WHEN** `fix-checks` runs on a pull request and an item that hold `owner/service`
- **THEN** the step judges the failed check

#### Scenario: A moved head returns skipped
- **WHEN** the head of the pull request differs from the expected head
- **THEN** the step returns skipped

#### Scenario: Caps enforce round limits
- **WHEN** a pull request reaches 5 rounds or reaches the soft cap without error reduction
- **THEN** the step halts further attempts

#### Scenario: Head cap stops after 3 heads
- **WHEN** a pull request already has 3 distinct heads recorded and a new head arrives with a failed check
- **THEN** the step halts further attempts

#### Scenario: A draft whose checks pass after the third repair is marked ready
- **WHEN** the step runs with `--confirm` on the head that its third repair pushed, every check passes, and `draft_readiness` answers ready
- **THEN** the step marks the draft ready and returns `ready`
