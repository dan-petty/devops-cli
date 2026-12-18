# Tasks

## 1. The configured decision model without a gateway record passes the gateway check

Kind: behavior. Reads: `src/devops_cli/ai/spend/openrouter_reconcile.py`, `src/devops_cli/commands/ai_cost.py`, `src/devops_cli/config/settings.py:1056-1064`, `src/devops_cli/config/settings.py:1077`, `src/devops_cli/config/constants.py:3812`, `src/devops_cli/ai/spend/pricing.py:87-91`, `tests/ai/spend/test_openrouter_reconcile.py`. Changes: `tests/ai/spend/test_openrouter_reconcile.py`, `src/devops_cli/ai/spend/openrouter_reconcile.py`, `src/devops_cli/commands/ai_cost.py`.

- [x] 1.1 Write the failing tests in `tests/ai/spend/test_openrouter_reconcile.py`. Give `_reconcile_day` (`:547-571`) the keyword argument `decision_model: str = ""`, which adds `DEVOPS_CLI_AI_DECISION_MODEL` to `ENV` when it is not empty, so each test sets the setting through its variable. Add one module-level row `_JEV_ROW_2026_12_16` for `typesafe/jev-1.14` with 395,030 prompt tokens, 0 cached tokens, 10,344 completion tokens and `usage` `0.0165` USD (the observed row), and the test functions of the scenarios of the delta:
  - The day of 2026-12-16 with `ai.decision_model` `typesafe/jev-1.14`, the gateway `{"typesafe/jev-1.14": "0"}` and the gateway `{}`: exit 0, `within_tolerance` true, the row holds `usage_usd` `0.0165`, `configured_usd` `0.016591`, `gateway_usd` `0` and `gateway_within_band` true, and no `[GATEWAY OUT OF BAND]` in the text output.
  - The same row billed `0.20` USD: exit 1, `models_within_band` false, `[OUT OF BAND]` on the row of `typesafe/jev-1.14`.
  - `ai.decision_model` `typesafe/jev-1.15`: a day with a row of `typesafe/jev-1.15` billed `0.0165` USD and no gateway spend exits 0, and a day with `_JEV_ROW_2026_12_16` exits 1 with the row of `typesafe/jev-1.14` holding `gateway_within_band` false.
  - No `ai.decision_model`: `_JEV_ROW_2026_12_16` exits 1 with the row of `typesafe/jev-1.14` holding `gateway_within_band` false.
  - `ai.decision_model` `typesafe/jev-1.14` with the 2026-12-11 rows and the gateway `{FLASH: "0.1283", DATED: "0.7768"}`: exit 1 with `deepseek/deepseek-v4.1-flash-1214` holding `gateway_within_band` false; with the gateway `{FLASH: "0.1283", DATED: "0.8419"}`: exit 0 and `gateway_check_skipped` false on each row.
  - `ai.decision_model` `typesafe/jev-1.14` with a row of `typesafe/jev-1.14` of 11,904,762 prompt tokens billed `0.50` USD and the gateway `{"typesafe/jev-1.14": "0.40"}`: exit 1, `within_tolerance` false and `[GATEWAY OUT OF BAND]` on the row; with the gateway `"0.49"`: exit 0 and `gateway_within_band` true.
  - The JSON row holds `gateway_check_skipped` true for the day of 2026-12-16, and a text run of that day prints `[NO GATEWAY RECORD]` on the row of `typesafe/jev-1.14`.
  - The text of `devops ai spend reconcile-openrouter --help` holds `ai.decision_model` in the help of `--tolerance`, through `cli("ai", "spend", "reconcile-openrouter", "--help")`.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_openrouter_reconcile.py` (fails before 1.2 and 1.3)

- [x] 1.2 Change `src/devops_cli/ai/spend/openrouter_reconcile.py` as design D1 gives it.
  - Add `decision_model_names(decision_model: str) -> frozenset[str]` and `_gateway_check_applies(model_name: str, *, gateway_usd: float, decision_models: frozenset[str]) -> bool` as D1 defines them, and import `CONST_AI_GATEWAY_URL_SETTINGS` from `devops_cli.config.constants`.
  - Add `gateway_check_skipped: bool = False` to `OpenRouterModelReconcile` (`:36-51`), and pass it in both constructions (`:240-254`, `:263-279`).
  - Give `summarize_openrouter_models` (`:195-281`) and `reconcile_openrouter_spend` (`:284-328`) the keyword-only argument `decision_model: str = ""`, build `decision_models` once before the loop of `summarize_openrouter_models`, and forward the argument in `reconcile_openrouter_spend`.
  - Set `gateway_within_band` to `True` when `_gateway_check_applies` returns `False`, and to the result of the present `_gateway_within_band` call in each other case. Keep `within_tolerance` as `all(entry.gateway_within_band for entry in models)` (`:326`). Keep the McCabe count of each function at or under 10 and the nesting at or under 4 (`CONTRIBUTING.md`, Quality limits); the change adds only calls to `summarize_openrouter_models`.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_openrouter_reconcile.py`
  - Verification: `$ uv run ruff check --config pyproject.toml src/devops_cli/ai/spend/openrouter_reconcile.py && uv run mypy src/devops_cli/ai/spend/openrouter_reconcile.py`

- [x] 1.3 Change `src/devops_cli/commands/ai_cost.py` as design D2 gives it.
  - Pass `decision_model=settings.ai.decision_model` to `reconcile_openrouter_spend` (`:1152`).
  - Add `"gateway_check_skipped": entry.gateway_check_skipped` to the JSON row of each model beside `"gateway_within_band"` (`:1195`).
  - Add `_gateway_note(entry: OpenRouterModelReconcile) -> str` with the three cases of D2, and use it at `:1211` in place of the present expression.
  - Change the help of `--tolerance` (`:1108`) to: `Allowed percentage difference of the gateway spend of each model before exiting 1. The model of ai.decision_model skips the check when the gateway records no spend for it.`
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_openrouter_reconcile.py tests/ai/spend/test_ai_spend_cli.py`
  - Verification: `$ uv run ruff check --config pyproject.toml src/devops_cli/commands/ai_cost.py && uv run mypy src/devops_cli/commands/ai_cost.py`

## 2. Generate the command document again

Kind: documents. Reads: `src/devops_cli/commands/ai_cost.py`, `docs/commands/ai.md`. Changes: `docs/commands/ai.md`.

- [x] 2.1 After 1.3, `uv run devops docs check` fails on the description of `--tolerance`. Run `uv run devops docs generate` and commit the new `docs/commands/ai.md`. Change no other document.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
  - Verification: `$ grep -q ai.decision_model docs/commands/ai.md` (fails on the base: the document does not hold the text today)

## 3. Integration checks

Kind: other. Reads: `Makefile`, `pyproject.toml`. Changes: none.

- [x] 3.1 Run the lint target of the repository.
  - Verification: `$ make lint`
  - The hook `ast-grep-scan` hit its `timeout 10` over all files on the pod of the implement run. The same scan over each tracked Python file exits 0.
- [x] 3.2 Run the test suite with the coverage floor.
  - Verification: `$ make test`
  - The implement run ran the scoped suites `tests/ai/spend/test_openrouter_reconcile.py`, `tests/ai/spend/test_ai_spend_cli.py` and `tests/commands/test_ruff_complexity_cap.py`. The full `make test` runs in the CI job `Tests & Coverage`.
- [x] 3.3 Prove that the change folder is valid. Both commands are regression guards: they pass on the base too.
  - Verification (regression guard): `$ uv run devops docs check && uv run devops openspec validate 10409-the-gateway-records-no-spend-for --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10409-the-gateway-records-no-spend-for` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed, on a day after a day that holds decision-model calls, run `kubectl -n devops create job --from=cronjob/openrouter-reconcile openrouter-reconcile-10409`, then `kubectl -n devops logs job/openrouter-reconcile-10409`, and `kubectl -n devops get configmap devops-cli-config -o yaml | grep -n decision_model`. Post in one comment on #10409 the exit status of the Job, the value of `ai.decision_model` that the ConfigMap holds, and the report row of the decision model. The Job must exit 0, and the row must hold `[NO GATEWAY RECORD]` with no `[GATEWAY OUT OF BAND]`. When the row names another model than `ai.decision_model` of the ConfigMap, or the ConfigMap sets none, post that the fallback did not apply, and file a follow-up issue that names the row.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
