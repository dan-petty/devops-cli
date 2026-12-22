# Proposal: #11099

## Why
#11099 names four agent instructions that contradict the document that owns their topic, or that cover more text than their check covers. An agent then gets two different instructions for one step.

## What Changes
- `AGENTS.md` line 3 says that `CLAUDE.md`, `GEMINI.md` and `.github/copilot-instructions.md` link to it. Before, the line named the three stubs as the canonical source.
- `AGENTS.md` rule 9 covers docs. It keeps its number, because `CONTRIBUTING.md` and the `docs-ste-style` specification name it.
- The skill `devops-pr-ci` finishes the rebase and then generates the documents one time, as `CONTRIBUTING.md` says. It also tells an agent to wait for the end notice of a background command, when its harness sends one, and not to poll the output file.
- The skill `devops-roadmap` closes a duplicate with `--reason duplicate --duplicate-of`, as `SECURITY.md` says. It closes a superseded issue as `not planned`.

The change edits only instruction text. No command, option, message or service changes, so the change has no spec delta and sets `skip_specs: true`. It fits one pull request.

## Capabilities
None.

## Impact
Agents that read `AGENTS.md` and the two skills. The `.agents`, `.claude` and `.kilocode` copies of each skill stay identical.

## Feasibility
- `CLAUDE.md` says "This file is a pointer, not the source", and `src/devops_cli/templates/AGENTS.md.j2` says that the stubs link to `AGENTS.md`.
- `CONTRIBUTING.md` (Documentation Synchronization) runs `git rebase --continue` before `uv run devops docs generate`.
- `SECURITY.md` (Agent steps) closes a duplicate with `devops gh issue close --reason duplicate --duplicate-of`. `docs/commands/gh.md` lists `--reason`, `--duplicate-of` and `--confirm`.
- `.vale.ini` applies the ASD-STE100 rules to `*.md` files only.

## Existing Tool Considered
No tool is necessary. `tests/invariants/test_agents_md.py` checks the length of `AGENTS.md` and its links to the stubs.
