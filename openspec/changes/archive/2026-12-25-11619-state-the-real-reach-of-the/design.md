# Design

## Decisions

- **Public HTTPS hosts, and the package index as the example.** Rule 5 of `k8s/devops/networkpolicy.yaml` permits TCP 443 to each public address and to no private one. `SECURITY.md` names the same egress for the model shell. The model gateway stays in the list, because it is a cluster service that the agent uses.
- **"Is, or first needs".** The returned item covers a value that the plan needs before it can choose a design. The verdict stays `false`, because the job returns an item only for that verdict (`src/devops_cli/roadmap/stage/`).
- **The command in a code span.** The owner inbox prints the first code span of a `Pending an agent:` bullet as the command (`_agent_command_of_bullet` in `src/devops_cli/roadmap/inbox.py`), and the whole bullet when it has none.
- **One rule for unmeasured values.** The first sentence already forbids a measured value, a date and a command output that no command printed. The second sentence added only the wrong limit.

## Rejected alternatives

- **"Write only a measured value that a command printed" in place of the removed sentence.** It repeats the first sentence.
- **A narrower egress of the pod, so that the old sentence is true.** The setup of a repository downloads tools from more public hosts than the package index.
