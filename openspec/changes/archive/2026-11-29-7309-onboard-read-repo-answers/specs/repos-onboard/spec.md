## ADDED Requirements

### Requirement: Scopes from the labels file
When `.copier-answers.yml` is absent and `--scope` is omitted, `onboard` SHALL derive `scopes` from `scope/*` entries in the repository's `.github/labels.yml` (falling back to repository labels when `.github/labels.yml` is absent), excluding template-managed scopes `ci`, `deps`, and `docs`.

#### Scenario: A labels file holding template scopes and repository scopes
- **WHEN** `.github/labels.yml` contains `scope/ci`, `scope/deps`, `scope/docs`, `scope/infra`, and `scope/k8s` and `--scope` is omitted
- **THEN** the derived `scopes` answer is `infra,k8s` without `ci`, `deps`, or `docs`

### Requirement: Plan names the source of each answer
The onboard plan report SHALL print each template answer with its value and source (`option`, `repository`, or `default`).

#### Scenario: Plan report prints repository and option answer sources
- **WHEN** `onboard` runs on a repository with `.github/labels.yml` holding `scope/infra` and no `--scope` flag
- **THEN** the rendered report includes `scopes` with value `infra` and source `repository`
