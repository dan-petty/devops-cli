# Tasks

## 1. Behavior

- [x] 1.1 Change the advice test: make the Grafana token key differ too, and expect the plan first with `--context`. See the test fail.
  - Verification: `$ uv run pytest -q tests/k8s/test_cluster_secret_push.py -k differing_token_key`
- [x] 1.2 Give `PushPlan` the context of the push. Make `_no_adopt_hint` name `--context` and `--plan`.
  - Verification: `$ uv run pytest -q tests/k8s/test_cluster_secret_push.py -k differing_token_key`
- [x] 1.3 Write the test of a key that `devops-cli` and another manager both own. See it fail with `- self.live.foreign_keys` removed.
  - Verification: `$ uv run pytest -q tests/k8s/test_cluster_secret_push.py -k another_manager_also_owns`

## 2. Documents

- [x] 2.1 Fix the token commands in k8s/README.md (Cluster Secrets): the guard here-string, the plan stop line, the cleanup text and the Grafana advice.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Split the long sentences of the archives of #9740 and #9750, and remove the pull request number.
  - Verification: `$ openspec validate --all --strict`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
