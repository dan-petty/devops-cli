# Design: Unknown Variables, Settings, and Flag Rules in `docs check`

## Context

`DocGenerator.check_docs` (`src/devops_cli/docs/generator.py`) already loads the CLI tree and calls `check_documented_argv` and `check_documented_paths`. `#4904` established `src/devops_cli/docs/path_collector.py` as the rule module over `hand_written_documents(root)` (skipping `generated`, `record`, `prompt`, `tool-owned`, and `tool-generated` classes in `CONST_DOCS_INVENTORY`).

## Architecture & Key Decisions

1. **Oracles** (`src/devops_cli/config/env.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/core/command_resolver.py`):
   - **Environment variables**: `spec.env_var for spec in get_all_env_var_specs()`, values and keys of `keyring_names()`, plus internal process variables (`DEVOPS_CLI_GATE_SLOT_HELD`, `DEVOPS_CLI_BROKER_URL`, `DEVOPS_CLI_BROKER_TOKEN`) listed in `CONST_DOCS_RUNTIME_ENV_VARS` so `tests/security/test_config_declarations.py` remains untouched while documented subprocess variables pass.
   - **Settings keys**: walk `Settings` recursively across `BaseModel.model_fields`, `Optional`/`Union` annotations, `dict`/`Mapping` value annotations (consuming one dynamic map key such as `ai.tasks.<task>.model`), `@property` attributes (such as `service.github_app.bot_login`), and `secret_keys()` from `CREDENTIALS`.
   - **Flags**: resolve each `devops ...` command span with `cited_command_length` and `resolve_command_path`, inspect Click/Typer `Option` `opts` and `secondary_opts` (descending one level when the node is a command group), and validate standalone `--flag` spans in table rows and `devops` clauses that do not reference external CLI binaries.
2. **Precision rules**:
   - Skip `<placeholder>`, `{expr}`, `$ENV_VAR` references, wildcard patterns, filenames with extensions (`.yml`, `.yaml`, `.json`, `.toml`, `.conf`, `.css`, etc.), domains (`.com`, `.dev`, etc.), and known non-`Settings` external tool attributes (`CONST_DOCS_EXTERNAL_DOTTED_KEYS`, such as OpenTelemetry `service.name`, `k8s.cluster.name`, VS Code `search.exclude`, SearXNG `search.formats`, Argo CD `ui.cssurl`, `catalog.yaml` `prometheus.stage_sli`, audit record `infra.apply`).
   - Check `config.yaml` fenced YAML blocks directly against `Settings` / `secret_keys()` without external allowlist bypasses.
3. **Remediated living findings**:
   - Update stale `service.webhook_secrets` references in `docs/CLUSTER.md` to `service.github_app.webhook_secret` (#4417/#7694).
   - Fix mismatched flag clauses in `src/devops_cli/ai/knowledge_base/devops_cli/tasks/ai_code_review.md`, `k8s_stack_deployment.md`, and `it_domains/topics/cloud_native_kubernetes_and_gitops.md`.

## Non-Goals

- Checking `docs/adr/` historical records or generated reference pages (`docs/ENV_VARS.md`, `docs/CONFIGURATION.md`, `docs/CLI_REFERENCE.md`).
