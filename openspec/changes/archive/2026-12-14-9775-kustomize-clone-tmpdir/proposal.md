# Proposal: #9775

## Why

Remote kustomize bases leave clones in the shared temporary folder (#9775). `k8s/devops/valkey-roadmap/kustomization.yaml:22-26` names 4 remote refs to `https://github.com/dan-petty/infra`, and each build that reads them clones the repository into `$TMPDIR/kustomize-<n>`, once for each ref. There are two causes of a leak:

- kube-linter 0.8.3 leaks on every normal run. It builds a kustomization through `k8s-manifests-lib`, whose union file system refuses `RemoveAll` (`unionfs.go:48-49`). Each `devops k8s lint k8s/devops`, which the hook `kube-linter` of each `make lint` runs, leaves 4 complete clones of 7.3 MB.
- A build that a signal stops keeps the clone of the ref that it reads. Kustomize removes each clone before it clones the next ref, but it has no signal handler, so a stop skips its cleanup.

On 2026-12-13 the devcontainer disk was full: `/tmp` held 9,170 such folders (176.7 GB). After a cleanup, 40 new clones came in about 3 hours, in 10 groups of 4.

## What Changes

- `run_subprocess` and the `ProcessRunner` protocol get the option `private_tmpdir`. The default runner then makes a folder with the prefix `CONST_CHILD_TMPDIR_PREFIX` in the temporary folder of the process, just before a real child start. The child gets `TMPDIR` set to that folder. The runner removes the folder when the call ends: after a normal exit, a non-zero exit, a timeout, a Ctrl+C or another error. A dry-run plan makes no folder.
- The stop of the recorded children (`stop_children`, which `SigtermExport` calls) removes each private folder of a call that has not ended, after it stops the children. So when every recorded child ends in the stop grace, a SIGTERM of devops-cli removes the folders. When a child outlives the grace, the folders stay (#9816).
- These children run with `private_tmpdir=True`: the `kubectl kustomize` build of `build_manifest_path` and `render_manifest_path` (`k8s/template.py`), `kustomize build`, `kubectl diff -k` and `kubectl apply -k` of `devops kustomize`, the `kubectl apply -k` and `kubectl delete -k` calls of `deploy-stack` and `teardown-stack` (through `_run_cmd` of `commands/k8s/cluster_runtime.py`), and each tool of the direct tool executor (`security/tool_executor.py`). The sandbox executor keeps the `TMPDIR` of its sandbox, which is on its own tmpfs.
- The hook `kubeconform` of `.pre-commit-config.yaml` runs `kubectl kustomize k8s/devops` with `TMPDIR` set to a `mktemp -d` folder. A trap removes the folder on EXIT. Each signal trap exits with 129, 130 or 143, so a stopped hook fails and removes its folder.
- `ProcessFake` records `private_tmpdir` in each `ProcessCall`.
- `ARCHITECTURE.md` names the private `TMPDIR` of a child in its subprocess section.
- The change alters what a child of devops-cli gets and what the process runner removes, so it carries a spec delta for `subprocess-environment`.

## Criteria

These are the acceptance criteria of #9775. The tasks and tests below map each one.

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

## Capabilities

- `subprocess-environment`: ADDED requirements for the private `TMPDIR` of a child, its removal by the stop of the recorded children, and the children that get it.

## Impact

- Code: `src/devops_cli/core/process.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/k8s/template.py`, `src/devops_cli/commands/kustomize.py`, `src/devops_cli/commands/k8s/cluster_runtime.py`, `src/devops_cli/commands/k8s/stack_lifecycle.py`, `src/devops_cli/security/tool_executor.py`, `tests/support/fakes/process.py`.
- Tests: `tests/core/test_process_contract.py`, `tests/k8s/test_k8s_template.py`, `tests/commands/test_kustomize.py`, `tests/commands/k8s/test_k8s.py`, `tests/commands/k8s/test_k8s_devops_stack.py`, the tests of the tool executors.
- Configuration: the hook `kubeconform` of `.pre-commit-config.yaml`. The file is in `_skip_if_exists` of the Copier template, so the template does not write it again.
- Documents: `ARCHITECTURE.md`.
- A child with `private_tmpdir=True` can no longer leave a file in the shared temporary folder for a later run. No caller reads such a file: each site captures the output of the child or writes to a path that the user gives. `kubectl diff -k` keeps its `LIVE-<n>` and `MERGED-<n>` folders only while it runs.
- A SIGKILL or a SIGHUP of devops-cli still leaves its private folders. So does a SIGTERM when a child outlives the stop grace (#9816). Their prefix names devops-cli as the owner.
- The change fits one pull request.

## Feasibility

- Go `os.MkdirTemp("", ...)` uses `os.TempDir()`, which returns `$TMPDIR` on Unix when it is set (`os/file_unix.go`). Kustomize makes each clone with `os.MkdirTemp("", "kustomize-")` (`kyaml/filesys/confirmeddir.go:20` at `api/v0.21.1`). kubectl v1.37.4 has that version. With `TMPDIR=<folder>`, strace of kubectl, kustomize v5.8.3 and kube-linter 0.8.3 shows each clone in that folder and no path under `/tmp`.
- `TMPDIR=<folder> kube-linter lint k8s/devops/valkey-roadmap` exited 0 and left 4 folders `kustomize-<n>` of 7.3 MB in `<folder>`. `TMPDIR=<folder> kubectl kustomize k8s/devops/valkey-roadmap` with SIGTERM after 2 s exited 143 and left 1 folder.
- `TMPDIR` is in `DEFAULT_ALLOWED_ENV_VARS` (`core/process.py:107`), and no pattern of `CONST_CODE_LOADING_ENV_PATTERNS` matches it, so `build_subprocess_env` takes it from a caller.
- `SigtermExport` stops the recorded children on a daemon thread, and waits for it for the stop grace. Then it sends SIGTERM again with the default action (`telemetry/sigterm_export.py:237-275`). A removal at the end of that stop runs before the process ends when each child ends in the grace (#9816). A Python `with` block does not, which is why the stop removes the folders.

## Existing Tool Considered

- `tempfile.TemporaryDirectory` of the standard library makes and removes each folder. It resets the permissions of read-only entries, such as the objects of a git clone, before it removes them.
- `kustomize localize` (alpha in kustomize v5.8.3, not in kubectl) copies remote bases into a folder. Rejected: ADR 0032 keeps one copy of each base in `dan-petty/infra`, which consumers pin by `?ref=`. kube-linter would still clone the refs of a target that is not localized.
- No kustomize or git option and no `KUSTOMIZE_*` variable sets the clone folder (`api/internal/git/gitrunner.go:24-38`). The only `KUSTOMIZE_` strings in the binaries are the managed-by label and three plugin keys.
- `systemd-tmpfiles` or `tmpreaper` remove old files of `/tmp`. Rejected: PID 1 of the devcontainer is `sh`, so no timer runs, and an age rule removes the clone of a build that still runs.
- A private tmpfs (`bwrap --tmpfs /tmp`) is what the sandbox executor already uses. The direct executor and the kubectl children run where the host may not allow user namespaces, so this change uses `TMPDIR`.
- The upstream fix of the kube-linter leak is in `k8s-manifests-lib`. This change does not wait for it: each kube-linter clone goes into a folder that the runner removes.

Cost to build instead of a tool: about 60,000 tokens and 2 hours to write and test. The cost to keep is small, because the code uses `tempfile.TemporaryDirectory` and the existing stop of the process runner.
