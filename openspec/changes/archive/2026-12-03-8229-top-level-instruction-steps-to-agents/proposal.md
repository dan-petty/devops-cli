# Proposal: #8229

## Why

On 2026-12-03 the owner decided that an agent does each project step that a command can do. Such steps are project management, a cleanup after a migration, the rotation of a credential whose value no agent sees, a repository setting and an action on a homelab node. The instruction names the actor, the command, a limit and a review. The top-level instructions of devops-cli still give such steps to a person (#8229):

- `AGENTS.md` keeps "secrets, repository settings and hardware" with a person.
- `README.md` and `CONTEXT.md` give milestones to a person, but `AGENTS.md` gives them to agents.
- `SECURITY.md` keeps the dismissal of a code scanning alert and the level of `devops infra` and `devops tf` with a person.
- The `AGENTS.md` that `devops ai agents` writes for another repository names no agent step.

## What Changes

- `SECURITY.md` gets the section "Agent Steps". It gives the review rule and the command and the limit of each step. It also names the steps that stay with a person.
- In the review rule, a second agent checks each step. Before a destructive step, the agent also compares at least 2 options against a named source.
- `AGENTS.md` keeps "Only a person" for a merge, a secret value, hardware and a release. The line links the new section for each other step.
- The template `src/devops_cli/templates/AGENTS.md.j2` holds a short form of the same rule, so `devops ai agents` writes it. This changes the output of a command, so the spec `agent-instructions` gets a delta.
- `CONTRIBUTING.md`, `README.md`, `CONTEXT.md`, `ARCHITECTURE.md`, `.github/project-template.json` and `.github/workflows/pr-checks.yml` use the same words.

## Capabilities

- `agent-instructions`: the person-only line, the agent steps and their review.

## Impact

Agents read the new rule in each session. A repository that runs `devops ai agents --force` gets the short form. No code gate changes. `devops infra` still refuses an agent that raises a level. `devops tf apply` still refuses an agent on a `tf/github` stack. The change fits one pull request.

## Feasibility

Each command that the new text names exists and accepts an agent:

- `devops config set --help`: `--generate` prints "the kind and the length of the value, never the value itself".
- `devops k8s push-secrets --help`: the command has `--plan` and `--rotate`.
- `devops infra node --help` and `devops infra apply --help`: the command refuses only `--force` to an agent.
- `devops tf converge` applies only the changes of `CONST_TF_CONVERGE_ALLOWED_CHANGES`. #8227 must add a required check of another repository to that set.
- `CONST_GH_API_PROTECTED_ROUTES` holds no route of a code scanning alert, so an agent can dismiss one.
- `.gitignore` holds `/config.yaml`, so a change of an agent access level stays one owner edit.

## Existing Tool Considered

No tool applies: the change is the text of instructions and of the `AGENTS.md` template. The change deletes no internal code.
