## MODIFIED Requirements

### Requirement: kubeconform reads the one report object that it writes
The kubeconform adapter SHALL run the kubeconform on PATH with `-output json`. The parser SHALL give one HIGH finding for each resource with the status `statusInvalid` or `statusError`. The finding SHALL be at `<manifest>:<Kind>/<name>`, or at `<manifest>` when the resource has no kind. The parser SHALL give no finding for `statusValid` or `statusSkipped`.

#### Scenario: kubeconform finds two invalid resources and one it cannot validate
- **WHEN** kubeconform 0.8.0 validates a manifest directory and exits 1. It reports the ConfigMap `settings` and the Service `web` as `statusInvalid`, and the Widget `blue` as `statusError`
- **THEN** the scan ran, and its findings are three HIGH findings, at `k8s/app.yaml:Widget/blue`, `k8s/app.yaml:ConfigMap/settings` and `k8s/app.yaml:Service/web`, in the order of the report

#### Scenario: A verbose report also lists valid and skipped resources
- **WHEN** the parser reads a kubeconform 0.8.0 `-verbose` report with one resource of each status
- **THEN** the findings are two HIGH findings, for the `statusError` resource and the `statusInvalid` resource

#### Scenario: kubeconform finds nothing
- **WHEN** kubeconform writes `{"resources": []}` and exits 0
- **THEN** the scan ran and has no finding

#### Scenario: kubeconform reports a file that does not parse
- **WHEN** the parser reads a report with a `statusError` resource of `k8s/app.yaml` that has an empty `kind` and an empty `name`
- **THEN** the finding is one HIGH finding at `k8s/app.yaml`

### Requirement: kubeconform validates only the manifests of the target
The kubeconform adapter SHALL give kubeconform only the path of each Kubernetes manifest of the target, and of each YAML file of the target that does not parse and is not a Helm template. Each file SHALL be one that git lists and does not ignore. When the target holds no such file, the scan SHALL be `not_applicable`, and kubeconform SHALL NOT start.

#### Scenario: A directory holds manifests and other YAML and JSON files
- **WHEN** the adapter validates a directory with a manifest and other YAML and JSON files. The other files are a Helm values file, a Helm template, a dashboard, a workflow, a package file, and a manifest that git ignores
- **THEN** kubeconform starts once, and its command names only the manifest

#### Scenario: A directory holds no manifest
- **WHEN** the adapter validates a directory that holds no manifest and no YAML file that does not parse, other than a Helm template
- **THEN** the outcome status is `not_applicable`, the reason is `No Kubernetes manifest in the target`, and kubeconform does not start

#### Scenario: A directory holds YAML files that devops-cli cannot load
- **WHEN** the adapter validates a directory with `broken.yaml` that holds `bad: [unclosed`, a ConfigMap with the value `op: =`, an `mkdocs.yml` with a `!!python/name:` tag, a `.gitlab-ci.yml` with a `!reference` tag whose script text holds `apiVersion: v1`, and a Helm template with `name: {{ .Release.Name }}`
- **THEN** kubeconform starts once, and its command names only `broken.yaml` and the ConfigMap
