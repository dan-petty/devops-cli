# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Add failing tests: in `tests/commands/k8s/test_k8s.py`, which renders pass through the destination build, and in `tests/gate/k8s_checks/destination_namespace.py`, the objects of a path build with the real `kubectl`
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_k8s.py`
  - Verification: `$ uv run devops ci --check --only k8s`
- [x] 1.2 Build each Kustomize build of a path source in the namespace that the destination names, and give no render a namespace when it names none
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_k8s.py tests/k8s/test_empty_environment_tree.py tests/k8s/test_app_render.py tests/k8s/test_image_pins.py`
  - Verification: `$ uv run devops ci --check --only k8s`

## 2. Documents

Kind: other.

- [x] 2.1 Update the docstring of `devops k8s lint` and regenerate the documents with `devops docs generate`, name the new check in `docs/TESTING.md`, and correct the design of #7889
  - Verification: `$ uv run devops ci docs`
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).

## Workflow follow-up

- A path folder with no kustomization gets no destination namespace: #7899.
