# Proposal: Refine writes proof commands that cannot run

## Why

Issue #8932. A criterion of a refine proposal names commands that a builder runs as proof. Refine wrote `devops ci` and `devops openspec check` into 11 sections after #8578 deleted these commands, and it wrote `pre-commit run kube-linter` with no stage, a hook that runs only in the stage `manual`. The stage job plans from these criteria and the implement step runs them, so the builder gets an error or must return the item. The form checks of refine test only that each part has text, and a new round reads the old section, so it can copy the bad command.

## What Changes

- A new form check `unrunnable_command` (`proof_commands.py`) resolves each `devops` command of a criterion `when` and `then` against the command tree with the resolver of the docs check, in a code span or as `uv run devops ...` in plain text. A command that the problem statement, or the name or the requirement of any criterion, names, a command after a negation and a command marked `(target)` or `(example)` are exempt, because they are commands to add or to reject.
- The same check reads `pre-commit run <id>` commands. The hook must exist in the `.pre-commit-config.yaml` at the commit of the round, and its stages must hold the stage of the command (`--hook-stage`, default `pre-commit`).
- A Ready item whose section older rules wrote and that names a `devops` command that does not exist gets one new round. `CONST_ROADMAP_REFINE_RULES_SINCE` moves to 2026-12-09T13:00:00+00:00, so the round records the new version and the item gets no second one.
- `docs/roadmap/refine.md` names the form check and the new round.
- Not in this change: the scenario lines of `openspec/specs` in the docs check. The resolver gives 117 findings in 44 specs on main, mostly deliberate wrong inputs, so that part is #9189.

## Capabilities

- Modified: `roadmap-refine/proposal`, `roadmap-refine/selection`.

## Impact

A proposal whose criterion names a command that cannot run fails the form check and refine tries again, up to 3 tries, with the failure in the next request. Each open item that older rules left at the step `failed`, or that waits on a person, gets one new round because the rules version moved, as for each earlier change of the version. The change fits one pull request.

## Feasibility

On main at 8bf1ddf40, `uv run devops ci --help` prints `The top-level ci command was removed` and `resolve_devops_argv` reports `unknown command 'ci' under 'devops'`. `uv run pre-commit run kube-linter` exits 1 with no hook in the stage `pre-commit`, as the issue records. The resolver, the collector and `ruamel.yaml` are present, so no new parser is needed.

## Existing Tool Considered

Adopt `resolve_devops_argv`, `cited_command_length` and `collect_markdown_argv_references` of the docs check, and `ruamel.yaml` for the stages of the hooks. No outside tool resolves a written command against the Typer tree (alternatives check of the issue). The change deletes no internal code.
