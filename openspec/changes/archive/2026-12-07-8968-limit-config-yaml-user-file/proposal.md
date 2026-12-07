# Proposal: #8968

## Why

The person-only `config.yaml` rule targets the devops-cli user configuration file (`~/.config/devops-cli/config.yaml` or untracked root `config.yaml`). Because rule texts and the `config edits` regex in `resolve.py` named bare `config.yaml`, models and `resolve` treated committed repository files such as `openspec/config.yaml` and manifests as person-only steps while missing `~/.config/devops-cli/config.yaml`.

## What Changes

- Scope the `config edits` pattern in `src/devops_cli/roadmap/resolve.py` using `CONST_APP_NAME` and `CONST_PROJECT_CONFIG_FILENAME` so only bare `config.yaml` (no leading directory) and `~/.config/devops-cli/config.yaml` match.
- Update person-only rule texts across prompts (`roadmap_refine_reply.md`, `roadmap_resolve_answer.md`), messages, `AGENTS.md`, `AGENTS.md.j2`, `CONTRIBUTING.md`, `SECURITY.md`, `CONTEXT.md`, and specs to name the devops-cli user configuration file `config.yaml`.
- Clarify in `roadmap_refine_reply.md` and `roadmap_resolve_answer.md` that committed files such as `openspec/config.yaml` are changed by agents via pull requests.

## Capabilities

### Modified Capabilities
- `roadmap-resolve`: Match only the user configuration file (`config.yaml` or `~/.config/devops-cli/config.yaml`) for `config edits`.
- `roadmap-refine/proposal`: Name the devops-cli user configuration file `config.yaml` in pre-build person-question rules.
- `agent-instructions`: Limit person-only `config.yaml` constraints in `AGENTS.md` and templates to the user `config.yaml`.

## Impact

- `src/devops_cli/roadmap/resolve.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/roadmap/refine/refine.py`
- `src/devops_cli/ai/tasks/roadmap_refine_reply.md`, `src/devops_cli/ai/tasks/roadmap_resolve_answer.md`
- `AGENTS.md`, `src/devops_cli/templates/AGENTS.md.j2`, `CONTRIBUTING.md`, `SECURITY.md`, `CONTEXT.md`

## Feasibility

Verified against `src/devops_cli/roadmap/resolve.py:140-241`, `src/devops_cli/config/constants.py:21-41`, and the failing `owner_class_of` / `post_check` cases reported on `origin/main`.

## Existing Tool Considered

No external open tool decides which file a project rule names. Editing the existing texts and pattern adds no module.
