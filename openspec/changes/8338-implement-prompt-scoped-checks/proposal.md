# Proposal: #8338

## Why
Six of the last eight implement Jobs of devops-cli ended with `class=oom`. The kernel killed the container `agent` at its limit of 11Gi, and the attempt lost its work. Step 4 of the implement prompt tells the agent to use `make lint` and `make test`. In devops-cli, `make test` runs the whole suite on 4 workers, and one run needs more than 11Gi when a second command runs beside it (#8213).

## What Changes
Step 4 of `src/devops_cli/ai/tasks/roadmap_implement.md` tells the agent to run the narrowest command that covers its change. It names no whole-suite target. It tells the agent to run a whole-suite target only where a document of the repository asks for it for this task. The checks of the pull request run the whole suite.

## Capabilities
Modified: `roadmap-implement-runner`.

## Impact
The agent of an implement or fix-checks Job runs fewer tests. The pull request checks stay the authority, as `phases/agent.py` already says. The prompt stays neutral: it names no tool of devops-cli. The stage prompt `roadmap_stage_coder.md` stays as it is: 27 of 28 stage `agent` containers peaked at 1,080 MiB or less.

## Feasibility
Checked on 2026-12-04 with `kubectl describe` and Prometheus. The killed container is `agent` in 7 of 7 OOM pods. The memory is RSS (11,070 MiB of 11,217 MiB working set for Job 8162) and grew from 0.7 to 11.1 GiB in 18 minutes. The prompt text is the only instruction that names `make test`. The agent log holds no command text, so no Job proves the command. The measure of #8213 proves the need of one whole run.

## Existing Tool Considered
No tool covers it. A larger row of 16Gi would need 96 GiB for 6 Jobs of the 107 GiB free request of the cluster. A prompt line costs no code.
