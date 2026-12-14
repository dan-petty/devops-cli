## ADDED Requirements

### Requirement: Credential-free preview Kustomize stack
The repository SHALL hold a Kustomize stack at `k8s/preview` that `kubectl kustomize` renders into `ConfigMap`, `Deployment`, and `Service` objects with `service.preview: true`, no cluster-scoped kind, no `Namespace` object, and no `Secret` or Secret reference (`secretKeyRef`, `secretName`, `secretRef`).

#### Scenario: Render preview stack without cluster-scoped objects or Secrets
- **WHEN** `kubectl kustomize k8s/preview` runs
- **THEN** the command exits 0, outputs at least one Kubernetes object, and emits no cluster-scoped kind, no `Namespace` object, no `Secret`, and no Secret reference

### Requirement: Label-gated preview image publish workflow
`.github/workflows/preview-image.yml` SHALL build and push `ghcr.io/<repo>/service` tagged with the pull request head commit SHA only when a same-repository pull request carries the `preview` label, and SHALL skip unlabelled or fork pull requests.

#### Scenario: Workflow passes actionlint and zizmor
- **WHEN** `actionlint` and `zizmor` check `.github/workflows/preview-image.yml`
- **THEN** both exit 0 with no finding
