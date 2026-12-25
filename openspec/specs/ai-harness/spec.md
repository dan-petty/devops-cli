# ai-harness Specification

## Purpose

What the local searches of the agent harness (`devops ai harness offload` and `devops ai harness run`) report, so that a reader can tell a complete search from one that left files out.

## Requirements

### Requirement: A harness search that stops at its limit is incomplete
The symbol search, the file search and the symbol catalog of the harness SHALL each have the status `incomplete` when a file or a match past the limit exists, and `success` when the search read the full tree. The output of an incomplete search SHALL say that the search is not complete and SHALL name the limit.

#### Scenario: A tree past the limit
- **WHEN** `devops ai harness offload` searches for a symbol in a tree of 101 Python files, for a pattern that 51 files match, or catalogs a tree of 31 Python files
- **THEN** the command exits 1 with the status `incomplete`
- **AND** the output starts with `The search is not complete: it stopped at the limit of` and names `100 Python files`, `50 matching files` or `30 Python files`

#### Scenario: A tree of exactly the limit
- **WHEN** the tree holds 100 Python files, 50 files that match the pattern, or 30 Python files for the catalog
- **THEN** the command exits 0 with the status `success`, and the output names no limit

### Requirement: The harness commands exit 1 when a search is not a success
`devops ai harness offload` and `devops ai harness run` SHALL exit 1 for a search that is incomplete or failed, after they print the result. `devops ai harness run` SHALL show the status `incomplete` and name the limit in its summary.

#### Scenario: A harness run past the limit
- **WHEN** `devops ai harness run` searches for a symbol in a tree of 101 Python files
- **THEN** the command exits 1 with the status `incomplete`, and the summary gives the count of matches and the limit

#### Scenario: A missing folder
- **WHEN** `devops ai harness offload` or `devops ai harness run` gets a `--repo` folder that does not exist
- **THEN** the command exits 1 and shows the status `failed`
