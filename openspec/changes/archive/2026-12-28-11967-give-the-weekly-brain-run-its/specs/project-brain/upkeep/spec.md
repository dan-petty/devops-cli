# Spec Delta

## ADDED Requirements

### Requirement: The weekly run resolves its repository from service.repos

`devops roadmap brain weekly` SHALL take its repository from `--repo`, else from the origin of the checkout of the working folder, else from the first repository of `service.repos`, by the rule of the incident step.

#### Scenario: No checkout with a configured service.repos
- **WHEN** a test in `tests/commands/test_roadmap_brain.py` runs `devops roadmap brain weekly --confirm` in a folder that is no checkout, with `service.repos` set to `["acme/one", "acme/two"]` and no `--repo`, and a recorder replaces the weekly run
- **THEN** the run receives `acme/one` as its repository and the command exits 0

#### Scenario: An explicit repository overrides the setting
- **WHEN** a test runs `devops roadmap brain weekly --repo acme/explicit --confirm` with `service.repos` set to `["acme/setting"]` and a recorder replaces the weekly run
- **THEN** the run receives `acme/explicit` as its repository

### Requirement: The weekly run names service.repos when it resolves no repository

When `--repo`, a checkout and `service.repos` all name no repository, `devops roadmap brain weekly` SHALL exit 1 with a message that names `--repo` and `service.repos`.

#### Scenario: No repository source
- **WHEN** a test in `tests/commands/test_roadmap_brain.py` runs `devops roadmap brain weekly --confirm` in a folder that is no checkout, with `service.repos` empty and no `--repo`
- **THEN** the command exits 1 and its error output holds `--repo` and `service.repos`
