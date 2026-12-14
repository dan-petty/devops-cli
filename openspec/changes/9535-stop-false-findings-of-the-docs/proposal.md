# Proposal

## Why

The claims check of the docs-audit step reports valid text as missing code: a negation, a file of another product, a result key of another tool and a real command flag. 3 of the 6 planned creates of the live run of PR #9499 hold such false findings, and the `plan` mode hides them; a write mode would file wrong issues (#9535). The check also titles each group `implement missing claim in <path>`, which asks for an implementation of a stale document or of a command that the owner removed.

## What Changes

- Replace the private path heuristics `_looks_like_path` and `_path_exists` in `src/devops_cli/roadmap/steps/docs_audit_claims.py` with the shared docs path check: build a `TrackedTree` with `tracked_tree_from_files` from `list_repo_files`, and call the public `missing_path_for_span` from `src/devops_cli/docs/path_collector.py`. A path claim counts only under a tracked top-level entry or a package directory, and a gitignored file is no tracked path.
- Remove the `missing-identifier-claim` rule and the source corpus scan. The claims check reports no identifier claim; semantic claims go to the decision point of #8648.
- Report a command claim only for `UNKNOWN_COMMAND`, `UNKNOWN_OPTION`, `INVALID_CHOICE` and `UNEXPECTED_ARGUMENT`, and skip `MISSING_REQUIRED`. The filter acts on a clone with no `src/devops_cli`, where `check_commands` stays true; a clone that holds the CLI source resolves no command span (#9866). Add a keyword-only `defects` filter to `describe_unresolved_references` in `src/devops_cli/docs/source_argv_collector.py`; its default keeps every defect for the docs and source checks.
- Give each claims group the title `fix missing claim in <path>`.
- Change `openspec/specs/docs-audit-claims/spec.md` with a delta for the path, identifier, command and title rules. Change `openspec/specs/roadmap-docs-audit/spec.md` with a delta that moves the `urlsplit` requirement from the deleted `_looks_like_path` to the shared path check.
- No command, option or message changes, so no generated document changes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-audit-claims`: the two existing claim requirements are replaced by two requirements without the identifier rule (REMOVED and ADDED), and new requirements state the anchored shared path check, the use of the public path function, the removal of the source symbol read, the command defect filter and the neutral title.
- `roadmap-docs-audit`: the requirement "Claims and path classifiers tolerate spans rejected by urlsplit" names `docs_audit_claims._looks_like_path`; a MODIFIED block names the shared path check in its place.

## Impact

- Code: `src/devops_cli/roadmap/steps/docs_audit_claims.py`, `src/devops_cli/docs/source_argv_collector.py`.
- Tests: `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, `tests/docs/test_docs_source_argv_collector.py`.
- The change deletes `_looks_like_path`, `_path_exists`, `_looks_like_identifier`, `_identifier_found`, the source corpus read and the identifier regexes from `docs_audit_claims.py`. It keeps the public `missing_path_for_span` and `tracked_tree_from_files` in `path_collector.py`; it adds no parser and no dependency.
- The docs-audit plan of devops-cli and homelab stops reporting the false path and identifier claims, and the group title changes. The plan of a clone with no CLI source, such as homelab, also stops reporting a missing required parameter of a real command. The devops-cli plan already reports no command claim since #9866. A consumer observes the groups, so the change carries a spec delta.

## Feasibility

The premise holds on `origin/main` with Python 3.15 and devops-cli 0.345.1, narrowed for commands: the command part applies to a clone with no CLI source. The path, identifier and title parts apply to every clone, because `_looks_like_path`, `_looks_like_identifier` and the `implement` verb are still in `docs_audit_claims.py`:

- `missing_path_for_span` is public: `src/devops_cli/docs/path_collector.py` sets `missing_path_for_span = _missing_path_for_span` and lists it in `__all__`. A probe with `tracked_tree_from_files(["ansible/playbooks/site.yaml", ...])` returns `None` for `template/default.tmpl` and the missing path `ansible/playbooks/nope.yaml` for that span.
- `resolve_devops_argv(("gh", "api", "--paginate"))` returns `MISSING_REQUIRED` with token `endpoint`; `resolve_devops_argv(("nosuchcommand",))` returns `UNKNOWN_COMMAND`. The `--paginate` option is declared in `src/devops_cli/commands/gh.py`, and `CommandReferenceDefect` in `src/devops_cli/core/command_resolver.py` holds `MISSING_REQUIRED`. On a clone that holds `src/devops_cli`, `_collect_groups` in `docs_audit.py` passes `check_commands=False` and the span gives no finding; on a clone with none, `collect_claim_groups` resolves it against the command tree of the running process and reports it.
- The section "An accepted record does not change" of `docs/adr/README.md` says that an agent never edits the body of an accepted record, so the ADR 0006 command finding cannot be fixed in place.
- The path family counts in the issue (344 of 546 devops-cli path claims and 38 of 52 homelab path claims removed by the anchored check) and the identifier sample (4 sure false positives in 15 of 190) are from the live run of PR #9499. This plan did not re-count them; the probe of the claims check on this checkout timed out after 5 minutes.

## Existing Tool Considered

The alternatives check of 2026-12-13 in the issue body records `none`: no open, maintained tool verifies inline code spans against repository paths, identifiers or CLI flags. It considered mktestdocs, pytest-codeblocks, pytest-examples, lychee and vale; each tests fenced code blocks, checks links or lints prose style. The change adds no library and no parser. It calls the existing public `missing_path_for_span` and `tracked_tree_from_files` in `src/devops_cli/docs/path_collector.py` and the Click-based resolver in `src/devops_cli/core/command_resolver.py`, and it deletes the private heuristics `_looks_like_path`, `_path_exists`, `_looks_like_identifier` and `_identifier_found`, the source corpus read, the identifier regexes and the private path existence check. Written cost of the change: about 80k model tokens and 2 hours. The change fits one pull request.
