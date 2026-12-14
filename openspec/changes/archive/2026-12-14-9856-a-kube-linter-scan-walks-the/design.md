# Design: #9856

## Context

`devops scan report` takes the folder to scan, and `DEFAULT_CURRENT_PATH` gives it `.` when the caller names none (`src/devops_cli/commands/scan.py:831-835`). `scan_report` resolves that path and hands it to `scan_all`, which runs `KubelinterScanner` (`src/devops_cli/security/registry.py:37`). The scanner resolves the target and builds `kube-linter lint <target> --format json` (`src/devops_cli/security/kubelinter.py:119`, `src/devops_cli/config/commands.py:188`).

kube-linter walks every folder below its target and stops at a Helm chart, a `.tgz` file or a kustomization root only. It skips no hidden or gitignored folder, and it reads no `.gitignore`. A scan at the root of the main checkout therefore lints the agent worktrees under `.data/` (`.gitignore:74`), reports the findings of other branches, and builds each kustomization that it finds there: on 2026-12-14, 93 of the 169 worktrees held `k8s/devops/valkey-roadmap/kustomization.yaml` with remote bases, so one scan made 93 kustomize builds with their network clones (#9856).

kube-linter has the mechanism: `--ignore-paths strings`, and the same patterns under the `ignorePaths` config key, which its own matcher reads against the walk. The fix gives the tool one pattern for the `.data` folder of its target. The change names `.data` in code because the tool reads no `.gitignore`.

## Goals / Non-Goals

Goals:

- A kube-linter scan of a folder reports no object under the `.data` folder of that folder.
- The same scan builds no kustomization under that folder, so it starts no clone of a remote base there.
- The fix uses the option of the tool and adds no folder walk of its own.

Non-Goals:

- No general ignore list, no `.gitignore` parser and no config key of the repository: the issue asks for the `.data` folder only, and a wider rule is another change.
- No change to the `kube-linter` pre-commit hook, which lints `k8s/devops` and walks no `.data` folder.
- No change to a scan of a single file, which kube-linter reads alone.

## Decisions

### The option comes from the command builder

`build_kubelinter_cmd` takes a keyword-only `ignore_paths: Sequence[str] | None = None` and adds `--ignore-paths <pattern>` for each pattern, after `--format json` and before `--config`. The builder stays the one place that knows the shape of a kube-linter command, and ADR 0037 makes a command take the options of its tool. The alternative of a committed `.kube-linter.yaml` fails because kube-linter reads the config of its working folder, which is the target folder of the scan, and because a review scan passes its own config.

### The pattern is the resolved target joined to the data folder

`KubelinterScanner.build_command` computes `Path(target_abs) / ".data" / "**"` from the target that it resolves (`src/devops_cli/security/kubelinter.py:123`) and passes it as `ignore_paths`. Measured with kube-linter 0.8.3: on the fixture of local kustomizations, the option dropped the 6 reports under `root/.data/` and left 6; on a fixture whose data folder names a `file://` remote base, it left no `kustomize-*` folder and no object of the base. The pattern `root/.data/**` dropped nothing from a working directory of the target folder, because kube-linter reads a relative pattern against its working directory, which is the target folder of a folder scan (`src/devops_cli/security/base.py:653-669`).

### Only a folder target gets the option

A file target has no walk to skip, and `_REVIEW_CONFIG` runs the review over a single manifest. Adding the option to a file scan would change the recorded argv of a review's run (`tests/fixtures/scanner_runs/runs_with_findings.json`, kube-linter's `argv` of `<tree>/k8s/deploy.yaml`) for no behaviour and would need a re-record of that fixture. The scanner adds the pattern when `Path(target_abs).is_dir()`.

### The proof of the report side is a recorded run of the tool

A test that starts kube-linter fails collection, because the suite starts no system program (ADR 0056) and `LIVE_ALLOWLIST` holds no `kube-linter` (`tests/support/live_marks.py:14`). So the change adds the fixture `tests/fixtures/kubelinter_data_ignore/root`, records one real run of kube-linter over it with the option of the fix, and commits the transcript as `tests/fixtures/scanner_runs/kubelinter_data_ignore_run.json`. The test replays the transcript through the fake tool executor and asserts the whole list of finding locations, so a transcript recorded without the option fails the test. The fixture holds `.data` in a committed folder because `.data/*` is anchored to the repository root: `git check-ignore -v tests/fixtures/kubelinter_data_ignore/root/.data/agent/wt1/app/deploy.yaml` exits 1.

The fixture's `.data` kustomizations name a local `deploy.yaml`, so the recording needs no network and no git, and kube-linter still reads them: without the option, `kube-linter lint <root> --format json` reported 12 objects, 6 of them under `root/.data/`; with it, 6 objects, all under `root/app/`. The recording starts in the fixture folder, as a scan of it does, and kube-linter reads the `.kube-linter.yaml` of its working folder only, so it uses the default checks and not the file of the repository root: measured, a scan of a fixture folder inside the checkout reports 6 objects of a Deployment, and a scan started at the repository root reports 11.

### The proof of the build side is a recorded build count

A default test cannot start kube-linter (ADR 0056), and `DirectToolExecutor` removes the private `TMPDIR` of a scan when its command ends (`src/devops_cli/core/process.py:937`), so a default test cannot count the `kustomize-*` folders of a scan. The `record` suite can start the tool (see below). `record_kube_linter_build_counts` builds a scratch tree: the `app` folder of the fixture, a scratch git repository with a Deployment `base-app` and a kustomization, and a `.data/agent/wt1/app/kustomization.yaml` that names the repository as a `file://` remote base. It runs `kube-linter` twice, each time in its own private `TMPDIR`, with the pattern of a scan and without it, and writes `tests/fixtures/scanner_runs/kubelinter_data_ignore_builds.json`. Each run keeps its command, the count of `kustomize-*` folders left in `TMPDIR`, and the counts of reports and of `base-app` reports. Recorded with kube-linter 0.8.3: with the option, no folder, 6 reports, no `base-app` report; without it, one folder, 12 reports, 6 `base-app` reports.

A default test replays this record. It runs `run_kubelinter_scan` on a folder with the fake tool executor, and asserts that the command of the scan equals the recorded command of the run that built nothing, and differs from the control run. So a scan that drops the option fails the test, and the control run proves that the record sees a build. This follows the rule of ADR 0056: a contract suite replays recorded runs of the real tool, and the `record` suite is the only place that starts it. The record is written again with `uv run pytest -m record tests/security/test_scanner_record.py -k kube_linter_builds`.

### The recorder must find the real program

`tests/support/refused_programs.py` puts a stand-in for each scanner first on `PATH`, so `shutil.which("kube-linter")` in a test finds the stand-in, which exits 127. The recorder looks the program up with `shutil.which(name, path=clean_path)` over a `PATH` without `refused-program-bin`, as `tests/security/test_golangci_lint_scanner.py:146-151` does. A `record`-marked test may start `kube-linter` by name: `check_live_marks` skips an item that carries an opt-in suite marker (`tests/support/live_marks.py:63`), and `_is_allowed_process` allows a program of a `@pytest.mark.live` mark (`tests/conftest.py:583`).

### The record tests stay four plus two

`record_kube_linter_data_folder_run` and `record_kube_linter_build_counts` join `tests/support/scanner_recording.py` as their own functions, so `record_scanner_fixtures` keeps writing its three files and `tests/security/test_scanner_recording_route.py` only changes its count of the record tests from 4 to 6.

## Rejected alternatives

- **A committed `.kube-linter.yaml` with `ignorePaths`.** kube-linter reads the config of its working directory, and `scan_report` starts a folder scan in the target folder (`src/devops_cli/security/base.py:653-669`), so a scan of another folder reads no such file. A review scan passes its own `--config` (`src/devops_cli/security/kubelinter.py:114-117`), which would drop the key. Evidence: the option in the argv, measured to drop the objects and the build, is the only form that travels with the scan.
- **A folder walk of the scan that drops the ignored files.** The issue forbids a walk of its own, and it duplicates the matcher of the tool. `GitleaksScanner` walks its target with `rglob` and asks `is_ignored_by_git` of each file (`src/devops_cli/security/gitleaks.py:92-109`), and kube-linter would need the same filter on every path it reads, which its own matcher gives.
- **Derive the pattern in `build_kubelinter_cmd` for each caller.** The builder mirrors the options of the tool (ADR 0037) and has callers that scan a folder they built themselves, such as the render folder of `devops k8s lint`. The policy of one caller does not belong there.
- **`<target>/.data/**` with the target as the caller gives it.** Measured: from a working directory of the target folder, `--ignore-paths 'root/.data/**'` dropped nothing (12 reports), because kube-linter reads a relative pattern against its working directory.
- **`**/.data/**` alone.** Measured to work as well: it dropped the 6 reports and left no `kustomize-*` folder. Rejected because it also ignores a `.data` folder below a sub-folder of the target, which is another folder than the one the scan walks, and because it names no target.
- **The option for every target, a file too.** A file target has no walk, and it would change the recorded argv of a review's scan for no behaviour.
- **A default test that starts the real kube-linter binary.** The suite starts no system program (ADR 0056), and `kube-linter` is not in `LIVE_ALLOWLIST` (`tests/support/live_marks.py:14`), so such a test fails collection at `check_live_marks` before it runs. Only a `record`-marked test may start it, and that is how the transcript is made.
- **A fake answer with no recording.** It would check the command and the parse and prove nothing about what the tool reads. The transcript is the real tool's answer for the fixture, so the test fails if the tool reads the data folder.

## Risks / Trade-offs

- The pattern names `.data` in code, so a checkout that keeps its data under another folder name still walks it. The issue asks for `.data` only, and the repository holds that name in `.gitignore:74`.
- A scan of a folder whose `.data` holds a kustomization that the caller wants to lint loses those objects. No caller asks for that: the pre-commit hook lints `k8s/devops`, and `devops scan report` reports the objects of a checkout.
- The transcript is one recorded run of kube-linter 0.8.3. A new release that changes the checks of the fixture gives another transcript, and the recorder writes it again with `uv run pytest -m record tests/security/test_scanner_record.py -k data_folder`.

## Migration Plan

None. The change adds one option to one command, and no stored data, config key or recorded run of another tool changes.

## Open Questions

None.
