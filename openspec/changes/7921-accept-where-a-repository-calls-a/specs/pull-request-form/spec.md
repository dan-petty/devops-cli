## ADDED Requirements

### Requirement: The plan body check refuses a breaking mark only where the repository asks
`plan_body_problems` SHALL name the message `form_body_breaking` when the body holds `BREAKING CHANGE` and its `refuse_breaking` argument is true, and SHALL name no such text when the argument is false. The argument SHALL be a keyword argument that is false by default.

#### Scenario: A plan body with the mark and no request
- **WHEN** `plan_body_problems` judges a plan body for issue 7921 that holds `BREAKING CHANGE`, with no `refuse_breaking` argument
- **THEN** the returned texts hold no `form_body_breaking` text

#### Scenario: A repository asks for the refusal
- **WHEN** `plan_body_problems` judges that body with `refuse_breaking=True`
- **THEN** the returned texts hold the `form_body_breaking` text

### Requirement: The plan body builder takes the refusal
`build_plan_body` SHALL pass its `refuse_breaking` argument to `plan_body_problems`, and SHALL raise `ValidationError` that names `form_body_breaking` only when the argument is true. The argument SHALL be a keyword argument that is false by default.

#### Scenario: The builder accepts the mark
- **WHEN** `build_plan_body` builds a plan body for issue 7921 from a `why` that holds `BREAKING CHANGE`, with no `refuse_breaking` argument
- **THEN** it returns a body that holds the text

#### Scenario: The builder refuses the mark on request
- **WHEN** `build_plan_body` builds that body with `refuse_breaking=True`
- **THEN** it raises `ValidationError` that names the `form_body_breaking` text

### Requirement: devops pr create takes the refusal from the target repository
`devops pr create` SHALL pass the fact `pull_request.refuse_breaking` of the target repository to `plan_body_problems`: the project profile of the checkout when `--repo` is absent, and the project file of the base branch read through the roadmap store when `--repo` names a repository. A missing project file SHALL read as false, and a project file that does not read SHALL stop the command with exit status 1 and its error.

#### Scenario: The target repository asks for the refusal
- **WHEN** `uv run devops pr create --repo example/roadmap` runs, the base branch of that repository holds a project file that sets `[pull_request] refuse_breaking = true`, and the plan body holds `BREAKING CHANGE`
- **THEN** the exit status is 1, the command sends no create request, and stderr names the `form_body_breaking` text

#### Scenario: The target repository asks for nothing
- **WHEN** `uv run devops pr create --repo example/roadmap` runs, that repository holds no project file, and the plan body holds `BREAKING CHANGE`
- **THEN** the command sends the create request with `--draft` and the body as given

#### Scenario: The base branch decides
- **WHEN** `uv run devops pr create --repo example/roadmap --base legacy` runs, the default branch of that repository holds a project file that sets the fact, that file on `legacy` sets no fact, and the plan body holds `BREAKING CHANGE`
- **THEN** the command sends the create request with the body as given

#### Scenario: A dry run in the checkout
- **WHEN** `uv run devops pr create --dry-run` runs in a checkout whose project file sets `[pull_request] refuse_breaking = true`, and the plan body holds `BREAKING CHANGE`
- **THEN** the exit status is 1, and stderr names the `form_body_breaking` text

#### Scenario: This repository keeps its rule
- **WHEN** `uv run devops pr create --dry-run` runs in this checkout, and the plan body holds `BREAKING CHANGE`
- **THEN** the exit status is 1, and stderr names the `form_body_breaking` text
