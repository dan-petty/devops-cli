# Tasks

## 1. Behavior

- [x] 1.1 Write the tests. A push of `devops/mcp-server` has empty keyring entries for the two tokens, and live values that the push wrote. It stores nothing, applies the live values unchanged, restarts no pod and names the empty entry. The dry run lists only the keyring write of `mcp_token`.
  - Verification: `$ uv run pytest -q tests/k8s/test_cluster_secret_push.py tests/k8s/test_cluster_secret_plan.py -k "never_adopt_a_live or never_adopts"`
- [x] 1.2 Add `SecretEntry.adopt` and set it to false on the two token keys. Follow it in the plan, the warning and the dry run. A key that never adopts keeps its live value with the state `would keep`.
  - Verification: `$ uv run pytest -q -n 4 tests/k8s tests/commands/k8s tests/security`
- [x] 1.3 Write the test: a kept value that is not UTF-8 text goes back byte for byte. Then encode values with `surrogateescape`.
  - Verification: `$ uv run pytest -q tests/k8s/test_cluster_secret_push.py -k kept_live_value`
- [x] 1.4 Write the tests: the plan state of a token key for each live state, including an empty live value. Also test the stop advice of a differing token key next to a differing key that adopts. Then make the warning and the stop tell what the push does, and name only the Secrets of such keys in the stop advice.
  - Verification: `$ uv run pytest -q tests/k8s/test_cluster_secret_push.py -k "plan_of_a_token or differing_token_key"`
- [x] 1.5 Write the tests: the keyring writes of the dry run for each kind of key, and the applied Secret of the dry run for a token key. Then list a keyring write only for a key that adopts or has a generator. Name the live value as the second source of a token key.
  - Verification: `$ uv run pytest -q tests/k8s/test_cluster_secret_plan.py -k "keyring_write_only or live_value_that_a_token_key_keeps"`

## 2. Documents

- [x] 2.1 Tell the behavior in k8s/README.md (Cluster Secrets), and fix the token commands: a subshell, the plan line, the guard, the stop line of each step, `--context` and `--` for the delete.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 List the plan guard of #9750 as a decision, and correct the live check of #9740 and its documents.
  - Verification: `$ openspec validate --all --strict`
- [x] 2.3 Name the exception in the help of `devops k8s push-secrets` and in the Rotation paragraph. In the README commands, fix the advice after a plan stop, the guard pipe and the list of tokens that stayed. Stop them on a `would keep` or an `unchanged` of the Argo CD token without `rotate=--rotate`. Make the Grafana advice plan first. Split the long sentences.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
