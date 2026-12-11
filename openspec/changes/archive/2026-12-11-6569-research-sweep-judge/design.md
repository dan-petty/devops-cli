# Design: #6569

## Architecture

1. **Rule first, judge second**: `run_sweep` runs the deterministic rule (`is_actionable` -> `_carriers` -> `intake_candidate`, capped at `research.max_candidates_per_sweep`) before calling the judge. Only unfiled non-actionable advisory findings and release records (`ReleaseReport`) enter the judge queue.
2. **Read-only sweep corpus (`SweepCorpus`)**: Implements `ReadOnlyCorpus` in `src/devops_cli/research/sweep_judge.py`. Serves run records by id (and advisory id), URL membership, substring/regex text matching, component inventory (`Inventory.components`), and read-only RAG code search (`SemanticRetriever.search` via `resolve_rag_components`, or an injected search callable in tests).
3. **Cache Valkey memory (`SweepJudgeMemory`)**: Uses two `TieredMapping` instances under `CONST_VALKEY_RESEARCH_PREFIX = "valkey:threat_intel:research:v1"` (inside the existing `sweep` ACL `valkey:threat_intel:*`):
   - `judged`: `TieredMapping[bool]` with 30-day TTL (`30 * 86400`), key `judged:<record_id>:<sha256_16(text)>`. Changed text hashes to a new key and re-judges.
   - `daily_tokens`: `TieredMapping[int]` with 2-day TTL (`2 * 86400`), key `tokens:<YYYY-MM-DD>` (UTC). Read before `judge_records` to populate `JudgeLimits.tokens_used_today`, incremented after the judge run.
   - On Valkey read failure, `ValkeyCacheTier`'s circuit breaker fails soft so the sweep completes bounded by `research.judge.record_limit`.
4. **Shared candidate cap & deferred findings**: After `judge_records` returns kept findings and dropped citations, `run_sweep` files kept `yes` findings via `file_judged_findings` using the same `intake_candidate` path up to `remaining = max(0, max_candidates - rule_filed_count)`. Any kept `yes` finding deferred by `remaining == 0` is counted in `SweepReport.deferred` and is NOT written to `SweepJudgeMemory.judged`, so the next sweep re-judges and files it.
5. **CronJob manifest**: `k8s/devops/cronjob-research-sweep.yaml` keeps `DEVOPS_CLI_VALKEY_PASSWORD` (`VALKEY_SWEEP_PASSWORD`) and adds `DEVOPS_CLI_QDRANT_API_KEY` from Secret `devops-cli` (`secretKeyRef`). Default egress already permits TCP 6379 and TCP 6333 to namespace `llm`.
