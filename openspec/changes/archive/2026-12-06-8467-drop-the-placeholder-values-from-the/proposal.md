# Proposal: #8467

## Why

The base ConfigMaps `devops-cli-config` and `devops-cli-config-sandbox` hold placeholder values for settings that only the environment can supply: `service.repos: [owner/repo]` (`k8s/devops/configmap.yaml:171-172`, `k8s/devops/configmap-sandbox.yaml:169-170`), `service.github_app.app_id: 1` (`k8s/devops/configmap.yaml:176`, `k8s/devops/configmap-sandbox.yaml:174`) and `roadmap.resolve.repos: [owner/repo]` (`k8s/devops/configmap.yaml:275-276`, `k8s/devops/configmap-sandbox.yaml:273-274`). A deploy of the base with no override holds values that look configured: `service.repos` and `app_id` pass their start checks, and `rag-ingest`, which runs no Service start check, reads `owner/repo` and fails each run with an error that names a repository that does not exist (`src/devops_cli/ai/rag/ingest.py:390-394`), not the missing override. #7903 recorded 454 failed `rag-ingest` runs, and its triage close of 2026-12-04 names this placeholder as the probable cause. The default override ConfigMap holds `{}` (`k8s/devops/configmap-overrides.yaml`), and the `Cluster overrides` row of `k8s/README.md:470` already lists `service.repos` and `service.github_app` as values that the environment supplies, so the base must hold no value for them.

## What Changes

- `k8s/devops/configmap.yaml`: the two lines `repos:` and `- owner/repo` of `service` (`:171-172`) become `repos: []`; the key `service.github_app.app_id: 1` leaves the file (`:176`); the two lines `repos:` and `- owner/repo` of `roadmap.resolve` (`:275-276`) become `repos: []`. `installation_ids: {}` (`:177`) and `slug: devops-cli-service` (`:178`) stay.
- `k8s/devops/configmap-sandbox.yaml`: the same three edits (`:169-170`, `:174`, `:273-274`), so the sandbox copy stays the base with its credentials dropped.
- The two lists stay equal, as `openspec/specs/roadmap-resolve-schedule/spec.md:38` requires, because both become an empty list.
- The `Cluster overrides` row of `k8s/README.md` (`:470`) states that the base holds no value for `service.repos`, `service.github_app.app_id` and `service.github_app.installation_ids`, and that a deploy with no override stops at the Service start check with an error that names the missing setting.
- The docstring of `render_active_devops_configmap` (`src/devops_cli/k8s/configmap.py:216-218`) still calls the cluster-specific fields of the base "safe placeholders" after this change. This pull request does not carry its correction: a change to a `.py` file under `src/` in a fix pull request makes `Fail-to-Pass Check` require a changed test that fails on base (`src/devops_cli/core/fail_to_pass.py:392-406`, `.github/workflows/fail-to-pass.yml:13-18`, `:36-45`), and this change adds no test (owner decision of 2026-11-16). A follow-up `docs(k8s)` pull request corrects the docstring, and a `docs` title runs no fail-to-pass job. AGENTS.md rule 8 asks for the correction in this pull request, and this plan states why it cannot be here.
- The start checks of the Service (`src/devops_cli/server/service.py:1472-1490`) and of `rag-ingest` (`src/devops_cli/ai/rag/ingest.py:290-295`) stay as they are. A deploy of the base with no override stops at the first check, and the message names `service.repos` (probed); a `rag-ingest` run with no repository stops with a message that names the setting.
- The change fits one pull request.
- It carries a delta of the capability `devops-configmap-layering`, because a manifest that a consumer applies and a document that a person reads change. No `devops` command, option or message changes.
- How the ConfigMaps change first (`docs/CLUSTER.md:203`): the base stops supplying the four settings, and the `devops-cli-config-overrides` patch of dan-petty/homelab supplies them, as the issue's evidence of 2026-12-04 records (9 repositories, `service.github_app.app_id`, `service.github_app.installation_ids` and `service.github_app.slug`). No override patch changes before this one. A cluster whose override does not set them stops at the Service start check, and the message names the setting.

## Capabilities

### Modified Capabilities

- `devops-configmap-layering`: the base ConfigMaps hold no value for the two repository lists and the App id, and the `Cluster overrides` row of `k8s/README.md` states which settings the environment supplies and what a deploy with no override does.

## Impact

- `k8s/devops/configmap.yaml`: 2 lines become 1 in each of 2 blocks, and 1 key line leaves.
- `k8s/devops/configmap-sandbox.yaml`: the same 3 edits.
- `k8s/README.md`: 1 table row of the section `Homelab Values at Deploy Time`.
- No file under `src/` changes, so `Fail-to-Pass Check` runs no job (`.github/workflows/fail-to-pass.yml:13-18`, `:36-45`).
- No test is added: the owner decision of 2026-11-16 refuses a test that reads a manifest value, and `tests/k8s/test_k8s_configmap.py` already loads both files into `Settings` and checks the sandbox copy.
- No setting, schema, workload, image or dependency changes. No internal code is deleted.

## Feasibility

- The premise is confirmed at `7e6b15a51` (the scaffold commit of this change), with Python 3.14.10 and OpenSpec 2.3.0.
- `git grep -n -E 'owner/repo|app_id: 1$|installation_id: 1$' -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` printed 6 lines: `- owner/repo` at `configmap.yaml:172` and `:276`, `app_id: 1` at `configmap.yaml:176`, and the same 3 at `configmap-sandbox.yaml:170`, `:274` and `:174`.
- `git grep -n -F 'installation_id: 1' -- k8s/` exits 1. The key is `installation_ids: {}` (`configmap.yaml:177`, `configmap-sandbox.yaml:175`), a map with no entry, and `git grep -n -F 'installation_id' -- k8s/` names only that key and the Renovate setting of `k8s/README.md:303` and `:328`. So the issue's line `installation_id: 1` holds for no file, and this change removes 1 App id key, `app_id`.
- `git grep -n 'resolve\.repos' -- src` exits 1: no reader of `roadmap.resolve.repos`. The setting is `RoadmapResolveConfig.repos` (`src/devops_cli/config/settings.py:2300-2303`), and `src/devops_cli/commands/roadmap_jobs.py:351` reads only the limits of `settings.roadmap.resolve`.
- The edited files load and hold the intended values. A probe read both committed configs, set `service.repos` and `roadmap.resolve.repos` to `[]` and dropped `app_id`, and printed `service.repos: []`, `app_id: None`, `installation_ids: {}`, `slug: devops-cli-service`, `resolve.repos == service.repos: True`, `sandbox == base without credentials: True` and `github_app keys: ['installation_ids', 'slug']`.
- A deploy of the base with no override stops at the Service start check, and the message names the setting. With the edited base, `validate_service_mode(settings, raw_webhook_secret="x", has_private_key=True)` raised `ValidationError -> Configuration error: service.repos must configure at least one target repository.` With `service.repos` set and no `app_id`, it raised `ValidationError -> Configuration error: the Service acts as a GitHub App, so service.github_app.app_id, service.github_app.installation_ids must be configured.`
- The layering keeps a cluster with an override working. With `DEVOPS_CLI_CONFIG` on the edited base and `DEVOPS_CLI_CONFIG_OVERRIDE` on an override that sets 2 repositories, `app_id` 123456, one installation id and the slug, `load_settings()` printed `repos: ['example-org/one', 'example-org/two']`, `app_id: 123456`, `installation_ids: {'example-org': 654321}` and `slug: devops-cli-service`.
- The committed base already stops at the empty `installation_ids` map: the same call raised `ValidationError -> Configuration error: service.github_app.installation_ids is empty. ...`. So the sentence of the issue "The start checks of the Service do not stop it" holds for `app_id: 1` and `service.repos: [owner/repo]` only, and after this change the check stops one step earlier, at `service.repos`. The harm of the issue holds for `rag-ingest`, which runs no Service start check and reads `service.repos` directly (`src/devops_cli/ai/rag/ingest.py:290-295`).
- The checks pass on this tree: `uv run pytest -n 4 tests/k8s/test_k8s_configmap.py` printed `31 passed`, and `uv run devops k8s lint k8s/devops` printed `✓ Kube-linter audit passed: no security warnings.`
- The proposed design of the issue names `uv run devops ci --check --only kube-linter`. That command does not exist: `_COMMAND_SPECS` of `src/devops_cli/main.py:64-109` holds no `ci` group. This plan uses `uv run devops k8s lint k8s/devops`, the entry of the `kube-linter` hook (`.pre-commit-config.yaml:298-305`).
- The docstring at `src/devops_cli/k8s/configmap.py:216-218` becomes wrong with the change, and the correction cannot ride in this pull request. `_source_syntax_changed` of `src/devops_cli/core/fail_to_pass.py:392-406` compares the syntax tree of every changed `.py` file under `src/`, and a docstring changes the tree: a probe that replaced the sentence and printed `ast.dump(ast.parse(...))` of the two versions printed `same tree: False`. The gate then needs at least one changed test that fails on base (`src/devops_cli/core/fail_to_pass.py:226-232`), and a manifest edit adds no test. The follow-up `docs(k8s)` pull request of the tasks carries the correction.

## Existing Tool Considered

Kustomize (`https://github.com/kubernetes-sigs/kustomize`, Apache-2.0, maintained), with the verdict `in-use` of the alternatives block of #8467. The repository builds `k8s/devops` with Kustomize (`k8s/devops/kustomization.yaml`), and the environment patches the values of the base from dan-petty/homelab. It covers the cluster values: an overlay replaces a base value at build. It lacks what the issue needs: a patch leaves the placeholder lines in the base files, so `k8s/devops/configmap.yaml` still names `owner/repo` for a reader, a new cluster and a tool that reads the file; and it adds no check of a deploy with no override. The Service start check and the `rag-ingest` start check already give that error, so this change adds no tool and no code: two lists become `[]`, one key leaves, and one table row says so. Cost: no code to build, keep or fix; the estimate of #8467 is about 20,000 tokens and 30 minutes.

No internal code is deleted: the change edits no code.
