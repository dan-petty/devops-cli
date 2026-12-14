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
`docs_audit_claims._looks_like_path`, `path_collector._check_path_token`, `refine._is_valid_source`, and `refine_judge._cited_proposal_names` SHALL treat any span or token that `urllib.parse.urlsplit` rejects with `ValueError` (such as `https://[name]:6443/healthz`) as having no URL scheme and SHALL continue without raising `ValueError`.

#### Scenario: Docs-audit claims check handles a bracketed placeholder URL span
- **WHEN** `run_docs_audit` scans a Markdown page containing `https://[name]:6443/healthz` alongside a missing repository path
- **THEN** the claims check completes with no `ValueError` and still reports the missing repository path

### Requirement: A failed check tool stops the docs audit
A check tool of the step that fails SHALL stop the run with a `ToolExecutionError` that names the tool, its exit code and the end of its output on one line, at most 300 characters, masked. A tool fails on an exit code that it does not use for findings, or on output that is not its JSON shape. The step SHALL give no finding and no clean audit for a failed tool.

#### Scenario: Each failure of a check tool
- **WHEN** a test runs the step on a clone of devops-cli where rumdl prints `{}`, rumdl prints no JSON, rumdl exits 2, Vale exits 2 with an indented JSON error on stderr, Vale prints no JSON, `docs check` exits 2 with "Connection refused", `docs check` exits 1 with a traceback and no summary line, `docs check` prints its summary line and no defect line, `docs generate` exits 1, `docs generate` prints no JSON, or the drift probe exits 1 with an import error
- **THEN** each run raises `ToolExecutionError` that names the tool or the end of its output, and the error of Vale holds the `Text` field of its JSON error

### Requirement: Each defect line of docs check gives a finding
`devops docs check` exits 1 with its summary line `Documentation check failed. ...` when it finds defects. Then the step SHALL give one finding for each defect line, group the findings by page in the check `stale-docs`, and go on with the other checks. A stale or missing generated page and a missing index link SHALL keep their rules. A line that starts with `<file>:<line>` SHALL get the rule `docs-check`. Exit code 1 with no summary line SHALL be a failed tool.

#### Scenario: A code-span path that is not in git and a stale page
- **WHEN** a test runs the step on a clone of devops-cli where `docs check` exits 1 with the line `docs/TESTING.md:295: code-span path 'src/devops_cli/not_there_xyz.py' does not exist in git`, the line of a stale `docs/CLI_REFERENCE.md` and the summary line
- **THEN** the step gives a `stale-docs` group for `docs/CLI_REFERENCE.md` with the rule `stale-generated-doc`, and a `stale-docs` group for `docs/TESTING.md` with the title `fix the docs check defects of docs/TESTING.md` and the rule `docs-check`

### Requirement: A defect line of docs check names a page of the clone
A defect line of `devops docs check` SHALL give a finding only when its file, after the normalization of the path, is a relative path in the clone that git does not ignore. A Python warning line that names a host path, or a path under `.venv`, SHALL give no finding.

#### Scenario: Python warning lines on stderr
- **WHEN** a test runs the step on a clone of devops-cli where `docs check` exits 1 with a defect line of `docs/TESTING.md` and the summary line on stdout, and with a warning line of a host path and a warning line of a path under `.venv` on stderr
- **THEN** the step gives one `stale-docs` group, for `docs/TESTING.md`

### Requirement: The docs-audit step turns the command check off for the devops-cli clone
The docs-audit step SHALL pass `check_commands=False` to `collect_claim_groups` for a repository whose clone holds `src/devops_cli`, and SHALL call it with the default for each other repository.

#### Scenario: The arguments of the claims check
- **WHEN** a test runs the docs-audit collection for a fake clone that holds `src/devops_cli` and for one that holds none, and it records the arguments of `collect_claim_groups`
- **THEN** the first call holds `check_commands=False` and the second call holds no `check_commands` argument
