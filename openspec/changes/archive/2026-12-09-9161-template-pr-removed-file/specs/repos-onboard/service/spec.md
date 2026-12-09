## ADDED Requirements

### Requirement: Row 9 does not add a file that a merged commit removed
Row 9 SHALL NOT add a template file that the default branch lacks when a commit in the history of the default branch removed it. Row 9 SHALL read that history with `GET /repos/<repo>/commits?sha=<default head>&path=<path>&per_page=1`, SHALL return the path as kept with the removing commit, and SHALL log the skip. A path that no commit ever held SHALL stay a file to add. An open template pull request that holds a removed path SHALL lose it with the next commit of the branch.

#### Scenario: A repository removed a template file
- **WHEN** a merged commit removed `.copier-answers.yml` from the default branch and `--confirm` runs
- **THEN** no tree write holds `.copier-answers.yml`, and the kept files name it with the removing commit

#### Scenario: A repository never held a template file
- **WHEN** no commit of the default branch ever held `.github/labels.yml` and `--confirm` runs
- **THEN** row 9 adds `.github/labels.yml`
