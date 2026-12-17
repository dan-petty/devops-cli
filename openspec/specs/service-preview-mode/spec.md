# service-preview-mode Specification

## Purpose

Preview mode lets the roadmap Service start and serve health probes without GitHub App credentials or a webhook secret, while refusing outbound GitHub writes and inbound webhook deliveries.

## Requirements

### Requirement: Start without GitHub credentials
The roadmap Service SHALL start and serve `/healthz` with no GitHub App private key and no webhook secret when the setting `service.preview` is true.

#### Scenario: Preview settings with empty credentials
- **WHEN** a test builds the app with `service.preview` true, an empty GitHub App private key and an empty webhook secret, and requests `/healthz`
- **THEN** the response status is 200 and the body holds the health payload, as `tests/service/test_preview_mode.py` asserts

### Requirement: Refuse GitHub writes in preview
The Service MUST refuse each write request to GitHub in preview mode and MUST log the refusal.

#### Scenario: Write request with preview mode on
- **WHEN** a test sends a POST request through the GitHub client with `service.preview` true and a mock transport that records each request
- **THEN** the client raises the preview write refusal error before the transport sees a request, and one WARNING log names the method and the path, as `tests/service/test_preview_write_guard.py` asserts

### Requirement: Refuse webhooks in preview
The Service MUST reject each webhook request in preview mode with status 503 and MUST log the rejection.

#### Scenario: Webhook request with preview mode on
- **WHEN** a test sends a POST request to the webhook route with `service.preview` true and an empty webhook secret
- **THEN** the response status is 503 and one WARNING log names the refused webhook, as `tests/service/test_preview_webhook.py` asserts

### Requirement: Keep the strict start check outside preview
The Service MUST fail its start check when preview mode is off and the GitHub App private key or the webhook secret is empty.

#### Scenario: Default settings with an empty private key
- **WHEN** a test builds the app with `service.preview` false and an empty GitHub App private key
- **THEN** the start check raises the settings error that names the missing private key, as `tests/service/test_preview_mode.py` asserts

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

### Requirement: Start with no managed repository in preview
The roadmap Service SHALL start with an empty `service.repos` list when `service.preview` is true. The Service MUST refuse an empty `service.repos` list when `service.preview` is false.

#### Scenario: Preview settings with an empty repos list
- **WHEN** a test runs the start check with `service.preview` true and `service.repos` empty, builds the app, and requests `/healthz` and `/readyz`
- **THEN** each response status is 200, as `tests/service/test_preview_mode.py` asserts

#### Scenario: Empty repos list outside preview
- **WHEN** a test runs the start check with `service.preview` false and `service.repos` empty
- **THEN** the start check raises the settings error that names `service.repos`, as `tests/service/test_preview_mode.py` asserts
