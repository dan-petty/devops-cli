# Design

## Decisions
- **The setting holds for the classes `critical_alert`, `slo_burn` and `warning_alert`.** A `CIJobTimeOverBudget` alert stays in the first repository: `job_time_decision` of the stage job reads the CI run times of the repository that holds the issue.
- **The search of the new repository comes first.** After a transfer, the search of the old repository can still list the issue for a time.
- **One search of the first repository for each run.** The step reads its alert issues one time and compares each class with that list.
- **The check uses `service.repos`.** It is the list of repositories to which the Service writes. The check ignores letter case, as GitHub does, and sends no request.
- **`--repo` goes before the setting.** A person who names a repository gets the issues there.
- **The later jobs need no change.** Refine, stage and implement read the issue in the repository of their round. `prepare` reads Alertmanager by the name of the alert in the body, and the merged fixes in the clone of that repository.

## Rejected alternatives
- **Set the value in `k8s/devops/configmap.yaml`.** Rejected: `service.repos` is empty there, so the check would stop the step of each environment that manages other repositories. `k8s/README.md` gives the cluster overrides as the home of such a value.
- **Use `env_tree_repo` for the issues.** Rejected: its meaning would change for each environment that sets it for the timeline.
- **Search both repositories for each signal.** Rejected: it doubles the searches, and GitHub limits searches for each minute.
- **Move the open issues in code.** Rejected: a transfer is one command for each issue, and it occurs one time.
