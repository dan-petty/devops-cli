# Proposal: Check Unknown Variables, Settings, and Command Flags in Docs

## Why

`devops docs check` resolves documented `devops` command invocations and inline code-span file paths (`src/devops_cli/docs/path_collector.py`), but ignores standalone `DEVOPS_CLI_*` environment variables, dotted `Settings` keys, and `--flag` references paired with a `devops` command on a line or table row. Stale references such as removed `service.webhook_secrets` keys in `docs/CLUSTER.md` and mismatched flags in knowledge-base files therefore pass silently.

## What Changes

1. Extend `src/devops_cli/docs/path_collector.py` (the `#4904` docs reference rule module) with three validators invoked alongside `check_documented_paths` in `DocGenerator.check_docs`:
   - `check_documented_env_vars`: verify every `DEVOPS_CLI_*` variable referenced in hand-written documents resolves against `get_all_env_var_specs()`, `keyring_names()`, or declared internal runtime variables (`CONST_DOCS_RUNTIME_ENV_VARS`), skipping placeholders (`<...>`, `$VAR`, `{...}`).
   - `check_documented_settings`: verify every dotted key whose root matches a top-level `Settings` field (in inline code spans or `config.yaml` YAML fences, excluding filenames, URLs/TLDs, and declared external tool attributes `CONST_DOCS_EXTERNAL_DOTTED_KEYS`) walks `Settings` or `secret_keys()`.
   - `check_documented_flags`: verify standalone `--flag` spans in table rows or single-tool `devops` clauses belong to the resolved Typer command tree (including group subcommand options).
2. Fix the remaining living findings on `main` (`service.webhook_secrets` in `docs/CLUSTER.md`, and flag mismatches in `src/devops_cli/ai/knowledge_base/`) so `devops docs check` passes with zero findings.
3. Add negative-control and clean-repo tests in `tests/docs/test_docs_path_collector.py`.

## Existing Tools & Cost

Uses the existing Pydantic `Settings` model, `env.py` oracle (`get_all_env_var_specs`, `keyring_names`, `secret_keys`), and `devops_cli.core.command_resolver` Typer tree walker already loaded by `devops docs check`.

## Risks & Deferrals

- Existing ADR records under `docs/adr/` stay excluded (historical record class in `CONST_DOCS_INVENTORY`); record remediation remains separate.
- Pending a person: confirm whether any external tool dotted key exceptions belong in dedicated docs annotations after merge.
