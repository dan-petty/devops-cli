## ADDED Requirements

### Requirement: The k8s row validates rendered product manifests with kubeconform
The `k8s` row of `devops ci` SHALL pass the `kubectl kustomize k8s/devops` render output (and SHALL NOT pass a `kustomization.yaml` file) to the kubeconform runner with `-strict`, `-schema-location default`, and a commit-pinned `datreeio/CRDs-catalog` schema location using a 40-character commit SHA (and not `main`).

#### Scenario: Schema error in a rendered manifest fails the k8s row
- **WHEN** a rendered fixture manifest has a schema error reported by kubeconform
- **THEN** the `k8s` row check reports a failure naming the manifest error and exits non-zero

#### Scenario: Missing kubeconform on PATH fails the k8s row
- **WHEN** `kubeconform` is absent from `PATH`
- **THEN** the `k8s` row check fails and states that `kubeconform` is required

#### Scenario: Uncatalogued custom resource fails unless listed with a reason in k8s/kubeconform-skip.yaml
- **WHEN** a rendered fixture contains a custom resource kind missing from default schemas and the pinned CRD catalog
- **THEN** the `k8s` row check fails unless `k8s/kubeconform-skip.yaml` lists that kind with a non-empty reason, in which case the check prints the reason and passes

### Requirement: Static Analysis installs kubeconform and skips duplicate Security Scan execution
The `static` (`Static Analysis`) job in `.github/workflows/ci.yml` SHALL include `kubeconform` in its `./.github/actions/devtools-commands` step (without calling `devops install-tools`), and the `Security Scan` step SHALL pass `--skip bandit,trivy,kubelinter,kubeconform`.

#### Scenario: Static Analysis workflow configuration validates rendered manifests once
- **WHEN** a check inspects `.github/workflows/ci.yml`
- **THEN** `devtools-commands` in job `static` includes `kubeconform`, no step calls `devops install-tools`, and `Security Scan` skips `kubeconform`
