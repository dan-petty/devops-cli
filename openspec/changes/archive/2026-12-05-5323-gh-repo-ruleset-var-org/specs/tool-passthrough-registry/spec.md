## ADDED Requirements

### Requirement: Pass-through registry holds gh repo, gh ruleset, gh variable, and gh org entries
`devops_cli.core.passthrough.REGISTRY` SHALL register `'gh repo view'`, `'gh repo list'`, `'gh repo edit'`, `'gh repo archive'`, `'gh repo unarchive'`, `'gh repo rename'`, `'gh repo autolink list'`, `'gh repo autolink view'`, `'gh repo autolink create'`, `'gh repo autolink delete'`, `'gh repo deploy-key list'`, `'gh repo deploy-key add'`, `'gh repo deploy-key delete'`, `'gh ruleset list'`, `'gh ruleset view'`, `'gh ruleset check'`, `'gh variable list'`, `'gh variable get'`, `'gh variable set'`, `'gh variable delete'`, and `'gh org list'` with `runner` equal to `run_gh`, positive `run_cost` and `timeout`, valid `mcp_allowlist` keys inside `owned_options`, `mode` equal to `'read'` or `'write'`, and `devops_paths` resolving cleanly via `resolve_devops_argv`. No entry SHALL equal or begin with `'gh repo delete'`.

#### Scenario: Approved repo, ruleset, variable, and org entries exist
- **WHEN** `tests/core/test_passthrough.py` inspects all approved `gh repo`, `gh ruleset`, `gh variable`, and `gh org list` keys in `REGISTRY`
- **THEN** each key has the required read/write mode, positive cost and timeout, valid `mcp_allowlist`, resolving `devops_paths`, and `'gh repo delete'` stays absent

### Requirement: Pass-through write guard refuses agent callers on write entries
`devops_cli.core.passthrough.require_passthrough_write_access` SHALL refuse an agent caller when the registered entry's `mode` is `'write'` before constructing a request or dry-run plan, while permitting person callers and `'read'` entries.

#### Scenario: Agent write is refused at registry guard
- **WHEN** `require_passthrough_write_access` runs under an agent caller for any approved write verb (`gh repo edit`, `gh repo archive`, `gh repo unarchive`, `gh repo rename`, `gh repo autolink create`, `gh repo autolink delete`, `gh repo deploy-key add`, `gh repo deploy-key delete`, `gh variable set`, `gh variable delete`)
- **THEN** it raises a `DevOpsCLIError` refusal and records zero `gh` calls
