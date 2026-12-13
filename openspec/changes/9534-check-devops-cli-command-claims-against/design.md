# Design

## Context

See `proposal.md` for the motivation. `_audit_span` sends each span that matches `_DEVOPS_CMD_RE` to `describe_unresolved_references` (`src/devops_cli/roadmap/steps/docs_audit_claims.py:288-303`). That function imports the command tree of the running process (`src/devops_cli/core/command_resolver.py:435` and `:442`). It does not read the clone. `collect_claim_groups` (`docs_audit_claims.py:341`) calls `_audit_span` for each span (`:373`). `_collect_groups` (`src/devops_cli/roadmap/steps/docs_audit.py:671`) calls `collect_claim_groups` at `:677` and already computes the predicate `(clone_dir / CONST_SOURCE_ROOT_DIR / "devops_cli").is_dir()` at `:678` for the three checks of the clone at `:679-681`.

`_DEVOPS_CMD_RE` is `^(?:uv\s+run\s+)?devops(?:\s+.*|$)` (`docs_audit_claims.py:36`). A flag in no such span, such as `--in-cluster`, gives no finding.

## Goals / Non-Goals

**Goals:**

- The claims check of devops-cli resolves no `devops` span against the runner CLI.
- Each other repository keeps the runner resolver, because the released CLI is the CLI that it runs.
- The change is one flag and one call site.

**Non-Goals:**

- No whole claims check in a subprocess of the clone.
- No change to `command_resolver.py` or `docs/generator.py`.
- No new coverage of the unclassified guides of devops-cli.
- No change to the summary-text comparison of `_check_stale_docs` (`docs_audit.py:438`).

## Decisions

### 1. A keyword-only `check_commands` flag on the claims check

`collect_claim_groups` gains `*, check_commands: bool = True` and forwards it to `_audit_span`, which also gains the keyword-only argument with the default `True`. `_audit_span` returns `[]` for a `_DEVOPS_CMD_RE` span when the flag is false; otherwise it keeps the current branch. The default keeps each existing caller and each other repository on the runner resolver. The flag is on the claims module and not on `describe_unresolved_references`, because the resolver is shared with `check_documented_argv` (`docs/markdown_argv_collector.py:268`), which already runs in the clone.

### 2. The docs-audit step passes the flag only for a clone that holds the CLI

`_collect_groups` computes `holds_cli = (clone_dir / CONST_SOURCE_ROOT_DIR / "devops_cli").is_dir()` once and uses it for the claims check and the three existing checks. When `holds_cli` is true, it calls `collect_claim_groups(..., check_commands=False)`; otherwise it calls `collect_claim_groups(...)` with no flag. The conditional call keeps the default call for each other repository, as the requirement states. The predicate is the one the step already uses at `docs_audit.py:678`, so the claims check and `_check_stale_docs` agree on which clone holds the CLI.

### 3. The tests sit in the module that mirrors the step

The tests go in `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, which holds the claims cases (`:818-1010`) and the process fake. Two tests call `collect_claim_groups` directly with the two clones; one test monkeypatches `collect_claim_groups` and calls `_collect_groups` to record the arguments. The direct calls prove the flag; the recorder proves the wiring. No test reads the live command tree of a fake clone.

## Rejected alternatives

- **Run the whole claims check in the clone with `uv run python -m ...`**: the module imports `describe_unresolved_references` at `docs_audit_claims.py:17`, which imports `devops_cli.main` at `command_resolver.py:435`; a subprocess needs a new entry point and a JSON schema for `FindingIssueGroup`. It adds a second process and a second report path for a defect that one flag fixes. The issue body rejects it as not necessary.
- **Load the command tree of the clone into the running process**: `_root_command` is `@cache`d and imports `devops_cli.main` (`command_resolver.py:433-435`). Two versions of one package in one process give a second command tree and import errors.
- **Resolve with the runner and filter the findings afterwards**: `describe_unresolved_references` returns the message of each unresolved reference (`docs_audit_claims.py:289-303`), not the resolved tree, so a filter cannot tell a release lag from a real missing command. It would need the clone's CLI, which is the problem.
- **Add the flag to `describe_unresolved_references`**: the function is shared with `check_documented_argv` (`docs/markdown_argv_collector.py:268`), which runs in the clone and needs no flag. A parameter on the shared resolver changes a second caller for one need.

## Risks / Trade-offs

- **The unclassified guides of devops-cli lose the command check.** `check_documented_argv` covers the prompt docs, the hand-written docs and `openspec/specs`, but not the unclassified guides, which only the claims call at `docs_audit.py:677` reads. The issue accepts the narrower coverage. Mitigation: the doc classes that `devops docs check` covers stay checked, and the claims check keeps the path and identifier checks of the guides.
- **A repository that holds `src/devops_cli` but is not devops-cli also loses the command check.** The predicate is the one the step already uses for the other checks. The docs-audit set comes from the Service rows and is not countable from the tree; the count is unverified. Mitigation: a repository that holds the package runs its own `devops docs check`, which resolves the command lines in the clone.
- **The summary-text comparison of `_check_stale_docs` stays.** `_check_stale_docs` compares the clone's output with `MESSAGES.docs.check_failed` of the runner (`docs_audit.py:438`). A runner older than the clone can fail on a changed message. The issue's comment names this second site; this change does not alter it. A follow-up item is needed.

## Migration Plan

No data migration. The release that holds the change makes the next docs-audit of devops-cli skip the command spans. A revert restores the runner resolver with no data change.

## Open Questions

- The second site: should a follow-up item compare the summary line of `devops docs check` with the clone's own message, or drop the text comparison and read the exit code and the defect lines? This change does not alter the comparison, and the issue's proposed design does not cover it.
