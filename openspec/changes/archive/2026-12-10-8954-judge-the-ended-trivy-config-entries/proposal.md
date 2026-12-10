# Proposal: #8954

## Why
Nine entries of `.trivyignore.yaml` ended from 2026-12-01 to 2026-12-03. Trivy stops to apply an entry on its end date, so code scanning shows the findings again. The agent limit for these entries is 2026-12-13. #8989 makes `devops scan report` read this file in the `Security Scan` step, so each ended entry would then fail each pull request.

## What Changes
- Delete the 3 KSV-0013 entries. Each image has the tag `set-by-environment`, and `trivy config` reports no KSV-0013.
- Dismiss alerts 1447 (KSV-0036) and 1387, 1435 and 1483 (KSV-01010) as `false positive`, each with the file and the lines as evidence. Delete the ended entries of these two rules.
- Set `runAsUser`, `runAsGroup` and `fsGroup` to 10001 in `cronjob.yaml`, `cronjob-runner.yaml`, `cronjob-stage.yaml`, `cronjob-repos-drift.yaml`, `cronjob-openrouter-reconcile.yaml` and `mcp-server/deployment.yaml`. Narrow the KSV-0020 and KSV-0021 entries to the two workloads that keep 1000.
- Correct the sentences of `SECURITY.md`, `docs/CLUSTER.md` and ADR 0061 that name UID 1000 for these pods.

## Capabilities
- New: `workload-user`.

## Impact
The six pods start as user 10001. The planner run Job (the admission policy `roadmap-service-jobs` needs 1000) and the Service pod (its `local-path` volume ignores `fsGroup`, and its files belong to 1000) keep 1000. Their KSV-0020 and KSV-0021 entries, the KSV-0125 and KSV-0048 entries stay ended until the owner answers the questions of step 4 of #8954.

## Feasibility
`trivy config --ignorefile /dev/null` on `k8s/devops` of `origin/main` reports KSV-0020 and KSV-0021 for 8 files each and no KSV-0013. On the branch it reports them for the 2 files that keep 1000 only. The runner, service and mcp-server images start as `--user 10001:10001 --read-only --cap-drop ALL`, write to `/tmp`, `/home/devops` and `/run/roadmap`, and run `devops --version` and `git config --global`. The mcp-server starts and serves on port 8001.

## Existing Tool Considered
Trivy and `kubectl` cover the check. The change is 18 changed lines in the manifests and an edit of the ignore file.
