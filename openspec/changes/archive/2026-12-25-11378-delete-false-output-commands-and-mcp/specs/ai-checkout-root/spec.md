## MODIFIED Requirements

### Requirement: The code maps read the checkout they run in
When a person names no folder, `devops ai repomap` and `devops ai ast graph` SHALL read the nearest folder, from the working directory upward, that holds `.git` or `pyproject.toml`. A clone under the `repos/` folder of a workspace and a linked worktree of such a clone SHALL each be read on their own.

#### Scenario: A clone and a worktree of the clone
- **WHEN** `devops ai repomap` runs in a clone under `repos/` of a workspace, and then in a linked worktree of the clone
- **THEN** each run lists the files of the folder that it runs in, and no file of the workspace

#### Scenario: A workspace folder without git
- **WHEN** `devops ai repomap` runs in a workspace folder that holds a `pyproject.toml` and no `.git`
- **THEN** it lists the files of the workspace folder
