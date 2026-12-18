# Proposal

## Why

`devops k8s check` finds each case of the environment dashboards by the panel title and the refId (#10517). dan-petty/homelab#1725 writes the panel titles of `llm-stack.json` in sentence case, so two cases find no panel and the check runs no promtool case of that dashboard.

## What Changes

- The two cases of `src/devops_cli/k8s/dashboard_queries/llm-stack.yaml` name the panel `GPU SM activity and occupancy`.
- The scenario of `k8s-environment-check` and the fixtures of `tests/commands/k8s/test_k8s_check.py` name the same title.
- This change and dan-petty/homelab#1725 merge together: between the two merges, the check reports this panel on the tree of the homelab `main` branch.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-environment-check`: the scenario of a case that is not the query of its panel names the new title.

## Impact

`devops k8s check` runs the cases of `llm-stack.json` on a tree with the new title.

## Feasibility

- `devops k8s check --k8s-dir <tree>` of v0.375.3 on the tree of dan-petty/homelab#1725 prints `panel 'GPU SM Activity and Occupancy' refId A: expected 1 target, found 0`.
- dan-petty/homelab#1725 renames 114 panel titles. A `git grep -w -F` of those titles, without `CHANGELOG.md` and `openspec/changes/archive/`, finds one lookup: `GPU SM Activity and Occupancy` in the case file, its test and its spec. The other two matches, `LLM Pool Load` and `Memory Profiling`, are headings of command output.

## Existing Tool Considered

`promtool test rules` runs the cases, and `devops k8s check` already builds its input. The change needs no new tool and no new code, and it deletes none.
