# Tasks

## 1. Security exception

- [x] 1.1 Record `KSV-0125` exception for `k8s/devops/crawl4ai/deployment.yaml` in `.trivyignore.yaml`
  - Verification: `$ trivy config --ignorefile .trivyignore.yaml --severity MEDIUM,HIGH,CRITICAL --skip-check-update --skip-dirs .venv --skip-dirs "**/node_modules" --skip-dirs tests/fixtures --format json .`
- [x] 1.2 Verify Trivy config ignore test and CI checks pass
  - Verification: `$ uv run devops ci test tests/security/test_trivy_config_ignore.py`

## 2. Documents

- [x] 2.1 Validate OpenSpec and docs checks
  - Verification: `$ uv run devops ci --check --only lint,format,docs,openspec,k8s`
