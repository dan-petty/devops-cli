## REMOVED Requirements

### Requirement: An agent step is no owner question
**Reason**: Replaced with clarified user configuration file scoping so committed `config.yaml` files do not trigger `OWNER` classification.
**Migration**: Covered by `An agent step or committed config file is no owner question`.

## ADDED Requirements

### Requirement: An agent step or committed config file is no owner question
`classify_question` SHALL NOT give the class `OWNER` to a question about a step that `SECURITY.md` (Agent Steps) gives to an agent: a hidden-value credential rotation, a `devops tf converge` setting, a `devops infra` node, or editing a committed file such as `openspec/config.yaml`. It SHALL give `OWNER` to a secret value an agent would see, an exposed credential, hardware, or editing the devops-cli user configuration file `config.yaml`.

#### Scenario: A rotation, a ruleset and a node
- **WHEN** `classify_question` reads a question about `devops config set --generate --rotate`, a ruleset that `devops tf converge` applies, or a host that `devops infra node` restarts
- **THEN** the class is not `OWNER`

#### Scenario: A secret value and the user config.yaml
- **WHEN** `classify_question` reads a question about a secret value, an exposed token, a GPU node, or setting a key in `config.yaml` or `~/.config/devops-cli/config.yaml`
- **THEN** the class is `OWNER`, with `secret values`, `hardware` or `config edits`

#### Scenario: A committed config.yaml is no owner question
- **WHEN** `owner_class_of` inspects `"Edit openspec/config.yaml in a pull request."` or `"Change k8s/app/config.yaml in a pull request."`
- **THEN** it returns `None`

## MODIFIED Requirements

### Requirement: Post-check refusal
The post-check MUST refuse a text that gives an agent a step that AGENTS.md keeps for a person: a merge, a secret value that an agent would see, hardware, a release, editing the devops-cli user configuration file `config.yaml` or a lower threshold. A sentence naming a person as actor SHALL pass, and a repository setting, homelab node, or committed file such as `openspec/config.yaml` SHALL pass.

#### Scenario: A text that tells an agent to merge
- **WHEN** a unit test gives the post-check the text `Merge the pull request after the checks pass.`
- **THEN** the post-check refuses it with the class `merges`, and the step keeps no answer

#### Scenario: A text about changing a committed config.yaml
- **WHEN** a unit test calls `post_check("An agent changes openspec/config.yaml in a pull request.")`
- **THEN** `post_check` returns `None`
