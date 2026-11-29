# Design

## Decisions
- **Direct operators to `llm/profiles/ollama-profiles.yaml` in both GPU placement warnings**: Keep the existing message format keys (`{node}`, `{vram_label}`, `{value}`) in `MESSAGES.k8s.gpu_node_without_total` and `MESSAGES.k8s.gpu_node_total_not_accepted`, remove the `kubectl label node` instruction, and name `llm/profiles/ollama-profiles.yaml` as the durable configuration location.

## Rejected alternatives
- **Keep `kubectl label node` as a secondary hint**: Node Feature Discovery overwrites manual node labels, so keeping the command invites transient fixes.
- **Change `gpu_placement.py` format call signatures**: Unnecessary when the warning strings keep the same placeholders.
