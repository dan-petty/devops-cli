## MODIFIED Requirements

### Requirement: The metrics row and inbox command send the count of each counted kind
`emit_inbox_counts` SHALL send one value of `devops_cli_roadmap_inbox_items` for each kind of `COUNTED_KINDS`, with the repository as the label `repo` and the kind as `kind`. The metrics row and `inbox_cmd` SHALL call it. The metrics row SHALL send no read that only an uncounted kind needs. It SHALL read `.github/labels.yml` from the clone of the rows when a fetch ended in it in the last 15 minutes, else from GitHub.

#### Scenario: Fake repository with known counts
- **WHEN** A fake repository returns two `blocked` lines and one `refine` line, and no line of the other counted kinds
- **THEN** The emitted points show 2 for `blocked`, 1 for `refine` and 0 for each other counted kind, with the repository name in `repo`

#### Scenario: A round with an updated clone
- **WHEN** a fetch ended in the clone 5 minutes before the round, and its default branch holds `.github/labels.yml`
- **THEN** the round sends no contents request, and the count of `labels` comes from the file of the clone

#### Scenario: A round with a clone that is not up to date
- **WHEN** the last fetch of the clone ended 16 minutes before the round, or failed, or the clone does not hold the file
- **THEN** the round reads `.github/labels.yml` from GitHub, and sends no request for `openspec/changes`

#### Scenario: The repository has no clone
- **WHEN** the folder of the clone does not exist
- **THEN** the round of that repository fails with the message that names the folder, as before, and sends no count
