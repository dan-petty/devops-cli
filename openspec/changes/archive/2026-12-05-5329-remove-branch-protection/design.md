# Design

## Decisions
1. **Complete removal without compatibility shim**: Delete `branch_protection.py`, `test_github_branch_protection.py`, and the `devops gh branch-protection` Typer sub-app cleanly without leaving a compatibility shim (`AGENTS.md` Rule 2, owner decision 16 of `#5311`).
2. **Preserve unrelated `branch_protection` features**: Keep `BlockerKind.BRANCH_PROTECTION` in `src/devops_cli/github/merge_readiness.py` and the Gitea `branch_protections`/`create_branch_protection` client calls in `src/devops_cli/gitea/client.py`.
3. **ADR `0043` Status History without body edits**: Append one dated Status History line to `docs/adr/0043-required-checks-and-main-ruleset-gate-merges.md` while keeping ADR `0004` and ADR `0043` bodies unchanged.

## Rejected alternatives
- **Adding a deprecation shim**: Rejected because shims keep dead code alive and violate `AGENTS.md` Rule 2.
- **Editing ADR bodies**: Rejected because ADR invariant checks verify immutable body hashes for accepted/superseded records.
