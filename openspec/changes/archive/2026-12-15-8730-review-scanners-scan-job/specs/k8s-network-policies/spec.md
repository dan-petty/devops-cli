# Delta Specification: k8s-network-policies

## MODIFIED Requirements

### Requirement: The planner run Job denies all egress
The stack SHALL hold NetworkPolicy `devops-cli-scan-run` selecting `app.kubernetes.io/name: devops-cli-scan-run` with `policyTypes: [Egress]` and no egress rule. The default perimeter policies `devops-default-perimeter-ingress` and `devops-default-perimeter-egress` SHALL exclude `devops-cli-scan-run` so the scan pod reaches no network (ADR 0076).

#### Scenario: The egress rules of the planner run Job pod
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops`
- **THEN** `devops-cli-scan-run` is the sole NetworkPolicy selecting the pod of CronJob `devops-cli-scan-run` and holds `Egress` with no egress rule

#### Scenario: A pod with the planner label reaches no address
- **WHEN** a throwaway pod with the label `app.kubernetes.io/name: devops-cli-scan-run` in namespace `devops` runs `nc -w 3 <CoreDNS Service address> 53`, started with `kubectl run --rm -i --restart=Never`
- **THEN** the connect times out, so the pod reaches not even DNS
