## ADDED Requirements

### Requirement: Row 10 leaves out a baseline check of a removed workflow
Row 10 SHALL NOT add a required check of the baseline ruleset when a commit removed from the default branch each rendered workflow that reports it. Each requirement that adds a baseline check has this exception. A check that another source requires SHALL stay required. One warning line SHALL name each such check, the commit and the file: `leaves out` for a check that the row does not require, else `requires`. A check that a check run reported SHALL get no line.

#### Scenario: A removed title workflow
- **WHEN** a commit removed `.github/workflows/pr-title.yml`, whose job `PR title` calls a reusable workflow, the baseline requires `PR title / Semantic PR title` and `K8s`, no other source requires a check, and `--confirm` runs
- **THEN** the ruleset requires `K8s` and not `PR title / Semantic PR title`, and one warning line says that the row leaves out that check, with the commit and the file

#### Scenario: A removed workflow with a job that has no name
- **WHEN** a commit removed a rendered workflow whose job `Lint` has no name, and the baseline requires `Lint`
- **THEN** the ruleset does not require `Lint` from the baseline

#### Scenario: A workflow that the repository holds or never held
- **WHEN** the default branch holds the rendered workflow of a baseline check, or no commit of it ever held that workflow, and `--confirm` runs
- **THEN** the ruleset requires that check, and no warning line names it

#### Scenario: Another source requires the check
- **WHEN** a commit removed the workflows of two baseline checks, the live ruleset requires one and the `github/repository.yaml` of the default branch requires the other
- **THEN** the ruleset requires both, and one warning line for each says that the row requires a check that no rendered workflow reports

#### Scenario: The settings file is the render
- **WHEN** a commit removed the workflow of a baseline check, and the `github/repository.yaml` of the default branch is the render, which requires that check
- **THEN** the ruleset requires the check, and one warning line names it, the commit and the file

#### Scenario: A check run reports the check
- **WHEN** a commit removed the workflow of a baseline check, and a check run of the open template pull request of that name ended `success`
- **THEN** the ruleset requires the check, and no warning line names it

#### Scenario: A dry run of the ruleset row
- **WHEN** `--dry-run --only 10` runs
- **THEN** the reads list the contents of each rendered workflow that reports a baseline check, and the commit history of each missing one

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

### Requirement: Row 10 names each live setting that it keeps
Row 10 SHALL write one warning line that names the rule and the parameter of each live rule and each live parameter that it keeps because the baseline does not hold it or holds a weaker value. It SHALL write no warning line for a required check that it keeps, because its change line names each required check; the line of a removed workflow is the one exception; a kept live parameter of the required checks rule gets a warning line as any other kept parameter. It SHALL exit 0.

#### Scenario: Warning names the coverage rule
- **WHEN** the live `main` ruleset holds the `code_coverage` rule with `minimum_coverage` set to 90 and the baseline holds no `code_coverage` rule
- **THEN** the output holds one warning line that names `code_coverage` and `minimum_coverage`, the row is `present`, and the command exits 0.

#### Scenario: An unranked parameter stays
- **WHEN** the live `main` ruleset holds a rule parameter that the comparison table does not rank and the baseline does not hold it
- **THEN** the merged ruleset body holds the live parameter, and the output holds one warning line that names the rule and the parameter.

#### Scenario: Equal rulesets give no warning
- **WHEN** the live `main` ruleset equals the baseline ruleset, and no commit removed the workflow of a baseline check
- **THEN** the output holds no warning line, the row is `present`, and the run sends no ruleset write.

#### Scenario: The required checks rule takes no warning
- **WHEN** the live `main` ruleset requires the check `PR title / Semantic PR title` and the baseline does not require it
- **THEN** the merged ruleset body requires that check, no warning line names the required checks rule, and the row is `present`.
