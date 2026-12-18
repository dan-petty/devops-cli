## ADDED Requirements

### Requirement: A leaf repository takes no template file
`github.leaf_repositories` SHALL hold `owner/name` entries, and SHALL be empty by default. For a repository that the list names, under the name of the run or the name that GitHub gives, rows 9 and 11 SHALL be `skipped` with a reason that names the setting. They SHALL send no write. The command SHALL refuse an entry that is not `owner/name`.

#### Scenario: A confirm over a leaf repository
- **WHEN** the list names a repository that lacks each template file, also in another case, and `--confirm --only 9,11` runs
- **THEN** rows 9 and 11 are `skipped`, their reason names `github.leaf_repositories`, and the run sends no write and starts no merge

#### Scenario: A repository that the list does not name
- **WHEN** the list names another repository and `--plan --only 9` runs
- **THEN** row 9 is `pending`

#### Scenario: A round of the Service
- **WHEN** the list names a repository of `service.repos` and the round of the Service runs
- **THEN** the round creates the missing labels, writes no branch and opens no pull request, and its onboarding issue does not name the template pull request

#### Scenario: An entry with no owner
- **WHEN** the setting holds `devtools`
- **THEN** the settings refuse it and name `github.leaf_repositories`

## MODIFIED Requirements

### Requirement: Row 10 leaves out a baseline check of a removed workflow
Row 10 SHALL NOT add a required check of the baseline ruleset when a commit removed from the default branch each rendered workflow that reports it, or, for a repository of `github.leaf_repositories`, when a rendered workflow reports it. Each requirement that adds a baseline check has this exception. Another source SHALL keep a check required. One warning line SHALL name each such check and its cause: `leaves out` for a check not required, else `requires`. A reported check SHALL get no line.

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

#### Scenario: A leaf repository
- **WHEN** `github.leaf_repositories` holds the repository, the baseline requires `K8s`, `Lint` and `PR title / Semantic PR title`, rendered workflows report only the last two, and `--confirm` runs
- **THEN** the ruleset requires `K8s` of the three, and one warning line for each of the other two names `github.leaf_repositories`

#### Scenario: Another source requires a check of a leaf repository
- **WHEN** `github.leaf_repositories` holds the repository and the live ruleset requires `PR title / Semantic PR title`, which a rendered workflow reports
- **THEN** the ruleset keeps that check, and its warning line says that row 9 does not write the rendered workflow
