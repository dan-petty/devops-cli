## MODIFIED Requirements

### Requirement: Service test stage installs dev dependencies and test tools from devtools
`Dockerfile` SHALL define a `service-test` stage `FROM service` that installs `/lock/dev.txt` into `/app/.venv` with `uv pip install --require-hashes --no-deps` and copies `promtool` and `kubectl` from the `devtools` stage, while the shipped `service` stage keeps no pytest and `.github/workflows/publish.yml` never builds `service-test`.

#### Scenario: Isolated python finds pytest in service-test stage
- **WHEN** `/app/.venv/bin/python -I -c 'import pytest'` runs in the `service-test` image
- **THEN** it exits 0 without `PYTHONPATH`
