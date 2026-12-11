# Proposal: #6569

## Why

The research judge of #3909 (`judge_records` and `file_judged_findings` in `src/devops_cli/research/judge.py`) has no production caller. `devops research sweep` never calls the judge, no production class implements `ReadOnlyCorpus`, and `judge_limits_from_settings` leaves `tokens_used_today` at zero on each run so four daily sweeps can spend `research.judge.daily_token_limit` four times.

## What Changes

- Add `src/devops_cli/research/sweep_judge.py` with:
  - `SweepCorpus` implementing `ReadOnlyCorpus` over the run records, pin inventory, and RAG code search.
  - `SweepJudgeMemory` using two `TieredMapping` instances under `CONST_VALKEY_RESEARCH_PREFIX` (`valkey:threat_intel:research:v1`): one with a 30-day TTL for judged records (keyed by record id and text hash) and one with a 2-day TTL for the UTC daily token count.
  - `SweepJudgeRecord` builders for non-actionable advisory findings and release records.
- Wire `run_sweep` (`src/devops_cli/research/sweep.py`) and `devops research sweep` (`src/devops_cli/commands/research.py`) to run the deterministic rule first, then call `judge_records` with the task model `chat` (`get_task_model`) on new unfiled records only.
- File kept `yes` findings through `file_judged_findings` and the shared `intake_candidate` path under `research.max_candidates_per_sweep`, leaving deferred `yes` findings uncached so the next run judges and files them.
- Emit judge digest lines (record id, verdict, reason, issue number) and unread-record/setting notices when `research.judge.record_limit` or `research.judge.daily_token_limit` stops the run.
- Add the read-only `DEVOPS_CLI_QDRANT_API_KEY` from Secret `devops-cli` (`secretKeyRef`) to `k8s/devops/cronjob-research-sweep.yaml` while keeping `DEVOPS_CLI_VALKEY_PASSWORD` (`VALKEY_SWEEP_PASSWORD`).
- Update `openspec/specs/research-sweep/spec.md` purpose line and requirements.

## Capabilities

- `research-sweep`: Run the research judge after the deterministic rule on new records only, with corpus access, Valkey cache memory, daily token budget, shared candidate limit, digest lines, and CronJob read-only Qdrant key.

## Impact

- `src/devops_cli/config/constants.py`, `src/devops_cli/research/judge.py`, `src/devops_cli/research/models.py`, `src/devops_cli/research/sweep.py`, `src/devops_cli/research/sweep_judge.py`, `src/devops_cli/commands/research.py`, `src/devops_cli/lang/en/messages.py`, `k8s/devops/cronjob-research-sweep.yaml`, `openspec/specs/research-sweep/spec.md`, `tests/research/test_sweep_judge.py`.

## Feasibility

Verified all building blocks in the tree: `judge_records` and `file_judged_findings` (`src/devops_cli/research/judge.py`), `TieredMapping` (`src/devops_cli/valkey/tiered.py`), `SemanticRetriever` (`src/devops_cli/ai/rag/retriever.py`), `get_task_model("chat")` (`src/devops_cli/ai/client/factory.py`), `VALKEY_SWEEP_PASSWORD` (`k8s/devops/cronjob-research-sweep.yaml`), and `DEVOPS_CLI_QDRANT_API_KEY` in Secret `devops-cli` (`k8s/README.md:349`).

## Existing Tool Considered

The repository already uses `pydantic-ai` (`https://github.com/pydantic/pydantic-ai`, MIT, maintained) for the research judge agent (`judge_records`, structured `JudgeFinding`, and `FunctionModel` for tests) and `TieredMapping` over Valkey with `fakeredis` for tests. No new dependency is needed. The sweep corpus adapter, two `TieredMapping` cache wrappers, and sweep wiring take ~2,000–4,000 tokens and under one hour to implement and maintain.
