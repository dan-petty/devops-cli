# Proposal: #8859

## Why
`.trivyignore.yaml` holds 3 entries for the research sweep CronJob (KSV-0020, KSV-0021, KSV-0125) that end on 2026-12-10. `devops scan report` exits 1 on the day before an entry ends, so the `Static Analysis` job fails on each open pull request from 2026-12-09. The roadmap Service jobs that open pull requests wait on that check. Two of the three findings have a fix in the manifest.

## What Changes
- `k8s/devops/cronjob-research-sweep.yaml` runs as user, group and `fsGroup` 10001 in place of 1000.
- `.trivyignore.yaml` loses the entries of KSV-0020 and KSV-0021 for the manifest.
- The entry of KSV-0125 for the manifest ends on 2026-12-13 and names #8859. It is the third 3-day period of the entry (first date 2026-12-04, 14-day limit 2026-12-18).

## Capabilities
### Modified Capabilities
- `research-sweep`: a requirement for the user of the CronJob pod (user, group and `fsGroup` 10001).

## Impact
The sweep pod runs as user 10001. Its files stay readable and its write paths stay writable (see the design). No other manifest changes, and no other ignore entry changes.

## Feasibility
- `trivy config --ignorefile /dev/null k8s/devops/cronjob-research-sweep.yaml` on `origin/main` reports KSV-0020 (LOW), KSV-0021 (LOW) and KSV-0125 (MEDIUM), so the 3 findings are real.
- The service image runs `devops repos clone` and `devops research sweep` as user 10001 with a read-only root and no capability (see the tasks).

## Existing Tool Considered
Trivy and kube-linter, which the repository runs already: `trivy config` proves the findings, `devops k8s lint` and `devops k8s validate` check the manifest. No new tool and no new code.
