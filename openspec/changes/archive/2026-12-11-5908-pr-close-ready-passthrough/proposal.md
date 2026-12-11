# Proposal: pr close and pr ready pass gh arguments (#5908)

## Why

`devops pr close` and `devops pr ready` reject undeclared `gh` flags, `devops pr ready` exposes non-`gh` flags (`-m/--monitor` and `-f/--force`), `devops pr create` and `devops pr edit` hide `gh` failures behind REST fallbacks, and `devops pr update` uses a verb that `gh` names `pr update-branch`. ADR 0037 requires tool wrappers to mirror the tool's verb and option names and pass undeclared arguments through.

## What Changes

- Enable Click extra-argument passthrough on `devops pr close` and `devops pr ready` and forward `ctx.args` to `gh pr close` / `gh pr ready` unchanged and in order (including in `--dry-run` plans).
- Remove `-m/--monitor` and `-f/--force` from `devops pr ready`, exit 2 before any `gh` call when `ctx.args` holds `-m`, `--monitor`, `-f`, or `--force`, remove `--force` advice from refusal messages, and route `--undo` through `mark_draft` without calling the readiness verdict.
- Rename `devops pr update` to `devops pr update-branch` (and MCP tool `pr_update` to `pr_update_branch`) while keeping the required-check guard and `expected_head_sha` request.
- Delete `_fallback_create_pr` and `_fallback_patch_pr` from `src/devops_cli/commands/pr.py` so `pr create` and `pr edit` return `gh` failures directly.
- Update `openspec/specs/pr-update/spec.md`, `openspec/specs/pr-merge-readiness/spec.md`, `docs/SDLC.md`, all three `devops-pr-ci` skill copies, generated docs, and tests.

## Existing Tool Considered

GitHub CLI (`https://github.com/cli/cli`, MIT, maintained) covers `pr close`, `pr ready`, and `pr update-branch`. This change adopts `gh` directly via thin wrappers and keeps only the `expected_head_sha` head lock, required-check guard, and `--dry-run` plan that `gh` lacks.
