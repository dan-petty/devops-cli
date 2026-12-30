# Design: #12179

## Decisions
- **The deployment names the release, not the version of the pod.** The pod of the CronJob takes the image of the newest release. A release that is replaced at minute 35 still ran its window, and its deployment still names it.
- **Each query reads the end of the window.** The `time` parameter of Prometheus and Loki makes a second run give the same answer, so the step keeps no state of its own. The line in the release and the issue are the record.
- **No data is a result of its own.** `devops argo rollouts analyze` read an absent metric as a failure and stopped a rollout, and it was removed (#11306, #11479). Here an absent series gives `no_data`: no pass, and an issue that says so.
- **The error limit has no default.** The normal count of error lines in 30 minutes is not measured yet. Without a limit, the check gives the count, and mode `on` stops with an error.
- **An issue holds no repository name.** `roadmap.incident.issue_repo` can be unset, and then the issue goes to the public repository. The sweep check gives a count of repositories only.

## Rejected alternatives
- **A check that stops or reverts a release.** The owner chose on 2026-12-30 to mark a release only. RL4 of `docs/SERVICE_PATTERNS.md` also says not to hold releases back.
- **A row of the Service.** An outage of the Service also stops its rows: in #9468 the rows of the failed release did not run. ADR 0069 moved the incident step out of the Service for this reason.
- **A CronWorkflow.** The step is one container with no phases, as `roadmap-incident` is, and a CronJob needs no controller but that of Kubernetes.
- **The live digests of the cluster** (`src/devops_cli/roadmap/release_roll.py`). They need a Role and one registry read for each tag. `kube_pod_container_info` holds the image of each container in Prometheus.
