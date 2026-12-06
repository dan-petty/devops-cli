# Tasks

## 1. Behavior

- [x] 1.1 Show that the 3 findings are real on `origin/main` (the fail side)
  - Verification: `$ trivy config --ignorefile /dev/null --format json -q k8s/devops/cronjob-research-sweep.yaml` (reports KSV-0020, KSV-0021 and KSV-0125 before the change)
- [x] 1.2 Run the manifest as user, group and `fsGroup` 10001
  - Verification: `$ trivy config --ignorefile /dev/null --format json -q k8s/devops/cronjob-research-sweep.yaml` (reports KSV-0125 only after the change)
- [x] 1.3 Drop the entries of KSV-0020 and KSV-0021 and renew the entry of KSV-0125 to 2026-12-13
  - Verification: `$ uv run devops scan report --scanner trivy-config --sarif .data/scan.sarif .` (no result for `cronjob-research-sweep.yaml`)
- [x] 1.4 Run the pod steps as user 10001 with the pod limits
  - Verification: `$ podman run --rm --user 10001:10001 --read-only --cap-drop ALL --tmpfs /tmp --tmpfs /home/devops --tmpfs /work <service image> repos clone <repository URL> --base-dir /work/repos` then `research sweep --root /work/repos/<repository>` (exit 0)
- [x] 1.5 Check the manifest against the schemas and kube-linter
  - Verification: `$ uv run devops k8s validate k8s/devops/cronjob-research-sweep.yaml && uv run devops k8s lint k8s/devops`

- [x] 1.6 Add the requirement for the user of the pod to the `research-sweep` spec
  - Verification: `$ openspec validate research-sweep --strict`

## 2. Documents

- [x] 2.1 Check the documents: none names the user of the sweep pod
  - Verification: `$ uv run devops docs check`
