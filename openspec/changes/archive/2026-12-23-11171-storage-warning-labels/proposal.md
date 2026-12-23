# Proposal: #11171

## Why
The incident job groups warning alerts by alert name, namespace, and node. `ALLOWED_ALERT_LABELS` in `src/devops_cli/roadmap/incident.py` has no `persistentvolumeclaim`, `resource`, or `mountpoint`, so a storage warning ticket names only one claim or resource and writes no comment for another object under the same class key.

## What Changes
- Add `persistentvolumeclaim` and `resource` to `ALLOWED_ALERT_LABELS` in `src/devops_cli/roadmap/incident.py`.
- Leave `mountpoint` out of `ALLOWED_ALERT_LABELS`, with a comment explaining that `sanitize_public_text` keeps device paths and private paths.
- Keep `_WARNING_CLASS_LABELS` unchanged so the new labels act as object labels and the class key does not change.
- Add tests in `tests/roadmap/test_roadmap_incident.py` for allowlisting, masking/omission of private host names and device paths, two claims in one namespace, and space plus inode warnings on one claim.

## Capabilities
- `incident-warning-objects`: allowlist `persistentvolumeclaim` and `resource` while keeping `mountpoint` out of public alert labels.

## Impact
Storage warning tickets and comments name each claim and resource under the same class key, without publishing device paths or duplicating open tickets.

## Feasibility
Verified against `src/devops_cli/roadmap/incident.py` and `src/devops_cli/security/sanitizer.py`: `sanitize_public_text` only masks private hosts/IPs and secrets; it leaves `/dev/sda1`, `/dev/nvme0n1p1`, `/dev/mapper/vg0-lv0`, and `/var/lib/kubelet/pods/abc/volumes/pv-1` unchanged. Per #11171, `mountpoint` stays out of `ALLOWED_ALERT_LABELS`.

## Existing Tool Considered
No external tool applies: this change updates the label allowlist of the repository's own incident evaluator.
