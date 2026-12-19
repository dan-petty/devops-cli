# Design

## Decisions
The caller reads the environment of the process, not a marker that the parent sets. Kubernetes sets `KUBERNETES_SERVICE_HOST` in each pod, and each child process inherits it, also with `isolate_env=False`. The order is `mcp`, `agent`, `service`, `ci`, `person`: an agent marker names the tool more exactly, so the series of agents stay as they are.

## Rejected alternatives
A new variable that the Service sets for each job: it needs a change in each job manifest, and a child can lose it. A rule in the metric code for the job name: it is a special case, not a fix at the cause.
