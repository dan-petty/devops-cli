# Spec Delta

## ADDED Requirements

### Requirement: The implement prompt keeps a plan pull request inside the plan
The implement prompt `src/devops_cli/ai/tasks/roadmap_implement.md` SHALL name a plan pull request
as a kind of task of its own. It SHALL tell the agent that the pull request holds only a plan, that
the agent repairs only the files of its change folder, and that it implements nothing, ticks no
task and archives nothing. It SHALL say that the rule to tick each task and archive the change is
for a change that the agent implements.

#### Scenario: A plan pull request
- **WHEN** the agent reads the implement prompt for a plan pull request
- **THEN** step 3 tells it that the pull request holds only a plan, to repair only the files of the
  change folder, to implement nothing, to tick no task and to archive nothing, and step 5 says that
  it is for a change that the agent implements
