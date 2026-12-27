## REMOVED Requirements

### Requirement: A SearXNG update waits for an approval in its own branch
**Reason**: This repository holds no SearXNG image and no Renovate rule for it (#7816).
**Migration**: The base `searxng` of dan-petty/infra pins the image, and Renovate merges its update there with no approval and no branch of its own. An agent runs `devops k8s searxng-check` after the rollout (`docs/CLUSTER.md`).
