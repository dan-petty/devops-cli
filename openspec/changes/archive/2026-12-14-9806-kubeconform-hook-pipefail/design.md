# Design: Fail kubeconform hook on render errors or zero resources

## Context

`kubectl kustomize k8s/devops | kubeconform -strict -summary ...` under `dash` masked `kubectl kustomize` failures because `kubeconform` exits 0 on an empty stream.

## Decisions

1. Run the hook under `bash -c` with `set -o pipefail` so any `kubectl kustomize` failure fails the pipeline.
2. Keep the private `TMPDIR` and HUP/INT/TERM/EXIT traps from #9775.
3. Fail closed with exit 1 if the `kubeconform` summary reports 0 resources.
