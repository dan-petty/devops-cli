## ADDED Requirements

### Requirement: Image input detection uses the image workflow filter
`devops pr update-branch --dispatch-ci` SHALL read `.github/workflows/image.yml` at the updated head in the target repository and SHALL match each changed file of the pull request against the `on.pull_request.paths` patterns. It SHALL treat the check as false when the file or its paths list is absent.

#### Scenario: Dockerfile matches the image workflow filter
- **WHEN** the updated head changes `Dockerfile` and the target repository's `image.yml` lists `Dockerfile` in `on.pull_request.paths`
- **THEN** the image-input check returns true

#### Scenario: A glob pattern matches a nested path
- **WHEN** the updated head changes `src/app/main.py` and the target repository's `image.yml` lists `src/**` in `on.pull_request.paths`
- **THEN** the image-input check returns true

#### Scenario: The target repository has no image workflow
- **WHEN** the target repository has no `.github/workflows/image.yml` at the updated head
- **THEN** the image-input check returns false and the command sends no `image.yml` dispatch

### Requirement: Image input read failure stops the dispatch
When the read of `.github/workflows/image.yml` or of the pull request files fails, `devops pr update-branch --dispatch-ci` SHALL print the error, send no `image.yml` dispatch and exit 1.

#### Scenario: The image workflow cannot be read
- **WHEN** the read of `.github/workflows/image.yml` fails
- **THEN** the command prints the error, sends no `image.yml` dispatch and exits 1

#### Scenario: The pull request files cannot be read
- **WHEN** the read of the pull request files fails
- **THEN** the command prints the error, sends no `image.yml` dispatch and exits 1

### Requirement: Dispatch the image workflow after an image input change
`devops pr update-branch --dispatch-ci` SHALL dispatch `image.yml` once after it updates a head that lives in the target repository and changes an image input.

#### Scenario: One image dispatch for a Dockerfile change
- **WHEN** `devops pr update-branch --dispatch-ci` updates a head that changes `Dockerfile` and the head lives in the target repository
- **THEN** the process fake records one `gh api -X POST` call to `repos/<owner>/<repo>/actions/workflows/image.yml/dispatches` with `ref=<branch>`

#### Scenario: No image dispatch for a head in a fork
- **WHEN** the head of the pull request lives in a fork
- **THEN** the command sends no `image.yml` dispatch and exits 0

### Requirement: No image workflow dispatch without an image input change
`devops pr update-branch --dispatch-ci` SHALL NOT dispatch `image.yml` when the updated head changes no path in the `on.pull_request.paths` filter, and SHALL still dispatch `ci.yml`.

#### Scenario: No image dispatch for a documentation-only change
- **WHEN** `devops pr update-branch --dispatch-ci` updates a head that changes only `CONTRIBUTING.md` and the target repository's `image.yml` does not list that path
- **THEN** the process fake records no `gh api -X POST` call to `repos/<owner>/<repo>/actions/workflows/image.yml/dispatches` and records one to `repos/<owner>/<repo>/actions/workflows/ci.yml/dispatches`

### Requirement: One image workflow dispatch per branch update
`devops pr update-branch --dispatch-ci` SHALL dispatch `image.yml` at most once for each branch update.

#### Scenario: One dispatch when several image inputs change
- **WHEN** the updated head changes `Dockerfile` and `pyproject.toml`
- **THEN** the process fake records exactly one `gh api -X POST` call to `repos/<owner>/<repo>/actions/workflows/image.yml/dispatches`

### Requirement: The dry-run plan includes the image dispatch
The dry-run plan of `devops pr update-branch --dispatch-ci` SHALL hold the reads of `image.yml` and the pull request files and the conditional POST request to dispatch `image.yml` after the `ci.yml` dispatch request.

#### Scenario: Plan lists the image dispatch after the CI dispatch
- **WHEN** `plan_update_single_pr` runs with `dispatch_ci=True`
- **THEN** the returned plan holds the reads of `image.yml` and the pull request files, and a POST request to `repos/<owner>/<repo>/actions/workflows/image.yml/dispatches` after the `ci.yml` dispatch request
