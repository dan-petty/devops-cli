# Tasks

## 1. Quote the Qdrant node label in the RAG flowchart

Kind: documents. Reads: `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`, `docs/DESIGN.md`. Changes: `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`.

- [x] 1.1 In `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`, in the section "2. Architecture & RAG Pipeline", change line 27 from `C --> D[Vector Index (Qdrant)]` to `C --> D["Vector Index (Qdrant)"]`. Keep the indentation, the label text and every other line of the block unchanged.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pre-commit run --files src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12272-the-flowchart-of-the-rag-task` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `git grep -n 'D\["Vector Index (Qdrant)"\]' -- src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md` and `uv run devops docs check`, and post their results in one comment on #12272. The grep must print line 27 with the quoted Qdrant label, and `uv run devops docs check` must exit 0.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
