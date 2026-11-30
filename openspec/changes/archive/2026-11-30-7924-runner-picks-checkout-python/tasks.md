# Tasks

## 1. Runner image

- [x] 1.1 Add the check to stage `runner-smoke` of `smoke.Dockerfile` that bootstraps a project that requires Python 3.15. It fails on the runner image of `main`.
  - Verification: `$ docker build -t devops-cli-runner:local --target runner .`
  - Verification: `$ docker build -f smoke.Dockerfile --target runner-smoke .`
- [x] 1.2 Remove `UV_PYTHON` from stage `runner-deps` of the `Dockerfile`, name the Python of the image venv with `uv venv --python`, and remove the variable from stage `uv-seed-smoke`.
  - Verification: `$ uv run devops ci --check --only hadolint`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md` and the docstrings of `runner_tools.py` and `implement_shell.py`.
  - Verification: `$ uv run devops ci --check --only docs`

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
