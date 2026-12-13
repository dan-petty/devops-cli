## ADDED Requirements

### Requirement: The source check of a refine item reads each cited file once

The source check of one refine item SHALL read each cited file at the item's sha in at most one `git cat-file --batch` process, and SHALL keep the content of a file for the other sources that cite it. A cited path that the sha does not hold, or that is not a blob, SHALL map to no content, so the source check rejects it.

#### Scenario: Three cited sources in two files at one sha

- **WHEN** the source check of one refine item validates three cited sources in two different files at one sha
- **THEN** the item starts at most two git processes, and at most one for each of the two different files

#### Scenario: A cited path that the sha does not hold

- **WHEN** the source check of one refine item validates a cited path that the sha does not hold and a cited file that the sha holds
- **THEN** the source check rejects the missing path and accepts the cited file that the sha holds

#### Scenario: A cited path that is a directory

- **WHEN** the source check of one refine item validates the cited path `src`, and `src` is a tree at the item's sha
- **THEN** the source check rejects the cited path

#### Scenario: A CRLF file or a binary blob before a valid file in one batch

- **WHEN** the batch read of one refine item holds a cited file with CRLF line endings, a cited blob that is not UTF-8 and a valid cited file, in that order
- **THEN** the batch read gives the valid cited file its own content, and the source check accepts a source that the valid cited file holds
