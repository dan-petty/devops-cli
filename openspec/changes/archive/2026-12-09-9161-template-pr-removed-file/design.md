# Design

## Decisions
- One call of `GET /repos/<repo>/commits?sha=<default head>&path=<path>&per_page=1` for each missing file. The file is missing, so the newest commit that changes it is the commit that removed or moved it. No second call reads the status of that commit.
- The history is the history of the default branch, so only a merged removal counts.
- A repository with no commit on the default branch has no history, and the row reads none.
- The removed files go in the kept list of the report, with the short sha, and in the log.

## Rejected alternatives
- An opt-out list in the settings of each repository. It needs a person to write each decision that git already holds.
- A Copier `_exclude` entry. It changes the template for all repositories.
