# Spec Delta

## Purpose

Holds the rules that the file scan commands of this project apply to the target that a person names: a missing target fails, the command reports how many files it read, a scan that read no file fails, and `devops scan complexity` names each file that it could not parse.

## ADDED Requirements

### Requirement: A scan of a missing target fails
`devops scan injection` and `devops scan complexity` SHALL exit 1 with an error that names the path when the scan target does not exist.

#### Scenario: A missing target
- **WHEN** a test runs `devops scan injection <path>` and `devops scan complexity <path>` with a path that does not exist
- **THEN** each command exits 1 and its output holds that path and the text `does not exist`

### Requirement: Both scan commands print the number of files read
`devops scan injection` and `devops scan complexity` SHALL print the number of files that they read in table output.

#### Scenario: A target with one readable file
- **WHEN** a test runs `devops scan injection` on a folder that holds only `a.md`, which has no injection vector, and `devops scan complexity` on a folder that holds only `a.py`
- **THEN** each command exits 0 and its output holds `Files read: 1.`

### Requirement: A scan that reads zero files exits 1
`devops scan injection` and `devops scan complexity` SHALL print the count of zero files and exit 1 with an error when the scan reads no file.

#### Scenario: A target with no file that the scan reads
- **WHEN** a test runs `devops scan injection` on a folder whose only file is `node_modules/a.md`, and `devops scan complexity` on a folder whose only file is `notes.md`
- **THEN** each command prints `Files read: 0.` and exits 1 with the text `zero files`

### Requirement: The complexity scan names each file it cannot parse
`devops scan complexity` SHALL print one line that names each file whose text it could not read or could not parse as Python.

#### Scenario: A Python file with a syntax error
- **WHEN** a test runs `devops scan complexity` on a folder that holds `ok.py` and the file `broken.py` with the text `def f(:`
- **THEN** the command output holds `Could not parse broken.py.` and `Files read: 1.`, and the command exits 0
