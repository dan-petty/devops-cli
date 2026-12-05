# Design

## Decisions

- Extract claims logic into `src/devops_cli/roadmap/steps/docs_audit_claims.py` so `docs_audit.py` stays modular.
- Validate `devops` command spans via `collect_markdown_argv_references` and `describe_unresolved_references` with original line numbers preserved (`model_copy(update={"line": line_no})`).
- Check path spans against `list_repo_files(clone_dir)` (and local filesystem existence), and check identifier spans (`SCREAMING_SNAKE_CASE`, `snake_case`, non-file dotted keys) against tracked non-document source files (`not rel.lower().endswith(".md") and not explicit_classes(rel)`).
- Only ADRs with `status: accepted` and no `superseded-by` frontmatter produce `feat` findings; inactive ADRs and prose-only lines without code spans produce zero groups.

## Rejected alternatives

- Invoking an LLM or decision model for prose-only claims: deferred to `#8648`.
- Running `rg` subprocesses when no markdown/spec documents exist or during offline fixture tests guarded by `ProcessFake`: Python scanning of non-document files works identically on cloned git repos and offline `tmp_path` fixtures without extra process hooks.
