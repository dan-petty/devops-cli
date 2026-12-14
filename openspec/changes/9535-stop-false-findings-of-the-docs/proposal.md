# Proposal

## Why

The claims check of the docs-audit step reports valid text as missing code: a negation, a file of another product, a result key of another tool and a real command flag. 3 of the 6 planned creates of the live run of PR #9499 hold such false findings, and the `plan` mode hides them; a write mode would file wrong issues (#9535). The check also titles each group `implement missing claim in <path>`, which asks for an implementation of a stale document or of a command that the owner removed.

## What Changes

- Replace the private path heuristics `_looks_like_path` and `_path_exists` in `src/devops_cli/roadmap/steps/docs_audit_claims.py` with the shared docs path check: build a `TrackedTree` with `tracked_tree_from_files` from `list_repo_files`, and call the public `missing_path_for_span` from `src/devops_cli/docs/path_collector.py`. A path claim counts only under a tracked top-level entry or a package directory.
- Remove the `missing-identifier-claim` rule and the source corpus scan. The claims check reports no identifier claim; semantic claims go to the decision point of #8648.
- Report a command claim only for `UNKNOWN_COMMAND`, `UNKNOWN_OPTION`, `INVALID_CHOICE` and `UNEXPECTED_ARGUMENT`, and skip `MISSING_REQUIRED`. Add a keyword-only `defects` filter to `describe_unresolved_references` in `src/devops_cli/docs/source_argv_collector.py`; its default keeps every defect for the docs and source checks.
- Give each claims group the title `fix missing claim in <path>`.
- Change `openspec/specs/docs-audit-claims/spec.md` with a delta for the path, identifier, command and title rules.
- No command, option or message changes, so no generated document changes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-audit-claims`: the two existing requirements lose the identifier rule, the path rule uses the anchored shared check, the command rule skips a missing required parameter, and a new requirement gives the neutral title.

## Impact

- Code: `src/devops_cli/roadmap/steps/docs_audit_claims.py`, `src/devops_cli/docs/source_argv_collector.py`.
- Tests: `tests/roadmap/steps/test_roadmap_step_docs_audit.py`, `tests/docs/test_docs_source_argv_collector.py`.
- The change deletes `_looks_like_path`, `_path_exists`, `_looks_like_identifier`, `_identifier_found`, the source corpus read and the identifier regexes from `docs_audit_claims.py`. It keeps the public `missing_path_for_span` and `tracked_tree_from_files` in `path_collector.py`; it adds no parser and no dependency.
- The docs-audit plan of devops-cli and homelab stops reporting the false path, identifier and command claims, and the group title changes. A consumer observes the groups, so the change carries a spec delta.
- Blocker: #9534 is an active change that MODIFIES the same two requirements of `docs-audit-claims` (`openspec/changes/9534-check-devops-cli-command-claims-against/specs/docs-audit-claims/spec.md:5` and `:12`). Two active changes never MODIFY one requirement, so this change archives after #9534. Its MODIFIED blocks keep the `check_commands` clause that #9534 adds. If #9534 is closed as not planned, remove that clause before archive.

## Feasibility

The premise holds on `origin/main` `6bbf45f7c` with Python 3.15 and devops-cli 0.343.0:

- `missing_path_for_span` is public: `src/devops_cli/docs/path_collector.py:670` sets `missing_path_for_span = _missing_path_for_span`, and `:679` exports it. A probe with `tracked_tree_from_files(["ansible/playbooks/site.yaml", ...])` returns `None` for `template/default.tmpl` and the missing path `ansible/playbooks/nope.yaml` for that span.
- `resolve_devops_argv(("gh", "api", "--paginate"))` returns `MISSING_REQUIRED` with token `endpoint`; `resolve_devops_argv(("nosuchcommand",))` returns `UNKNOWN_COMMAND`. The `--paginate` option is declared at `src/devops_cli/commands/gh.py:1860`, and the resolver keeps `MISSING_REQUIRED` at `src/devops_cli/core/command_resolver.py:64`.
- `docs/adr/README.md:55` says that an agent never edits the body of an accepted record, so the ADR 0006 command finding cannot be fixed in place.
- The path family counts in the issue (344 of 546 devops-cli path claims and 38 of 52 homelab path claims removed by the anchored check) and the identifier sample (4 sure false positives in 15 of 190) are from the live run of PR #9499. This plan did not re-count them; the probe of the claims check on this checkout timed out after 5 minutes.
- The active change #9534 is in the tree: `git merge-base --is-ancestor 320dbff62 HEAD` exits 0, and `uv run openspec list` shows `9534-check-devops-cli-command-claims-against` with 0/6 tasks. Its delta MODIFIES the same two requirements, so the blocker is real.

## Existing Tool Considered

The alternatives check of 2026-12-13 in the issue body records `none`: no open, maintained tool verifies inline code spans against repository paths, identifiers or CLI flags. It considered mktestdocs, pytest-codeblocks, pytest-examples, lychee and vale; each tests fenced code blocks, checks links or lints prose style. The change adds no library and no parser. It calls the existing public `missing_path_for_span` and `tracked_tree_from_files` in `src/devops_cli/docs/path_collector.py` and the Click-based resolver in `src/devops_cli/core/command_resolver.py`, and it deletes the private heuristics `_looks_like_path`, `_path_exists`, `_looks_like_identifier` and `_identifier_found`, the source corpus read, the identifier regexes and the private path existence check. Written cost of the change: about 80k model tokens and 2 hours. The change fits one pull request.
