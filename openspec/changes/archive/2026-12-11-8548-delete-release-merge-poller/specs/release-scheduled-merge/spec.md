## REMOVED Requirements

### Requirement: The workflow runs daily with read-only permissions
**Reason**: `.github/workflows/release-merge.yml` is deleted because the shared `release.yml` workflow already arms auto-merge on pushes to `main` and respects `hold-release` (#8548).
**Migration**: Rely on `.github/workflows/release.yml` and `Tests on Main` (`devops_cli.release.release_files`).

### Requirement: The pick reads and the merge step merges the picked commit
**Reason**: `devops_cli.release.merge_candidate` and `.github/workflows/release-merge.yml` are deleted (#8548).
**Migration**: Auto-merge is armed by `.github/workflows/release.yml`; `Tests on Main` enforces the compare-based file guard via `devops_cli.release.release_files`.

### Requirement: Only the merge step gets the release App token
**Reason**: `.github/workflows/release-merge.yml` is deleted (#8548).
**Migration**: Only the pinned reusable workflow in `.github/workflows/release.yml` reads the release App key in the `release` environment.

### Requirement: The pull request must be a release pull request of the release App
**Reason**: `devops_cli.release.merge_candidate` is deleted (#8548).
**Migration**: `.github/workflows/release.yml` manages release pull requests and auto-merge directly.

### Requirement: The pull request must change only the files that release-please writes
**Reason**: Replaced by `devops_cli.release.release_files` running in `Tests on Main` (#7220, #8548).
**Migration**: Covered by requirement `The release check refuses a file outside the release set`.

### Requirement: A run picks at most one pull request and a failed read fails the run
**Reason**: `devops_cli.release.merge_candidate` is deleted (#8548).
**Migration**: `devops_cli.release.release_files` checks one release pull request per `Tests on Main` run and exits 1 on a GitHub read error.

### Requirement: The pick reads the files from the compare of the base branch
**Reason**: `devops_cli.release.merge_candidate` is deleted (#8548).
**Migration**: `devops_cli.release.release_files` reads the compare of `main` and the head commit.

## MODIFIED Requirements

### Requirement: A person holds a release with a label, and the rule is documented
`.github/labels.yml` SHALL declare `hold-release` describing that the release workflow keeps auto-merge off. `RELEASE_CYCLE.md` SHALL document setting `hold-release`, disabling auto-merge once, and removing `hold-release` to resume automatic releases.

#### Scenario: The label and the procedure
- **WHEN** `.github/labels.yml` and `RELEASE_CYCLE.md` are read
- **THEN** `hold-release` is declared and `RELEASE_CYCLE.md` documents the `hold-release` and **Disable auto-merge** procedure without naming `release-merge.yml`
