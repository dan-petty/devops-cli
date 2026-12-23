# Proposal: #11172

## Why
The sweep cannot write in its home folder (#11172). Its root file system is read-only, and it mounts only `/tmp` and `/home/devops/.data`. The onboarding row runs `copier`, which writes its cache in `/home/devops/.cache`. So the row renders no template, and the onboarding issue of nine repositories holds `OSError: [Errno 30] Read-only file system: '/home/devops/.cache'`.

## What Changes
WorkflowTemplate `roadmap-sweep` mounts the `emptyDir` volume `user-home` at `/home/devops`. Volume claim `roadmap-service-home` stays at `/home/devops/.data`.

## Capabilities
- `roadmap-service-deployment`: the sweep has a writable home folder.

## Impact
The onboarding row reads its rows again and updates or closes its issues. The volume lives as long as the pod, so the claim holds no cache. The change fits one pull request.

## Feasibility
- `_render` in `src/devops_cli/github/onboard/baseline.py` starts `copier` with the environment of the process, so its cache is in the home folder.
- `k8s/devops/roadmap-service/deployment.yaml` and `k8s/devops/cronjob-repos-drift.yaml` mount an `emptyDir` volume at `/home/devops`. The sweep is the only template that runs the onboarding row without one.

## Existing Tool Considered
Kubernetes `emptyDir` is the standard volume for this need, and each other template with a home folder uses it.
