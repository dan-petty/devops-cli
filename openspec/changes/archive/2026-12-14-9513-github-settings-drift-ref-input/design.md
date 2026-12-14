# Design: #9513

## Context

WorkflowTemplate `github-settings-drift` clones each configured GitHub settings repository and runs an OpenTofu plan to check for drift. Previously it always cloned the remote default branch.

## Goals / Non-Goals

- **Goals**: Accept an optional `ref` parameter on WorkflowTemplate `github-settings-drift`; pass `--branch <ref>` to `git clone` via `clone_argv` / `clone_repository` when non-empty; keep existing default behavior when omitted or empty.
- **Non-Goals**: Do not change drift exit codes or OpenTofu plan behavior.

## Decisions

- **Optional `ref: str | None = None`**: Add `ref` to `clone_argv` and `clone_repository`, and wire the WorkflowTemplate `ref` parameter through `plan-stack`, ignoring empty strings so default runs keep cloning the default branch.
