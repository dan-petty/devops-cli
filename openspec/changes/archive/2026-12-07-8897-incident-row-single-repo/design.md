# Design

## Decisions

- Add an optional keyword parameter `include_global_triggers: bool = True` to `run_incident_job`. When `False`, `run_incident_job` skips `fetch_alertmanager_state`, `evaluate_alertmanager_triggers`, and `evaluate_slo_budget_triggers`, while still running `evaluate_required_check_triggers` and `evaluate_revert_commit_triggers` for `repo`.
- In `_run_incident_adapter`, load `settings = load_settings()`, treat `not settings.service.repos or repo == settings.service.repos[0]` as primary, call `run_incident_job(repo, config=settings.roadmap.incident, now=now)` without extra kwargs for the primary repo (preserving existing adapter stub signatures), and pass `include_global_triggers=False` for secondary repositories.
- Configure `roadmap.incident.alertmanager_url: http://prometheus-alertmanager.monitoring.svc.cluster.local:9093` and `mode: "on"` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`.
- Restrict the new egress rule in `k8s/devops/roadmap-service/networkpolicy-egress.yaml` to namespace `monitoring` (`kubernetes.io/metadata.name: monitoring`) and pod label `app.kubernetes.io/name: alertmanager` on TCP `9093`.

## Rejected alternatives

- Skipping `run_incident_job` completely for `repos[1:]` (unlike `redeliver`) would disable per-repository `red_required_check` and `revert_on_main` detection on secondary repositories.
- Adding a separate `incident_repo` setting duplicates `service.repos[0]` already used by `_run_redeliver_adapter` (#7925).
- Adding TCP 9093 egress to `devops-default-perimeter-egress` would widen egress for unrelated pods in namespace `devops`.
