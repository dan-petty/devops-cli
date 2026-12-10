# Tasks

## Criteria

- The filter is now inline Python in the manifest (lines 64-69). The fix moves it into project code, and `resolve-stacks` calls that code. A test calls that code and proves exit 1, with a message that names `tf.stacks`, when `tf.stacks` has no entry with a `repo` and a `tf/github/` path. The same test proves exit 0 and a list of one item for the entry `{path: tf/github/dan-petty, repo: dan-petty/homelab}`. The test does not assert a manifest value.
- The clone in `plan-stack` gets a token. A test proves that the clone of the stack repository gives git an installation token of the Service App, and that the token is not in the clone URL, the argv or the log.
- `openspec/specs/github-settings-drift/spec.md` states the zero-stack failure. `openspec/specs/tf-github-agent-guard/spec.md:31` names dan-petty/homelab as the home of `tf/github/dan-petty`.
- A pull request in dan-petty/homelab adds the `tf.stacks` entry above to the `devops` overrides.
- Live check after the release, the homelab sync and the next 06:15 UTC run:
  - LogQL `sum(count_over_time({namespace="devops", app_kubernetes_io_name="devops-cli-job"} | pod=~"github-settings-drift-.+-plan-stack-.+" [1d]))` gives a value more than 0. (`pod` is structured metadata in Loki, not a stream label. Thus a `pod=~` matcher in the stream selector gives no result.)
  - `kubectl -n devops get workflow <name> -o json | jq -r '.status.nodes[] | select(.displayName | startswith("plan-stack(")) | .phase'` prints `Succeeded`. It prints `Failed` only when the `plan-stack` log shows a real plan diff.
  - PromQL `sum(increase(argo_workflows_workflowtemplate_triggered_total{name="github-settings-drift",phase="Succeeded"}[1d]))` is at least 1, together with the LogQL value above more than 0.

## 1. A command resolves the drift stacks and fails on none

Kind: behavior.

- [x] 1.1 Add the failing tests to `tests/commands/test_tf.py`. They call `devops tf drift-stacks --json` through the `tf` Typer app with the `config` fixture. With `tf.stacks` empty, and with only `{path: tf/examples/aws, repo: example/stacks}` and `{path: tf/github/dan-petty}` (no `repo`), the command exits 1, the output names `tf.stacks` and standard output holds no JSON list. With `{path: tf/github/dan-petty, repo: dan-petty/homelab}`, `{path: ./tf/github/example/, repo: example/settings}` and `{path: tf/examples/aws, repo: example/stacks}`, the command exits 0 and standard output is the JSON list `[{"repo": "dan-petty/homelab", "path": "tf/github/dan-petty"}, {"repo": "example/settings", "path": "tf/github/example"}]`. The default table format prints the repo and the path. No test reads a manifest.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/commands/test_tf.py`
- [x] 1.2 Add `drift_stacks(settings)` to `src/devops_cli/tf/access.py`. It returns one `{repo, path}` item for each `tf.stacks` entry with a `repo` and a `path` that starts with `tf/github/` in the normal form of `normalize_stack_path`, and raises `ConfigurationError` with `key="tf.stacks"` and the new message `ERRORS.tf.drift_stacks_none` when no entry qualifies. Add the command `devops tf drift-stacks` with `--json` and `--format` to `src/devops_cli/commands/tf.py`, with dry run class `no-external-request` and the new help `HELP.tf.drift_stacks`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/k8s/test_github_settings_drift.py tests/tf/test_access.py tests/commands/test_tf.py tests/git/test_git_operations.py`
- [x] 1.3 Regenerate the documents, because the change adds a command, a help text and a message.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 2. A test proves the token of the stack clone

Kind: test-only.

- [x] 2.1 Add a test to `tests/git/test_git_operations.py`, the mirror of `clone_repo`. The process acts as the Service App: the App private key is in the environment, and `service.github_app` has `app_id`, `installation_ids` and `drift_check: true`. The GitHub API fake answers the installation token mint. `faked_children` answers the git child, so the real process runner and its token pin run. The test calls `clone_repo("https://github.com/dan-petty/homelab.git", <dir>, depth=1)`, as `plan-stack` does. It proves that the git child gets the minted installation token only as `GH_TOKEN` and in no other environment variable, that the mint asks for `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, and that the token is not in the clone URL, the argv or the log. The change adds no token code.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/git/test_git_operations.py`
  - Verification: `$ git diff --quiet origin/main -- src/devops_cli/core/process.py src/devops_cli/git/operations.py`

## 3. Step resolve-stacks runs the command

Kind: manifests.

- [x] 3.1 In `k8s/devops/workflowtemplate-github-settings-drift.yaml`, make step `resolve-stacks` run `devops tf drift-stacks --json` and delete the inline Python filter. Delete the assertion of `tests/k8s/test_github_settings_drift.py` that holds the command text of the step.
  - Verification: `$ ! git grep -n "import json" k8s/devops/workflowtemplate-github-settings-drift.yaml`
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 4. The alert row names the zero-stack run

Kind: documents.

- [x] 4.1 In the row of `GitHubSettingsDriftFailed` in `k8s/README.md`, say that a run that resolves no `tf/github/` stack from `tf.stacks` also ends `Failed` and fires the alert.
  - Verification: `$ git grep -n "#9284" k8s/README.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up (after the merge)

These checks run after the merge, the release and the homelab tag update of the runner image.

- dan-petty/homelab#1242 adds the entry `{path: tf/github/dan-petty, repo: dan-petty/homelab}` to `tf.stacks` of the `devops` overrides.
- Pending an agent: read the newest `github-settings-drift` run after the first 06:15 UTC run that uses the released runner image, within 7 days. Confirm that `kubectl -n devops get workflowtemplate github-settings-drift -o yaml` shows `devops tf drift-stacks --json` in step `resolve-stacks`. Then run the three checks of the criteria: the LogQL count of `plan-stack` lines is more than 0, `kubectl -n devops get workflow <name> -o json | jq -r '.status.nodes[] | select(.displayName | startswith("plan-stack(")) | .phase'` prints `Succeeded` (or `Failed` with a real plan diff in the log), and the PromQL increase of `phase="Succeeded"` over 1 day is at least 1. Post the values in one comment on #9284.
- Pending an agent: prove that the released guard fires when no stack resolves, with no change to a live object that git owns. Run the released runner image with an empty configuration: `podman run --rm --entrypoint /bin/sh ghcr.io/dan-petty/devops-cli/runner:<release tag> -c 'printf "{}\n" > /tmp/empty.yaml && DEVOPS_CLI_CONFIG=/tmp/empty.yaml DEVOPS_CLI_CONFIG_OVERRIDE=/tmp/empty.yaml devops tf drift-stacks --json'`. The configuration loader refuses `/dev/null` as a path. The check passes when the command exits 1, its message names `tf.stacks` and standard output holds no JSON list. Post the exit code and the message in the same comment on #9284. A second agent checks the comment.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
