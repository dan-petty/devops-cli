# Spec Delta

## REMOVED Requirements

### Requirement: A regression test holds the stage prompt rules
**Reason**: The requirement asks for a test of the sentences of a prompt that no program reads. Such a test fails when a person writes the rule in other words, and it does not show that the agent obeys the rule.
**Migration**: None. The requirements `The stage prompt lists what the implement agent can reach`, `The stage prompt marks a post-merge read as pending an agent` and `The stage prompt returns an item whose wanted result is a live read` hold the three rules.

## MODIFIED Requirements

### Requirement: Stage coder prompt names both pending bullets
The stage coder prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL name `Pending an agent:` and `Pending a person:`, SHALL give the agent bullet to a command-checked step with one review comment, and SHALL give the person bullet only to a step that `SECURITY.md` Agent Steps leaves to a person.

#### Scenario: Prompt test holds the pending rule
- **WHEN** `uv run pytest -n 0 tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` runs after the change to `src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- **THEN** the test passes and asserts that the prompt holds both bullet prefixes

### Requirement: The stage prompt lists what the implement agent can reach
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL state that the implement agent can reach only the checkout, the model gateway, GitHub and the package hosts of Python, npm, OpenTofu and Ansible, and that a proxy refuses each other public host. It SHALL forbid a plan task that needs a refused host, the cluster, a metric store or a provider account.

#### Scenario: A planner drafts a cluster task
- **WHEN** the stage agent plans an item, and one step of the work needs a refused host, the cluster, a metric store or a provider account
- **THEN** the agent writes no plan task for that step

### Requirement: The stage prompt marks a post-merge read as pending an agent
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL direct the planner to write a read that can run after the merge as a plain bullet that starts with `Pending an agent:`, names the read and gives its command in a code span.

#### Scenario: A read can run after the merge
- **WHEN** the stage agent plans an item that needs a read, and the read can run after the merge
- **THEN** the agent writes a plain bullet that starts with `Pending an agent:`, names the read and gives its command in a code span

### Requirement: The stage prompt returns an item whose wanted result is a live read
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL direct the plan job to return the item and name the read when the wanted result of the item is, or first needs, a live read that needs the cluster, a metric store or a provider account.

#### Scenario: The wanted result is a live read
- **WHEN** the wanted result of an item is, or first needs, a live read that needs the cluster, a metric store or a provider account
- **THEN** the agent writes the verdict `false` and names the read, and the plan job returns the item and opens no pull request
