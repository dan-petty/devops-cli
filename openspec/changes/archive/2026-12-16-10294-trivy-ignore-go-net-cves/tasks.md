# Tasks

## 1. Ignore entries

- [x] 1.1 Add the five entries to `.trivyignore.yaml` under `vulnerabilities:`.
  - Verification: `$ uv run python -c "import yaml; d = yaml.safe_load(open('.trivyignore.yaml')); assert sorted(e['id'] for e in d['vulnerabilities']) == ['CVE-2026-97044', 'CVE-2026-97047', 'CVE-2026-97048', 'CVE-2026-97049', 'CVE-2026-97053'] and all(str(e['expired_at']) == '2026-12-19' for e in d['vulnerabilities'])"`
- [x] 1.2 Scan the devtools image of the `Dockerfile`, which holds the three binaries, with the ignore file, and count the findings of `gh`, `helm` and `kubectl`. The count is above 0 with the ignore file of `origin/main` and 0 after 1.1. The image holds other tools that the image jobs of CI do not scan, so the command counts the three targets only.
  - Verification: `$ trivy image --config /dev/null --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --ignorefile .trivyignore.yaml --format json --quiet "$(grep -o 'ghcr.io/dan-petty/devtools:[^ ]*' Dockerfile | head -1)" | python3 -c "import json,sys; d=json.load(sys.stdin); n=[v['VulnerabilityID'] for r in d['Results'] if r['Target'] in ('usr/local/bin/gh','usr/local/bin/helm','usr/local/bin/kubectl') for v in r.get('Vulnerabilities') or []]; print(len(n)); sys.exit(1 if n else 0)"`

## 2. Documents

- [x] 2.1 Check the documents and the change.
  - Verification: `$ uv run devops docs check && openspec validate 10294-trivy-ignore-go-net-cves --strict`

## Workflow follow-up

- Pending an agent: on or before 2026-12-19, check the newest releases of `gh`, `helm` and `kubectl` in #10305. Drop the entries when the tools hold the fix, and renew them with new evidence when they do not (`SECURITY.md`, "A Finding with No Fix"). After 14 days in all (2026-12-30), ask the owner.
