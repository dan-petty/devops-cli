# Proposal: File a P2 ticket issue for each warning alert (#8872)

## Why
SRE rule SRE4 treats warning alerts as tickets, and the owner decision of 2026-11-13 makes the incident step the single issue writer. The incident step currently emits no signal for plain warning alerts, logs no planned signals in `plan` mode, and leaves `roadmap.incident.env_tree_repo` unset in the cluster ConfigMap.

## What Changes
- Add `roadmap.incident.triggers.warning_alert_minutes` (default 15.0) and the `warning_alert` trigger class for unsilenced warning alerts (excluding `Watchdog`).
- File warning tickets with P2 labels (`type/bug`, `scope/monitoring`, `status/new`, `priority/p2-medium`), no assignee, and no repeat comments while open.
- Log one INFO line per planned signal in `plan` mode with class and key.
- Set `roadmap.incident.env_tree_repo: dan-petty/homelab` in `k8s/devops/configmap.yaml` and update the SRE guideline routing bullet.
