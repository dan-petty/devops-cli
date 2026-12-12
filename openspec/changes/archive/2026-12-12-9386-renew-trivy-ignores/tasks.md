# Tasks

## 1. Ignore data

- [x] 1.1 Set `expired_at` of the KSV-0020, KSV-0021, KSV-0048 and KSV-0125 entries of `.trivyignore.yaml` to 2027-03-12, keep their `id` and `paths`, and add `owner decision 2026-12-12 on #9386: renew to 2027-03-12` to each `statement` in single quotes
  - Verification: `$ uv run python -c "import yaml; print(yaml.safe_load(open('.trivyignore.yaml')))"`
- [x] 1.2 Check that the scan hides the 5 findings of KSV-0020, KSV-0021 and KSV-0048 and changes no other finding: run `trivy config .` from the root with the flags of `TrivyConfigScanner` and `--ignorefile .trivyignore.yaml` on `origin/main` and on the branch, and compare the findings
  - Verification: `$ uv run devops scan report --scanner trivy --scanner trivy-config --format json`

## Workflow follow-up

- Pending an agent: after the first scan of `main` that holds the change, run `uv run devops gh api 'repos/dan-petty/devops-cli/code-scanning/alerts?state=open&tool_name=Trivy-config&per_page=100'`. The review agent posts in one comment on #9386 that alerts 1449 and 1470 to 1473 are closed, and that no open alert names KSV-0020, KSV-0021, KSV-0048 or KSV-0125 for the 4 files of the entries.
