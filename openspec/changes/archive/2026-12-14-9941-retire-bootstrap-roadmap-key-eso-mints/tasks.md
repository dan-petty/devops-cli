# Tasks

## 1. Behavior

- [x] 1.1 Remove `devops k8s bootstrap-roadmap-key`, its registration and its tests.
  - Verification: `$ uv run devops k8s --help | grep -c bootstrap-roadmap-key` prints 0.
- [x] 1.2 Remove the managed credential `roadmap_service.llm_key` and its declaration in the tests.
  - Verification: `$ uv run pytest -q tests/security/test_config_declarations.py`

## 2. Documents

- [x] 2.1 Tell the source of the key in k8s/README.md (Cluster Secrets) and in docs/CLUSTER.md. Generate the command and variable references again.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the merge, delete the old key with the alias `roadmap-service` from the gateway (`POST /key/delete` with `key_aliases`). Then delete keyring entry `roadmap_service_llm_key`. First confirm with `GET /key/info` that the live key of `devops/roadmap-service-llm-key` has no alias. Print 0 characters of a key. Limit: 1 delete request. A second agent checks the roadmap Service log for HTTP 401 or 403 from the gateway for 1 hour. It posts the result on #9941.
- dan-petty/homelab#1461: a check that the generator list holds each chat model of the Service configuration. The issue also adds the step that gives the live key a new model.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
