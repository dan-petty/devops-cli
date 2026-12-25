# k8s-validate Specification

## Purpose
The `devops k8s validate` command validates Kubernetes manifests against their JSON schemas with the kubeconform on PATH. It never reports a pass when kubeconform did not run.

## Requirements

### Requirement: A validation that did not run is no pass
When kubeconform did not run, the `devops k8s validate` command SHALL exit 1 and say that the validation did not run. It SHALL give the status and the reason of the scan. It SHALL NOT say that the manifests are valid.

#### Scenario: kubeconform is not on the path
- **WHEN** `devops k8s validate <manifest>` runs and no directory of PATH holds kubeconform
- **THEN** the command says that the kubeconform validation is `unavailable` because `Binary 'kubeconform' not found on PATH`, says no pass, and exits 1

#### Scenario: The target holds no manifest
- **WHEN** `devops k8s validate <directory>` runs over a directory that holds no Kubernetes manifest and no YAML file that does not parse, other than a Helm template
- **THEN** the command says that the kubeconform validation is `not_applicable` because `No Kubernetes manifest in the target`, says no pass, and exits 1

### Requirement: A clean validation passes
The `devops k8s validate` command SHALL say that the manifests are valid only when kubeconform ran and reported no invalid resource, and SHALL then exit 0.

#### Scenario: kubeconform finds nothing
- **WHEN** `devops k8s validate <manifest>` runs, and kubeconform writes `{"resources": []}` and exits 0
- **THEN** the command says that the manifests are valid and exits 0

### Requirement: Unparseable YAML is reported as a finding
`devops k8s validate` SHALL give kubeconform each YAML file of the target that does not parse, and SHALL report each finding that kubeconform returns for it. A file that does not parse, holds `{{` and `}}` and lies below the `templates` directory of a chart (a directory with a `Chart.yaml`) is a Helm template, and the command SHALL NOT give it to kubeconform. The result SHALL be the same when the target is that chart or its `templates` directory.

#### Scenario: Valid manifest beside an unparseable YAML file and a Helm template
- **WHEN** a test runs `devops k8s validate` on a folder with a valid ConfigMap in `ok.yaml`, `broken.yaml` holding `bad: [unclosed`, and a chart with `chart/Chart.yaml` and a Helm template in `chart/templates/deploy.yaml` holding `apiVersion: apps/v1` and `name: {{ .Release.Name }}`, and the kubeconform fake reports `statusError` for `broken.yaml`
- **THEN** the command prints the finding for `broken.yaml`, prints no finding for `chart/templates/deploy.yaml`, and exits 1

#### Scenario: A target with only an unparseable YAML file
- **WHEN** a test runs `devops k8s validate` on a folder that holds only `broken.yaml` with `bad: [unclosed`, and the kubeconform fake reports `statusError` for it
- **THEN** kubeconform starts with `broken.yaml` in its arguments, the command prints the finding, and the command exits 1

#### Scenario: A broken manifest with template brackets outside a templates directory
- **WHEN** a test runs `devops k8s validate` on a folder with a valid ConfigMap in `ok.yaml` and `alerts/alert.yaml` holding `name: {{ x }}` and `broken: [unclosed`, and the kubeconform fake reports `statusError` for `alerts/alert.yaml`
- **THEN** kubeconform starts with `alerts/alert.yaml` in its arguments, the command prints the finding for it, and the command exits 1

#### Scenario: The target is the templates directory of a chart
- **WHEN** a test reads the manifests of `chart/templates`, which holds a Helm template, and `chart` holds a `Chart.yaml`
- **THEN** the set holds no Helm template

#### Scenario: A broken file below a templates directory is no Helm template
- **WHEN** a test reads the manifests of a tree with a broken file below `chart/templates` that holds no `{{`, or a broken file with `{{` below a `templates` directory with no `Chart.yaml` beside it
- **THEN** the set holds the broken file

### Requirement: A finding exits with code 1 in each output format
`devops k8s validate` SHALL exit with code 1 after it prints at least one finding, in table output and in each serialized output format. It SHALL exit 0 only when kubeconform ran and reported no finding.

#### Scenario: A finding in table output and in each serialized format
- **WHEN** a test runs `devops k8s validate` on a manifest that has a schema finding with `--format table`, with `--json`, and with each of `--format json`, `--format yaml` and `--format yml`
- **THEN** each run prints the finding and exits with code 1

### Requirement: Repeated schema location option
`devops k8s validate` SHALL accept `--schema-location` more than once and SHALL pass each distinct value to the kubeconform command in the given order. When a person gives `default` as one of the values, it SHALL keep its place. When a person gives values but not `default`, the command SHALL pass `default` before them.

#### Scenario: Two schema locations
- **WHEN** a test runs `devops k8s validate <folder> --schema-location https://schema-a.example --schema-location https://schema-b.example`
- **THEN** the kubeconform command contains `-schema-location default`, `-schema-location https://schema-a.example` and `-schema-location https://schema-b.example` in that order

#### Scenario: No schema location
- **WHEN** a test runs `devops k8s validate <folder>` with no `--schema-location`
- **THEN** the kubeconform command contains no `-schema-location` argument and keeps the default schema location of kubeconform

### Requirement: A local schema location is a path of the caller
`devops k8s validate` SHALL read a `--schema-location` value that is not `default` and does not start with `http` as a path of the directory in which the person runs the command. It SHALL pass the absolute path to kubeconform and SHALL keep the text of a path template. The dry-run plan SHALL print the same values.

#### Scenario: A relative path template and the default given last
- **WHEN** a test runs `devops k8s validate manifests --schema-location ./schemas/{{.ResourceKind}}.json --schema-location default` in the parent directory of `manifests`
- **THEN** the kubeconform command contains `-schema-location <parent directory>/schemas/{{.ResourceKind}}.json` and then `-schema-location default`, and no other schema location

#### Scenario: The dry-run plan of a relative path
- **WHEN** a test runs the same command with `--dry-run`
- **THEN** the plan prints `-schema-location <parent directory>/schemas/{{.ResourceKind}}.json`, and no kubeconform starts

### Requirement: The MCP tool takes no schema location
The MCP tool `k8s_validate` SHALL publish no `schema_locations` parameter and SHALL refuse a call that gives one, because a URL or a path that a model gives is untrusted input. The command `devops k8s validate` SHALL keep the option `--schema-location` for a person.

#### Scenario: A call with a schema location
- **WHEN** a client calls the MCP tool `k8s_validate` with `schema_locations` holding `https://schema-a.example`
- **THEN** the reply is an error of the kind `HALLUCINATED_PARAM`, and no kubeconform starts

### Requirement: Kustomization document gives no finding
`devops k8s validate` SHALL report no finding for a file that holds only kustomization documents of group `kustomize.config.k8s.io`, whatever its file name, and for a kustomization document that has a `kind` and no comma in its `apiVersion` or `kind`, in a file that also holds another manifest. It SHALL exit 0 when the remaining manifests are valid. When no manifest remains, it SHALL say that the validation is `not_applicable` and SHALL exit 1.

#### Scenario: A correct Pod beside a kustomization file
- **WHEN** a test runs `devops k8s validate` on a folder with a correct Pod manifest and a `kustomization.yaml` holding `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command exits 0, reports no finding for `Kustomization`, and the kubeconform command contains no path of the kustomization file

#### Scenario: A correct Pod beside a kustomization document with another file name
- **WHEN** a test runs `devops k8s validate` on a folder with a correct Pod manifest and `base.yaml` holding `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command exits 0, reports no finding for `Kustomization`, and the kubeconform command contains no path of `base.yaml`

#### Scenario: A correct Pod beside a kustomization document in one file
- **WHEN** a test runs `devops k8s validate` on a folder with `mixed.yaml` holding a correct Pod and a kustomization document of `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command exits 0, reports no finding for `Kustomization`, and the kubeconform command contains the path of `mixed.yaml` and `-skip kustomize.config.k8s.io/v1beta1/Kustomization`

#### Scenario: A target with only kustomization files
- **WHEN** a test runs `devops k8s validate` on a folder that holds only a `kustomization.yaml` with `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command says that the validation is `not_applicable` because `No Kubernetes manifest in the target`, says no pass, starts no kubeconform, and exits 1

### Requirement: Unknown kind stays a finding
`devops k8s validate` SHALL keep a document whose kind has no schema in the default location or in any given `--schema-location` as a finding and SHALL exit 1. The finding SHALL name the document, and its description SHALL say that kubeconform found no schema.

#### Scenario: Kind absent from all schema locations
- **WHEN** a test runs `devops k8s validate` with `--json` on a correct document of the kind `Widget`, and this kind is absent from the default schema location and from each given `--schema-location`
- **THEN** the command exits 1 and prints a finding whose location names the document and whose description is `could not find schema for Widget`

### Requirement: Helm Chart.yaml gives no finding
`devops k8s validate` SHALL report no finding for a file named `Chart.yaml` when each manifest document in it holds no `kind`. It SHALL exit 0 when the remaining manifests are valid. When no manifest remains, it SHALL say that the validation is `not_applicable` and SHALL exit 1. A YAML document with `apiVersion` and no `kind` in another file SHALL stay a finding.

#### Scenario: A correct manifest beside a Helm Chart.yaml
- **WHEN** a test runs `devops k8s validate` on a folder with a valid ConfigMap in `ok.yaml` and `chart/Chart.yaml` holding `apiVersion: v2`, `name: web` and `version: 1.0.0`, and the kubeconform fake writes `{"resources": []}` and exits 0
- **THEN** the command exits 0, prints no finding for `chart/Chart.yaml`, and the kubeconform command contains the path of `ok.yaml` and no item that ends with `Chart.yaml`

#### Scenario: A target with only a Helm Chart.yaml
- **WHEN** a test runs `devops k8s validate` on a folder that holds only `chart/Chart.yaml` with `apiVersion: v2`, `name: web` and `version: 1.0.0` and no `kind`
- **THEN** the command says that the validation is `not_applicable` because `No Kubernetes manifest in the target`, says no pass, starts no kubeconform, and exits 1

#### Scenario: A document with apiVersion and no kind in another file
- **WHEN** a test runs `devops k8s validate` on a folder with `ok.yaml` holding a valid ConfigMap and `other.yaml` holding `apiVersion: v1` and no `kind`, and the kubeconform fake reports `statusError` for `other.yaml`
- **THEN** the kubeconform command contains the path of `other.yaml`, the command prints the finding for `other.yaml`, and exits 1
