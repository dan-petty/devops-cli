# Design

## Decisions

### The changed attributes of an entry

`changed_attributes(before, after)` in `src/devops_cli/tf/analysis.py` returns the sorted names of the top-level keys whose values differ between `change.before` and `change.after`. A side that is no object, such as the `null` after of a delete, counts as an object with no keys. The function compares values but returns only names. Thus no value goes to the table, the JSON report or the error of the converge drift check. An entry with no `before` and no `after`, such as an entry of the event stream of `tofu plan -json`, has no changed attributes and still counts.

### The ignore rule is one constant

`CONST_TF_DRIFT_IGNORED_ATTRIBUTES` maps a provider source to the attributes that can change alone. It holds `registry.opentofu.org/integrations/github` and `registry.terraform.io/integrations/github`, each with `etag`. An entry does not count when all of these conditions are true:

- Its provider is a key of the map.
- It has at least one changed attribute. An entry with no changed attribute counts.
- The set of the provider holds each changed attribute.

The entry then goes to `ignored` (`IgnoredDrift`: address, provider, attributes and reason). The match on the full provider source is exact, so a fork with the same short name does not match.

The comment of the constant names integrations/terraform-provider-github#3694 and integrations/terraform-provider-github#3693. It also gives the removal sequence of #9748. The `tf/github` roots are in dan-petty/homelab.

1. A provider release of integrations/github holds integrations/terraform-provider-github#3693.
2. The Renovate update to that release also sets `legacy_client = false` in the provider block of each `tf/github` root.
3. A `github-settings-drift` run with a new token exits 0 and lists no ignored entry. The guard alone makes the run exit 0, so the empty ignored list is the proof.
4. A devops-cli change deletes the constant and its rule, and keeps the changed-attribute names.

### One exit-code rule for tf drift and converge

`drift_exit_code(result)` returns 1 for a plan error, a plan exit code other than 0 and 2, or a failed or unknown check. It returns 2 for a counted entry (`result.drifted`) or an output change that is not `no-op` (`result.output_changes`). Else it returns 0. The exit code 2 of `tofu plan` alone does not give 2, because OpenTofu exits 2 also for a change of an ignored attribute (`internal/plans/plan.go`, `CanApply`). `devops tf drift` and `require_no_drift` of `devops tf converge` call this function, so the two rules cannot differ. `require_no_drift` prints each ignored entry, and its error names the changed attributes of each counted entry.

`read_plan_drift` decodes the output of `tofu show -json <plan file>` once. When the output is no JSON object, it returns a plan error. Before this change, such an output with plan exit 2 gave exit 2. With the new rule it would give exit 0, which is a false green, so the change makes it exit 1.

### The report

`PlanDriftResult` and `IaCDriftReport` get `changed_attributes` (address to attribute names, for each counted entry), `ignored` and `output_changes`. `drifted` keeps the counted addresses only, and an ignored address is in neither `drifted` nor `in_sync`. `drift_detected` is true for a counted entry or an output change. The table has the columns Address, Changed Attributes and Result (`drift` or `ignored`). The summary is "{drifted} drifted, {ignored} ignored, {synced} in sync." Each different reason of the ignored entries shows once under the summary.

### Open question

The changed attributes of the 8 rulesets of the daily run are not measured. The diagnostic Workflow did not start, because the controller refuses a Workflow with no `workflowTemplateRef`. An Optional and Computed ruleset attribute that the configuration does not set, with an API value that changes with the caller, is also possible. The new attribute names tell the two causes apart on the first run after the release. If an attribute other than `etag` shows, the cause of #9748 is not correct, and the ignore list must not grow.

## Rejected alternatives

- Filter the address list only, and keep exit 2 for a plan exit code 2. Rejected: `src/devops_cli/commands/tf.py:672` at `origin/main` returns 2 when `plan_returncode == 2`, and an `etag`-only refresh makes `tofu plan -refresh-only -detailed-exitcode` exit 2 (OpenTofu `CanApply`), so the daily run stays red.
- Select the attributes with `relevant_attributes` of the plan JSON. Rejected: in a refresh-only plan, only resource and output changes that are not `NoOp` add to `relevant_attributes`. Thus the list is empty, and the filter would drop each drift entry.
- `lifecycle { ignore_changes = [etag] }` in the module `github-repository` of dan-petty/infra. Rejected: `ignore_changes` acts on the proposal of the configuration against the state. It does not act on the drift of the prior state against the refreshed state. Also, `etag` is Computed only (provider `resource_github_repository_ruleset.go:679`).
- One stable token for the drift run, such as a personal access token. Rejected: it breaks the split of the reader App and the writer App in SECURITY.md, and an installation token expires after 1 hour.
- Remove `devops tf drift` from the `plan-stack` step of `k8s/devops/workflowtemplate-github-settings-drift.yaml`. Rejected: the run then loses the drift of attributes that the configuration does not set, and the exit 1 of a failed check. Manual runs and step 6 of `devops tf converge` keep the fault.
- Compare nested paths with deepdiff, jsonpatch or dictdiffer. Rejected: the rule needs the top-level names only, and none of the three is a dependency (`pyproject.toml`).
