# Tasks

## Criteria

- A test: a child of `run_subprocess` with `private_tmpdir=True` gets a `TMPDIR` folder that does not exist after the call, for a normal exit, a non-zero exit and a timeout.
- A test: `stop_children()` removes the `TMPDIR` folder of a recorded child that it stops.
- A test: a dry run of `run_subprocess` with `private_tmpdir=True` makes no folder.
- A test: the `kubectl kustomize` build of `build_manifest_path` runs with `private_tmpdir=True`.
- A test: `devops kustomize build`, `devops kustomize diff` and `devops kustomize apply` run their child with `private_tmpdir=True`.
- A test: the `kubectl apply -k` and `kubectl delete -k` calls of `deploy-stack` and `teardown-stack` run with `private_tmpdir=True`.
- A test: the direct tool executor runs each tool with `private_tmpdir=True`, and the sandbox executor does not.
- The entry of the hook `kubeconform` makes a `mktemp -d` folder, sets `TMPDIR` to it, removes it with a `trap` on EXIT, and exits with 129, 130 and 143 on HUP, INT and TERM.
- Command proof in the pull request: run the hook command, stop it with SIGTERM after 2 s, and `find /tmp -maxdepth 1 -name 'kustomize-*' -newer <marker file>` gives 0 lines.
- Command proof in the pull request: `uv run devops k8s lint k8s/devops` adds no `kustomize-*` folder to the temporary folder.

## 1. The process runner gives a child a private TMPDIR

Kind: behavior.

- [x] 1.1 Add the failing tests to `tests/core/test_process_contract.py`. Through `popen_answering`, an answer makes `kustomize-1` in the `TMPDIR` of the child and exits 0, exits 3 or raises `TimeoutExpired`. The `TMPDIR` is a folder with the prefix `CONST_CHILD_TMPDIR_PREFIX` in `tmp_path`. The offline keys of the caller `env` reach the child, and the folder does not exist after the call. A dry run makes no folder. A worker call whose answer blocks loses its folder when `stop_children()` returns. A fresh interpreter with `install_sigterm_export()` runs a `sh` child with `private_tmpdir=True`, and SIGTERM ends it with `-SIGTERM` and no folder. `ProcessFake` records `private_tmpdir`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/core/test_process_contract.py`
- [x] 1.2 Add `CONST_CHILD_TMPDIR_PREFIX` to `src/devops_cli/config/constants.py`. In `src/devops_cli/core/process.py`, add `private_tmpdir` to `run_subprocess`, to the `ProcessRunner` protocol and to `DefaultProcessRunner.run`. After the dry-run branch, `run` makes the folder with `tempfile.TemporaryDirectory`, records it and sets `TMPDIR` on top of the caller `env`. It removes the folder and its record when the call ends. `_stop_recorded_children` removes each recorded folder after its stop. In `tests/support/fakes/process.py`, add `private_tmpdir` to `ProcessCall` and record it in `ProcessFake.run`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/core/test_process_contract.py tests/core/test_subprocess_env_boundary.py tests/telemetry/test_sigterm_export.py`

## 2. The children that clone remote bases pass the option

Kind: behavior.

- [x] 2.1 Add the failing tests. `tests/k8s/test_k8s_template.py`: the `kubectl kustomize` call of `build_manifest_path` has `private_tmpdir=True`. `tests/commands/test_kustomize.py`: the children of `devops kustomize build`, `diff` and `apply` have it. `tests/commands/k8s/test_k8s.py`: each `kubectl apply -k` and `kubectl delete -k` call of `deploy-stack` and `teardown-stack` has it. `tests/security/test_scanner_tool_executor.py`: the direct executor call has it and the sandbox executor call does not.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/k8s/test_k8s_template.py tests/commands/test_kustomize.py tests/commands/k8s/test_k8s.py tests/security/test_scanner_tool_executor.py`
- [x] 2.2 Pass `private_tmpdir=True` in `_build_kustomize_dir` of `src/devops_cli/k8s/template.py`, in `build`, `diff` and `apply` of `src/devops_cli/commands/kustomize.py`, in `_start` of `src/devops_cli/security/tool_executor.py` for the direct executor, and through a new `private_tmpdir` parameter of `_run_cmd` (`src/devops_cli/commands/k8s/cluster_runtime.py`) for the `-k` calls of `src/devops_cli/commands/k8s/stack_lifecycle.py`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/k8s tests/commands/test_kustomize.py tests/commands/k8s tests/security tests/sandbox tests/ai/test_tool_executor_contract.py tests/github/onboard`

## 3. The hook kubeconform removes its folder

Kind: other.

- [x] 3.1 Change the entry of the hook `kubeconform` in `.pre-commit-config.yaml`: make `d=$(mktemp -d)`, set `trap 'rm -rf "$d"' EXIT`, `trap 'exit 129' HUP`, `trap 'exit 130' INT` and `trap 'exit 143' TERM`, and run `TMPDIR="$d" kubectl kustomize k8s/devops`.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 4. The architecture document names the private TMPDIR

Kind: other.

- [x] 4.1 Add a bullet "Private TMPDIR" to section 3 of `ARCHITECTURE.md`. It names the option, the prefix, the removal at the end of the call and at the stop, and the children that use it.
  - Verification: `$ git grep -n -F "private_tmpdir" ARCHITECTURE.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- The hook `kubeconform` passes when the render of `k8s/devops` fails. That is no part of this change: #9806.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
