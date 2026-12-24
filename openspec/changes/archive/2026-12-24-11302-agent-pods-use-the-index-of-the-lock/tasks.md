# Tasks

## 1. Let uv of the agent read the index of the lock

- [x] 1.1 Write `test_agent_environment_names_no_package_index` in `tests/roadmap/phases/test_roadmap_phase_agent.py`, with the plain values of the `agent` container of the runner CronJob, and see it fail with `UV_INDEX_URL` and `UV_INSECURE_HOST`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/phases/test_roadmap_phase_agent.py -k names_no_package_index`
- [x] 1.2 Remove the setting `roadmap.implement.python_index_url`, its use in `environment()`, its three tests and its entry in `tests/security/test_config_declarations.py`
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_agent.py tests/security/test_config_declarations.py`
- [x] 1.3 Remove the variable from the runner CronJob and from the admission policy, and remove `k8s/devops/networkpolicy-runner-devpi.yaml`
  - Verification: `$ git grep -niE 'python_index_url|devpi' -- src k8s docs tests openspec/specs` prints nothing
- [x] 1.4 Generate the documents of the settings
  - Verification: `$ uv run devops docs check`
