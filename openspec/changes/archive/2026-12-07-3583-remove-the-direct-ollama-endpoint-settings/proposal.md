# Proposal: #3583

## Why
The VS Code extension `Ollama.ollama` of the devcontainer, and of each devcontainer that `devops devcontainer init` writes, sends its requests straight to an Ollama Service of the cluster through the settings `ollama.endpoint` and `ollama.model`. #3583 removes that path, because only the gateway `llm-gateway` may reach the Ollama pods (owner decision of 2026-12-04). The endpoint also names the namespace `ollama`, which does not exist yet (`kubectl get namespace ollama` gave NotFound on 2026-12-06), and a client that names another model to a tier makes Ollama unload `qwen3.8:27b` (#3567, `src/devops_cli/ai/knowledge_base/it_domains/tools/ollama.md:106`).

The NetworkPolicy and the ingress `ollama-ingress` change in dan-petty/homelab#268. This change holds only the change of this repository.

## What Changes
- Remove the settings `ollama.endpoint` and `ollama.model` from the blocks `customizations.vscode` and `customizations.antigravity` of `.devcontainer/devcontainer.json`, 4 lines at `:69-70` and `:126-127`.
- Remove the same 4 lines from `src/devops_cli/templates/devcontainer.json.j2`, at `:134-135` and `:191-192`, so that a devcontainer that `devops devcontainer init` writes agrees with the manifest of this repository.
- Keep the extension `Ollama.ollama` in each block, and the forwarded port 11434 when `minikube` is on (`src/devops_cli/templates/devcontainer.json.j2:42-49`). The extension then serves a local Ollama only, and a person reaches a cluster model through the gateway with `devops ai`.
- Add no test. The owner decision of 2026-11-16 on #6060 forbids a test that reads a value of a config file. The three commands of #3583 prove the change.
- Add one requirement to each of two capabilities, because the manifest of this repository and the rendered manifest of `devops devcontainer` are output that a consumer observes, and a spec delta describes that output. Each scenario names a command as its proof, as `openspec/config.yaml` asks for a config file.

The change fits one pull request.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `devcontainer-agent-config`: the `customizations` blocks that `devops devcontainer init` writes hold the extension `Ollama.ollama` and no `ollama.endpoint` and no `ollama.model`.
- `devcontainer-workspace-image`: `.devcontainer/devcontainer.json` holds the extension `Ollama.ollama` and no `ollama.endpoint` and no `ollama.model`.

## Impact
- A devcontainer of this repository, and each generated devcontainer, loses its direct path to a cluster Ollama Service. The extension `Ollama.ollama` stays for a local Ollama on the forwarded port 11434.
- No Python code changes, and no dependency changes. The template loses 4 lines and the manifest loses 4 lines.
- No document changes: `git grep -n 'ollama\.endpoint' -- docs README.md AGENTS.md CONTRIBUTING.md ARCHITECTURE.md` prints no line, so no document names the removed setting, and the example manifest of `docs/DEVCONTAINER_USAGE.md:108-150` names neither setting.
- `openspec/changes/archive/2026-10-26-1898-devcontainer-image-metadata/proposal.md:11` keeps the name `ollama.endpoint` as the history of an archived change. An archived change is a record, so this change does not edit it, and the check of #3583 reads the two files.

## Feasibility
The premise is confirmed against this tree with commands:
- `git grep -cE '"ollama\.(endpoint|model)"'` prints `.devcontainer/devcontainer.json:4` and `src/devops_cli/templates/devcontainer.json.j2:4`, so 8 lines hold the settings and no other file holds them.
- The value of the setting is `http://ollama-48gib.ollama.svc.cluster.local:11434` at `.devcontainer/devcontainer.json:69`, which names the namespace `ollama` that the issue reports as absent.
- `grep -c '"Ollama.ollama"' .devcontainer/devcontainer.json src/devops_cli/templates/devcontainer.json.j2` prints `2` for each file, so the extension stays in both blocks of both files.
- `jq empty .devcontainer/devcontainer.json` exits 0 on the base tree, with `jq --version` at `jq-1.8.2`.
- `uv run pytest tests/commands/test_devcontainer.py tests/core/test_template_rendering.py -q -n 4` passes 141 tests on the base tree, and `git grep -n 'ollama' -- tests/commands/test_devcontainer.py tests/core/test_template_rendering.py` prints no line, so no test reads the removed settings and the two files pass with no edit.
- The owner decision of 2026-12-04 on #3583 records option A, "the gateway `llm-gateway` alone", and the answer of 2026-12-06 names this removal as its design. The NetworkPolicy, the ingress and the gateway routes live in dan-petty/homelab, so this repository cannot confirm them and this change does not depend on them.

The premise holds, so this change needs no re-scope.

## Existing Tool Considered
- The gateway LiteLLM (BerriAI/litellm, MIT per `https://deps.dev/pypi/litellm`, last activity 2026-12-05) carries the cluster model access. The alternatives check of #3583 gives it the verdict `partly`: it holds a key-checked OpenAI-compatible API, a model list and spend metrics, and it has no native `/api/tags` route for the extension.
- This change adds no route to the gateway and builds no code, so it costs no build, keep or fix time. A gateway route is a rejected alternative (design D3).
- Internal code that this change deletes: the 4 setting lines of `src/devops_cli/templates/devcontainer.json.j2` and the 4 setting lines of `.devcontainer/devcontainer.json`. No Python code and no test goes.
