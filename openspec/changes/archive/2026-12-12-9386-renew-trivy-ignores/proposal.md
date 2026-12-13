# Proposal: #9386

## Why
#9386 asks the owner for one answer for each of the open `trivy config` findings of `.trivyignore.yaml`. The entries of KSV-0020, KSV-0021 and KSV-0048 ended on 2026-12-03, so Trivy applies them no more. The scan reports 5 findings again, and code scanning shows alerts 1449 and 1470 to 1473. The KSV-0125 entry of the `docker.io` image of `browser-relay` ends on 2026-12-14. The agent limit of 14 days ends on 2026-12-13, so an agent cannot renew these entries. On 2026-12-12 the owner renewed the 4 entries to 2027-03-12, and an agent recorded the decision in #9386. The earlier answer for the `ghcr.io` images of KSV-0125 stays as #9566 delivered it.

## What Changes
- Set `expired_at` of the 4 entries of `.trivyignore.yaml` to 2027-03-12: KSV-0020 and KSV-0021 of `k8s/devops/roadmap-service/cronjob-planner-run.yaml` and `k8s/devops/roadmap-service/deployment.yaml`, KSV-0048 of `k8s/devops/roadmap-service/role.yaml` and KSV-0125 of `k8s/devops/browser-relay/deployment.yaml`. The `id` and the `paths` of each entry do not change.
- Add the owner decision to each `statement`: `owner decision 2026-12-12 on #9386: renew to 2027-03-12`. `SECURITY.md` asks for this text when the owner sets a date past the agent limit.
- Put each `statement` in single quotes. YAML reads ` #` in a plain scalar as the start of a comment, and `: ` as a key. Without the quotes, Trivy and `devops scan report` read only the text before ` #9386`. The old KSV-0125 statement already lost the text after `(#4409,` for the same cause.
- The scan result of 3 manifests changes, so the change carries a delta of `trivy-config-alerts`.

The change fits one pull request.

## Capabilities
- `trivy-config-alerts`: ADDED requirements "An ignore entry past the agent limit names the owner decision" and "The renewed entries end on the owner date".

## Impact
- `trivy config` from the root, `devops scan report` and the `Security Scan` step of CI hide the 5 findings of KSV-0020, KSV-0021 and KSV-0048 until 2027-03-12. Code scanning closes alerts 1449 and 1470 to 1473 at the next scan of `main`.
- The KSV-0125 finding of `browser-relay` stays hidden until 2027-03-12.
- `devops scan report` with the scanner `trivy` lists no entry under `Ignore entries ending soon` and exits 0 until 2027-03-09.
- No other finding changes. KSV-0036 of `roadmap-service/deployment.yaml` and the 3 KSV-01010 findings stay.

## Feasibility
- The owner decision is in the comment of 2026-12-12 on #9386. It names the 4 entries, their paths and the date 2027-03-12.
- Trivy 0.77.0 (`trivy --version`) ran `trivy config .` from the root, with the flags of `TrivyConfigScanner` and `--ignorefile .trivyignore.yaml`. On `origin/main` it reports 9 findings, with KSV-0020 and KSV-0021 for 2 files each and KSV-0048 for `role.yaml`. On the branch it reports 4 findings: KSV-0036 and 3 KSV-01010. With `--ignorefile /dev/null` it reports 10 findings, with KSV-0125 for `browser-relay/deployment.yaml`.
- `uv run devops scan report --scanner trivy --scanner trivy-config --format json` exits 1 on `origin/main`, and `expiring_ignores` holds the 3 ended entries and KSV-0125. On the branch it exits 0, `expiring_ignores` is empty, and the findings differ only by the 5 findings above.
- `yaml.safe_load` of the old file gives the KSV-0125 statement as text that ends with `(#4409,`. With the quotes, each statement holds the full text.

## Existing Tool Considered
Trivy, the scanner that the repository already uses, covers the need with its ignore file and the field `expired_at`. The change edits data and builds no code. Build cost: none. The change deletes no internal code.
