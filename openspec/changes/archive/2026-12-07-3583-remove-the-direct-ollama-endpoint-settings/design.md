# Design

## Context
See `proposal.md` for the motivation. The two files that this change edits:
- `.devcontainer/devcontainer.json` is the manifest of the devcontainer of this repository.
- `src/devops_cli/templates/devcontainer.json.j2` is the template that `devops devcontainer init` (`src/devops_cli/commands/devcontainer.py:93`) renders through `render_json_template`, so each generated devcontainer holds its output. `devops devcontainer update` (`src/devops_cli/commands/devcontainer.py:224`) writes the `image` of an existing manifest and no other key, so it neither adds nor removes a setting.

The two settings sit at the end of the block `customizations.vscode` and of the block `customizations.antigravity` of each file, after the entry `rust-analyzer.check.command`. The extension `Ollama.ollama` sits in the `extensions` array of each block, which this change does not touch. The template forwards the port 11434 when `minikube` is on (`src/devops_cli/templates/devcontainer.json.j2:42-49`).

## Goals / Non-Goals

**Goals:**
- Each block of both files holds the extension `Ollama.ollama` and no `ollama.endpoint` and no `ollama.model`.
- `.devcontainer/devcontainer.json` stays valid JSON, and the two test files that render and scaffold the manifest pass with no edit.
- The proof of the change is a command that runs again: the grep over the two files, `jq empty`, the scaffold of `devops devcontainer init`, and the two test files of the issue.

**Non-Goals:**
- Change the NetworkPolicy, the ingress `ollama-ingress` or the gateway of the cluster. dan-petty/homelab#268 holds that work, and no file of this repository holds it.
- Add a route to the gateway, remove the extension `Ollama.ollama`, or change any other setting of the CLI, such as `ai.ollama_urls` (`src/devops_cli/config/defaults.py:499`).
- Add a test that reads a value of `.devcontainer/devcontainer.json` (#6060).

## Decisions

**D1. Delete the 4 setting lines of each file, and keep the rest of each block.** `git grep -cE '"ollama\.(endpoint|model)"'` prints `.devcontainer/devcontainer.json:4` and `src/devops_cli/templates/devcontainer.json.j2:4`, so the deletion is 8 lines and no other line of the two blocks changes. The entry before each pair, `rust-analyzer.check.command`, stays the last entry of its block, so no trailing comma and no other JSON edit is needed. `grep -c '"Ollama.ollama"'` prints `2` for each file, which is the extension in each block.

**D2. Prove the change with commands, and add no test.** `git grep -n 'ollama' -- tests/commands/test_devcontainer.py tests/core/test_template_rendering.py` prints no line, so no test reads the removed settings, and the pytest command of the issue passes on the base tree (141 tests) and after the deletion. The owner decision of 2026-11-16 on #6060 forbids a test that reads a value of a config file, and the rule of `openspec/config.yaml` says that no test asserts a value of a config file. `CONTRIBUTING.md` section 1 gives a deletion no test and a command that proves it.

**D3. Rejected: point `ollama.endpoint` at the gateway.** The gateway Service has one port, 4000, and each request needs a key, which no file in git may hold (AGENTS.md rule 10). The extension speaks the native Ollama API, such as `/api/tags`, and the gateway serves no such route: the comment of 2026-12-03 on #3583 records that the gateway has one pass-through route, `/v1/systemone`, and that a `curl` of `/api/tags` gave exit 000. No file of this repository holds the gateway route or its port: `git grep -n 'llm-gateway' -- src/devops_cli/templates .devcontainer` prints no line.

**D4. Rejected: correct the namespace of the endpoint to `llm`.** The namespace is not the fault. dan-petty/homelab#268 admits only the gateway to the Ollama pods, and a direct client that names another model to a tier makes Ollama unload `qwen3.8:27b` (`src/devops_cli/ai/knowledge_base/it_domains/tools/ollama.md:106`, #3567). A corrected endpoint keeps that bypass.

**D5. Rejected: add an `/api/*` pass-through route to the gateway.** The client then names the model again, which is the cause of #3567 (`src/devops_cli/ai/knowledge_base/it_domains/tools/ollama.md:106`), and the route belongs to the gateway of dan-petty/homelab, not to this repository.

**D6. Rejected: remove the extension `Ollama.ollama` too.** The template forwards the port 11434 when `minikube` is on (`src/devops_cli/templates/devcontainer.json.j2:42-49`), and `docs/DEVCONTAINER_USAGE.md:294-298` shows a local Ollama on the host at that port, so the extension keeps a use for a local Ollama. #3583 removes the settings only.

**D7. Rejected: a test that reads `.devcontainer/devcontainer.json`.** The owner decision of 2026-11-16 on #6060 forbids it, and the rule of `openspec/config.yaml` says that no test asserts a value of a config file. The scenarios of the spec deltas name the grep, `jq` and `devops devcontainer init` commands as their proof.

**D8. Put the delta in the two capabilities that own the two files.** `openspec/specs/devcontainer-agent-config/spec.md:28` owns the `customizations` blocks that `devops devcontainer init` writes, and `openspec/specs/devcontainer-workspace-image/spec.md:8` owns the manifest of the devcontainer of this repository. Each delta adds one requirement with its scenarios, so no existing requirement changes and no new capability is needed.

**D9. Leave the archived change as it is.** `openspec/changes/archive/2026-10-26-1898-devcontainer-image-metadata/proposal.md:11` names `ollama.endpoint` as the history of an archived change. An archived change is a record of a past release, so this change does not edit it, and the check of #3583 reads the two files that hold the setting.

## Risks / Trade-offs
- A person loses the direct path from the devcontainer to a cluster Ollama Service → the person reaches a cluster model through the gateway with `devops ai`, and a local Ollama stays on the forwarded port 11434.
- A generated devcontainer of another repository keeps the setting until a person scaffolds it again with `devops devcontainer init --force` → the endpoint names the namespace `ollama`, which does not exist, so the setting has no path today and no merge order with dan-petty/homelab#268 is needed.
- A deletion can leave a trailing comma and invalid JSON → `jq empty .devcontainer/devcontainer.json` and the two test files, which parse the rendered template and the scaffolded manifest, catch it.
- The grep of the check matches the setting key only → the two files hold 4 lines each today, and a later block that adds the key fails the same check.

## Migration Plan
None. The change deletes 8 lines of two config files and touches no data and no service. A revert of the commit restores the setting.

## Open Questions
None. The owner decision of 2026-12-04 on #3583 settles the question that the issue held, and the answer of 2026-12-06 records this removal as its design.
