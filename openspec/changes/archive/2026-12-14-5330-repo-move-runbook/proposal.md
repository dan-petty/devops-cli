# Proposal: #5330

## Why
No document orders a repository move from `dan-petty` to `retric-ai` or records what a GitHub repository transfer keeps and what each move must compare.

## What Changes
Add the section `Move a repository to another owner` to `docs/ROUTINE_TASKS.md` with:
- Move rules in two separate sentences (no new repository or fork at an old name; one-way move for `devops-cli`).
- Seven ordered steps (preflight, pause, transfer, stack move, verify, package visibility, resume), each naming its command and actor.
- The table `What a transfer keeps`, citing GitHub Docs or noting `not documented: compare the reads of steps 1 and 5`.

## Capabilities
Documentation only; no CLI behavior or specification change.

## Impact
Updates `docs/ROUTINE_TASKS.md` only.

## Feasibility
Confirmed against `docs/ROUTINE_TASKS.md`, ADR 0026, ADR 0046, `src/devops_cli/config/constants.py`, `src/devops_cli/tf/access.py`, and GitHub Docs.

## Existing Tool Considered
The alternatives check of 2026-12-08 recorded `not-applicable` for a docs item. The transfer uses GitHub REST `POST /repos/{owner}/{repo}/transfer` through `devops gh api`, and OpenTofu `state rm` and import blocks perform the stack move. This change adds documentation only, with no new code.
