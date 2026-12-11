# Spec Delta

## ADDED Requirements

### Requirement: Split runs cover each repository of the Service
`WorkflowTemplate/roadmap-split` SHALL pass no `--repo`, so each run covers each repository of `service.repos` and `--limit 2` bounds the items of one run over all of them.

#### Scenario: The template arguments validate
- **WHEN** `argo lint --offline k8s/devops/workflowtemplate-roadmap-split.yaml` and `uv run python -c "import yaml, sys; a=yaml.safe_load(open('k8s/devops/workflowtemplate-roadmap-split.yaml'))['spec']['templates'][0]['container']['args']; print(a); sys.exit(0 if '--plan' in a and a[a.index('--limit') + 1] == '2' and '--repo' not in a else 1)"` run
- **THEN** each command exits 0, the args hold `--plan` and `--limit 2`, and they hold no `--repo`
