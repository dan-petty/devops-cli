# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/commands/k8s/test_k8s.py` for the destination namespace of a chart render and for `--no-charts`
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_k8s.py`
- [x] 1.2 Give each chart render of the tree its destination namespace in `write_application_renders`, add `--charts/--no-charts` to `devops k8s lint`, and name each chart source that it leaves out
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_k8s.py tests/k8s/test_empty_environment_tree.py tests/k8s/test_app_render.py tests/k8s/test_image_pins.py`

## 2. Documents

- [x] 2.1 Update the help and the docstring of `devops k8s lint`, then regenerate the documents with `devops docs generate`
  - Verification: `$ uv run devops ci docs`
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
