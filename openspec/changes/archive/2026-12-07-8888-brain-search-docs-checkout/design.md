# Design

## Decisions
- Extend `BrainRecord` in `src/devops_cli/roadmap/brain_service.py` with `source` (`"digest"`, `"docs"`, `"index"`, or `"checkout"`, default `"index"`), `text`, and `citation` (`dict[str, Any] | None`) while preserving existing fields and `BrainSearch.tier` semantics (`shared`, `local`, `unavailable`) for the brain index.
- Keep `_checkout_root(repo)` anchored to `Path.cwd()` repository discovery (`_repo_root_candidates`) matching `get_repo_origin_name(root).casefold() == repo.casefold()`, so tests with another repo name or without a git checkout cleanly return no digest/checkout hits and `tier == "unavailable"`.
- Query `digest` only for this repository (checkout containing `src/devops_cli` and `pyproject.toml`), matching commands, settings, pinned tools, and ADRs with their `head_commit` SHA and source path.
- Query `SemanticRetriever.search(text, project=repo, category="docs")` via injected retriever or `_get_or_create_retriever`, filtering strictly to `doc_class in {"generated", "hand-written", "record"}` and excluding `default_excluded` and `CONST_RAG_DEFAULT_EXCLUDED_PREFIXES`.
- Trigger `git grep -n -I -i -F -e <text> HEAD -- '*.md'` (`checkout` fallback) only when `docs` retrieval is unavailable (no Qdrant URL, Qdrant unreachable, or `EmbeddingsError`/lookup error) and a matching git checkout exists, applying the same `document_class` and prefix exclusions.

## Rejected alternatives
- Adding result reranking here: tracked separately under #4961/#4972; #8888 preserves fixed merge order (`digest`, `docs`, `index`, `checkout`).
- Using ripgrep for checkout search: container images install `git` rather than `ripgrep`.
- Caching Qdrant docs hits inside `valkey-roadmap`: the git checkout is already the durable source of tracked docs.
