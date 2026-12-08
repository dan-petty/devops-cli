# Proposal: #8888

## Why
`search_brain` and `devops brain search` read only the `valkey-roadmap` alternatives index (`src/devops_cli/roadmap/brain_service.py`). They omit project digest facts, RAG docs passages with ADR 0025 citations, and a `git grep` checkout fallback when Qdrant or embeddings do not answer.

## What Changes
- Merge four sources in fixed order inside `search_brain`: `digest` (when searching this repository and matching a command, setting, pin, or ADR), `docs` (`SemanticRetriever.search` on the docs collection keeping classes `generated`, `hand-written`, and `record` outside `CONST_RAG_DEFAULT_EXCLUDED_PREFIXES`), `index` (`valkey-roadmap` / local tier), and `checkout` (`git grep -n -I -i -F -e <text> HEAD -- '*.md'` when Qdrant or embeddings fail to answer and a matching git checkout exists).
- Tag each returned record with `source` (`digest`, `docs`, `index`, or `checkout`) and structured citation metadata (`path`, `lines`, `commit`, `doc_class`, permalink), while keeping `tier` (`shared`, `local`, `unavailable`) for the brain index.
- Update `--dry-run` on `devops brain search` to list `valkey-roadmap`, `embedding`, and `qdrant` without sending requests, and render non-index hits in plain text output even when `valkey-roadmap` is unavailable.
- Update `CONTEXT.md` ("Project brain") and `.agents/skills/project-brain/SKILL.md`, and regenerate docs.

## Capabilities
- `project-brain/service`: Multi-source `brain search` combining project digest facts, RAG docs passages, brain index entries, and git checkout fallback with ADR 0025 citations.

## Impact
- `devops brain search`, `brain_search` MCP tool, and job toolsets answer documentation, config, and ADR queries with exact commit citations and stay usable when Qdrant and Valkey are unreachable.

## Feasibility
Confirmed against `origin/main`:
- `build_project_digest` (`src/devops_cli/ai/project_digest.py:165`), `SemanticRetriever` (`src/devops_cli/ai/rag/retriever.py:292`), `StructuredCitation` / `render_permalink` (`src/devops_cli/citation.py:56,208`), `document_class` (`src/devops_cli/docs/inventory.py:48`), and `CONST_RAG_DEFAULT_EXCLUDED_PREFIXES` (`src/devops_cli/config/constants.py:3124`) all exist as cited.

## Existing Tool Considered
Reuses existing `build_project_digest`, `SemanticRetriever`, `StructuredCitation`, `document_class`, and standard `git grep` (`Dockerfile` includes `git` across runtime images; ripgrep was rejected because images do not install it). Estimated ~60k tokens and 2 hours.
