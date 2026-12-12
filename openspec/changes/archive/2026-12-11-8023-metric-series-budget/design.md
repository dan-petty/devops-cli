# Design: Hold Metric Series to a Measured Budget (#8023)

## Decisions

- **Keep `class` and `repo` on `devops_cli_service_implement_failures_total`**: Removing `size_bucket` and `item_class` lowers primed sets from 11,880 to 216 for 9 repositories while preserving `size_bucket` and `item_class` on `devops_cli_service_implement_jobs_total` and `stage.size` in job records.
- **Disable `_created` series at Service startup**: Call `prometheus_client.disable_created_metrics()` in `_prepare_service_startup()` before counter priming and `/metrics` serving.
- **Keep per-pod and per-process `service.instance.id`**: Concurrent writers sharing one `service.instance.id` drop delta points in the OpenTelemetry collector, so each pod and CLI process keeps a unique `service.instance.id`.
- **Enforce with unit test + Prometheus alert**: A unit test blocks regressions above 2,000 primed label sets per counter for 9 repositories; `DevopsCliMetricSeriesOverBudget` alerts on `max(scrape_samples_scraped{job="roadmap-service"}) > 8000` for `30m` without failing scrapes (unlike `sample_limit`).
- **Record ADR 0021 updates in Status History only**: Keep the ADR 0021 body and its `body-hash` unchanged.
