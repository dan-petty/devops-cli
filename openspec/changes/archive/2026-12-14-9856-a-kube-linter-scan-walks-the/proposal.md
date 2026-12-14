# Proposal: #9856

## Why

`devops scan report` lints the folder that its caller gives it, and with no target it lints the current folder (`src/devops_cli/commands/scan.py:831-835`). kube-linter walks every folder below its target and stops at no hidden or gitignored folder. So a scan at the root of the main checkout lints the agent worktrees under the gitignored `.data/` folder (`.gitignore:74`) and reports the findings of other branches. It also builds each kustomization that it finds there: on 2026-12-14, 93 of the 169 worktree folders of the main checkout held `k8s/devops/valkey-roadmap/kustomization.yaml` with remote bases, so one scan made 93 kustomize builds with their network clones (#9856). Since #9775 the runner removes those clones after the scan, but the builds still use time, network and disk while the scan runs.

kube-linter has its own option for this: `--ignore-paths`, and the same patterns under the `ignorePaths` config key. The scan passes no such option today: `build_kubelinter_cmd` (`src/devops_cli/config/commands.py:188`) gives the tool the target folder and nothing that names a folder to skip.

## What Changes

- `build_kubelinter_cmd` takes a new keyword-only `ignore_paths` argument and adds one `--ignore-paths <pattern>` option for each pattern that its caller gives, after `--format json` and before `--config`.
- `KubelinterScanner.build_command` (`src/devops_cli/security/kubelinter.py:119`) gives the tool the pattern `<resolved target>/.data/**` when its target is a folder, and no option when its target is a file, because kube-linter reads a named file alone. Every caller of a folder scan gets the pattern: `devops scan report` with its default target `.`, the agent tool `scan_kubelinter` with its default `.`, and `devops k8s lint` of a folder.
- The change adds no folder walk: kube-linter's own matcher skips the folder.
- A new fixture folder `tests/fixtures/kubelinter_data_ignore/root` holds `app/` and `.data/agent/wt1/app/`, each a kustomization of one Deployment, and a recorded run of kube-linter over it proves that a scan reports no object under `.data`.
- Two tests that assert the whole command of a folder scan (`tests/commands/k8s/test_k8s.py:1740` and `tests/k8s/test_empty_environment_tree.py:160`) name the new option.
- The count of the record tests in `tests/security/test_scanner_recording_route.py:62` goes from 4 to 5.

The command that a scan starts changes, and a consumer sees fewer findings, so the change carries a spec delta and fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `scanner-adapters`: the kube-linter command builder passes each ignore pattern; a scan of a folder ignores the `.data` folder of its target; a scan of a folder reports no object and builds no kustomization under that folder.

## Impact

- `src/devops_cli/config/commands.py` and `src/devops_cli/security/kubelinter.py`.
- Tests: `tests/config/test_command_builders.py`, a new `tests/security/test_kube_linter_scan_ignores_the_data_folder.py`, `tests/security/test_scanner_record.py`, `tests/support/scanner_recording.py`, the module docstring of `tests/support/fakes/scanners.py`, `tests/security/test_scanner_recording_route.py`, `tests/commands/k8s/test_k8s.py` and `tests/k8s/test_empty_environment_tree.py`.
- Fixtures: a new `tests/fixtures/kubelinter_data_ignore/root/` folder and a new `tests/fixtures/scanner_runs/kubelinter_data_ignore_run.json` and a new `tests/fixtures/scanner_runs/kubelinter_data_ignore_builds.json`.
- No new dependency and no new tool: kube-linter 0.8.3 has the option, and the `kube-linter` pre-commit hook lints `k8s/devops` only (`.pre-commit-config.yaml:325`), which holds no `.data` folder, so the hook's result does not change.
- No document changes: no hand-written document says what a kube-linter scan walks, so none becomes wrong. The `k8s lint` pages are generated from the command help, which does not change.

## Feasibility

Read and run on 2026-12-14 with kube-linter 0.8.3 (`kube-linter version` prints `0.8.3`) and `kube-linter lint --help`, which lists `--ignore-paths strings  IgnorePaths is a list of path to ignore from applying checks`:

- A fixture `root/` with `root/app/{kustomization.yaml,deploy.yaml}` and `root/.data/agent/wt1/app/{kustomization.yaml,deploy.yaml}`, each a kustomization of one Deployment of a privileged container: `kube-linter lint root --format json` exited 1 with 12 reports, 6 of them at `root/.data/agent/wt1/app/deploy.yaml`. With `--ignore-paths '<absolute root>/.data/**'` it exited 1 with 6 reports, all at `root/app/deploy.yaml`. The premise holds and the option drops the objects.
- The same fixture whose `.data/agent/wt1/app/kustomization.yaml` names a `file://` remote base: `TMPDIR=<dir> kube-linter lint root --format json` left one `kustomize-*` folder in `<dir>` and reported the object of the base (`Deployment/base-app`). With `--ignore-paths '<absolute root>/.data/**'` it left no `kustomize-*` folder and reported no object of the base. The relative form `**/.data/**` also stopped the build, and `root/.data/**` from a working directory of the target dropped nothing (12 reports), because kube-linter reads a relative pattern against its working directory.
- `devops scan report <scratch root> --scanner kubelinter --format json` reported 12 findings, 6 of them of `Deployment/base-app`, which exists only after the build of the `.data` kustomization. The report names `path` as `.` for a tree outside a checkout, so the live proof reads `symbol`.
- A scan of a path inside a checkout names a `path` relative to the checkout: `uv run devops scan report tests/fixtures/scanner_runs/trees/kube-linter --scanner kubelinter --format json` names `tests/fixtures/scanner_runs/trees/kube-linter/k8s/deploy.yaml`. So a finding of the fixture under `.data` names a location under `.data`, and the test of the fixture can assert on the locations of the findings.
- `DirectToolExecutor` gives each tool a private `TMPDIR` (`src/devops_cli/security/tool_executor.py:717`, `src/devops_cli/core/process.py:920`) and removes it when the command ends (`src/devops_cli/core/process.py:937`). A `kustomize-*` folder of a scan through devops-cli therefore cannot be counted after the command, so a `record` test counts it in a `kube-linter` command that it starts itself, and a default test replays the record.
- `.gitignore:74` is `.data/*`, which holds a slash and so is anchored to the repository root: `git check-ignore -v tests/fixtures/kubelinter_data_ignore/root/.data/agent/wt1/app/deploy.yaml` exits 1, so the fixture folder is committable.
- `tests/support/refused_programs.py` puts a stand-in for each scanner first on `PATH`, so the recorder must find the real program with `shutil.which(name, path=clean_path)` over a `PATH` without `refused-program-bin`, as `tests/security/test_golangci_lint_scanner.py:146-151` does. A `record`-marked test may start `kube-linter` by name: `check_live_marks` skips an item that carries an opt-in suite marker (`tests/support/live_marks.py:63`), and `_is_allowed_process` allows a program of a `@pytest.mark.live` mark (`tests/conftest.py:583`).

The second acceptance criterion of #9856 asks for a test that counts the `kustomize-*` folders of a `file://` remote base in a private `TMPDIR`. A default test cannot start kube-linter, because `LIVE_ALLOWLIST` holds no `kube-linter` and the suite starts no system program (ADR 0056), and the runner removes the private `TMPDIR` of a scan when its command ends (`src/devops_cli/core/process.py:937`, #9775). So a `record` test starts the real tool on a scratch tree with a `file://` base, counts the `kustomize-*` folders of each run in its private `TMPDIR`, and commits the counts as `tests/fixtures/scanner_runs/kubelinter_data_ignore_builds.json`. A default test replays that record and checks that the command of the scan is the recorded command of the run that built nothing.

## Existing Tool Considered

kube-linter (`https://github.com/stackrox/kube-linter`, Apache-2.0, last activity 2026-12-13) covers the need with its own `--ignore-paths` option and `ignorePaths` config key. The alternatives block of 2026-12-14 in #9856 gives the verdict `in-use` and names what the tool lacks: it reads no `.gitignore`, each pattern is written by hand, and the docs show no check that an ignored path skips a kustomize build. The change writes one pattern by hand and proves that the build is skipped. The change deletes no internal code.
