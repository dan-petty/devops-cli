# k8s-helper-images Specification

## Purpose

Helper pods and evaluation containers read images from Kubernetes CronJob manifests and packaged files so that automated dependency managers track their versions.

## Requirements

### Requirement: Probe image from template
The service probe SHALL read the BusyBox image and the pod and container security contexts from suspended CronJob `devops/service-probe` in the cluster.

#### Scenario: Probe pod uses template image
- **WHEN** a unit test answers the CronJob read with a body whose `probe` container names a BusyBox tag and digest and a restricted security context, and the test builds the probe pod
- **THEN** the pod image, the pod security context and the container security context equal those of the template

### Requirement: Missing template error
A command that needs a template MUST fail with an error that names the missing CronJob and its namespace `devops` when the cluster has none.

#### Scenario: Missing template CronJob
- **WHEN** the cluster returns an empty body for the template read
- **THEN** the command raises `ServiceProbeError` naming `devops/service-probe`
