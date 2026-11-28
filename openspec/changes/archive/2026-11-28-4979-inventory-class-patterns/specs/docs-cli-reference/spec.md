# docs-cli-reference Delta Specification

## ADDED Requirements

### Requirement: Same hand-written file list
`hand_written_documents` SHALL return the same sorted list of Markdown paths as `PurePosixPath.full_match` for the repository and for a fixture tree.

#### Scenario: Compare old and new on a fixture tree
- **WHEN** The test builds a fixture tree with files that match each inventory class, hidden files and hand-written files, and runs both implementations.
- **THEN** The two sorted lists are equal.

### Requirement: One compiled pattern and one match per class
`explicit_classes` SHALL compile one regular expression for each class of `CONST_DOCS_INVENTORY` and SHALL make at most one match call for each file and class in one scan.

#### Scenario: Count compilations and matches in one scan
- **WHEN** A test spies on `glob.translate`, `re.compile` and the compiled pattern's match method, then calls `hand_written_documents` on a tree with many Markdown files.
- **THEN** `glob.translate` runs once for each inventory glob, `re.compile` runs once for each class, and the match method runs at most once for each file and class.

### Requirement: No per-file full_match
`hand_written_documents` MUST NOT call `PurePosixPath.full_match` for each Markdown file.

#### Scenario: Forbid full_match in the hot path
- **WHEN** A test replaces `PurePosixPath.full_match` with a function that raises `AssertionError`, then calls `hand_written_documents` on a fixture tree.
- **THEN** The call returns the expected list and does not raise.

### Requirement: Inventory order and first class
`explicit_classes` SHALL return matching class names in `CONST_DOCS_INVENTORY` order, and `document_class` SHALL return the first name.

#### Scenario: A path matches two classes
- **WHEN** A test calls `explicit_classes` on a path that matches two inventory classes.
- **THEN** The result lists both names in inventory order, and `document_class` returns the first name.

### Requirement: Benchmark shows lower scan time
A benchmark SHALL show that `check_documented_argv` on the repository takes less time after the change than before it on the same runner.

#### Scenario: Record the before and after time
- **WHEN** The benchmark runs `check_documented_argv` on the repository with the old and new `hand_written_documents` implementations.
- **THEN** The elapsed time after the change is lower than the elapsed time before the change.

### Requirement: Docs test time below baseline
`tests/docs/test_docs.py::test_docs_cli_generate_and_check` SHALL take less than 5.51 s on the reference runner after the change.

#### Scenario: Measure the docs test
- **WHEN** The benchmark runs `tests/docs/test_docs.py::test_docs_cli_generate_and_check` on the reference runner.
- **THEN** The elapsed time is less than 5.51 s.
