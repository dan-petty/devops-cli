## MODIFIED Requirements

### Requirement: The admission policy admits a stage Job of the Service with its own rules
The policy `roadmap-service-jobs` SHALL check a Job of the Service whose name starts with `devops-cli-stage-` with the rules of a stage Job, and every other Job with the rules of a runner Job.

#### Scenario: The Job of the template passes
- **WHEN** the policy judges the Job that `build_job` makes from CronJob `roadmap-stage`, with the runner image alone, with a tag, with a digest, or with both.
- **THEN** no rule refuses it.

#### Scenario: A stage Job that breaks one rule
- **WHEN** the stage Job has the Service image, an image that only starts with the name of the runner repository, an `envFrom`, a `secretKeyRef` to a key that the policy does not list, such as the MCP server key or a key of a Secret other than `devops-cli`, `valkey-roadmap-auth` and `devops-jobs-llm-key`, a `fieldRef` or a `configMapKeyRef`, a token mount, another ServiceAccount, `backoffLimit: 2` with no `podFailurePolicy`, a deadline other than 10800, other args than `roadmap stage --repo <owner/name> --job-item <n> --confirm`, a plain environment name that is not in the template or in `stage_job_env`, a token repository other than the repository of `--repo` or none, other resources, or no component label.
- **THEN** one rule refuses it.

#### Scenario: A runner Job with a rule of a stage Job
- **WHEN** a runner Job has `backoffLimit: 2`, the `podFailurePolicy` of a stage Job, or the component label `roadmap-stage`.
- **THEN** one rule refuses it.
