# Design

## Decisions

- **Declarative trial settings in `RoadmapConfig`**: Add `model_trials: Annotated[list[ModelTrialConfig], Variable()]` defaulting to `[]`, with a JSON-string before-validator so both `config.yaml` and `DEVOPS_CLI_ROADMAP_MODEL_TRIALS` load cleanly.
- **Stable SHA-256 low-32-bit bucket routing**: Hash `f"{trial_name}:{item}"` with SHA-256 and compare the low 32 bits against `share * 2**32`, matching Key Question 3 without shared Valkey state.
- **Immutable effective model resolution**: `get_task_model(task, *, settings=..., item=..., trial=...)` copies `ai` settings only for the returned Pydantic-AI model instance and leaves loaded settings untouched.
- **Result-line correlation via `AttemptContext`**: `AttemptContext.record_trial(trial, model=...)` emits `trial=<name>` (and fallback `model=<candidate>` when no gateway response override exists) so all job result lines inside an attempt carry `trial=` and `model=`.
- **Decision-point `shadow` recording**: `ResolverChain` resolves the active model normally and optionally queries a `shadow` candidate model on the same prepared request; candidate failures never alter or fail the primary decision, and `DecisionRecord` holds `trial`, `candidate`, and `candidate_band` alongside `band`.
- **Statistical comparison**: `evaluate_trial` uses `statsmodels.stats.proportion.test_proportions_2indep`, `measure_grade` (Wilson 95% interval via `proportion_confint`), and `scipy.stats.mannwhitneyu`, checking the 6-hour 5-failure circuit breaker first, then sample / `max_days` gates, then `p < 0.05` degradation revert, then `local` grade-80 and 25% per-success efficiency checks.

## Rejected alternatives

- **Random per-attempt assignment**: Sends the same item to different models across retries, breaking comparability.
- **Separate Valkey counter store**: Duplicates attempt records already emitted by `job_result.py` and read by `job_grade_report.py`.
- **Hand-written z-test or bootstrap**: Lacks validated two-proportion p-values and adds statistical code already provided by `statsmodels` and `scipy`.
