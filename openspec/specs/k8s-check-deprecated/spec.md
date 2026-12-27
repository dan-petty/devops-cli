# k8s-check-deprecated Specification

## Purpose

The `devops k8s check-deprecated` command reads the manifests of a target with the Pluto on PATH and names each object on a deprecated or removed API version. It says that the check passed only when Pluto ran and the target holds a Kubernetes object.

## Requirements

### Requirement: A check that did not run is no pass
When Pluto did not run or ended with an error, the `devops k8s check-deprecated` command SHALL exit 1 and say that the check did not pass. It SHALL give the status and the reason of the scan. It SHALL NOT say that the check passed.

#### Scenario: Pluto is not on the path
- **WHEN** `devops k8s check-deprecated <folder>` runs and no directory of PATH holds Pluto
- **THEN** the command says that the Pluto API check is `unavailable` because `Binary 'pluto' not found on PATH`, says no pass, and exits 1

#### Scenario: Pluto ends with an error
- **WHEN** `devops k8s check-deprecated <folder>` runs, and Pluto writes `Error running finder: specified path does not exist` and exits 1
- **THEN** the command gives the text of Pluto as the reason, says no pass, and exits 1

### Requirement: A finding fails the check
The `devops k8s check-deprecated` command SHALL print each deprecated or removed API version that Pluto reports, and SHALL then exit 1.

#### Scenario: Two removed API versions
- **WHEN** `devops k8s check-deprecated <folder>` runs, and Pluto reports a Deployment and a PodSecurityPolicy on removed API versions
- **THEN** the command prints the location of both objects and exits 1

### Requirement: A clean check passes
The `devops k8s check-deprecated` command SHALL say that the check passed, and exit 0, only when Pluto ran, reported no finding, and the target holds a Kubernetes object.

#### Scenario: Pluto finds nothing in a manifest
- **WHEN** `devops k8s check-deprecated <folder>` runs on a folder with a ConfigMap, and Pluto reports no finding
- **THEN** the command says that the check passed and exits 0

### Requirement: A target with no Kubernetes object is no pass
Pluto exits 0 with no finding for a target in which it reads no object. When the target of such a run holds no Kubernetes object, the `devops k8s check-deprecated` command SHALL exit 1 and say that the check did not pass, with the status `not_applicable` and the reason `No Kubernetes manifest in the target`. A Kubernetes object is a YAML or JSON document with an `apiVersion` and a `kind`. A Kustomize file is none.

#### Scenario: A folder with no object
- **WHEN** `devops k8s check-deprecated <folder>` runs on a folder that is empty or holds only a Helm values file, a chart source, a kustomization or a file that does not parse, and Pluto reports no finding
- **THEN** the command says that the target holds no Kubernetes manifest, says no pass, and exits 1

### Requirement: The search for an object reads the files that Pluto reads
The search for a Kubernetes object SHALL read a file that the person names, or each file below a folder, whatever its name and also one that git ignores. It SHALL leave out a file that does not parse, as Pluto does, such as one with a broken UTF-8 byte.

#### Scenario: A folder that git ignores
- **WHEN** a folder that git ignores holds a Service, and Pluto reports no finding for it
- **THEN** the search finds the object

#### Scenario: A manifest with a plain equals sign
- **WHEN** a folder holds only a CustomResourceDefinition with the YAML value `=`, and Pluto reports no finding for it
- **THEN** the search finds the object

#### Scenario: A file with another name
- **WHEN** the target is the file `render.txt`, or a folder with only the file `render`, which holds a Service, and Pluto reports no finding for it
- **THEN** the search finds the object

#### Scenario: A file with a broken UTF-8 byte
- **WHEN** a folder holds only a manifest with a removed API and a broken UTF-8 byte, and Pluto reports no finding for it
- **THEN** the search finds no object
