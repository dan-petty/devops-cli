# Tasks

## 1. Behavior

Kind: data.

- [x] 1.1 Install `tini` in the runner image, start `devops` under it, and add the orphan check to the runner smoke checks.
  - Verification: `$ docker run --rm --entrypoint tini devops-cli-runner:local -- sh -c '(sleep 0.2 &); sleep 1; ! grep -ls "^State:[[:space:]]*Z" /proc/[0-9]*/status'`

## 2. Documents

- [x] 2.1 Name the init of the runner containers in `docs/CLUSTER.md`.
  - Verification: `$ uv run devops ci docs`
