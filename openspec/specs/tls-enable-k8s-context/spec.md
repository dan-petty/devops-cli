# tls-enable-k8s-context Specification

## Purpose

Aligns `devops tls enable-k8s --context` validation with other Kubernetes commands by using `validate_k8s_context_name` while preserving strict RFC 1123 namespace checks.

## Requirements

### Requirement: EKS ARN context accepted
`devops tls enable-k8s` SHALL accept every kubeconfig context name accepted by `validate_k8s_context_name`, including an EKS ARN.

#### Scenario: Dry run with an EKS ARN context
- **WHEN** `devops tls enable-k8s --context arn:aws:eks:us-east-1:123456789012:cluster/prod --dry-run` runs
- **THEN** the command exits with status 0 and prints no RFC 1123 context error

### Requirement: Context validator parity
`enable_k8s_cmd` SHALL validate `--context` with `validate_k8s_context_name` and SHALL NOT pass `context` to `validate_k8s_name`.

#### Scenario: The command calls the context validator
- **WHEN** `validate_k8s_context_name` and `validate_k8s_name` are spied in `devops_cli.commands.tls` during `enable-k8s --context arn:aws:eks:us-east-1:123456789012:cluster/prod --dry-run`
- **THEN** `validate_k8s_context_name` receives one call with that context and `validate_k8s_name` receives no call with label `"context"`

### Requirement: Shell metacharacters refused and namespace RFC 1123 kept
`devops tls enable-k8s` MUST reject contexts containing shell metacharacters and namespaces violating RFC 1123 rules.

#### Scenario: Metacharacter context or invalid namespace fails
- **WHEN** `--context 'prod;whoami'` or `--namespace Bad_NS` is passed with `--dry-run`
- **THEN** the command exits non-zero and names the invalid context or namespace

### Requirement: ARN context reaches kubectl
`devops tls enable-k8s` SHALL forward the validated context to each `kubectl` subprocess call.

#### Scenario: Secret apply receives the ARN context
- **WHEN** `enable-k8s --context arn:aws:eks:us-east-1:123456789012:cluster/prod` runs with existing certificates
- **THEN** each recorded `kubectl` argv contains `arn:aws:eks:us-east-1:123456789012:cluster/prod`
