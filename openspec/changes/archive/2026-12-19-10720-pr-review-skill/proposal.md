# Proposal: #10720

## Why
Agents fail on review, merge and worktree steps that only a long prompt explained: wrong lens names, the raw merge API, a worktree with no `devops_cli`, and commands past the 120 s tool limit.

## What Changes
Add the skill `devops-pr-review` and a "Set up a worktree" section in `devops-pr-ci`, in the three agent roots.

## Capabilities
- pr-review-skill (new)

## Impact
Agents that review, merge or implement a pull request read the skill and need no long prompt. No code changes.

## Feasibility
Each command runs with `--help`. `devops pr review-record --lens bogus` lists the six valid lenses.

## Existing Tool Considered
The existing `devops pr` commands cover each step. No new tool is needed.
