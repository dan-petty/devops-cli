## MODIFIED Requirements

### Requirement: Pass-through registry holds gh issue write entries
`devops_cli.core.passthrough.REGISTRY` SHALL register `'gh issue create'`, `'gh issue edit'`, `'gh issue close'`, `'gh issue reopen'`, and `'gh issue transfer'` with `runner` equal to `run_gh`, `mode` equal to `'write'`, non-empty `owned_options` and `refused_options`, positive `run_cost` and `timeout`, and `mcp_allowlist` whose entries all belong to `owned_options`.

#### Scenario: Registry contains valid write contracts for all four issue writes
- **WHEN** `tests/core/test_passthrough.py` inspects `REGISTRY['gh issue create']`, `REGISTRY['gh issue edit']`, `REGISTRY['gh issue close']`, `REGISTRY['gh issue reopen']`, and `REGISTRY['gh issue transfer']`
- **THEN** every entry has `mode == 'write'`, `runner is run_gh`, valid `mcp_allowlist` keys inside `owned_options`, and resolves cleanly via `resolve_devops_argv`
