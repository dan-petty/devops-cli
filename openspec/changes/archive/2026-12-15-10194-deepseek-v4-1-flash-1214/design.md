# Design

## Decisions

- Replace `deepseek-v4.1-flash-1017` with `deepseek-v4.1-flash-1214` across active source constants, defaults, built-in hosted prices, cluster ConfigMaps, living specs, documentation, and tests.
- Keep `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` in sync (`tests/k8s/test_k8s_configmap.py`).
- Keep historical records (`CHANGELOG.md`, archived changes, ADR 0019, and dated incident/measurement comments) unchanged so historical facts stay accurate.

## Rejected alternatives

- Keeping `deepseek-v4.1-flash-1017` alongside `deepseek-v4.1-flash-1214` in `CONST_AI_GATEWAY_HOSTED_MODELS` (`src/devops_cli/config/constants.py:3663`) and `_HOSTED_GROUP_PRICES` (`src/devops_cli/ai/spend/pricing.py:105`): rejected because pre-1.0 alpha code keeps no legacy aliases (`CONTRIBUTING.md`, Zero Zombie Code & Legacy Remnants).
