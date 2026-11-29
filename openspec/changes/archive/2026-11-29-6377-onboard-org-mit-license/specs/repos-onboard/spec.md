## MODIFIED Requirements

### Requirement: Each write goes through the route table
Each write of the command SHALL go through one route of `ROUTES`, which names its row, method, path form and owner. No route SHALL write a setting of another owner: an organization settings route or transfer route of OpenTofu, a status label or a comment of the Service, or a direct write of a file to the default branch. A route of `POST /graphql` SHALL name its mutations, and the writer SHALL refuse a document with another top field.

#### Scenario: The table holds no route of another owner
- **WHEN** the route-ownership test reads `ROUTES`
- **THEN** no route matches an organization settings/team route (other than `/orgs/{org}/repos` for repository creation), transfer, issue label, issue comment, or contents route

#### Scenario: Each request of a run is a route
- **WHEN** `--confirm` runs on a new repository of the fake GitHub
- **THEN** each write request that the fake gets matches a route of `ROUTES`, and each GraphQL mutation is a mutation of a route

#### Scenario: A mutation outside its route
- **WHEN** a row sends `addComment` through the route `pull-ready`
- **THEN** the writer refuses it and sends no request

### Requirement: The create row runs with create only
Row 1 SHALL be `present` for a repository that exists. For a missing repository, `--create` and `--confirm` SHALL send `POST /user/repos` when `repo.owner` matches `session.login` case-insensitively, or `POST /orgs/{org}/repos` when `repo.owner` is an organization differing from `session.login`, with `auto_init`, `license_template: "mit"`, and the visibility of `--visibility`. `PATCH /repos/{repo}` SHALL NOT include `license_template`. Without `--create`, the row SHALL be `failed` with the step, and the later rows SHALL be `skipped`.

#### Scenario: A missing repository without create
- **WHEN** the fake GitHub has no repository and `--plan` runs
- **THEN** row 1 is `failed` and names `--create`, and rows 2 to 15 are `skipped`

#### Scenario: An organization owner uses the organization endpoint
- **WHEN** the session login is `dan-petty`, GitHub answers 404 for `GET /repos/retric-ai/devtools`, and `devops repos onboard retric-ai/devtools --create --visibility public --confirm` runs
- **THEN** the command sends one `POST /orgs/retric-ai/repos` request with `license_template: "mit"` and `private: false`, and no `POST /user/repos` request

#### Scenario: A new repository gets the MIT license
- **WHEN** the session login matches the owner, GitHub answers 404 for the repository, and `--create --visibility public --confirm` runs
- **THEN** the command sends one `POST /user/repos` request with `license_template: "mit"` and `private: false`

#### Scenario: The license stays out of an update request
- **WHEN** the repository already exists with drifted settings and `--confirm` runs
- **THEN** no `PATCH /repos/<owner>/<name>` request contains a `license_template` key
