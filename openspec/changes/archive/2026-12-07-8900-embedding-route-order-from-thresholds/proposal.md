# Proposal: #8900

## Why
`devops ai gateway render` currently hardcodes `order: 1` for every embedding-only Ollama deployment using `_EMBEDDING_ONLY_ORDER` (`src/devops_cli/k8s/gpu_thresholds.py:57`), and `GpuThresholds` sets `extra="forbid"`. `dan-petty/homelab#286` adds a TEI embedding server at `order: 1` and needs Ollama embedding routes at `order: 2` as a fallback (#8900).

## What Changes
- Add optional field `embedding_order: int = 1` (positive integer, rejecting `0`, negative values, and booleans) to `GpuThresholds` in `src/devops_cli/k8s/gpu_thresholds.py`.
- Pass `order=thresholds.embedding_order` to `_embedding_route` in `render_tier_manifests` and remove `_EMBEDDING_ONLY_ORDER`.
- Update the module docstring of `src/devops_cli/k8s/gpu_thresholds.py` and `src/devops_cli/ai/knowledge_base/it_domains/tools/ollama.md` to name `embedding_order`.
- Add unit tests in `tests/k8s/test_gpu_thresholds.py` covering `embedding_order: 2`, default `1`, and validation failure on `0`.

## Capabilities
- `ai-gateway-routing`: Update `An embedding-only tier serves embedding models first` so each embedding deployment uses `embedding_order` (default `1`).

## Impact
- `src/devops_cli/k8s/gpu_thresholds.py`, `src/devops_cli/ai/knowledge_base/it_domains/tools/ollama.md`, `tests/k8s/test_gpu_thresholds.py`
- Fits one pull request.

## Feasibility
Confirmed in `src/devops_cli/k8s/gpu_thresholds.py:57,66-73,364` and LiteLLM routing documentation (`https://docs.litellm.ai/docs/router/learn/selection`, `https://docs.litellm.ai/docs/routing`): LiteLLM selects the lowest `order` available and falls back to `order: 2` when `order: 1` deployments fail.

## Existing Tool Considered
LiteLLM router deployment `order` (`https://docs.litellm.ai/docs/routing`, "Deployment Ordering (Priority)"). No custom router or fallback code is added; deletes `_EMBEDDING_ONLY_ORDER`.
