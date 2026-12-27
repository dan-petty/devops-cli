## MODIFIED Requirements

### Requirement: The stage prompt lists what the implement agent can reach
The stage prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL state that the implement agent can reach only the checkout, the model gateway, GitHub and the package hosts of Python, npm, OpenTofu and Ansible, and that a proxy refuses each other public host. It SHALL forbid a plan task that needs a refused host, the cluster, a metric store or a provider account.

#### Scenario: A planner drafts a cluster task
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- **THEN** the prompt names the checkout, the model gateway, GitHub and the package hosts as the resources that the implement agent can reach, and forbids a plan task that needs a refused host, the cluster, a metric store or a provider account
