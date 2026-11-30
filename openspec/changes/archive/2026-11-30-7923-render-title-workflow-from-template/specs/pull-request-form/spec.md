# pull-request-form Specification Delta

## MODIFIED Requirements

### Requirement: The workflow and the module hold the same rule
Each title check of a pull request into `main` SHALL allow the titles that the rules allow. The scope list of each check SHALL be the scopes of the `scope/*` labels of `.github/labels.yml` and `main`. `.github/workflows/pr-title.yml` SHALL take its list from the Copier answer `scopes`, and the job `Semantic PR title` of `.github/workflows/pr-checks.yml` holds its own list. Each check SHALL refuse a summary over the limit of the module.

#### Scenario: The pattern and the scopes
- **WHEN** a pull request into `main` has a title with a scope that no `scope/*` label declares, or with a summary of 61 characters
- **THEN** the checks `Semantic PR title` and `PR title / Semantic PR title` fail, as a live run on the pull request shows
