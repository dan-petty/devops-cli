# roadmap-docs-audit Specification

## Purpose

Define the `devops roadmap step docs-audit` command, settings, check execution rules, and finding-issue grouping for repository documentation audits (#5155).

## Requirements

### Requirement: Docs-audit step command and setting
The CLI SHALL provide `devops roadmap step docs-audit --repo <owner/repo>` writing one JSON line, and `roadmap.docs_audit.mode` SHALL have type `RowMode` with default `plan`.

#### Scenario: Step runs and respects mode setting
- **WHEN** `devops roadmap step docs-audit --repo example/project` runs on a clone with doubled subprocess outputs.
- **THEN** The command exits 0 and prints a single JSON object containing `groups` and `mode`.

### Requirement: Per-class per-page finding groups
The step SHALL group broken links (`MD051`/`MD057`), Markdown lint defects, prose style defects, stale generated pages, code entries with no doc, and optional drift findings into one `FindingIssueGroup` per check class and page or symbol, reconciling through `finding_issues.py`.

#### Scenario: Mode plan writes nothing while mode on reconciles issues
- **WHEN** `run_docs_audit` runs with `mode="plan"` vs `mode="on"` and `confirm=True` on defects.
- **THEN** `mode="plan"` triggers zero issue writes and zero file writes in the clone, while `mode="on"` creates or updates issues through `finding_issues.py`.

### Requirement: Conditional checks and repository configuration precedence
The step SHALL check `docs/**/*.md` and root `*.md` unless `layout` globs exist on the profile, omit `--config` when the clone holds a rumdl/markdownlint config, pass `--no-config` to rumdl when it holds none, restrict Vale to `hand-written` documents when `.vale.ini` exists, run `docs check` / `docs generate` / `docs drift` only when `src/devops_cli/` exists, and skip `docs drift` when the command is absent.

#### Scenario: Repository with no docs or without devops-cli exits cleanly
- **WHEN** A clone has no Markdown files or lacks `src/devops_cli/` or `devops docs drift` *(example)*.
- **THEN** No error is raised for missing optional checks and unsupported checks produce zero finding groups.

#### Scenario: A clone with no Markdown config
- **WHEN** a test runs the step on a clone with `docs/guide.md` and no rumdl or markdownlint config
- **THEN** the rumdl call holds `--no-config --enable MD038,MD051,MD057` and no `--config`, and the step writes no config file, so rumdl names each page by its path in the clone

### Requirement: The docs-audit step takes a phase and a run folder
`devops roadmap step docs-audit` SHALL take `--phase prepare|agent|publish` and `--work <folder>`, and `--phase` SHALL have no value `all`. A phase with no `--work` SHALL exit 1. With no `--phase`, one process SHALL run the clone, the checks and the reconcile. The agent phase SHALL clear the dumpable flag of its process before it runs a check, and SHALL refuse to start when its environment holds the App private key, `GH_TOKEN` or `GITHUB_TOKEN`.

#### Scenario: Each container of a docs-audit runner Job accepts its args
- **WHEN** a test builds the Job of `docs_audit_unit` with `runner_job` from the phased CronJob, and parses the args of each container with click `make_context` and no `resilient_parsing`
- **THEN** `prepare`, `agent` and `publish` each parse with no `NoSuchOption`, and each gets its own `--phase`

#### Scenario: A phase needs a run folder
- **WHEN** `devops roadmap step docs-audit --repo example/project --phase prepare` runs with no `--work`
- **THEN** the command exits 1, names `--work`, and clones nothing

#### Scenario: The agent phase refuses a GitHub token
- **WHEN** `devops roadmap step docs-audit --phase agent` starts with `GH_TOKEN` in its environment
- **THEN** the command exits 1, names `GH_TOKEN`, and runs no check

### Requirement: The docs-audit phases split the clone, the checks and the reconcile
`prepare` SHALL clone the repository into `work/` of the run folder and run no code of the clone. The agent phase SHALL run the checks on that clone, write the finding groups to `out/groups.json` and make no GitHub request. `publish` SHALL read the groups as data with a size limit, refuse a group that is not a docs-audit group of the repository, reconcile the finding issues as one run does, and write no file of the run folder. In mode `off`, no phase SHALL clone, check or send a request.

#### Scenario: The three phases give the result of one run
- **WHEN** `devops roadmap step docs-audit --repo example/project` runs with `--phase prepare`, then `--phase agent`, then `--phase publish` on one `--work` folder, with doubled outputs of git and `rumdl`
- **THEN** each phase exits 0, `prepare` starts only `git clone`, `publish` prints the groups and the result line of one run with no `--phase`, the agent phase sends no GitHub request and clears the dumpable flag of its process, and the files of the run folder and their SHA-256 after `publish` are those after the agent phase

#### Scenario: Publish refuses groups that are not docs-audit groups of the repository
- **WHEN** `out/groups.json` holds a group of another repository, of another job, of an unknown kind, or with an unknown key
- **THEN** `publish_docs_audit` raises `PhaseOutputError` that names the file, and sends no GitHub request

#### Scenario: Publish reads the groups of a large repository
- **WHEN** `out/groups.json` holds more than 2 MiB of docs-audit groups of the repository
- **THEN** `publish_docs_audit` reads the file, which is below its limit of 16 MiB, and plans each of its groups

#### Scenario: The phases in mode off
- **WHEN** `prepare_docs_audit`, `collect_docs_audit` and `publish_docs_audit` run in mode `off`
- **THEN** no program starts, no GitHub request is sent, and `publish_docs_audit` gives the result of one run in mode `off`

### Requirement: Claims and path classifiers tolerate spans rejected by urlsplit
`path_collector.missing_path_for_span` (the path check of the claims module), `path_collector._check_path_token`, `refine._is_valid_source`, and `refine_judge._cited_proposal_names` SHALL raise no `ValueError` for a span or token that `urllib.parse.urlsplit` rejects (such as `https://[name]:6443/healthz`).

#### Scenario: Docs-audit claims check handles a bracketed placeholder URL span
- **WHEN** `run_docs_audit` scans a Markdown page containing `https://[name]:6443/healthz` alongside a missing repository path
- **THEN** the claims check completes with no `ValueError` and still reports the missing repository path

### Requirement: A failed check tool stops the docs audit

A check tool of the step that fails SHALL stop the run with a `ToolExecutionError` that names the tool, its exit code and the end of its output on one line, at most 300 characters, masked. A tool fails on an exit code that it does not use for findings, or on output that is not its JSON shape. The step SHALL give no finding and no clean audit for a failed tool.

#### Scenario: Each failure of a check tool

- **WHEN** a test runs the step on a clone of devops-cli where rumdl prints `{}`, rumdl prints no JSON, rumdl exits 2, Vale exits 2 with an indented JSON error on stderr, Vale prints no JSON, `docs check` exits 2 with "Connection refused", `docs check` exits 1 with output that is not JSON, `docs generate` exits 1, `docs generate` prints no JSON, or the drift probe exits 1 with an import error
- **THEN** each run raises `ToolExecutionError` that names the tool or the end of its output, and the error of Vale holds the `Text` field of its JSON error

### Requirement: Each defect line of docs check gives a finding

`devops docs check --format json` exits 1 with a document when it finds defects. The step SHALL give one finding for each defect record, group the findings by page in the check `stale-docs`, and go on with the other checks. The finding SHALL hold the record's path and line in its location, the record's rule, and the record's message in its text.

#### Scenario: A code-span path that is not in git and a stale page

- **WHEN** a test runs the step on a clone of devops-cli where the document holds a code-span path defect for `docs/TESTING.md` at line 295 and a stale page defect for `docs/CLI_REFERENCE.md`
- **THEN** the step gives a `stale-docs` group for `docs/CLI_REFERENCE.md` with the rule `stale-generated-doc`, and a `stale-docs` group for `docs/TESTING.md` with the title `fix the docs check defects of docs/TESTING.md` and the rule `code-span-path`

#### Scenario: A valid document with no defect

- **WHEN** a test gives the step a process that exits 1 and writes `{"version": 1, "defects": []}`
- **THEN** the step gives no finding and raises no error

### Requirement: The docs-audit step turns the command check off for the devops-cli clone
The docs-audit step SHALL pass `check_commands=False` to `collect_claim_groups` for a repository whose clone holds `src/devops_cli`, and SHALL call it with the default for each other repository.

#### Scenario: The arguments of the claims check
- **WHEN** a test runs the docs-audit collection for a fake clone that holds `src/devops_cli` and for one that holds none, and it records the arguments of `collect_claim_groups`
- **THEN** the first call holds `check_commands=False` and the second call holds no `check_commands` argument

### Requirement: The step reads the JSON document

The docs-audit step SHALL run `devops docs check --format json`, read stdout through `_tool_json`, and make each finding from one record. It SHALL NOT read a defect from stderr text.

#### Scenario: A warning on stderr makes no finding

- **WHEN** a test in `tests/roadmap/steps/test_roadmap_step_docs_audit.py` replaces the process call with a fake that returns exit code 1, a valid defect document on stdout and a Python warning line on stderr, then calls `_check_stale_docs`
- **THEN** the step returns only the findings of the document, and no finding text holds the absolute path of the test clone

### Requirement: A stale page finding holds the path from the root

Each finding SHALL hold the path from the root in `location` and SHALL hold the record's message in `text`.

#### Scenario: Stale generated page

- **WHEN** the fake document of the test in `tests/roadmap/steps/test_roadmap_step_docs_audit.py` holds a stale-page defect with the path `docs/commands/k8s.md`
- **THEN** the finding has the rule `stale-generated-doc`, the location `docs/commands/k8s.md`, and a text with no absolute path

### Requirement: The step accepts a key that it does not know

The step SHALL read a version 1 document that holds keys it does not know and SHALL keep its findings.

#### Scenario: An added key

- **WHEN** the fake document of the test in `tests/roadmap/steps/test_roadmap_step_docs_audit.py` holds an extra key `severity` in each defect
- **THEN** the step returns the same findings and raises no error

### Requirement: The step has no text parse of the docs check

The docs-audit step SHALL NOT parse a text line of `devops docs check`. It SHALL NOT read the summary line `MESSAGES.docs.check_failed`, SHALL NOT filter a line by the files of the clone, and SHALL NOT give the rule `docs-check`.

#### Scenario: The text parse is gone

- **WHEN** a test runs `git grep -n -e _STALE_PATTERNS -e _DOCS_CHECK_DEFECT -e _docs_check_defect -e _is_repository_page -e _DOCS_CHECK_RULE` on `src/devops_cli/roadmap/steps/docs_audit.py`
- **THEN** the search finds no line

### Requirement: Docs-audit honors rumdl exclusions for frozen ADRs and archived docs
`docs-audit` SHALL exclude frozen numbered ADRs (`docs/adr/NNNN-*.md`), `openspec/changes/`, `docs/agent/archive/`, `tests/fixtures/`, `node_modules/`, and repository `exclude` entries from `.rumdl.toml`, `pyproject.toml`, and general `.pre-commit-config.yaml` `rumdl-check` hooks before invoking `rumdl` and when grouping `rumdl` findings.

#### Scenario: Excluded frozen ADR and archived docs emit zero links or markdown-lint findings
- **WHEN** `run_docs_audit` audits a repository holding `docs/adr/0010-openspec.md`, `docs/agent/archive/old.md`, a `.rumdl.toml`-excluded file, and `docs/guide.md`
- **THEN** `rumdl` receives only `docs/guide.md` and only findings for `docs/guide.md` are grouped
