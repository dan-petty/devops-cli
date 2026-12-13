# Tasks

## Criteria

- For each `resource_drift` entry, `read_plan_drift` names the top-level attributes whose `change.before` and `change.after` differ. The table and the JSON report show the names and no value.
- An entry of integrations/github whose only changed attribute is `etag` does not count. The JSON report lists it in `ignored` with its reason, and the table summary counts it apart.
- An entry with `etag` and `rules` counts. An `etag`-only entry of another provider counts.
- `devops tf drift` exits 0 when each entry is ignored, each output change is `no-op` and no check failed or is unknown. This is also true when `tofu plan` exits 2.
- The drift check of `devops tf converge` uses the same rule.
- One constant holds the rule. Its comment names the upstream issues and the 3 steps of the removal condition of #9748.

## 1. Changed attributes and the ignore rule in tf drift

Kind: behavior.

- [x] 1.1 Add the failing tests to `tests/tf/test_tf_analysis.py`. Use saved-plan fixtures with 3 entries. Two are ruleset entries of integrations/github: one changes only `etag`, and one changes `etag` and `rules`. The third is an `etag`-only entry of `hashicorp/aws`. Test `parse_plan_drift` for both registries of integrations/github. Test that an entry of integrations/github with no changed attribute counts. Test the changed attributes and the ignored entry of `read_plan_drift`. Test that the table and the JSON report hold no `VALUE-` string. Test exit 0 for a plan that exits 2 with only an ignored entry. Test exit 2 for an output change. Test exit 1 for a saved plan that is no JSON object. Test exit 1 and the stderr text when `tofu show -json <plan file>` exits 2. Rename `test_cli_drift_plan_returncode_two_without_resource_drift_exits_two` to `test_cli_drift_plan_returncode_two_alone_is_no_drift`, and make it expect exit 0. Change the summary of `test_cli_drift_replays_recorded_show_and_plan_with_process_fake` to "1 drifted, 0 ignored, 1 in sync".
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_tf_analysis.py`
- [x] 1.2 Add `CONST_TF_DRIFT_IGNORED_ATTRIBUTES` to `src/devops_cli/config/constants.py`. Add `IgnoredDrift` and the fields `changed_attributes`, `ignored` and `output_changes` to `src/devops_cli/models/tf.py`. Add `changed_attributes`, `parse_output_changes` and `drift_exit_code` to `src/devops_cli/tf/analysis.py`. Make `read_plan_drift` decode the saved plan once and split the entries into counted and ignored. For an output that is no JSON object, make it return a plan error. In `devops tf drift`, replace `_drift_exit_code` with `drift_exit_code`, show the new table columns and summary, and name the output changes. Make the command show each plan error and exit 1.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_tf_analysis.py tests/commands/test_tf_dry_run.py`

## 2. The converge drift check uses the same rule

Kind: behavior.

- [x] 2.1 Add the failing tests to `tests/tf/test_converge.py`. The fake refresh plan exits 2. With only `etag`-only entries of integrations/github, the run applies and exits 0. With an entry that changes `etag` and `enforcement`, the run stops at step `drift` and names `enforcement`. With an output change, the run stops at step `drift` and names the output. When `tofu show -json <plan file>` of the drift check exits 2, the run stops at step `drift`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_converge.py`
- [x] 2.2 Make `require_no_drift` of `src/devops_cli/tf/converge.py` stop only when `drift_exit_code` is not 0. Make it print each ignored entry. Name the changed attributes of each counted entry in its error.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_converge.py`

## 3. The command help and the generated documents

Kind: documents.

- [x] 3.1 Describe the ignore rule, the changed attributes and the exit codes in the help of `devops tf drift`. Regenerate the documents.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up (after the merge)

- Pending an agent: read the first `github-settings-drift` run after the release and the homelab tag update of the runner image. Run `kubectl -n devops get workflows -l workflows.argoproj.io/workflow-template=github-settings-drift --sort-by=.metadata.creationTimestamp` to find the run, and read the log of node `plan-stack(...)` with `kubectl -n devops logs <pod> -c main`. The check passes only when `etag` is the only changed attribute of each ruleset and the run is `Succeeded`. If a different attribute shows, the cause of #9748 is not correct: do not add the attribute to `CONST_TF_DRIFT_IGNORED_ATTRIBUTES`. Post the attribute names and the phase in one comment on #9748.
- The removal of the guard is no part of this change. dan-petty/homelab#1436 and #9771 do these steps in the sequence of #9748:
  1. A provider release of integrations/github holds integrations/terraform-provider-github#3693.
  2. In dan-petty/homelab#1436, the Renovate update to that release also sets `legacy_client = false` in each `tf/github` root.
  3. dan-petty/homelab#1436 blocks #9771. In #9771, a `github-settings-drift` run with a new token exits 0 and lists no ignored entry.
  4. Then #9771 deletes `CONST_TF_DRIFT_IGNORED_ATTRIBUTES` and `_ignored_reason`, and keeps the changed-attribute names.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
