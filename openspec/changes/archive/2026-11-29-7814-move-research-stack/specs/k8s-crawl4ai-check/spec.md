# Delta for k8s-crawl4ai-check

## MODIFIED Requirements

### Requirement: Forward to the service
The command SHALL forward a local port to Service `crawl4ai` in namespace `research`, SHALL send every request through that forward, SHALL stop the forward when it ends, and MUST stop before it sends a request with the token when the forward ends at once or `/health` gives no answer.

#### Scenario: The forward ends at once
- **WHEN** the process fake answers the forward with a child that has ended
- **THEN** the command exits 1 and the HTTP fake records no request.

### Requirement: NetworkPolicy layer
The command SHALL start a throwaway pod that carries the label `app.kubernetes.io/name=crawl4ai` in namespace `research`, SHALL report a destination as `blocked` or `reached` for the metadata address and for the private ClusterIP of `devops/roadmap-service`, SHALL exit 1 when the pod reaches a destination, and SHALL delete the pod after the probes.

#### Scenario: The pod cannot connect
- **WHEN** each connection probe of the pod fails
- **THEN** the report holds one `blocked` row for the metadata role and one for the private ClusterIP role, the command exits 0, and the last `kubectl` call deletes the pod.

#### Scenario: The pod connects
- **WHEN** the connection probe of the metadata address succeeds
- **THEN** the command exits 1, the report names the metadata role as `reached`, and the pod is deleted.
