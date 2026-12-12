# Proposal: #9502

## Why

Issue #9502 fixes the `Static Analysis` check of the rumdl v0.4.2 update. The hook `rumdl check` reports MD051 on links to four headings that hold an ampersand. rumdl v0.4.0 reads the flavor of `docs/` from `zensical.toml`, and the mkdocs flavor gives one hyphen for an ampersand where GitHub gives two. No link can be right on both renderers while the heading holds an ampersand.

## What Changes

Replace the ampersand with "and" in the four linked headings: `docs/SDLC.md` (Branch Governance and Hierarchy), `docs/DEVCONTAINER_USAGE.md` (2. Pre-Installed Tooling and Capabilities), `docs/ROUTINE_TASKS.md` (4. Failure Recovery and Troubleshooting Matrix) and the generated `docs/TELEMETRY.md` (Distributed Tracing and W3C Context Propagation, from `src/devops_cli/docs/generator.py`). Update the five links and one comment that name them. This change alters no behavior that a consumer observes, so it has no spec delta and sets `skip_specs: true` in `.openspec.yaml`. The change fits one pull request.

## Capabilities

None. This change edits headings and links of documents.

## Impact

Each anchor is the same on GitHub and on the docs site. `rumdl check` passes with rumdl v0.3.11 and with v0.4.2, so the update of rumdl (#9410) needs no other edit.

## Feasibility

Confirmed with command output. `uvx --from rumdl==0.3.11 rumdl check docs/SDLC.md CONTRIBUTING.md` passes. With `rumdl==0.4.2` it reports MD051 on `docs/SDLC.md:85` and `CONTRIBUTING.md:125`, and with `--flavor standard` it passes. The cache of rumdl names the flavor `mkdocs` for these files. The CI log of the `Static Analysis` job of #9410 lists the same MD051 findings for the four anchors.

## Existing Tool Considered

rumdl already checks the anchors, so this change adds no tool and no code. No internal code is deleted.
