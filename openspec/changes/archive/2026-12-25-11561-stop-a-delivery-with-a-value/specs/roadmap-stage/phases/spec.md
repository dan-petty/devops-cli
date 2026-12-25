## ADDED Requirements

### Requirement: The stage prompt lists what the implement agent can reach
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL state that the implement agent can reach only the checkout, the package index and the model gateway. It SHALL forbid a plan task that needs the cluster, a metric store or a provider account.

#### Scenario: A planner drafts a cluster task
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- **THEN** the prompt names the checkout, the package index and the model gateway as the resources that the implement agent can reach, and forbids a plan task that needs the cluster, a metric store or a provider account

### Requirement: The stage prompt marks a post-merge read as pending an agent
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL direct the planner to write a read that can run after the merge as a plain bullet that starts with `Pending an agent:`.

#### Scenario: A read can run after the merge
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- **THEN** the prompt directs the planner to write a read that can run after the merge as a `Pending an agent:` bullet

### Requirement: The stage prompt returns an item whose wanted result is a live read
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL direct the plan job to return the item and name the read when the wanted result of the item is a live read that needs the cluster, a metric store or a provider account.

#### Scenario: The wanted result is a live read
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- **THEN** the prompt tells the plan job to return the item and name the read when the wanted result needs the cluster, a metric store or a provider account

### Requirement: A regression test holds the stage prompt rules
`tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` SHALL hold a regression test for each new rule of the stage prompt. Each test SHALL fail and name the missing rule when that rule leaves the prompt.

#### Scenario: A required rule is removed from the stage prompt
- **WHEN** a developer removes one of the new rules from `src/devops_cli/ai/tasks/roadmap_stage_coder.md` and runs `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_agent_workspace.py`
- **THEN** a test fails and names the missing rule
