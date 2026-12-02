# Tasks

## 1. The hooks hold each static check

Kind: other. Configuration.

- [x] 1.1 Replace the three hooks that call `devops ci` with hooks that call their tools, and add the stages `pre-push` and `manual`
  - Verification: `! git grep -n "devops ci" -- .pre-commit-config.yaml`
- [x] 1.2 Bound each `pre-push` hook with `timeout` under the 120 s of the agent shell
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py`
- [x] 1.3 Run every hook of the stage `manual` over all files
  - Verification: `$ uv run pre-commit run --all-files --hook-stage manual --show-diff-on-failure`

## 2. The Makefile and the jobs of CI

Kind: other. A Makefile and a workflow.

- [x] 2.1 Add the targets `install`, `lint`, `test`, `test-bwrap` and `build`, and the shard list module with tests
  - Verification: `$ make -n test SHARD=2 SHARDS=6 && uv run pytest tests/core/test_test_shards.py`
- [x] 2.2 Point the jobs `Static Analysis`, `Tests & Coverage` and `Changed-Test Independence` at `make` and `pytest`
  - Verification: `$ actionlint .github/workflows/ci.yml .github/workflows/fail-to-pass.yml`

## 3. Delete the gate

Kind: other. A deletion.

- [x] 3.1 Delete `tests/gate/` and its tests, the rows of `devops ci` that ran it, and the gate replay of `devops ci fail-to-pass`
  - Verification: `! git ls-files tests/gate | grep .`
- [x] 3.2 Keep the git transcripts, the test settings, the Ruff caps and the ConfigMaps as plain tests
  - Verification: `$ uv run pytest tests/core/test_git_recording.py tests/invariants/test_test_settings.py tests/commands/test_ruff_complexity_cap.py tests/k8s/test_k8s_configmap.py`
- [x] 3.3 List each dropped rule in `design.md`
  - Verification: `$ grep -c "Needs a decision" openspec/changes/archive/2026-12-02-8041-checks-in-pre-commit-and-make/design.md`

## 4. Documents

Kind: other. Documents.

- [x] 4.1 Update the documents and the specs that described the gate
  - Verification: `$ uv run devops docs check`
