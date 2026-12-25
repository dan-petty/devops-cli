# Design

## Decisions

- **The user is `sweep`.** Only `router` and `sweep` may write `lock:record`, `item` and `items`. `router` is the user of the Service pod, and it also writes the delivery marks, the sentinel, the pause and the old brain kinds. So `sweep` is the narrowest user that exists.
- **`outcome-fit` keeps `agent`.** It reads Loki and opens one draft pull request with `GitHubPullWriter` (`src/devops_cli/roadmap/outcome_fit.py`). It opens no roadmap store.
- **`project-review` keeps `agent`.** Its listing goes through `_ReviewListing.read` (`src/devops_cli/roadmap/project_review/readers.py`), which writes only the snapshot of the review. `test_the_listing_writes_no_key_of_the_roadmap_state` shows it.
- **`grade-check` and `roadmap-usage-errors` keep `agent` while their row mode is `plan`.** Each files an issue through `_file_via_intake` only when the mode is `on` (`run_grade_check`, `run_usage_errors`). Intake then opens the roadmap store and takes the lock. ConfigMap `devops-cli-config` sets `plan` for `usage_errors`. It sets no mode for `grade_check`, and the default is `plan`. When a change of that ConfigMap sets a mode to `on`, the check fails until the template sends `sweep`. The check does not see an override of an environment.
- **The check is a custom check of kube-linter.** `docs/TESTING.md` lets no new test read a committed manifest: an open tool in a hook checks it. The hook `kube-linter` already renders `k8s/devops`, and a CEL expression reads the WorkflowTemplates and the ConfigMap of that render. So the check needs no new hook and no code.
- **The check names the commands that need no write.** Each other command needs `sweep`, so a new job with a read-only user fails until somebody proves that it writes nothing. `roadmap-docs` takes its step from a parameter, so its template needs `sweep` for each step.

## Rejected alternatives

- **Give `agent` the write of the lock and the read model.** Rejected: `agent` holds only `%R~` selectors, and #9700 narrows it to the pause. Four templates stay on a user that writes no key.
- **A new user for the two templates.** Rejected here: a new user changes the ACL template, the Secret and the recorded replies, and a push restarts `valkey-roadmap` and `roadmap-service`. #9700 owns the shape of the users.
- **A pytest test that reads the manifests and the ACL template.** Rejected: `docs/TESTING.md` refuses a new test of this kind. The check in `.kube-linter.yaml` names the users that may write, so a change of the ACL template must also change it.
- **Turn off the read model and the lock for a read-only user.** Rejected: the record lock guards the job record of an issue against a write of another process (ADR 0047), so a run with no lock can lose a mark.

## Open point

The change does not make the split safe to stop. A run that stops between `create_issue` and `add_sub_issue` leaves a part with no link and no record, and the next run files that part again. A run that stops after the link leaves the item half split: the item is a tracker, so the split skips it while the part is open. When the part had no record, a run after its close files it again. The refused lock of `agent` gives this second state each time that it splits an item. A separate issue holds the defect.
