# Spec Delta

## ADDED Requirements

### Requirement: One blob reader for a refine item

A refine item SHALL use one blob reader for its context collection, its source check and its other repository file reads, so each different file at the item's sha costs at most one `git cat-file --batch` process for the item. The context collection SHALL read the cited files through that reader, so the source check starts no new `git cat-file` process for a cited file that the context collection read.

#### Scenario: Context and source check share one reader

- **WHEN** a test runs one refine item over a fake git whose commit holds three ADRs, one spec and two cited files, and records each git process
- **THEN** the fake git records at most one `cat-file --batch` process for each different file, and the source check starts no new `cat-file` process for the two cited files

### Requirement: The context reads the ADR files in one batch

The context collection SHALL read the ADR files of the item's sha in one `git cat-file --batch` process that holds one spec for each ADR path, and SHALL start no `git cat-file -t` or `git show` process.

#### Scenario: Three ADRs in one context read

- **WHEN** a test runs the context collection over a fake git whose commit holds three ADRs in force and a body that cites one file
- **THEN** the fake git records one `cat-file --batch` process whose standard input holds the three ADR paths, and it records no `cat-file -t` or `show` process
