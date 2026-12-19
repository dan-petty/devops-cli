## ADDED Requirements

### Requirement: A task on the local model sets no window above its tier
A task of the committed ConfigMaps that names `local/qwen3.8:27b` SHALL set no `context_window` above 262,144 tokens, the window of the gateway tiers of that model. The sandbox ConfigMap SHALL hold the same tasks as the base ConfigMap.

#### Scenario: A window above the tier
- **WHEN** The test `test_a_task_on_the_local_model_sets_no_window_above_its_tier` in `tests/k8s/test_k8s_configmap.py` reads each committed ConfigMap with a task on the local model that sets a window of 300,000 tokens
- **THEN** the test fails and names the task

#### Scenario: The alternatives task on the local model
- **WHEN** The test `test_the_sandbox_config_is_the_base_config_without_its_credentials` in `tests/k8s/test_k8s_configmap.py` compares the two committed ConfigMaps after the task `alternatives` names `local/qwen3.8:27b`
- **THEN** the sandbox config equals the base config without its credentials
