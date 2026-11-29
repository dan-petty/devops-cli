# k8s-gpu-placement-warnings Specification

## Purpose

Defines the GPU placement warnings emitted by `devops k8s deploy-stack`, directing operators to `llm/profiles/ollama-profiles.yaml` instead of ephemeral `kubectl label node` commands (#7437).

## Requirements

### Requirement: GPU node without total names the tier list
The `gpu_node_without_total` warning SHALL name `llm/profiles/ollama-profiles.yaml` as the place to check or configure GPU tiers and SHALL not name `kubectl label node`.

#### Scenario: Warning for a node with no GPU total
- **WHEN** `MESSAGES.k8s.gpu_node_without_total` is formatted for a node with no `nvidia.com/gpu.total-vram-gib` label
- **THEN** the formatted text holds `llm/profiles/ollama-profiles.yaml` and holds no `kubectl label node`

### Requirement: GPU node total not accepted names the tier list
The `gpu_node_total_not_accepted` warning SHALL name `llm/profiles/ollama-profiles.yaml` as the place to change the GPU tier list and SHALL not name `kubectl label node`.

#### Scenario: Warning for a GPU total that no tier lists
- **WHEN** `MESSAGES.k8s.gpu_node_total_not_accepted` is formatted for a node whose total is not in the tier list
- **THEN** the formatted text holds `llm/profiles/ollama-profiles.yaml` and holds no `kubectl label node`

### Requirement: GPU placement warnings hold no manual label command
Every `gpu_node_*` warning of `MESSAGES.k8s` MUST NOT hold the text `kubectl label node`.

#### Scenario: GPU placement warning catalog
- **WHEN** a test inspects every attribute of `MESSAGES.k8s` whose name starts with `gpu_node_`
- **THEN** no attribute holds `kubectl label node`
