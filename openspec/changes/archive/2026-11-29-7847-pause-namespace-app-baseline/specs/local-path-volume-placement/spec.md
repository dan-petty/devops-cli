## ADDED Requirements

### Requirement: Pause namespace-tracking Application under `--allow-baseline`

When `--allow-baseline` opens a Pod Security `baseline` window on a `restricted` namespace, `plan_volume_move` SHALL also read the Argo CD tracking annotation of the `Namespace` object and include that Application in the paused Applications before relabeling and until `restricted` is restored.

#### Scenario: Separate Application manages the Namespace manifest

- **WHEN** a namespace enforcing `restricted` is tracked by Argo CD Application `base` while its claim is tracked by `devops` and `--allow-baseline` is set
- **THEN** `base` is paused and settled before `pod-security.kubernetes.io/enforce=baseline` is applied and resumed only after `restricted` is restored

#### Scenario: Move without `--allow-baseline` skips the namespace Application

- **WHEN** the same move runs without `--allow-baseline`
- **THEN** `base` is not added to the paused Applications
