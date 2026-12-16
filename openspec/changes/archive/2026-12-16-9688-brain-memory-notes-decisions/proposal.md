# Proposal: Record the owner decisions of agent memory notes

## Why

Local agent memory holds owner decisions that have no GitHub record, and no routine records them (#9688). ADR 0047 rule 1 says that Valkey never holds the only copy of a decision. Decision 3 of #9643 says that a person decision binds only from its GitHub record, and that a decision entry in the brain is a claim with links. SECURITY.md rule 14 names the controls of agent text: the login, the reply filter and the person who merges each pull request. So each claim must reach GitHub as an agent claim that the person who merges can see and confirm. `docs/ROUTINE_TASKS.md` has no routine for the brain: it has no step for unrecorded decision claims, open decision conflicts or the curate plan items.

## What Changes

- `docs/ROUTINE_TASKS.md`: add one row to the matrix of section 2, and add the section "Cadence F: Weekly Decision Routine" to section 3. The section holds the steps that file the claims, the fixed claim line, the fixed owner decision line, the open decision conflicts, the planned items of curate and the conditional items of #4624.
- `SECURITY.md`: add one bullet to the section Agent Steps for the decision routine, with its command, limit, review and retry.
- `skip_specs: true`: a routine and two documents alter no behavior that a consumer observes (`openspec/config.yaml`).
- The one-time backlog run of the local memory notes is not part of this change. It stays a `Pending an agent:` bullet of `tasks.md`, because the filter of the gate is not complete on the workstation of this run (see Feasibility).

This change fits one pull request.

## Feasibility

The premise was confirmed against command output on 2026-12-16, at `origin/main` commit `71426f7ea`:

- `uv run devops roadmap intake --help` lists `--title`, `--body-file`, `--source` and `--confirm`.
- `uv run devops brain gate --help` lists `--stdin`, `--origin` and `--json`. #9687 is closed.
- `uv run devops roadmap eval grades --help` lists `--window <6h|24h|7d>`.
- `uv run devops brain status --help` fails with `No such command 'status'`. #9694, #9696 and #9697 are open, so the documents name that command in plain text. `devops docs check` resolves each `devops` code span against the live command tree and reports `unknown command 'status' under 'devops brain'` (probe of `collect_markdown_argv_references`).
- `echo '<harmless text>' | uv run devops brain gate --stdin --origin workstation --json` prints `"public_allowed": false`. `load_private_rules` in `src/devops_cli/roadmap/brain_gate.py` returns `public_allowed` false while `roadmap.brain.private_rules_path` names no file. This workstation has no such file.

The backlog run (Part A of the issue) is not built here. Its filter is not complete: the gate refuses public promotion on this workstation, and no gate rule finds personal profile data in a note. The issue says that such a note stays local, and only a reader can decide that. So no note text reaches a GitHub issue, a comment, a pull request or a file of this change. The run moved to issue #10270 and stays with an agent whose gate passes. This change keeps no bullet for it.

## Existing Tool Considered

- `devops roadmap intake` files the items, sets the labels and runs the intake judge. `devops brain gate` checks each draft. `devops gh issue view` reads the filed bodies. `devops docs check` checks the new text. This change adds no command.
- No open tool exports Claude Code memory to GitHub records (design.md decision 17 of #9643). The issue gives the build cost of such an exporter as about 0.8 M tokens and 1 agent-day. This change builds none.
- This change deletes no code.
