## MODIFIED Requirements

### Requirement: The metric Resource reads the configured instance
The metric Resource SHALL take `service.instance.id` from `OTEL_RESOURCE_ATTRIBUTES` when that variable sets it, and from `<host>-<pid>` (`<platform.node()>-<os.getpid()>`) when it does not.

#### Scenario: A Job pod sets one instance for its workload
- **WHEN** A tracer starts with OTEL_RESOURCE_ATTRIBUTES set to service.instance.id=devops-cli-job.
- **THEN** The metric Resource holds service.instance.id=devops-cli-job.

#### Scenario: A workstation names its host as the instance
- **WHEN** A tracer starts with no OTEL_RESOURCE_ATTRIBUTES on a host with a known name.
- **THEN** The metric Resource equals service.name, service.instance.id set to `<host>-<pid>`, os.type, telemetry.sdk.name and telemetry.sdk.language, and holds no host.name.

#### Scenario: Two CLI processes on one host receive distinct instance IDs
- **WHEN** Two tracers start on the same host with no `OTEL_RESOURCE_ATTRIBUTES` and different process IDs (`os.getpid()`).
- **THEN** Their metric Resources set `service.instance.id` to `<host>-<pid>`, which starts with `<host>-`, differs between the two processes, and holds no `host.name`.

### Requirement: Both CronJob templates name one runner instance
Both CronJob templates SHALL keep `OTEL_RESOURCE_ATTRIBUTES` set to `service.instance.id=devops-cli-job` as a fallback, and every Job created by `RunnerUnit` or `devops k8s run-job` SHALL override `OTEL_RESOURCE_ATTRIBUTES` on every container to `service.instance.id=<job-name>`.

#### Scenario: Each CronJob container names the runner instance
- **WHEN** The runtime test reads the container environment of the two CronJob templates.
- **THEN** Each container sets OTEL_RESOURCE_ATTRIBUTES to service.instance.id=devops-cli-job.

#### Scenario: Two runner Jobs carry distinct instance IDs across every phase container
- **WHEN** `runner_job` builds two `RunnerUnit` Jobs of the same row from a phased runner template.
- **THEN** Every phase container (`prepare`, `agent`, `publish`) sets `OTEL_RESOURCE_ATTRIBUTES` as a plain env value `service.instance.id=<job-name>`, and the two Jobs carry distinct values.

#### Scenario: Two run-job invocations carry distinct instance IDs
- **WHEN** `devops k8s run-job` creates two Jobs from `DEFAULT_TEMPLATE`.
- **THEN** Each Job's container sets `OTEL_RESOURCE_ATTRIBUTES` as a plain env value `service.instance.id=<job-name>`, and the two Jobs carry distinct values.
