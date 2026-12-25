---
applies_to:
  - "tool:kubeconform"
sources:
  - "https://github.com/yannh/kubeconform"
reviewed: "2026-12-25"
tags:
  - "kubeconform"
  - "k8s"
  - "kubernetes"
---

# Kubeconform Tool Reference Manual

## 1. Overview & Operational Mandate
Kubeconform is a high-speed Kubernetes manifest validator based on OpenAPI JSON schemas. It checks whether Kubernetes resource YAML files strictly conform to declared Kubernetes API specifications without requiring a live cluster connection.

In `devops-cli`, Kubeconform is integrated via `devops k8s validate` and `run_kubeconform_validation()` under `src/devops_cli/security/kubeconform.py`. The devtools image installs `kubeconform`, and devops-cli finds it on PATH.

`kubeconform -output json` writes one JSON object, `{"resources": [...]}`. Each resource has `filename`, `kind`, `name`, `version`, `status` and `msg`, and an invalid resource also has `validationErrors`. The adapter gives one HIGH finding at `<manifest>:<Kind>/<name>` for each resource with `statusInvalid` or `statusError`. A resource with no kind, such as a file that does not parse, gives a finding at `<manifest>` alone. A resource with `statusValid` or `statusSkipped`, which only `-verbose` lists, is no finding. When kubeconform is not on PATH, the scan is `unavailable` and `devops k8s validate` exits 1: no hand-written check replaces the tool. `devops k8s validate` exits 1 when it has a finding.

kubeconform reads each YAML and JSON file of a directory that it gets. It reports each file that is not a manifest, such as a Helm values file, as `statusError`. Thus the adapter gives kubeconform the path of each manifest of the target that git lists and does not ignore, and no other file. A manifest is a YAML or JSON file with a document that has `apiVersion`. The adapter also gives kubeconform each YAML file that does not parse and that is not a Helm template, so the parse error of kubeconform becomes a finding. A Helm template holds `{{` and `}}`, is below the `templates` directory of a chart (a directory with a `Chart.yaml`) and stays out. A target is `not_applicable` when it holds no manifest and no such file: kubeconform does not start, and `devops k8s validate` exits 1.

Helm needs the key `apiVersion` and needs no `kind` in `Chart.yaml`. It is no object of a cluster, and kubeconform has no schema for it. The adapter leaves out a file named `Chart.yaml` when each manifest document in it holds no `kind` key. A `Chart.yaml` that holds a manifest document with a `kind` stays in the list. A file with another name that holds `apiVersion` and no `kind` stays a finding. A target with only a Helm `Chart.yaml` is `not_applicable`, and `devops k8s validate` exits 1 (#11582).

A kustomization document has the API group `kustomize.config.k8s.io`. It is not an object of a cluster, and kubeconform has no schema for it. The adapter leaves out a file that holds only kustomization documents, whatever its file name. When a file also holds another manifest, the adapter keeps the file and skips each kustomization document with `-skip <apiVersion>/<Kind>`. In such a file, a kustomization document with no `kind` stays a finding, because kubeconform cannot skip it. A target with only kustomization files is `not_applicable`, and `devops k8s validate` exits 1.

Kubeconform reads each schema from its default location on `raw.githubusercontent.com`, so a validation needs the network. The option `-schema-location` of kubeconform replaces this location, unless one of the values is `default`.

`devops k8s validate` accepts `--schema-location` more than once and keeps the default location in use:

- The default location comes first. When you give `default` as one of the values, it keeps its place.
- A value that is not `default` and does not start with `http` is a path of the current directory. The command makes it absolute, because kubeconform starts in the folder of the manifests.
- kubeconform reads the locations in order and stops at a failed download. With no network, give the local location first and `default` last.
- The MCP tool `k8s_validate` takes no schema location, because a URL or a path that a model gives is untrusted input.

A kind that no location knows stays a finding with the description `could not find schema for <Kind>`, and the command exits 1. The table shows the title and the fix. Use `--json` to see the description.

## 2. Key Capabilities
- **Validation without a cluster**: Validates manifests against the Kubernetes JSON schemas, with no cluster connection.
- **Strict Schema Enforcement**: Flags undeclared extra properties and structural anomalies with `--strict`.
- **Target Kubernetes Versions**: Supports arbitrary Kubernetes target versions (`--kubernetes-version 1.30.0`).

## 3. CLI Invocations
```bash
# Validate manifests in current directory against latest schema
devops k8s validate .

# Validate specific deployment file against Kubernetes 1.31.0
devops k8s validate k8s/deployment.yaml --kubernetes-version 1.31.0

# Validate custom resources with the default schemas and the schemas of a CRD catalog
devops k8s validate k8s/ \
  --schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json'

# Validate with local schemas first, for a host with no network
devops k8s validate k8s/ \
  --schema-location './schemas/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json' \
  --schema-location default

# Export validation errors as JSON
devops k8s validate . --json
```

## 4. Native Persona Tool Registration
- **Registered Tool**: `k8s_validate_manifests`
- **Personas**: `devsecops`, `architect`, `qa`
