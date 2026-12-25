# Spec Delta

## ADDED Requirements

### Requirement: Repeated schema location option
`devops k8s validate` SHALL accept `--schema-location` more than once and SHALL pass all values in the given order to the kubeconform command, after the default schema location.

#### Scenario: Two schema locations
- **WHEN** a test runs `devops k8s validate <folder> --schema-location https://schema-a.example --schema-location https://schema-b.example`
- **THEN** the kubeconform command contains `-schema-location default`, `-schema-location https://schema-a.example` and `-schema-location https://schema-b.example` in that order

#### Scenario: No schema location
- **WHEN** a test runs `devops k8s validate <folder>` with no `--schema-location`
- **THEN** the kubeconform command contains no `-schema-location` argument and keeps the default schema location of kubeconform

### Requirement: Kustomization document gives no finding
`devops k8s validate` SHALL report no finding for a kustomization document of group `kustomize.config.k8s.io`, whatever its file name and whether it shares a file with another manifest, and SHALL exit 0 when the remaining documents are valid.

#### Scenario: A correct Pod beside a kustomization file
- **WHEN** a test runs `devops k8s validate` on a folder with a correct Pod manifest and a `kustomization.yaml` holding `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command exits 0, reports no finding for `Kustomization`, and the kubeconform command contains no path of the kustomization file

#### Scenario: A correct Pod beside a kustomization document with another file name
- **WHEN** a test runs `devops k8s validate` on a folder with a correct Pod manifest and `base.yaml` holding `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command exits 0, reports no finding for `Kustomization`, and the kubeconform command contains no path of `base.yaml`

#### Scenario: A correct Pod beside a kustomization document in one file
- **WHEN** a test runs `devops k8s validate` on a folder with `mixed.yaml` holding a correct Pod and a kustomization document of `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command exits 0, reports no finding for `Kustomization`, and the kubeconform command contains the path of `mixed.yaml` and `-skip kustomize.config.k8s.io/v1beta1/Kustomization`

### Requirement: Unknown kind stays a finding
`devops k8s validate` SHALL keep a document whose kind has no schema in the default location or in any given `--schema-location` as a finding and SHALL exit 1. The finding SHALL name the document and report that its schema was not found.

#### Scenario: Kind absent from all schema locations
- **WHEN** a test runs `devops k8s validate` on a correct document whose kind is absent from the default schema location and from each given `--schema-location`
- **THEN** the command exits 1 and prints a finding that names the document and reports that its schema was not found
