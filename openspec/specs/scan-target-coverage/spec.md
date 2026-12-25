# scan-target-coverage Specification

## Purpose

Holds the rules that the file scan commands of this project apply to the target that a person names: a missing target fails, the command reports how many files it read, a scan that read no file fails, and `devops scan complexity` names each file that it could not parse.

## Requirements

### Requirement: A scan of a missing target fails
`devops scan injection` and `devops scan complexity` SHALL exit 1 with an error that names the path when the scan target does not exist.

#### Scenario: A missing target
- **WHEN** a test runs `devops scan injection <path>` and `devops scan complexity <path>` with a path that does not exist
- **THEN** each command exits 1 and its output holds that path and the text `does not exist`

### Requirement: Both scan commands print the number of files read
`devops scan injection` and `devops scan complexity` SHALL print the number of files that they read in every output format. They SHALL print the count to stdout in table output and to stderr in serialized output, so that a serialized scan that emits its report writes no other text to stdout. The count SHALL include a Python file that the scan read but could not parse.

#### Scenario: A target with one readable file
- **WHEN** a test runs `devops scan injection` on a folder that holds only `a.md`, which has no injection vector, and `devops scan complexity` on a folder that holds only `a.py`
- **THEN** each command exits 0 and its output holds `Files read: 1.`

#### Scenario: A serialized target with one readable file
- **WHEN** a test runs `devops scan injection` and `devops scan complexity` on that folder with `--json`
- **THEN** each command exits 0, its stdout parses as one JSON document, and its stderr holds `Files read: 1.`

### Requirement: A scan that reads zero files exits 1
`devops scan injection` and `devops scan complexity` SHALL print the count of zero files and exit 1 with an error when the scan reads no file, in every output format.

#### Scenario: A target with no file that the scan reads
- **WHEN** a test runs `devops scan injection` on a folder whose only file is `node_modules/a.md`, and `devops scan complexity` on a folder whose only file is `notes.md`
- **THEN** each command prints `Files read: 0.` and exits 1 with the text `zero files`

#### Scenario: A serialized target with no file that the scan reads
- **WHEN** a test runs `devops scan injection` and `devops scan complexity` on that folder with `--json`
- **THEN** each command prints `Files read: 0.` to stderr and exits 1 with the text `zero files`

### Requirement: The complexity scan names each file it cannot parse
`devops scan complexity` SHALL print one line that names each file whose text it could not read or could not parse as Python, in every output format. It SHALL print the line to stdout in table output and to stderr in serialized output.

#### Scenario: A Python file with a syntax error
- **WHEN** a test runs `devops scan complexity` on a folder that holds `ok.py` and the file `broken.py` with the text `def f(:`
- **THEN** the command output holds `Could not parse broken.py.` and `Files read: 2.`, and the command exits 0

#### Scenario: A folder whose only Python file has a syntax error
- **WHEN** a test runs `devops scan complexity` on a folder that holds only `broken.py` with the text `def f(:`
- **THEN** the command output holds `Could not parse broken.py.` and `Files read: 1.`, and the command exits 0

#### Scenario: A serialized run with a Python file that has a syntax error
- **WHEN** a test runs `devops scan complexity` on that folder with `--format json`
- **THEN** the command exits 0, its stdout parses as one JSON document, and its stderr holds `Could not parse broken.py.` and `Files read: 2.`
