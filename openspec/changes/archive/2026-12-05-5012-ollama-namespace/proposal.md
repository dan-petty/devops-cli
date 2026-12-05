# Proposal: Move Ollama references to the `ollama` Namespace (#5012)

## Why

The `llm` Namespace holds the gateway with provider keys and the spend database. Ollama DaemonSets require a hostPath model store and `CAP_CHOWN` initContainer, preventing `llm` from enforcing restricted Pod Security until `dan-petty/homelab#290` moves Ollama workloads into the `ollama` Namespace.

## What Changes

- Add `DEFAULT_OLLAMA_NAMESPACE = "ollama"` in `src/devops_cli/config/defaults.py` while keeping `DEFAULT_LLM_NAMESPACE = "llm"` for gateway Services.
- Point `DEFAULT_OLLAMA_CLUSTER_URL`, `DEFAULT_OLLAMA_EMBEDDING_CLUSTER_URL`, `src/devops_cli/k8s/gpu_matrix.json`, `.devcontainer/devcontainer.json`, and `src/devops_cli/templates/devcontainer.json.j2` at `<service>.ollama.svc.cluster.local:11434`.
- Use `DEFAULT_OLLAMA_NAMESPACE` / `"ollama"` across Ollama URL detection, port-forwarding, `kubectl exec` prune calls, pod reads, and stack endpoint info lines (`networking.py`, `ollama.py`, `ollama_prune.py`, `stack_lifecycle.py`).
- Update affected tests, fixtures, `openspec/specs/ai-spend-pricing/spec.md`, and regenerate `docs/CONFIGURATION.md`.
