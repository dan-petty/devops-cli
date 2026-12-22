# release-concurrency-and-renovate Specification

## Purpose
Keep the runs of the release workflow from overlapping, and configure Renovate, through a shared preset, to update every pin of the Service repositories on a fixed schedule, with security fixes at once, limits for the CI cap, taxonomy labels and titles that pass the semantic title check.

## Requirements

### Requirement: Renovate manages Terraform, devcontainers, pre-commit, and action digests under taxonomy labels
The shared preset `github>dan-petty/infra//renovate/base` SHALL label each update `type/chore` and `scope/deps`, add `scope/ci` to github-actions, pre-commit and devcontainer updates, add `scope/infra` to dockerfile, docker-compose, kubernetes, argocd, helm-values and terraform updates, pin the digests of github-actions and dockerfile, and turn the pre-commit manager on. Each label SHALL exist in `.github/labels.yml` or in the workflow labels.

#### Scenario: The Renovate configuration is read
- **WHEN** Renovate opens a pull request in devops-cli that updates an action, and a person runs `devops gh api repos/dan-petty/devops-cli/issues/<number> --jq '[.labels[].name]'`
- **THEN** the labels are `type/chore`, `scope/deps` and `scope/ci`
- **AND** each label is in `.github/labels.yml` or in the workflow labels of `src/devops_cli/roadmap/workflow_labels.py`

#### Scenario: An update of a chart
- **WHEN** Renovate opens a pull request in a repository of the preset that moves the chart of an Argo CD Application
- **THEN** the labels of the pull request are `type/chore`, `scope/deps` and `scope/infra`

### Requirement: Renovate sets no minimum release age
`.github/renovate.json` and the shared preset `github>dan-petty/infra//renovate/base` SHALL hold no `minimumReleaseAge`. The preset SHALL extend only `config:recommended`, and `.github/renovate.json` SHALL extend only the preset, so that Renovate opens the pull request for a release with a security fix or a bug fix on the day it is published.

#### Scenario: The Renovate configuration is read
- **WHEN** a person runs `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** the command exits 0

#### Scenario: A patch release on the day it is published
- **WHEN** a dependency that devops-cli pins publishes a patch release, and the next run of CronJob `renovate` ends
- **THEN** Renovate has opened the pull request of the patch, or the Dependency Dashboard issue lists the patch as held by the hourly or the concurrent limit, or by the schedule or the Dashboard approval that a package rule sets (the Renovate and SearXNG images)
- **AND** no Renovate pull request or Dashboard line holds the update for a release age

### Requirement: Renovate proposes a security fix at once
The shared preset `github>dan-petty/infra//renovate/base` SHALL turn on OSV alerts and give an alert pull request the labels `type/security` and `scope/deps`, the prefix `fix(deps):`, at most 4 open, and the newest fixed release. The Dependency Dashboard SHALL list unresolved CVEs and abandoned packages. A Python minor or major, and a major of Node, PostgreSQL or Mattermost, SHALL wait for an approval on the Dashboard.

#### Scenario: The security settings are read
- **WHEN** OSV publishes an advisory with a fixed release for a dependency that devops-cli pins, and the next run of CronJob `renovate` ends
- **THEN** Renovate has opened a pull request that moves the dependency to the newest fixed release, with the labels `type/security` and `scope/deps` and the title prefix `fix(deps):`

#### Scenario: A new Python minor
- **WHEN** Python publishes a new minor, and the next run of CronJob `renovate` ends
- **THEN** the Dependency Dashboard issue of devops-cli lists the minor for an approval, and no Renovate pull request moves the Python minor

### Requirement: Every pin of the repository has a Renovate manager
No rule SHALL turn off a manager. Each pinned file SHALL match a file pattern of its manager. Custom managers SHALL read the pins that no built-in manager reads: the Python minor. No custom manager SHALL write a tool version into a file under `src/`. Pins of one tool in several files SHALL share one group of every update type.

#### Scenario: The managers are read against the tracked files
- **WHEN** a person reads the detected dependencies of the Dependency Dashboard of devops-cli
- **THEN** it lists each pinned file under its manager
- **AND** the coupled groups `uv`, `node`, `python runtime`, `ruff`, `actionlint`, `openspec` and `devtools` set no update type
- **AND** the group `devtools` holds the devtools image of both Dockerfiles

#### Scenario: A uv or Node update changes no runtime code
- **WHEN** Renovate opens a pull request in the group `uv` or `node`
- **THEN** its diff holds no file under `src/devops_cli/`, and no `Fail-to-Pass Check` runs on it

### Requirement: Renovate titles fit the semantic title check
The preset SHALL write each title as `chore(deps): update <dependency> to <version>`, name an action without the word `action`, name a devcontainer feature by the last part of its reference, and add no `[SECURITY]` suffix, so that each summary has at most 60 characters.

#### Scenario: A title is built for each pinned dependency
- **WHEN** a test builds the summary of an update for each dependency that the repository pins, and for each group
- **THEN** no summary has more than 60 characters

### Requirement: Renovate pins no digest of a version input of an action
The shared preset `github>dan-petty/infra//renovate/base` SHALL pin the digests of github-actions and dockerfile dependencies, but not of a `uses-with` dependency of github-actions, such as the `version` input of setup-uv, because that input names a release tag and has no place for a digest.

#### Scenario: The digest pin rules are applied to each dependency type
- **WHEN** Renovate opens a pull request in devops-cli that moves the `version` input of setup-uv
- **THEN** the diff writes the new release tag to the input with no digest
- **AND** each `uses:` line and each `FROM` line that the diff changes names a digest

### Requirement: A security fix branch holds one update of each dependency
The shared preset `github>dan-petty/infra//renovate/base` SHALL set `vulnerabilityAlerts.separateMajorMinor` to false, so that the branch of a security fix holds only the newest fixed release of its dependency and never a minor and a major update of it together.

#### Scenario: The security settings are read
- **WHEN** an advisory names a fixed release in the current major and one in a newer major of a dependency that devops-cli pins, and the next run of CronJob `renovate` ends
- **THEN** one Renovate pull request of a security fix moves the dependency, and it moves it to the newest fixed release

### Requirement: A Renovate update of runtime code has the prefix of a release
The repository configuration SHALL give each update that changes a file under `src/devops_cli/` the prefix `fix(deps):`, because the `Semantic PR title` check refuses a hidden type for runtime code and release-please must release the change. A group takes the prefix of its first update, so each group that holds such a file, and lock file maintenance, SHALL set the same prefix for each of their updates.

#### Scenario: An update of a pin under src
- **WHEN** Renovate opens a pull request that changes a file under `src/devops_cli/`, alone, in the group `python runtime`, `bandit` or `tools`, or as lock file maintenance
- **THEN** its title has the prefix `fix(deps):`, the `Semantic PR title` check passes with no manual retitle, and release-please adds a changelog line for it
- **AND** no update changes the runner tools table `RUNNER_TOOLS`, because it holds no version

### Requirement: Release workflow requests owner review and Renovate avoids per-package automerge opt-outs
The job `Release / Release Please`, which `.github/workflows/release.yml` calls from the library `github-workflows`, SHALL use the release App token in its step `Request review on the release pull request` to request `dan-petty` on open release pull requests when the author is not `dan-petty` and `dan-petty` is not already requested. `.github/renovate.json` SHALL NOT override `automerge` to `false` on package rules, so approved updates merge automatically once checks pass.

#### Scenario: Release workflow and Renovate config pass validation
- **WHEN** a person or CI runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files` and `renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** both commands exit 0

### Requirement: The release runs do not overlap
`.github/workflows/release.yml`, the render of the repository template, SHALL put each run in the concurrency group `release` with `cancel-in-progress: false`. No job of `publish.yml` SHALL set that group, because the run holds it until `publish.yml` ends.

#### Scenario: A push during a release run
- **WHEN** a commit is pushed to `main` while a `Release` run publishes
- **THEN** the live check `devops gh run list --workflow release.yml --limit 5` shows the later run as waiting until the earlier run ends

#### Scenario: The workflows pass their checks
- **WHEN** a person runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** both commands exit 0

### Requirement: Renovate groups ecosystem and multi-manager updates without duplicate pull requests
The shared preset `github>dan-petty/infra//renovate/base` SHALL use time zone UTC, group non-major updates by ecosystem (`separateMinorPatch: true`), group multi-manager tools (`uv`, `ruff`, `rumdl`, `actionlint`), keep `dan-petty/github-workflows` callers on one minor/patch branch, and schedule `copier`, lock file maintenance, and high-churn images weekly on Monday (UTC).

#### Scenario: The preset and repository Renovate config pass strict validation
- **WHEN** `renovate-config-validator --strict --no-global .github/renovate.json` and `uv run pre-commit run openspec-validate --all-files` run
- **THEN** both commands exit 0

#### Scenario: Multi-manager updates open a single pull request per release
- **WHEN** `uv` updates across `.github/workflows/*.yml` and `Dockerfile`, or `dan-petty/github-workflows` updates across reusable workflow callers and the Copier template outside the Monday `copier` window
- **THEN** Renovate groups the cross-manager `uv` updates into one `uv` pull request and keeps `dan-petty/github-workflows` workflow callers on one branch without opening a mid-week duplicate `copier` pull request

### Requirement: A Renovate update of the UI bundle has the prefix of a release
A rule of `.github/renovate.json` SHALL give the prefix `fix(deps):` to each update of a package that changes the build of the UI bundle and to each update of `chart.js`, because the bundle and the Chart.js copy are runtime code. The title SHALL have the prefix when Renovate opens the pull request, because GitHub stores the squash title when auto-merge turns on.

#### Scenario: An update of a package of the UI bundle
- **WHEN** Renovate opens a pull request that updates `chart.js` or a package that changes the build of the UI bundle, alone or in the group `tailwindcss monorepo` or `vue monorepo`
- **THEN** its first title has the prefix `fix(deps):`, and the commit on `main` has the type `fix` with no manual retitle

#### Scenario: A new package with no rule
- **WHEN** `package.json` holds a new package that has no rule of the prefix and no recorded reason to be left out, and `uv run pytest tests/invariants/test_workflow_contracts.py -k renovate` runs
- **THEN** the test fails and names the package

#### Scenario: The config validates
- **WHEN** a person runs `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** the command exits 0
