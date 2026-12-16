# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the one ranked list, the fusion fallback and the retriever copy.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_service.py tests/ai/rag/test_gateway_reranker.py`
- [x] 1.2 Add `GatewayReranker.rank`, `SemanticRetriever.without_reranker` and the ranked list of `search_brain`, and name the rerank request in the dry run.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_service.py tests/ai/rag/test_gateway_reranker.py tests/commands/test_brain_commands.py`

## 2. Documents

- [x] 2.1 Update `ARCHITECTURE.md`, `CONTEXT.md` and the `project-brain` skill.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked: `uv run devops openspec archive 10244-rerank-brain-search`.
- Pending an agent: after the release, and after the gateway serves the rerank route of `ai.rag.rerank_model` (`dan-petty/homelab#283`), run `devops brain search --json "<question>"` for 5 natural-language questions with known answers. Post in one comment on #10244 the rank of each answer with the route and without it.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
