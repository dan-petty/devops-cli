# Proposal: The docs check resolves the commands of the spec scenarios

## Why

Issue #9189, split from #8932. A scenario step line of a spec names a command that a person or a test runs as proof. The docs check resolved the `devops` commands of the documents and the source, and read no spec. The resolver, run on the step lines of `openspec/specs` at commit 1b2fc2326, gave 129 findings in 51 specs. 45 findings were real defects: a renamed or removed command (`devops argo cd apps`, `devops openspec regenerate`, `devops analyze`, `devops grafana alerts`) or a command with no required argument. 73 were deliberate: a wrong input of an error path, a removed command that the scenario proves is refused, or a fixture. 11 needed a decision by hand. The stage plan reads these specs, so a deleted command in a step reaches the builder.

## What Changes

- `collect_spec_scenario_references` reads the step lines of each `openspec/specs/**/spec.md`, and `collect_documented_argv_references` adds them to the documents that the docs check resolves. A code span that the mark `*(example)*` follows is skipped, as in the path check (#7652). A requirement line is no step line and stays unread.
- The hook `docs-check` runs when a file under `openspec/specs/` changes.
- The 129 findings are decided: 73 marked as a deliberate wrong input or a quoted fragment, 45 corrected to the command that the tree takes (a real defect), 11 decided by hand. Of the 11, 3 are marked (a fixture and two quoted message fragments), 3 are corrected, and the stage specs lose the requirements and scenarios of the removed options `--plan`, `--dry-run`, `--filter` and `--limit` (see the delta of `roadmap-stage`, and the scenarios dropped in the spec files).
- The requirement of the check is added to `docs-command-lines`.
- Not in this change: the prose of the requirements of `roadmap-stage` (`--filter`, `--limit`, `--item`, `--why`) and of other specs, and the product messages that name the removed `devops roadmap retitle`. The check reads step lines only. The follow-up issues name them.

## Capabilities

- Modified: `docs-command-lines` (ADDED), `roadmap-stage/round` and `roadmap-stage/selection` (REMOVED). Four scenarios of the stage specs are dropped or reworded in the files, because archive refuses a MODIFIED block that omits a scenario.

## Impact

A spec scenario that names a command the tree does not take fails `devops docs check` and the hook. The 47 specs hold the corrected commands and the marks. No product behavior changes.

## Feasibility

On main at 1b2fc2326, `resolve_devops_argv` gave 129 findings in 51 specs for the step lines. After the change, `uv run python -c` over the same specs gives 0, and the docs check passes. `devops roadmap stage --help` lists `--job-item` and no `--plan`, `--dry-run`, `--filter` or `--limit`.

## Existing Tool Considered

Reuse `collect_markdown_argv_references`, `resolve_devops_argv` and the mark of the path check. No outside tool resolves a written command against the Typer tree (alternatives check of the issue). The change adds one small function and deletes no internal code.
