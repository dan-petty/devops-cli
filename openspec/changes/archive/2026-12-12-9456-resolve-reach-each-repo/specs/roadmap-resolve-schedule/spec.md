## MODIFIED Requirements

### Requirement: Resolve runs cover each repository of the Service
`WorkflowTemplate/roadmap-resolve` SHALL pass no `--repo`, so each run covers each repository of `service.repos`, and SHALL give the main container a writable `tmp` volume for the clones. A run SHALL divide the limit over the repositories: it reads them from a start that moves one place for each run of the schedule, and each repository takes at most its share of what remains of the limit, so a repository with many eligible items cannot starve the others.

#### Scenario: The template arguments and the tmp volume validate
- **WHEN** `argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml` and `uv run python -c "import yaml, sys; t=yaml.safe_load(open('k8s/devops/workflowtemplate-roadmap-resolve.yaml'))['spec']['templates'][0]; a=t['container']['args']; m={x['name']: x['mountPath'] for x in t['container']['volumeMounts']}; print(a, m); sys.exit(0 if '--repo' not in a and m.get('tmp')=='/tmp' else 1)"` run
- **THEN** each command exits 0, the args hold no `--repo`, and the `tmp` volume is mounted at `/tmp`

#### Scenario: The limit divides over the repositories
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_resolve.py -k "large_first or in_turn"` runs
- **THEN** the tests pass: with a limit of 5 and two repositories of 5 eligible items each, both repositories are read in one run, and with 3 repositories and a limit of 1, each repository is read over 3 runs
