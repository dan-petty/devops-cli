# Delta for k8s-searxng-check

## MODIFIED Requirements

### Requirement: Forward to the service
The command SHALL forward a local port to Service `searxng` in namespace `research`, SHALL wait for `/healthz`, SHALL stop the forward when it ends, and MUST stop before it sends a search request when the forward ends at once or `/healthz` gives no answer. The code of the forward and of the pods SHALL be the code of `src/devops_cli/k8s/service_probe.py`, and the command module MUST define no second copy.

#### Scenario: The forward ends at once
- **WHEN** the process fake answers the forward with a child that has ended
- **THEN** the command exits 1 with a stated reason and the HTTP fake records no request.

#### Scenario: Health gives no answer
- **WHEN** `/healthz` gives no answer
- **THEN** the command exits 1, sends no search request and stops the forward.

### Requirement: NetworkPolicy peers
The command SHALL start a throwaway pod with a neutral label in namespace `research` that is not the label of a client of the service, and MUST fail when it connects to port 8080 of Service `searxng`. It SHALL start a throwaway pod with the label `app.kubernetes.io/name=searxng` in namespace `research`, and MUST fail when it connects to the metadata address or to the ClusterIP of Service `devops/roadmap-service`. It SHALL delete each pod after its probes.

#### Scenario: Both pods are blocked
- **WHEN** each connect probe of each pod fails
- **THEN** the report holds three `blocked` rows, the command exits 0, and the last `kubectl` call deletes a pod.

#### Scenario: The unlabeled pod connects
- **WHEN** the connect from the pod with the neutral label to port 8080 succeeds
- **THEN** the command exits 1, the report names the unlabeled pod and the service as `reached`, and the pods are deleted.

#### Scenario: The labeled pod reaches the metadata address
- **WHEN** the connect from the pod with the label of `searxng` to the metadata address succeeds
- **THEN** the command exits 1 and the report names the SearXNG pod and the metadata role as `reached`.
