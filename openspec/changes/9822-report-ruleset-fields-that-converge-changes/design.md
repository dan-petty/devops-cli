# Design

## Context

See proposal.md for motivation.

- `converge` has two apply paths. `_apply_reviewed_plan` re-checks the counts, applies the reviewed
  plan and calls `require_no_drift` (`src/devops_cli/tf/converge.py:758-770`). The plain path
  applies a plan that the run makes in a temporary folder and calls `require_no_drift` after the
  `with` block (`src/devops_cli/tf/converge.py:828-831`).
- `PlanCounts` holds `details`, a map from a resource address to `PlannedChange(before, after,
  after_unknown, actions)`, and `types`, a map from an address to its resource type
  (`src/devops_cli/tf/converge.py:99-112`). `parse_plan_counts` fills both
  (`:203-233`).
- `move_rules` lists the rulesets of a repository and finds `main` by name and target, then GETs it
  by ID (`src/devops_cli/tf/converge.py:370-375`). It writes the old `main` to
  `backup_folder()` before the first write (`:390-392`).
- `backup_folder()` is `user_data_root() / CONST_TF_CONVERGE_BACKUP_DIR`
  (`src/devops_cli/tf/converge.py:751-755`), outside every checkout.
- The API body of a ruleset is in `github/repository.yaml:21-64`: a top-level body with `name`,
  `target`, `enforcement`, `bypass_actors`, `conditions` and `rules`, and each rule with a `type`
  and `parameters`. The plan block shape is in `tests/tf/test_converge.py:53-70`: `rules` is a
  list of one object, each rule type is a list of one block, and the `required_status_checks` block
  holds `required_check` and `strict_required_status_checks_policy`.
- `session.rest("GET", path)` returns the JSON body and `session.paginate(path)` lists the rulesets
  (`src/devops_cli/github/session.py:97-150`).
- A dry run makes no external request, reads included (`src/devops_cli/dry_run/requests.py:3`). The
  private-root dry-run test asserts that no OpenTofu command ran (`tests/tf/test_converge.py:1564-1598`).

## Goals / Non-Goals

**Goals:**

- GET each ruleset that the saved plan updates before the apply and again after it, and save both
  answers in the backup folder.
- Stop with one error that names each ruleset field that changed and the plan did not.
- Treat a field as expected only when the plan `before` and `after` differ at the mapped path.
- Make no ruleset GET when the plan updates no ruleset.
- List the GETs in the dry run and send none.
- Run the same check in both apply paths.

**Non-Goals:**

- Prevent the change. The check runs after the apply.
- Model the provider field, change the provider, or change the `github_repository_ruleset` module
  of dan-petty/homelab.
- Change `devops tf drift` or the drift check of `converge`.
- Compare a field that the plan does not hold.

## Decisions

### D1. Find the planned ruleset updates from `PlanCounts`

Add a frozen dataclass `RulesetUpdate` with `repo`, `name`, `target`, `address` and `change`. Add
`planned_ruleset_updates(counts: PlanCounts) -> tuple[RulesetUpdate, ...]`. It filters
`counts.details.items()` where `counts.types.get(address) == "github_repository_ruleset"` and
`"update" in change.actions`.

- The repository comes from `change.after["repository"]` or `change.before["repository"]`. When
  neither holds it, the module key `module.repository["<repo>"]` of the address gives it. When
  neither gives it, the run stops with an error that names the address, because a guessed
  repository would GET the wrong ruleset.
- The name and target come from `change.before` (falling back to `change.after`), because
  before the apply GitHub holds the `before` name and target. When neither holds `name` or
  `target`, the run stops with an error that names the address.
- Only `update` reaches the check. A `create` has no before state, and a `replace` holds a
  `delete`, which `refused_resources` refuses before the apply (`src/devops_cli/tf/converge.py:245-262`).

This is a pure function, so the tests call it with `parse_plan_counts(...)` and no session.

### D2. Snapshot before the apply

Add `snapshot_rulesets(session, owner, updates, folder) -> tuple[RulesetSnapshot, ...]`.

- For each update, list `f"/repos/{owner}/{repo}/rulesets"` once per distinct repository with
  `session.paginate`, find the summary with the same `name` and `target`, and GET
  `f"/repos/{owner}/{repo}/rulesets/{id}"`. When the listing holds no matching summary (for
  example, in a test fake that does not seed that repository's rulesets, matching `move_rules` at
  `src/devops_cli/tf/converge.py:373-374`), skip that entry.
- Create `folder` with `folder.mkdir(parents=True, exist_ok=True)` and write the answer to
  `folder / f"{repo}-ruleset-{name}-{id}-before.json"` with
  `json.dumps(body, indent=2, sort_keys=True) + "\n"`, as `move_rules` writes its backup
  (`src/devops_cli/tf/converge.py:390-392`).
- Return one `RulesetSnapshot(repo, name, id, update, body, path)` for each.
- A plan with no update returns `()` and makes no request.

### D3. Check after the apply

Add `check_ruleset_snapshots(session, owner, snapshots, folder) -> None`.

- For each snapshot, GET the ruleset again and write `...-after.json` beside the before file.
- `ruleset_differences(before, after)` gives each `(path, before_value, after_value)`.
- For each difference, `_plan_changes_path(update.change, path)` decides whether the plan expects
  it. A path that the plan does not expect is a problem line.
- When at least one problem line exists, raise one `TFConvergeError` with `step="ruleset"`. The
  message lists each repository, ruleset, path, both values and the before backup file. One error
  reports every field, so a second run is not needed to see the next one.
- The message says that the apply is done and the command cannot prevent the change, as
  `converge_drift_remains` does (`src/devops_cli/lang/en/errors.py:673-675`).

### D4. Compare one value per top-level field and per rule parameter

Add `ruleset_differences(before, after) -> list[tuple[str, Any, Any]]`.

- For each top-level key of the union of both bodies, except `updated_at`, compare the values. A
  key other than `rules` gives `(key, before_value, after_value)`.
- For `rules`, build a map `{rule["type"]: rule}` for each side. A type that one side lacks gives
  `(f"rules.{type}", before_rule, after_rule)`. A type on both sides compares its `parameters`
  keys and gives `(f"rules.{type}.parameters.{param}", before_value, after_value)`.
- A value is one value: a list or a mapping is not split further. This matches the issue's "the
  top-level fields, and the `parameters` of each rule by its `type`".
- `_RULESET_SNAPSHOT_SKIP: Final[frozenset[str]] = frozenset({"updated_at"})` sits beside the other
  module constants. `id`, `source`, `source_type`, `created_at` and `_links` do not change between
  the two GETs, so the list stays one name.

### D5. Map a changed API path to a plan path

Add `_plan_changes_path(change: PlannedChange, path: str) -> bool`.

- A top-level path gives `before.get(key) != after.get(key)`.
- A path `rules.<type>` gives `_plan_rule(before, plan_type) != _plan_rule(after, plan_type)`,
  where `plan_type = _PLAN_RULE_NAMES.get(type, type)`.
- A path `rules.<type>.parameters.<param>` gives
  `_plan_parameter(before, plan_type, plan_param) != _plan_parameter(after, plan_type, plan_param)`,
  where `plan_param = _PLAN_PARAMETER_NAMES.get(param, param)`.
- A path of another shape returns `False`, so the run reports it. The error names the path, and a
  person adds the mapping when the plan did change it.
- `_plan_rule(plan, plan_type)` reads `((plan or {}).get("rules") or [{}])[0].get(plan_type)`.
  `_plan_parameter` reads the first block of that list, or the mapping itself, and its
  `plan_param`. The plan holds one `rules` block and one block for each rule type
  (`tests/tf/test_converge.py:53-70`).
- The alias tables, in API-name to plan-name form:

  ```python
  _PLAN_RULE_NAMES: Final[Mapping[str, str]] = MappingProxyType(
      {"code_scanning": "required_code_scanning"}
  )
  _PLAN_PARAMETER_NAMES: Final[Mapping[str, str]] = MappingProxyType(
      {
          "required_status_checks": "required_check",
          "code_scanning_tools": "required_code_scanning_tool",
      }
  )
  ```

The API names are in `github/repository.yaml:49-60`; the plan names are in
`tests/tf/test_converge.py:53-77`. A plain name match would stop the run on an approved
`required_status_checks` or `code_scanning` change.

### D6. Both apply paths use one backup folder

In `converge`, compute `folder = backup_dir or backup_folder()` before the `verified_plan` branch
and pass `session` and `folder` to `_apply_reviewed_plan(context, verified_plan, actual_sha, session, folder)`.

- In `_apply_reviewed_plan`, after `_show_and_check_counts` and before `apply_checked_plan`, call
  `snapshot_rulesets(...)`. After `apply_checked_plan`, call `check_ruleset_snapshots(...)`, then
  `require_no_drift(context)`.
- In the plain path, after `check_plan` and before `apply_checked_plan`, call
  `snapshot_rulesets(...)`. After `apply_checked_plan`, call `check_ruleset_snapshots(...)` inside
  the `with` block. `require_no_drift` stays after the `with` block.
- The move already uses the same folder (`src/devops_cli/tf/converge.py:805-807`), so the
  snapshots sit beside its backups.
- The check runs before the drift check, because it reports the field that the drift check cannot
  show. When the check passes, the drift check runs as before.

### D7. The dry run lists the GETs without reading the plan

In `plan_converge`, insert these requests around the apply in both branches:

- `PlannedRequest("GET", base, condition="for each repository of the plan that updates a github_repository_ruleset")`
- `PlannedRequest("GET", f"{base}/<ruleset id>", condition="for each github_repository_ruleset with an update action in the plan")`
- After the apply:
  `PlannedRequest("GET", f"{base}/<ruleset id>", condition="after the apply, for each ruleset that the snapshot step read before it")`

The reviewed branch says "in the saved plan" for the first two conditions. The plain branch says
"in the plan". The dry run does not run `tofu show` and does not read the plan file: the no-read
rule (`src/devops_cli/dry_run/requests.py:3`) and the private-root dry-run test
(`tests/tf/test_converge.py:1564-1598`) require it. The condition names the planned ruleset
updates, and the concrete ID comes from the listing at run time.

### D8. New strings

Add to `TfErrorMessages` in `src/devops_cli/lang/en/errors.py`:

```python
converge_ruleset_changed: str = (
    "The apply changed {count} ruleset field(s) that the plan did not change: {fields}. The "
    "command cannot prevent the change; it stopped after the apply. The answer before the apply "
    "is in the backup of each field. Fix the field in the root, or wait for a provider release "
    "that models it, then run the command again."
)
```

Add to `TfMessages` in `src/devops_cli/lang/en/messages.py`:

```python
converge_ruleset_field: str = (
    "{repo} ruleset {name}: {path}: {before} -> {after} (backup: {backup})"
)
```

A value is `json.dumps(value, sort_keys=True)`; an absent value is `"absent"`.

### D9. Tests

Add these tests to `tests/tf/test_converge.py`, all named with `ruleset_snapshot`:

- `test_ruleset_snapshot_reports_a_field_that_the_plan_does_not_change`: the plan updates one
  ruleset; the GET after the apply has `require_extra_approval_for_unattributed_changes` true; the
  run raises `TFConvergeError` that names the repository, `rules.pull_request.parameters.require_extra_approval_for_unattributed_changes`,
  `false`, `true` and the before backup path.
- `test_ruleset_snapshot_accepts_a_field_that_the_plan_changes`: the plan changes
  `required_approving_review_count` from 0 to 1; the after GET has 1; the run completes.
- `test_ruleset_snapshot_maps_the_required_check_alias`: the plan changes
  `required_status_checks.required_check`; the after GET changes the API
  `required_status_checks` parameter; the run completes.
- `test_ruleset_snapshot_ignores_updated_at`: only `updated_at` differs; the run completes.
- `test_ruleset_snapshot_writes_the_before_answer_to_the_backup_folder`: the before file exists
  when the apply call runs.
- `test_ruleset_snapshot_sends_no_get_without_a_ruleset_update`: a plan with no
  `github_repository_ruleset` update makes the fake session record no request.
- `test_ruleset_snapshot_runs_in_the_plain_path`: `converge` with no reviewed plan writes the
  before file and reads the ruleset again after the apply.
- `test_ruleset_snapshot_is_listed_in_the_dry_run`: `plan_converge` returns a GET whose path ends
  in `/rulesets/<id>` and whose condition names `github_repository_ruleset` updates; the fake
  session sent no request.
- `test_ruleset_snapshot_names_the_step_in_the_help`: the module docstring of
  `src/devops_cli/tf/converge.py` and `tf_converge.__doc__` name the ruleset snapshot step.

The test fixture `_ruleset_fields` already gives `name` and `target`; the address gives the
repository. The `RulesetApi` fake holds the ruleset body and answers the listing and the two GETs.
The test that needs a changed after answer mutates the held body between the two GETs, for example
from the `ProcessAnswer.side_effect` of the apply call (`tests/support/fakes/process.py:50-65`).

## Rejected alternatives

- **Read the ruleset history endpoint.** The reproduction of #9822 uses `/rulesets/{id}/history`
  and `/history/{version_id}` to find the change. The history lists versions across all changes,
  and the run would need to find the two versions by time. The two GETs give the two states in one
  compare, with no version lookup.
- **Wait for the provider to model the field.** integrations/terraform-provider-github#3768 and
  #3664 are open (#9822). The run must catch the change now.
- **Compare raw JSON paths.** The plan nests each rule in a block and the API holds a `type` list
  (`tests/tf/test_converge.py:53-70` against `github/repository.yaml:49-60`), so the paths do not
  align.
- **Match by rule type only.** The extra-approval field is under the `pull_request` rule, and the
  acceptance scenario changes `required_approving_review_count` under that same rule. A rule-type
  match would treat the unplanned field as expected. The issue's proposed solution step 6 says
  compare at the same path.
- **Skip each read-only field.** `id`, `node_id`, `created_at` and `_links` do not change between
  the two GETs, so only `updated_at` needs a skip (#9822, proposed solution step 5).
- **Run `tofu show` in the dry run to name the rulesets.** The dry run makes no read
  (`src/devops_cli/dry_run/requests.py:3`), and the private-root dry-run test asserts that no
  OpenTofu command ran (`tests/tf/test_converge.py:1564-1598`). The dry run lists a GET with a
  condition instead.

## Risks / Trade-offs

- The check runs after the apply, so it cannot prevent the change. The backup holds the old value,
  and a person or an agent must fix the field in the root.
- A provider release that models the field can reset the live value on each apply when the module
  does not declare it. The follow-up names #3768 and #3664.
- The alias table can miss a name pair. The run reports the path, so a person adds the entry. The
  tests cover the three known pairs.
- A plan that lacks `repository` and a module key that the helper cannot read stops the run before
  the apply. The error names the address, and no wrong ruleset is read.
- The dry run cannot name the concrete ruleset IDs. It lists the request class and its condition;
  the run names the IDs in its requests.

## Open Questions

- Does the live plan of `tf/github/dan-petty` hold `repository` on the ruleset change, or only the
  module key? The helper reads either. The live shape is unverified in this checkout; the first
  run of the check shows it, and a plan with neither stops with an error that names the address.
- Which provider release models `require_extra_approval_for_unattributed_changes`, and when does
  dan-petty/homelab take it? #3768 and #3664 are open. The follow-up in tasks.md handles it.
