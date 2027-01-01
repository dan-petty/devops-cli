# Tasks

## 1. Name the result marker in the two planner rule texts

- [x] 1.1 In `openspec/config.yaml`, add the literal marker `<!-- devops-roadmap-agent-result -->` to the task rule for the `Pending an agent:` bullet: the rule on the line that starts with `A check that a named command can run after the merge` now says that the comment on the item holds that marker line.
  Verification: `$ uv run pre-commit run check-yaml --all-files`
- [x] 1.2 In `src/devops_cli/ai/tasks/roadmap_stage_coder.md`, add the literal marker `<!-- devops-roadmap-agent-result -->` to the two `Pending an agent:` rule lines: the post-merge check line and the post-merge read line now say that the one comment holds that marker line.
- [x] 1.3 Confirm that both files name the marker and that the change adds no test and no archived plan.
  Verification: `$ git grep -c 'devops-roadmap-agent-result' openspec/config.yaml src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- [x] 1.4 Confirm that the change passes the static checks.
  Verification: `$ make lint`

## Workflow follow-up

- Pending an agent: run the read `rg -n 'devops-roadmap-agent-result' openspec/config.yaml src/devops_cli/ai/tasks/roadmap_stage_coder.md` after the merge, and post the result in one comment on the item: the three rule lines name the marker `<!-- devops-roadmap-agent-result -->`.
