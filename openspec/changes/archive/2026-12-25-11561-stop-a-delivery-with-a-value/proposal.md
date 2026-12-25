# Proposal: #11561

## Why

An implement Job can tick a task that asks for a live read and write a value that no command printed (#11561). The pull request then states a false cause, and its checks pass. The implement prompt tells the agent to tick each task and to archive the change, but gives no rule for an unreachable service. The stage prompt permits a plan task that needs the cluster, a metric store or a provider account.

## What Changes

- `src/devops_cli/ai/tasks/roadmap_implement.md` tells the agent to write no measured value, date or command output that no command of the run printed and that the task text does not give. When a task needs a service that the pod cannot reach, the agent leaves the task box empty, does not archive the change, and names the command and its error in the last message.
- `src/devops_cli/ai/tasks/roadmap_stage_coder.md` states that the implement agent can reach only the checkout, the package index and the model gateway. It forbids a plan task that needs the cluster, a metric store or a provider account. It tells the planner to write a read that can run after the merge as a `Pending an agent:` bullet. When the wanted result of the item is a live read of that kind, the plan job returns the item and names the read.
- Tests in `tests/roadmap/phases/test_roadmap_implement_prompt.py` and `tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` hold each rule. The stage prompt snapshot changes.

This change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-runner`: the implement prompt forbids unmeasured values and stops on a task that needs an unreachable service.
- `roadmap-stage/phases`: the stage prompt states reachable resources, marks post-merge reads, returns an item whose wanted result is a live read, and a regression test holds both prompt files.

## Impact

- Prompt files: `src/devops_cli/ai/tasks/roadmap_implement.md`, `src/devops_cli/ai/tasks/roadmap_stage_coder.md`.
- Tests: `tests/roadmap/phases/test_roadmap_implement_prompt.py`, `tests/roadmap/stage/test_roadmap_stage_agent_workspace.py`, and the stage prompt snapshot `tests/roadmap/stage/__snapshots__/test_roadmap_stage_agent_workspace.ambr`.
- No code, dependency, setting, command, option, metric or manifest changes.

## Feasibility

**Premise verdict:** holds

Confirmed on 2026-12-25 in this checkout at `a28d00ea8`, with `openspec --version` 2.4.1. #11561 is open in the read-only snapshot with the labels `status/ready` and `scope/roadmap`.

- `git grep -n -e measured -e unreachable -e "cannot reach" -e "metric store" -e "provider account" -e "package index" -e "model gateway" src/devops_cli/ai/tasks/roadmap_implement.md src/devops_cli/ai/tasks/roadmap_stage_coder.md` gives no match.
- `src/devops_cli/ai/tasks/roadmap_implement.md:15` tells the agent to tick each task and archive the change when all work is done, with no rule for an unreachable service.
- `src/devops_cli/ai/tasks/roadmap_stage_coder.md:33` already gives a `Pending an agent:` bullet for a command-checked post-merge step, but the prompt names no reachable resources and no rule for a live read.
- `src/devops_cli/roadmap/implement/implement_pull.py:204-205` refuses a draft with an unticked task box, so an implement run that leaves the box empty stops as the issue states.
- `k8s/devops/runner-sizes/base/cronjob-runner.yaml:5-6` gives the runner pod no route beyond the gateway, the cache, the OTLP collector and public HTTPS.

## Existing Tool Considered

The alternatives check of 2026-12-25 in #11561 records `none` and names no tool. No open tool or library enforces prompt-text rules for an agent run. The change edits two prompt files and adds tests to two existing test files. Written cost: about 1,000 to 2,000 tokens to write, keep and fix, and under 30 minutes elapsed. Internal code deleted: none.
