# Design: Remove the unused ai ingest and library-contract commands

## Scope

- Remove command definitions and supporting modules exclusively used by `devops ai ingest` and `devops ai audit-library-usage`.
- Keep `src/devops_cli/ai/review/ast_imports.py` intact; `tests/ai/review/test_contract_injection.py` parses a literal Python snippet and does not import `devops_cli.models.library`.
- Record the path deletion in ADR 0053 `Status History` without altering its accepted body, satisfying `adr-path-history`.
- Update living specs `command-dry-run-class`, `mcp-tool-path-confinement`, `valkey-cache-tier`, and `rag-access-scope` through this OpenSpec change.

## Verification

- `devops ai ingest --help` and `devops ai audit-library-usage --help` exit 2 with `No such command`.
- Source grep for removed symbols returns no matches under `src/`.
- `tests/ai/mcp/test_mcp_tool_listing.py`, `tests/ai/mcp/test_mcp_prompts_and_resources.py`, and affected test suites pass.
- `devops docs check` and `make lint` pass.
