## 1. Live Comparison and Offline Test

- [x] 1.1 Generate `tests/fixtures/kb_gold_set/run_chunker_before.json` on a temporary Qdrant collection using `3a13aba21^:src/devops_cli/ai/rag/chunker.py`.
- [x] 1.2 Add `test_chunker_change_exact_identifier_ndcg10_comparison_offline` asserting before, after, and mean delta within 0.001 and confirming no fall.
