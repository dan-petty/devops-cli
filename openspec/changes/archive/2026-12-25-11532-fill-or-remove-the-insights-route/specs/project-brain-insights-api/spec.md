# Spec Delta

## REMOVED Requirements

### Requirement: Insights API route
**Reason**: No code writes the hash `roadmap:v1:brain-insight-public:<owner>/<name>` that the route reads (#11532): `git grep -n publish_public_insights origin/main -- src` prints no line, and `git grep -n brain-insight-public origin/main -- src` prints only the key helper and the reader. The route answered an empty list for each repository. Its only client, the `Project insights` panel of `k8s/devops/dashboards/roadmap-pipeline.json`, leaves in the same change.
**Migration**: None. The route is cluster-private, no command or document names it, and the panel that read it leaves in the same change.

## MODIFIED Requirements

### Requirement: Roadmap pipeline Project brain row
`k8s/devops/dashboards/roadmap-pipeline.json` SHALL contain a collapsed `Project brain` row with task runs by result, time since last task success, and Loki `audit_change` logs using `${loki_datasource}`.

#### Scenario: Dashboard lint passes
- **WHEN** `devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json` runs
- **THEN** it reports 0 errors
