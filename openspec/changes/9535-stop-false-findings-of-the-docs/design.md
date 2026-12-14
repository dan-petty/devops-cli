# Design

## Context

See `proposal.md` - Why. The claims check in `src/devops_cli/roadmap/steps/docs_audit_claims.py` uses three private heuristics: `_looks_like_path` and `_path_exists` for paths, `_looks_like_identifier` and `_identifier_found` for identifiers, and `_DEVOPS_CMD_RE` plus `describe_unresolved_references` for commands. The shared docs path check in `src/devops_cli/docs/path_collector.py` already anchors each path at a tracked top-level entry or package directory and exposes `missing_path_for_span` and `tracked_tree_from_files` (`missing_path_for_span` and `__all__` in `path_collector.py`). The command resolver already separates the five defects in `CommandReferenceDefect` (`src/devops_cli/core/command_resolver.py`).

The living `docs-audit-claims` spec holds the `check_commands` clause that #9866 added (the change #9534, now archived). The ADDED blocks of this change keep that clause. On a clone that holds `src/devops_cli`, `_collect_groups` in `docs_audit.py` passes `check_commands=False`, so only a clone with no CLI source, such as homelab, reaches the command defect filter.

## Goals / Non-Goals

**Goals:**

- Report a path claim only when the shared anchored check reports a missing path.
- Delete the identifier rule and its source corpus read.
- Report a command claim only for a command, option, choice or extra-argument defect, not for a missing required parameter.
- Give every claims group the title `fix missing claim in <path>`.
- Keep the existing claims documents, group keys, categories and proposed fixes.

**Non-Goals:**

- Add a semantic checker for prose claims; #8648 owns that decision point.
- Change the command resolver, the command tree or the docs checks of hand-written documents.
- Change the docs-audit `plan` mode or the scheduled runs.

## Decisions

1. **Use `missing_path_for_span` with a `TrackedTree` built by `tracked_tree_from_files`.**
   - `_load_tracked_tree(clone_dir)` collects the relative paths from `list_repo_files(clone_dir)` and passes them to `tracked_tree_from_files`.
   - `_audit_span` calls `missing_path_for_span(tree, span, False)`. The loop already drops a marked span, so the third argument is `False`.
   - Keep the lazy tree build: `_doc_needs_repo_index` returns true when an unmarked non-command span holds `/`, and the test `"/" in span` replaces its call of the deleted `_looks_like_path`. A span with no `/` cannot be a path claim, because `_missing_path_for_span` returns `None` before it reads the tree (`_missing_path_for_span` in `path_collector.py`).
   - `list_repo_files` returns the git-tracked files of a clone and walks a directory that is not a git repository (`list_repo_files` in `src/devops_cli/core/repo.py`), so a test fixture under `tmp_path` and a real clone take the same code path.
   - Behavior change: the old `_path_exists` fell back to `(clone_dir / clean).exists()`, which accepted a gitignored file that is on disk. `list_repo_files` leaves out gitignored files, so the shared check reports one under a tracked top-level entry, such as an ignored `docs/gen.md` when `docs/a.md` is tracked. A gitignored path under no tracked top-level entry, such as `.data/x.md`, gives no finding. This is intended: a document claims a path of the repository. `test_claims_gitignored_path_follows_the_tracked_tree` covers both cases.

2. **Delete the identifier rule and the corpus read, before the path swap.**
   - The identifier branch of `_audit_span` reads the corpus that Decision 1 removes, so `tasks.md` removes the identifier rule first. `_load_repo_index` then returns only the file and directory sets, and Decision 1 replaces it.
   - Remove `_looks_like_identifier`, `_identifier_found`, `_SCREAMING_IDENT_RE`, `_SNAKE_IDENT_RE`, `_DOTTED_IDENT_RE`, `_NON_IDENT_SUFFIXES`, `_MAX_SOURCE_BYTES`, the `CONST_BINARY_EXTENSIONS` import and the corpus read of `_load_repo_index`. Keep the `explicit_classes` import, which `_collect_claim_documents` uses.
   - `_audit_span` and `collect_claim_groups` lose `ident_cache`. Decision 1 then replaces `_load_repo_index` with `_load_tracked_tree`, and `_audit_span` takes `tree` in place of `repo_index` and `clone_dir`.
   - A negation, a REST API field, a file of an upstream repository and an image version all stop being claims. #8648 takes the semantic cases.

3. **Filter defects in `describe_unresolved_references`, not in the claims module.**
   - Add a keyword-only `defects: Collection[CommandReferenceDefect] | None = None` parameter to `describe_unresolved_references` in `src/devops_cli/docs/source_argv_collector.py` and pass it to `_first_unresolved`.
   - `_first_unresolved` keeps the first finding whose defect is in the set. A default of `None` keeps every defect, so `check_source_argv` and `check_documented_argv` (`src/devops_cli/docs/markdown_argv_collector.py`) keep their behavior.
   - `docs_audit_claims.py` defines `_CLAIM_COMMAND_DEFECTS` with `UNKNOWN_COMMAND`, `UNKNOWN_OPTION`, `INVALID_CHOICE` and `UNEXPECTED_ARGUMENT`, and passes it in the command branch. `MISSING_REQUIRED` stays in `CommandReferenceDefect` for the resolver.
   - A span that names a real flag, such as `devops gh api --paginate`, gives no finding. A span that names an unknown subcommand, such as `devops nosuchcommand`, still gives one.

4. **Use the literal verb `fix` in the title.**
   - Replace `verb = "implement" if doc.kind is FindingKind.FEAT else "fix"` in `collect_claim_groups` with the literal `fix` in `title=f"fix missing claim in {doc.rel_path}"`.
   - The group `kind` keeps `FindingKind.FEAT` for specs and ADRs, so the category does not change.

5. **Write the delta on the living spec and keep its `check_commands` clause.**
   - The delta in `openspec/changes/9535-stop-false-findings-of-the-docs/specs/docs-audit-claims/spec.md` REMOVES the two living requirements "Spec and ADR claim findings emit feat groups" and "Guide and README missing claims emit docs groups", and ADDS the 2 requirements "Spec and ADR path and command claims emit feat groups" and "Guide and README path and command claims emit docs groups", then the 5 requirements for the anchored path check, the public path function, the removed source symbol read, the command defect filter and the neutral title. The 2 replacement requirements keep the `check_commands` exception, and each new scenario title names a path, not an identifier. The living requirement "The claims check resolves command spans only when asked" stays unchanged. The delta in `specs/roadmap-docs-audit/spec.md` MODIFIES "Claims and path classifiers tolerate spans rejected by urlsplit", because the living text names the deleted `docs_audit_claims._looks_like_path`.
   - A MODIFIED block cannot rename a scenario: `openspec archive` stops when the living requirement holds a scenario that the block does not hold. A MODIFIED block that keeps the old titles would leave scenario titles in the living spec that say the check reports identifiers. REMOVED plus ADDED with new names is the OpenSpec way to rename.
   - The archive pull request edits the Purpose of `openspec/specs/docs-audit-claims/spec.md` to drop `source identifiers`, because `openspec archive` keeps the existing Purpose.

## Rejected alternatives

- **Keep the private path heuristics and add an anchor.** Rejected because it duplicates `_missing_concrete_path` (in `src/devops_cli/docs/path_collector.py`), which already holds the top-level and package anchors, and leaves two rules that must agree. The shared check already has the tests of `check_documented_paths` in `path_collector.py`.
- **Keep the identifier rule and add negation and third-party vocabularies.** Rejected because a regex cannot see a negation or hold the vocabulary of each tool. The evidence is `openspec/specs/ai-toolset-execution/spec.md` ("without calling `asyncio.run_coroutine_threadsafe`"), `SECURITY.md` (`dismissed_reason`, a GitHub REST field), `docs/DESIGN.md` (`tailwind.config.js`, an upstream file) and `docs/DEVCONTAINER_USAGE.md` (`v0.2.35`, an image version). The ADR body cannot change in place (`docs/adr/README.md`, "An accepted record does not change").
- **Filter `MISSING_REQUIRED` in `docs_audit_claims.py`.** Rejected because it would duplicate the choice expansion and the first-defect rule of `_first_unresolved` (`source_argv_collector.py`). Two copies of that walk can disagree on a conditional command line.
- **Keep the `implement` verb for `FEAT` groups.** Rejected because a `FEAT` group can name a stale document or a spec that belongs to another repository. The issue names `devops ci`, which the owner removed, and `kubernetes.core.k8s_info`, which needs a spec move to infra, not an implementation.
- **Edit the living `docs-audit-claims` spec directly.** Rejected because only `openspec archive` writes a living spec, and a hand edit skips the delta validation. The archive pull request edits only the Purpose by hand.

## Risks / Trade-offs

- **The anchored check is less aggressive.** A real missing path under a new top-level directory gives no finding. Mitigation: the check family is in `plan` until #5161 reaches 90% precision, and `devops docs check` covers the hand-written docs and specs. A later item can widen the anchor.
- **The identifier family loses real findings.** Mitigation: #8648 takes the semantic decision, and #9522 (the faster identifier lookup) is replaced, because no code calls it after this change. An agent closes it as not planned after the implementation pull request merges (see the follow-up step in `tasks.md`).
- **The command filter skips a missing required parameter.** A span that names a real command but omits its endpoint gives no finding. This is intended: a span that names a flag claims the flag, not a full command line. `devops docs check` still resolves the command lines of the hand-written docs and specs.

## Open Questions

None.
