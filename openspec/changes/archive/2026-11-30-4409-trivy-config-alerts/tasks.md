# Tasks

## 1. Judge the alerts

- [x] 1.1 Add `HEALTHCHECK NONE` to the 4 Dockerfiles that DS-0026 names
  - Verification: `$ uv run devops ci test tests/invariants/test_service_image.py tests/commands/test_devcontainer.py tests/roadmap/implement/test_roadmap_implement_eval_harbor.py`
- [x] 1.2 Add the dated `.trivyignore.yaml` entries for KSV-0013, KSV-0020, KSV-0021, KSV-0125, KSV-01010, KSV-0036 and KSV-0048
  - Verification: `$ uv run devops scan report --scanner trivy-config --fail-on low`

## 2. Checks

- [x] 2.1 Run the static checks and the OpenSpec check
  - Verification: `$ uv run devops ci --check --only lint,format,constructs,swallowed-failures,deps,uv-check,domain,openspec,k8s`
