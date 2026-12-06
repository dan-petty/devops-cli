# Design: #8445

## Overview

Keep both Argo CD and native-cluster behavior accurate in operator documentation (`k8s/README.md` and `docs/CLUSTER.md`) and update remaining OpenSpec requirements outside `openspec/specs/roadmap-stage/` from the removed `k8s/devops/configmap.example.yaml` path to `k8s/devops/configmap.yaml`.

## Trade-offs

- **Choice**: Use `MODIFIED` deltas across all seven non-`roadmap-stage` spec files and archive in the same PR.
- **Alternative**: Leave spec files untouched or split per capability. Rejected because leaving removed filenames breaks spec accuracy and splitting adds unnecessary PR overhead.
