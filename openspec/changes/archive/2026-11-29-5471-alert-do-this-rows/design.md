# Design

## Decisions
- **Dedicated `Do this` column in `k8s/README.md`**: Match `docs/CLUSTER.md` (`### Alerts`) by using `| Alert | Fires when | For | Severity | Do this |` under `## Alerting`, separating trigger conditions (`Fires when`) from operator actions (`Do this`).
- **Rule-to-doc coverage via existing table parser**: Reuse `markdown-it-py` table extraction in `tests/prometheus/test_k8s_monitoring_alerting.py` to read both `k8s/README.md` (`## Alerting`) and `docs/CLUSTER.md` (`### Alerts`), verifying:
  1. Each alert table header ends with `Do this` and each row has a non-empty `Do this` cell (not empty or `—`).
  2. Every alert rule in `k8s/devops/monitoring/prometheus-rules-values.yaml` is listed in the `Alert` column of at least one alert table row with a non-empty `Do this` cell (per `docs/guidelines/sre.md` rule SRE3).
- **Deterministic failure check**: Factor a pure helper returning missing or empty-step alert names so pytest can prove both that committed rules pass and that adding an alert rule without a `Do this` row fails naming that alert.

## Rejected alternatives
- **Duplicating all 26 `docs/CLUSTER.md` roadmap-service/Crawl4AI rows inline in `k8s/README.md`**: Rule SRE3 explicitly puts rows in the document that owns the rule group (`docs/CLUSTER.md` for `roadmap-service*` and `crawl4ai`, `k8s/README.md` for product rules documented there). Duplicating every detail in two tables drifts over time.
- **Asserting Alertmanager route config from removed environment YAML**: Environment Alertmanager config moved to `dan-petty/homelab` (`dan-petty/homelab#300`).
