# Spec Delta

## MODIFIED Requirements

### Requirement: The stage prompt lists what the implement agent can reach
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL state that the implement agent can reach only the checkout, the model gateway and public HTTPS hosts, such as the package index. It SHALL forbid a plan task that needs the cluster, a metric store or a provider account.

#### Scenario: A planner drafts a cluster task
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- **THEN** the prompt names the checkout, the model gateway and public HTTPS hosts as the resources that the implement agent can reach, and forbids a plan task that needs the cluster, a metric store or a provider account

### Requirement: The stage prompt marks a post-merge read as pending an agent
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL direct the planner to write a read that can run after the merge as a plain bullet that starts with `Pending an agent:`, names the read and gives its command in a code span.

#### Scenario: A read can run after the merge
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- **THEN** the prompt directs the planner to write a read that can run after the merge as a `Pending an agent:` bullet with its command in a code span

### Requirement: The stage prompt returns an item whose wanted result is a live read
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL direct the plan job to return the item and name the read when the wanted result of the item is, or first needs, a live read that needs the cluster, a metric store or a provider account.

#### Scenario: The wanted result is a live read
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- **THEN** the prompt tells the plan job to return the item and name the read when the wanted result is, or first needs, a live read that needs the cluster, a metric store or a provider account
