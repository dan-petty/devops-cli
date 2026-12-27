## ADDED Requirements

### Requirement: The cleanup of the digests follows no link and stops at no failure
Of a link in the state folder, the cleanup SHALL delete only the link and no file of its target. A digest that cannot be deleted SHALL keep no other one. With a URL it SHALL stop no pull. With no URL, a start of the stdio server SHALL then name the class of the failure on standard error, and the pull command SHALL exit 1.

#### Scenario: Link to a folder
- **WHEN** a link in the state folder points to a folder that is 8 days old and holds a `claude-code.md`, and a pull runs
- **THEN** the link is gone, and each file of its target stays

#### Scenario: Digest folder that nobody can write to
- **WHEN** no URL is set, one digest folder is read-only, and a server starts
- **THEN** the file of that folder stays, each kept digest is gone, and a line on standard error names `PermissionError`

## MODIFIED Requirements

### Requirement: Files that no pull renews go after 7 days
Each pull, and each start of the stdio server, SHALL delete the digest folders that no pull renewed for 7 days, such as the one of a deleted checkout or of an earlier origin. It SHALL also delete each `digest-<hash>.json` that the client kept for an outage and that nobody renewed for 7 days, also while the endpoint is away. It SHALL delete no other file of the state folder.

#### Scenario: Deleted checkout
- **WHEN** the last pull of a checkout was 7.1 days ago and the one of another checkout 6.9 days ago, and a pull runs in a third one
- **THEN** the folder of the first is gone and the folder of the second stays

#### Scenario: Kept digest
- **WHEN** one `digest-<hash>.json` is 8 days old and one is 6 days old, and a pull runs or a stdio server starts, also in a folder with no repository
- **THEN** the first file is gone and the second one stays

#### Scenario: Outage after 7 days with no renewal
- **WHEN** nobody renewed the digests for 7.1 days, and the endpoint does not answer a pull
- **THEN** the pull exits 1, and no digest file is left for the checkout

### Requirement: With no brain URL there is no digest
When `roadmap.brain.url` has no value, a start of the stdio server SHALL start no process, SHALL create no file and SHALL delete the digest files of each repository, also each `digest-<hash>.json` that the client kept for an outage. The pull command SHALL do the same in each folder, also outside a repository, print `not configured` and exit 0.

#### Scenario: Removed URL
- **WHEN** a user removes the URL and a server starts
- **THEN** no digest file is left, and no process started
