## 1. Remove digest clear rule and settings

Kind: refactor. Reads: `src/devops_cli/roadmap/stop_clear.py`, `src/devops_cli/roadmap/digest_clears.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/lang/en/messages.py`. Changes: `src/devops_cli/roadmap/stop_clear.py`, `src/devops_cli/roadmap/digest_clears.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/lang/en/messages.py`.

- [x] 1.1 Remove `ClearRule.DIGEST`, `_TemplateDigest`, `_new_digest`, `_digest_decision`, `clear_stops(digest=...)`, and digest branches in `src/devops_cli/roadmap/stop_clear.py`; delete `src/devops_cli/roadmap/digest_clears.py`; remove `has_digest_clear` from `src/devops_cli/roadmap/stage/stage.py` (`priority_order`); stop passing `digest=` in `src/devops_cli/roadmap/implement/implement_submit.py`; remove digest-clear settings/defaults/constants/keys/messages.
  Verification: `$ uv run python -c "from devops_cli.roadmap.stop_clear import ClearRule, ClearLimits; assert [r.value for r in ClearRule] == ['retry', 'continue']; assert ClearLimits._fields == ('continuations',)"`

## 2. Update tests

Kind: behavior. Changes: `tests/roadmap/test_roadmap_stop_clear.py`, `tests/roadmap/test_roadmap_digest_clears.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`, `tests/roadmap/stage/test_roadmap_stage_selection.py`, `tests/roadmap/test_roadmap_rows_issue_answer.py`, `tests/roadmap/stores/test_job_comment_writer.py`, `tests/roadmap/implement/test_roadmap_implement_record_readers.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `tests/security/test_config_declarations.py`.

- [x] 2.1 Remove obsolete digest-clear tests, update callers (`ClearLimits`, `clear_stops`), update invariant registries, and add assertions proving `ClearRule` has only `retry`/`continue`, `stop_clear.py` has no `digest`, `digest_clears.py` is absent, and a new runner image clears no stop.
  Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_stop_clear.py tests/roadmap/test_roadmap_digest_clears.py tests/roadmap/implement/test_roadmap_implement_submit.py tests/roadmap/stage/test_roadmap_stage_selection.py tests/roadmap/test_roadmap_rows_issue_answer.py tests/roadmap/stores/test_job_comment_writer.py tests/roadmap/implement/test_roadmap_implement_record_readers.py tests/roadmap/test_roadmap_limit_classes.py tests/security/test_config_declarations.py -q`

## 3. Update k8s manifests and documentation

Kind: docs. Changes: `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`, `docs/roadmap/implement.md`, `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `CONTEXT.md`.

- [x] 3.1 Remove `digest_clears_per_class` and `digest_clears_per_item` from `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`, update workflow documentation, and run `uv run devops docs generate` and `uv run devops docs check`.
  Verification: `$ uv run devops docs check && uv run devops k8s lint k8s/devops`

## Workflow follow-up

- Live deployment order: remove `digest_clears_per_class` and `digest_clears_per_item` from the live ConfigMap before rolling out the Service image without those settings (#4036).

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
