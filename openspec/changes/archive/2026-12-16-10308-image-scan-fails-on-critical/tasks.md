# Tasks

## 1. Gate

- [x] 1.1 In `.github/actions/image-scan/action.yml`, make the scan step exit 0 with the SARIF of the HIGH and CRITICAL findings, and add the last step `Fail on a CRITICAL finding` with `--severity CRITICAL` and the `exit-code` input.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- [x] 1.2 Remove the five entries of #10294 from `.trivyignore.yaml`.
  - Verification: `$ ! grep -q "^vulnerabilities:" .trivyignore.yaml`
- [x] 1.3 Prove the gate on the devtools image of the `Dockerfile`. The old gate (`HIGH,CRITICAL`) finds the HIGH findings of `gh`, `helm` and `kubectl`, and the new gate finds none of them. The new gate still finds the CRITICAL findings of the image.
  - Verification: `$ trivy image --config /dev/null --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --ignorefile .trivyignore.yaml --format json --quiet "$(grep -o 'ghcr.io/dan-petty/devtools:[^ ]*' Dockerfile | head -1)" | python3 -c "import json,sys; d=json.load(sys.stdin); v=[(r['Target'],x['Severity']) for r in d['Results'] for x in r.get('Vulnerabilities') or []]; t=('usr/local/bin/gh','usr/local/bin/helm','usr/local/bin/kubectl'); old=[1 for a,s in v if a in t]; new=[1 for a,s in v if a in t and s=='CRITICAL']; crit=[1 for a,s in v if s=='CRITICAL']; print(len(old),len(new),len(crit)); sys.exit(0 if old and not new and crit else 1)"`

## 2. Documents

- [x] 2.1 Name the CRITICAL gate in `SECURITY.md` and `docs/guidelines/production-readiness.md`, and in the specs `ci-image-scan` and `mcp-server-image`.
  - Verification: `$ uv run devops docs check && openspec validate 10308-image-scan-fails-on-critical --strict`

## Workflow follow-up

- Pending an agent: after the merge, read the jobs `Service Image` and `Runner Image` of the next pull request that rebuilds an image. The step `Fail on a CRITICAL finding` runs and passes, and code scanning lists the HIGH findings of the category `trivy-image-service`.
