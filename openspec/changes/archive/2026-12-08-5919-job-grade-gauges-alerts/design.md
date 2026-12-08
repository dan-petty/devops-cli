# Design

## Decisions

1. **Alerts in existing `roadmap-job-grades` group:**
   Place `RoadmapJobGradeDrop`, `RoadmapJobBroken`, `RoadmapJobInfraShare`, and `RoadmapJobResultsMissing` right after the recording rules inside group `roadmap-job-grades` of `k8s/devops/monitoring/prometheus-rules-values.yaml`. Prometheus evaluates recording rules before alerting rules in the same group at one timestamp, so all alerts read fresh values from the same round and execute offline inside the existing `ROADMAP_JOB_GRADES_RULE_TESTS` fixture (`tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml`).
2. **Threshold and cold-start guards:**
   - `RoadmapJobGradeDrop` compares `devops_cli:job_success_wilson_upper:ratio7d < (clamp_max(devops_cli:job_grade:grade7d offset 3d, 90) / 100)` with `devops_cli:job_attempts:sum7d >= 30`. Clamping grade 100 to 90 sets a 0.90 floor so a single failed attempt after a 100% week stays quiet, and grade 0 sets a 0 floor so a previously failing workflow never re-triggers the drop alert.
   - `RoadmapJobBroken` fires at `(devops_cli:job_attempts:sum6h >= 5) and (devops_cli:job_successes:sum6h == 0)`.
   - `RoadmapJobInfraShare` fires at `(devops_cli:job_infra_share:ratio24h > 0.20) and (devops_cli:job_all_attempts:sum24h >= 10)`.
   - `RoadmapJobResultsMissing` fires at `(count(last_over_time(devops_cli:job_attempts:count1m[7d])) > 0 unless count(last_over_time(devops_cli:job_attempts:count1m[3h])) > 0) and (max(up{job="roadmap-service"}) == 1)` so cold-start clusters without Loki 1m series (`dan-petty/homelab#293`) stay silent.
3. **Six gauge/stat panels under `Roadmap Job Success`:**
   Add six Grafana panels (`bargauge` for grade, ratios, infra share, and tokens per success; `stat` for 7-day attempts) right below `Job Success Ratio by Day (7 d)` in row `Roadmap Job Success` of `k8s/devops/dashboards/roadmap-service-telemetry.json` (shifting subsequent panels down cleanly without overlap), each using `{repo=~"$repo"}`, `queryType: "instant"`, legend `{{roadmap_job}} ({{repo}})`, and unique panel IDs `903`-`908`.

## Rejected alternatives

- **Separate Python grading/alerting service:** Rejected because Prometheus recording/alerting rules and Grafana dashboard JSON are already deployed and verified offline by `promtool test rules` (`tests/prometheus/test_k8s_monitoring_alerting.py`) and `devops grafana dashboards lint` (`src/devops_cli/grafana/linter.py`).
- **Loki ruler alerts for job grades:** Rejected because `dan-petty/homelab#293` owns the Loki ruler deployment and `promtool test rules` cannot evaluate LogQL rules (`k8s/devops/monitoring/prometheus-rules-values.yaml:831-835`).
- **Unclamped 1.00 floor on grade 100 in `RoadmapJobGradeDrop`:** Rejected because the grade 100 rule requires 100% first-pass (`docs/roadmap/job-success.md:90`), which would alert on a single failure even when 7-day success remains well above 0.90.
