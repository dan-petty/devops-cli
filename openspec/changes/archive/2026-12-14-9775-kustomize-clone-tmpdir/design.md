# Design

## Decisions

### The process runner owns the private folder of a child

`DefaultProcessRunner.run` takes `private_tmpdir`. After the dry-run branch, it makes `tempfile.TemporaryDirectory(prefix=CONST_CHILD_TMPDIR_PREFIX)` in the temporary folder of the process. It puts `TMPDIR=<folder>` on top of the `env` of the caller. Thus `CONST_K8S_KUSTOMIZE_OFFLINE_ENV` and every other key of the caller stay. The rest of `run` does not change. The folder exists for the whole child run: kubectl fails with `stat <TMPDIR>` when the folder is absent.

The runner records the folder in a registry of open folders, from its creation to its removal. It writes the registry under `_CHILD_STOP_LOCK`, the lock of the recorded children, as `_record_child` and `_forget_child` do (#9818). The record does not depend on the pid of the child. `_run_child` forgets the child before `run` removes the folder. So a record by pid would leave a window in which a stop finds neither the child nor its folder.

When the call ends, also with an error, the runner removes the folder and its record. `TemporaryDirectory` resets the permissions of read-only entries, such as the objects of a git clone. It also ignores an entry that another thread removed first, so the stop and the end of the call can both remove one folder. Every other removal error propagates: the runner does not hide it. Such an error needs a process that writes in the folder after the stop of its child tree. `_stop_tree` limits that to a process that starts between its walk and its signals.

### The stop of the recorded children removes the open folders

`_stop_recorded_children` stops the children as before. Then it removes each folder of the registry, also when it found no live child. The stop waits for the children to end and sends SIGKILL to each survivor. So no child of devops-cli writes in the folder during the removal.

`SigtermExport` runs this stop on a thread. It waits for the thread for the stop grace, and then sends SIGTERM again with the default action. A Python `with` block does not run then, so only the stop removes the folders. When each child ends in the grace, the removal runs before the process ends. When a child outlives the grace, the process ends first, and the folder stays, as after a SIGKILL (#9816).

A caller can start a stop while another thread is between the creation of a folder and the start of its child. Then the stop removes that folder too, and that child fails at once with `stat <TMPDIR>`. A stop is the end of the run of each recorded child, and `SigtermExport` refuses each child start before it stops.

### The sites that build a kustomization pass the option

Each site that can clone a remote base passes `private_tmpdir=True`:

- `_build_kustomize_dir` of `k8s/template.py`, the one Python path of `kubectl kustomize`.
- The `build`, `diff` and `apply` commands of `devops kustomize`.
- The `-k` calls of `deploy-stack` and `teardown-stack`, through `_run_cmd`. `_run_cmd` gets a `private_tmpdir` parameter with the default False.

The census of #9775 found no other site. `manifest_plans.py` and the `_KUSTOMIZE` tuple of `image_pins.py` only plan a call. Popen appears only in `core/process.py` and `sandbox/host.py`.

The direct tool executor passes `private_tmpdir=True` for each tool. kube-linter is the one scanner that builds a kustomization. The sandbox executor already gives each tool a `/tmp` on its own tmpfs (`CONST_HOST_SANDBOX_DEFAULT_ENV`). So both executors now give a tool a folder of its own. The sandbox executor does not pass the option: a `TMPDIR` on the host would replace the `/tmp` of the sandbox, which does not bind that path.

### The hook removes its folder in shell

The hook `kubeconform` is a shell entry, not a child of devops-cli. It makes `d=$(mktemp -d)` and sets `trap 'rm -rf "$d"' EXIT`. It also sets `trap 'exit 129' HUP`, `trap 'exit 130' INT` and `trap 'exit 143' TERM`. In `dash`, a signal trap with no `exit` lets the script go on, so a TERM that reached only the shell ended the hook with exit 0. The entry uses `sh -c` and a pipeline as before. The hook passes when the render fails, which is a separate fault (#9806).

## Rejected alternatives

- **A `with tempfile.TemporaryDirectory()` block at each call site, as the issue first proposed.** Rejected: `SigtermExport` sends SIGTERM again with `signal.SIG_DFL` (`telemetry/sigterm_export.py:274-275`), so no `with` block ends. In a fresh interpreter, a `run_subprocess(..., env={"TMPDIR": d})` call inside `with TemporaryDirectory() as d` left `d` after SIGTERM. It exited 143, with and without `install_sigterm_export()`. The MCP dispatcher stops `k8s_lint`, `deploy-stack` and `teardown-stack` with SIGTERM at its time limits (`ai/mcp/dispatcher.py:133-167`). So a block at each site would leave a folder each time. Seven sites would also repeat the same block.
- **A private `TMPDIR` for every child of the runner.** Rejected: a child such as `mktemp` or a git hook can leave a file that its caller reads after the call. The option keeps the change to the children that clone remote bases and to the tools of the direct executor. There, the sandbox executor already gives the same isolation.
- **A sweep of old folders with the prefix at the start of each build.** Rejected: it is a second mechanism for a leak that the stop already prevents. An age rule can also remove the folder of a build of another process that still runs. A SIGKILL leaves the folder with a prefix that names the owner.
- **Set `os.environ["TMPDIR"]` or `tempfile.tempdir`.** Rejected: three renders build in `ThreadPoolExecutor` workers (`k8s/image_pins.py:849` and `:939`, `k8s/catalog.py:1026`). A value of the process would mix the folders of parallel builds.
- **Make the folder in `run_subprocess` before the runner.** Rejected: a dry run would make a folder and put a random `TMPDIR` into each plan. The default runner makes it after its dry-run branch.
- **Wait for an upstream fix.** Rejected: kustomize has no signal handler at `api/v0.21.1` and at master (2026-11-25). No upstream issue exists for the signal case or for the `RemoveAll` of `k8s-manifests-lib`. A SIGKILL can never run a cleanup.
