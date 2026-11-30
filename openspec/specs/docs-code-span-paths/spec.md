# docs-code-span-paths Specification

## Purpose

Validate inline code-span file and directory paths in hand-written documents via `devops docs check` against `git ls-files -z` so stale or moved paths fail before merge.

## Requirements

### Requirement: Rule runs over hand-written documents
`devops docs check` SHALL run the code-span path rule over the hand-written document class, which holds hand-written pages, project skills, and the bundled AI knowledge base, and over the prompt class, which holds the Markdown prompts under `src/devops_cli/ai/tasks/` and `src/devops_cli/ai/personas/`.

#### Scenario: Each hand-written document kind is inspected
- **WHEN** the check runs over a tree with one project skill and one knowledge-base document, each with one stale path
- **THEN** the check reports two findings, each with its file and line

#### Scenario: A prompt document is inspected
- **WHEN** the check runs over a tree with one prompt document that holds one stale path
- **THEN** the check reports one finding with the file and line of that path

### Requirement: Tracked top-level path must exist
The rule SHALL report a finding when the first segment of a code span is a tracked top-level entry and no tracked file or directory has the path.

#### Scenario: A moved document path fails
- **WHEN** a hand-written document holds the code span `docs/OLD_GUIDE.md` and git tracks no such path
- **THEN** the rule reports one finding at the line of the code span

### Requirement: Package path must exist
The rule SHALL report a finding when the first segment of a code span is a package under `src/devops_cli`, the span has an extension that a tracked file under that package has, and neither the span nor `src/devops_cli/<span>` is tracked.

#### Scenario: A moved module path fails
- **WHEN** a document holds the code span `roadmap/missing.py` and git tracks no such path at the root or under `src/devops_cli/roadmap/`
- **THEN** the rule reports one finding at the line of the code span

### Requirement: Unknown package extension is not inspected
The rule MUST NOT report a finding for a code span whose package has no tracked file with the extension of the span.

#### Scenario: An upstream Go path passes
- **WHEN** a document holds the code span `server/sched.go` and no tracked file under `src/devops_cli/server/` has the extension `.go`
- **THEN** the rule reports no finding

### Requirement: Glob matches a tracked file or directory
The rule SHALL report a finding when a code span holds a glob that matches no tracked file and no tracked directory, and SHALL match trailing-slash directory globs against ancestor directories of tracked files.

#### Scenario: Directory glob passes and missing glob fails
- **WHEN** a document holds `tests/gate/*_checks/` and `src/devops_cli/docs/*.missing` where git tracks `tests/gate/tree_checks/a.py`
- **THEN** `tests/gate/*_checks/` passes and `src/devops_cli/docs/*.missing` reports one finding

### Requirement: Planned, multi-placeholder, non-path, and fenced spans are skipped
The rule MUST NOT report findings for a code span followed by `*(target...)` emphasis, a span holding more than one `<...>` placeholder, a span holding a non-line colon, a slash token without a known file extension, glob, or trailing slash, a bare file name without `/`, or a span inside a fenced code block. A single `<...>` placeholder SHALL check only the prefix before `<`, and a trailing `:<line>` or `:<start>-<end>` suffix SHALL be stripped before resolution.

#### Scenario: Filtered and single-placeholder spans behave per rules
- **WHEN** a document holds `docs/NEW.md` *(target)*, `tests/support/fakes/<edge>.py`, `roadmap/listing/<owner>/<name>.json`, `valkey/valkey:9.1.2-alpine`, `gitea/gitea-admin`, `conftest.py`, `docs/OLD_GUIDE.md:12`, and a fenced `docs/OLD_GUIDE.md`
- **THEN** only `docs/OLD_GUIDE.md` reports a finding

### Requirement: Probable new paths and single git invocation
Each finding SHALL name up to five sorted tracked files with the same base name as the missing path, and the rule SHALL invoke `git ls-files -z` once per run.

#### Scenario: Moved path suggests replacement and starts git once
- **WHEN** ten documents hold paths including moved `docs/OLD_GUIDE.md` and git tracks `docs/guides/OLD_GUIDE.md`
- **THEN** the finding names `docs/guides/OLD_GUIDE.md` and git runs `ls-files` once

### Requirement: Repository tree compliance and documents update
The docs inventory SHALL classify `docs/HOMELAB_REPO_SWITCH.md` as `record`, the repository tree SHALL produce zero code-span path findings, `test_the_test_rules_name_only_test_files_that_exist` SHALL be removed, and `CONTRIBUTING.md` and `docs/ROUTINE_TASKS.md` SHALL name the code-span path rule.

#### Scenario: Docs check passes cleanly on repository tree
- **WHEN** `uv run devops docs check` runs over the repository tree
- **THEN** it exits 0 with zero code-span path findings

### Requirement: Shared top-level and package paths resolve against src
When the first segment of a code span matches both a tracked top-level entry and a package in `package_suffixes`, `_missing_concrete_path` and `_missing_placeholder_path` SHALL check `src/devops_cli/<candidate>` if the top-level path does not match, and SHALL report a finding when neither matches.

#### Scenario: Shared top-level github directory resolves package module and reports missing paths
- **WHEN** git tracks `github/repository.yaml` and `src/devops_cli/github/merge_readiness.py`
- **THEN** `github/merge_readiness.py` passes with zero findings while `github/absent.py` and `github/absent.yaml` each report one finding

### Requirement: An example span in a prompt document is skipped
The rule MUST NOT report a finding for a code span that a `*(example)*` or `_(example)_` mark follows. A span with no such mark is checked as before.

#### Scenario: A marked example and an unmarked stale path
- **WHEN** a prompt document holds `src/app.py:12` *(example)*, `tests/roadmap/test_feature.py` _(example)_, and `tests/roadmap/test_gone.py`
- **THEN** only `tests/roadmap/test_gone.py` reports a finding
