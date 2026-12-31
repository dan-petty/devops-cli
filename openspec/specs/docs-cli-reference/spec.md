# docs-cli-reference Specification

## Purpose
The CLI reference, `docs/CLI_REFERENCE.md`, is a short generated index of the `devops` command groups and the command matrix, so that a reader, a page fetch and the docs site can use it. The page of each group in `docs/commands/` holds the full text of its commands.

## Requirements

### Requirement: The CLI reference is an index of the command group pages
`devops docs generate` SHALL write `docs/CLI_REFERENCE.md` with one row for each command group, which holds the group, a link to `commands/<group>.md` and the one-line help of the group, and with the command matrix, which holds one row for each command with its usage and its summary. The CLI reference SHALL hold no usage block and no table of arguments or options. The page of each group SHALL hold them, and the description of the group when it is not the summary.

#### Scenario: A group with one command
- **WHEN** the generator renders the CLI reference of the group `dummy`, whose summary is `Dummy summary`, with the command `devops dummy run [OPTIONS]` *(example)*, whose summary is `Run dummy` and which has the flag `--flag`
- **THEN** the page holds one group row that links `commands/dummy.md` with the text `Dummy summary`, and one matrix row that links `commands/dummy.md` with the usage `devops dummy run [OPTIONS]` *(example)* and the text `Run dummy`, and it holds no code block and no `--flag`

#### Scenario: The page of a group holds the description of the group
- **WHEN** the generator renders the page of the group `dummy`, whose description is `Dummy long description`
- **THEN** the page holds `Dummy long description` after the summary and before the commands

### Requirement: The CLI reference tab of the docs site opens on the index
The `CLI reference` tab of `.nav.yml` SHALL list `docs/CLI_REFERENCE.md` as its first page, with the title `Index`, and then the pages of `docs/commands/`.

#### Scenario: The nav of the CLI reference tab
- **WHEN** `uv run devops docs site build --strict` builds the docs site using `.nav.yml`
- **THEN** the `CLI reference` tab opens on `docs/CLI_REFERENCE.md` and includes `docs/commands/*.md`

### Requirement: Generated documents carry the linguist-generated attribute

`.gitattributes` SHALL set `linguist-generated=true` for every glob of the generated class of `CONST_DOCS_INVENTORY`, and tracked Markdown files outside that class (except `CHANGELOG.md`, already marked generated for `release-please`) MUST remain `unspecified`. A missing glob line in `.gitattributes` MUST fail the attribute check and name both the glob and the missing attribute.

#### Scenario: Generated and hand-written attributes match inventory

- **WHEN** `git check-attr linguist-generated` checks every tracked Markdown file
- **THEN** each file matching `CONST_DOCS_INVENTORY["generated"]` prints `true` and every non-generated, non-`CHANGELOG.md` tracked Markdown file (including `README.md`) prints `unspecified`

#### Scenario: Missing generated glob fails attribute check

- **WHEN** a glob is added to `CONST_DOCS_INVENTORY["generated"]` without a line in `.gitattributes`
- **THEN** the attribute check fails and names the missing glob and `linguist-generated=true`

### Requirement: Review skip reads the generated class from inventory

`is_secret_scan_only` SHALL return `True` for every path matching `CONST_DOCS_INVENTORY["generated"]`, and `CONST_REVIEW_ROUTED_PATH_PATTERNS` MUST NOT contain `docs/commands/*.md`, `docs/CLI_REFERENCE.md`, or any generated glob.

#### Scenario: Dynamically added generated glob is skipped by review

- **WHEN** a glob is added to `CONST_DOCS_INVENTORY["generated"]` and passed to `is_secret_scan_only`
- **THEN** `is_secret_scan_only` returns `True`

### Requirement: CONTRIBUTING.md documents the generated-file rebase conflict step

The Documentation Synchronization bullet of `CONTRIBUTING.md` SHALL document running `git checkout --ours -- <file>`, `git rebase --continue`, and `uv run devops docs generate`.

#### Scenario: Conflict procedure appears beside docs generation

- **WHEN** a contributor reads the Documentation Synchronization bullet in `CONTRIBUTING.md`
- **THEN** it names `git checkout --ours -- <file>`, `git rebase --continue`, and `uv run devops docs generate`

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

### Requirement: Generated page source line
DocGenerator SHALL write a visible generated-by line under the H1 title of each generated page that `generate_all_docs` writes.

#### Scenario: Every generated page names its source module
- **WHEN** A test runs `generate_all_docs` into a temporary docs tree.
- **THEN** Each written page holds "Generated by `uv run devops docs generate` from `<module>`. Do not edit this file." under its H1, and its `<module>` equals the `generated_from` entry.

### Requirement: Page-to-source map
The generator SHALL export `generated_from`, a map from each page path to its source module path.

#### Scenario: Each page has one map entry
- **WHEN** A test builds the map for the page set.
- **THEN** The map holds one entry for each page that `generate_all_docs` writes, and each entry names a path under `src/` that the checkout holds.

### Requirement: Orphaned command page deletion
`write_all_docs` SHALL delete each file under `docs/commands/` that holds the generated-by line and that no command group writes.

#### Scenario: A removed command group loses its generated page
- **WHEN** A temporary docs tree holds a `docs/commands/` page of a command group that the command tree no longer names, and that page holds the generated-by line.
- **THEN** `write_all_docs` deletes that page and keeps each file under `docs/commands/` that holds no generated-by line.

### Requirement: Index block completeness
The generator SHALL write a named marker block in `docs/index.md` that links each reference page, the `docs/commands/` directory and the page of each command group.

#### Scenario: A new page appears in the index block
- **WHEN** A test writes a page set with a new reference page and a new command group into a temporary docs tree.
- **THEN** The index block holds a link to each page and to `docs/commands/`, and the test fails when the block lacks a link that the page set needs.

### Requirement: One marker-block function
The generator SHALL write the `docs/index.md` index block through one function `sync_marker_block(text, marker, body)`.

#### Scenario: The index block goes through one function
- **WHEN** A test replaces `sync_marker_block` with a spy and runs `write_all_docs` twice.
- **THEN** The spy receives one call for the index block, and the second run changes no byte of `docs/index.md`.

### Requirement: JSON output outside docs
`devops docs generate --format json` SHALL write its JSON document to stdout and MUST write no file under `docs/`.

#### Scenario: The JSON run changes no file under docs
- **WHEN** A test runs `uv run devops docs generate --format json` in a temporary copy of the repository that holds a docs directory.
- **THEN** stdout parses as JSON and no file under `docs/` changes.

### Requirement: JSON output directory
`devops docs generate --format json --output-dir <dir>` SHALL write one JSON file under `<dir>` and MUST write no file under `docs/`.

#### Scenario: The given directory holds the JSON document
- **WHEN** A test runs `uv run devops docs generate --format json --output-dir <tmp>`
- **THEN** One JSON file is under `<tmp>` and no file is under `docs/`.

### Requirement: Command resolver detects invalid option choices
`resolve_devops_argv` (`src/devops_cli/core/command_resolver.py`) SHALL emit a `CommandReferenceDefect.INVALID_CHOICE` finding naming both the option flag and invalid literal choice value when a documented command passes a literal value outside an option's finite choice or `Enum` set, while ignoring `ArgvPlaceholder` tokens. Repository documents and workflow skills MUST pass `uv run devops docs check` with zero references to removed close or edit flags.

#### Scenario: Documented close command with invalid choice is rejected
- **WHEN** `resolve_devops_argv` resolves `["gh", "issue", "close", "1", "--reason", "not-planned"]`
- **THEN** it returns a `CommandReferenceDefect.INVALID_CHOICE` finding whose token and description name `--reason` and `not-planned`, while `["gh", "issue", "close", "1", "-r", "not planned"]` returns `None`

### Requirement: Every visible command and group shows help in its parent list
`OTelTyper.add_typer` SHALL forward `typer_instance.info.help` when `help` is omitted (`None`), while preserving explicit `help=` overrides, so every visible command and sub-app entry across the `devops` CLI tree renders a non-empty help line in its parent command list and generated CLI reference.

#### Scenario: Implicit sub-app help and full CLI tree walk
- **WHEN** `add_typer` registers a sub-app without an explicit `help` argument, or with an explicit `help` override, and a test walks every visible group and command from the root `devops` app
- **THEN** implicit registrations show the sub-app's help, explicit `help` overrides win, and zero visible command or group entries have empty help text

### Requirement: Parameter table cells escape their bars
`DocGenerator._append_params_tables` SHALL pass each cell of the argument table and each cell of the option table through `_cell()`, so no cell of a generated command page holds an unescaped `|`. A row of such a table SHALL keep its default and its description after GitHub Flavored Markdown splits the row, also when the type names a list of choices.

#### Scenario: The option row of a choice parameter holds four cells
- **WHEN** a test renders the options table of a parameter whose type is `choice (json|table|yaml|yml)`, whose default is `table` and whose description is `Output format type (json, table, yaml, yml).`, and parses the table with the `table` rule of `markdown-it-py`
- **THEN** the row holds four cells, the second cell holds the type `choice (json|table|yaml|yml)` and the last cell holds the full description

#### Scenario: The argument row of a choice parameter holds four cells
- **WHEN** a test renders the argument table of an argument whose type is `choice (json|table|yaml|yml)` and whose description is `Output format type (json, table, yaml, yml).`, and parses the table with the `table` rule of `markdown-it-py`
- **THEN** the row holds four cells, the second cell holds the type `choice (json|table|yaml|yml)` and the last cell holds the full description

### Requirement: No command page table row holds more cells than its heading
Each table row below `docs/commands/` SHALL hold no more cells than the heading of its table, so the published command pages keep every cell of an option row.

#### Scenario: A scan finds no row with more cells than its heading
- **WHEN** a test writes every command page that `devops docs generate` builds into a temporary directory, scans the tables of each page and counts the cells of a row on its unescaped bars
- **THEN** the count of rows that hold more cells than the heading of their table is zero

#### Scenario: The scan fails on a row with an unescaped bar
- **WHEN** the same test scans a fixture page whose type cell is `choice (json|table|yaml|yml)` with no escape
- **THEN** the scan reports that row as one that holds more cells than the heading of its table
