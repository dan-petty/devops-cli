# Design

## Decisions
- Add a dedicated `roadmap-job-grades` group inside `serverFiles.devops_cli_alerting_rules.yml` in `k8s/devops/monitoring/prometheus-rules-values.yaml` before `# BEGIN slo-rules` so Prometheus loads it without `rule_files` changes and Sloth renders leave it untouched.
- Aggregate the 1-minute Loki remote-write series (`devops_cli:job_{attempts:count1m,tokens:sum1m,seconds:sum1m,cost_usd_micros:sum1m,model_calls:sum1m,gh_requests:sum1m}`) over `[6h]`, `[24h]`, and `[7d]` using `sum_over_time(...)` grouped `by (roadmap_job, repo)`.
- Record scored attempts (`infra="false"`) separately from total attempts so `infra="true"` cuts never affect `p`, `first_pass` ratio, or the 30-attempt gate while still counting toward `devops_cli:job_infra_share:ratio<w>`.
- Compute both `devops_cli:job_point_grade:grade<w>` (defined whenever scored attempts `> 0`) and `devops_cli:job_grade:grade<w>` (gated by `>= 30` scored attempts) so callers can observe un-gated point grades (e.g., 22 of 25 = 80) while minimum-attempt enforcement omits series below 30.
- Keep promtool test evaluation intervals at `1h` so 7d multi-window cases stay under `MAX_PROMTOOL_ROUNDS = 1_000`.

## Rejected alternatives
- Adding a separate `rule_files` entry was rejected because `devops_cli_alerting_rules.yml` is already loaded.
- Moving p90/max duration or token quantiles into Prometheus recording rules was rejected because 1-minute bucket sums carry no histogram buckets for quantiles.
