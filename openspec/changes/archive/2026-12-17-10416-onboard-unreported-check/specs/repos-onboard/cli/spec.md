## ADDED Requirements

### Requirement: Row 10 leaves out a baseline check of a removed workflow
Row 10 SHALL NOT add a required check of the baseline ruleset when a commit removed from the default branch each rendered workflow that reports it, and SHALL write one warning line that names that check, the commit and the file. Each requirement that adds a check of the baseline has this exception. A check that the live ruleset, the `github/repository.yaml` of the default branch or a check run requires SHALL stay required.

#### Scenario: A removed title workflow
- **WHEN** a commit removed `.github/workflows/pr-title.yml`, whose job `PR title` calls a reusable workflow, the baseline requires `PR title / Semantic PR title` and `K8s`, no other source requires a check, and `--confirm` runs
- **THEN** the ruleset requires `K8s` and not `PR title / Semantic PR title`, and one warning line names that check, the commit and the file

#### Scenario: A removed workflow with a job that has no name
- **WHEN** a commit removed a rendered workflow whose job `Lint` has no name, and the baseline requires `Lint`
- **THEN** the ruleset does not require `Lint` from the baseline

#### Scenario: A workflow that the repository holds or never held
- **WHEN** the default branch holds the rendered workflow of a baseline check, or no commit of it ever held that workflow, and `--confirm` runs
- **THEN** the ruleset requires that check, and no warning line names it

#### Scenario: Another source requires the check
- **WHEN** a commit removed the workflows of two baseline checks, the live ruleset requires one and the `github/repository.yaml` of the default branch requires the other
- **THEN** the ruleset requires both, and no warning line names a check that the row leaves out

## MODIFIED Requirements

### Requirement: Row 10 keeps each live required check
Row 10 SHALL keep each required check entry of the live ruleset. It SHALL add each required check of the baseline, of the settings file of the default branch, and of the checks that reported on the template pull request. The check of the baseline excludes each check that the requirement "Row 10 leaves out a baseline check of a removed workflow" leaves out.

#### Scenario: Live required checks rule kept
- **WHEN** the live `main` ruleset holds a `required_status_checks` rule with the check `Lint` and `strict_required_status_checks_policy` set to `true`, the baseline holds no `required_status_checks` rule, and the settings file of the default branch sets no parameter of that rule
- **THEN** the merged ruleset body holds the `required_status_checks` rule with the check `Lint` and `strict_required_status_checks_policy` set to `true`.

#### Scenario: A live check entry kept
- **WHEN** the live required checks rule requires the check `Lint` and the baseline required checks rule requires the check `Typecheck`
- **THEN** the merged ruleset body requires the checks `Lint` and `Typecheck`.

### Requirement: Row 10 adds each baseline rule and check that the live ruleset lacks
Row 10 SHALL add each rule of the baseline ruleset, each parameter of a baseline rule, and each required check of the baseline that the live ruleset does not hold, except a check that the requirement "Row 10 leaves out a baseline check of a removed workflow" leaves out.

#### Scenario: Baseline required check added
- **WHEN** the baseline `main` ruleset requires the check `Lint` and the live ruleset does not require it
- **THEN** the merged ruleset body requires the check `Lint`.
