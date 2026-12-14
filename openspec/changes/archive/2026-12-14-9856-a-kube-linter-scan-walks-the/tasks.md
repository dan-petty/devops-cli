# Tasks

## 1. The fixture folder

- [x] 1.1 Add `tests/fixtures/kubelinter_data_ignore/root/app/kustomization.yaml`, which lists `deploy.yaml`, with `deploy.yaml`, a Deployment named `root-app` of one container of the image `example.com/app:1` whose `securityContext` sets `privileged: true`. Add `tests/fixtures/kubelinter_data_ignore/root/.data/agent/wt1/app/kustomization.yaml` and `deploy.yaml` in the same shape, with the Deployment named `data-app`. Write no address of a host: `example.com` is the reserved name.
  - Verification: `$ cd tests/fixtures/kubelinter_data_ignore/root && kube-linter lint . --format json | jq '[.Reports[] | select(.Object.K8sObject.Name == "data-app")] | length'` prints 6, and the whole report holds 12 objects, so a scan of the fixture with no `--ignore-paths` reads the data folder. The fix of group 3 makes `uv run devops scan report tests/fixtures/kubelinter_data_ignore/root --scanner kubelinter --format json` print 6 findings, none of `data-app`.
  - Verification: `$ ! git check-ignore -q tests/fixtures/kubelinter_data_ignore/root/.data/agent/wt1/app/deploy.yaml` passes, so `.data/*` of `.gitignore:74` does not hold the fixture folder and git commits it.

## 2. The command builder passes each ignore pattern

- [x] 2.1 Write the failing test `test_the_kube_linter_command_builder_passes_each_ignore_pattern` in `tests/config/test_command_builders.py`: it asserts the whole tuple of `build_kubelinter_cmd("k8s", ignore_paths=["/srv/tree/k8s/.data/**"])`, `build_kubelinter_cmd("k8s", ignore_paths=["/a/**", "/b/**"])` and `build_kubelinter_cmd("k8s")` as `(["kube-linter", "lint", "k8s", "--format", "json", "--ignore-paths", "/srv/tree/k8s/.data/**"], ["kube-linter", "lint", "k8s", "--format", "json", "--ignore-paths", "/a/**", "--ignore-paths", "/b/**"], ["kube-linter", "lint", "k8s", "--format", "json"])`.
  - Verification: `$ uv run pytest -n 4 tests/config/test_command_builders.py -k ignore_pattern` fails, because `build_kubelinter_cmd` takes no `ignore_paths`.
- [x] 2.2 Add the keyword-only `ignore_paths: Sequence[str] | None = None` to `build_kubelinter_cmd` in `src/devops_cli/config/commands.py`, which adds `--ignore-paths` and the pattern for each pattern, after `--format json` and before `--config`, and extends the docstring of the function with the option.
  - Verification: `$ uv run pytest -n 4 tests/config/test_command_builders.py` passes.

## 3. The scan ignores the data folder of its target

- [x] 3.1 Write the failing test `test_the_scan_ignores_the_data_folder_of_its_target` in a new `tests/security/test_kube_linter_scan_ignores_the_data_folder.py`: a folder `root` with a `.data` folder and a manifest `root/app.yaml`; the fake answers kube-linter with `{"Checks": [], "Reports": []}`; the test runs `run_kubelinter_scan(root)` and `run_kubelinter_scan(root / "app.yaml")` and asserts the whole tuple `[(run.argv, run.cwd) for run in scanner_fake.runs]` as `[(["kube-linter", "lint", str(root), "--format", "json", "--ignore-paths", f"{root}/.data/**"], str(root)), (["kube-linter", "lint", str(root / "app.yaml"), "--format", "json"], str(root))]`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_kube_linter_scan_ignores_the_data_folder.py` fails, because the first command holds no `--ignore-paths`.
- [x] 3.2 Name the new option in the two tests that assert the whole command of a folder scan: `tests/commands/k8s/test_k8s.py` (`test_k8s_lint_of_the_tree_lints_the_build_of_each_application`, which records the render folder in `linted` beside the arguments, and expects `("--format", "json", "--ignore-paths", f"{folder}/.data/**", *config, "--fail-if-no-objects-found")`) and `tests/k8s/test_empty_environment_tree.py` (`test_lint_of_a_folder_needs_an_object_and_reads_the_config_of_its_repository`, which expects `("--format", "json", "--ignore-paths", f"{repo}/k8s/devops/.data/**", *config, "--fail-if-no-objects-found")`).
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s.py tests/k8s/test_empty_environment_tree.py` fails on the two tests, because the command holds no `--ignore-paths` yet.
- [x] 3.3 In `KubelinterScanner.build_command` of `src/devops_cli/security/kubelinter.py`, pass `ignore_paths=(str(Path(target_abs) / ".data" / "**"),)` when `Path(target_abs).is_dir()`, and `None` when it is not, and extend the docstring of the method with the pattern.
  - Verification: `$ uv run pytest -n 4 tests/security/test_kube_linter_scan_ignores_the_data_folder.py tests/commands/k8s/test_k8s.py tests/k8s/test_empty_environment_tree.py` passes.
  - Verification: `$ uv run devops scan report tests/fixtures/kubelinter_data_ignore/root --scanner kubelinter --format json` prints 6 findings, none with a `path` under `.data/`.

## 4. The recorded run of the fixture

- [x] 4.1 Add `record_kube_linter_data_folder_run(fixtures_root: Path, *, which_fn: Callable[[str], str | None] = shutil.which, run_fn: Callable[..., Any] = subprocess.run) -> Path` to `tests/support/scanner_recording.py`: it finds `kube-linter` with a `PATH` without `REFUSED_STAND_IN_DIRNAME` (as `tests/security/test_golangci_lint_scanner.py:146-151` does), runs `kube-linter lint <fixture>/root --format json --ignore-paths <fixture>/root/.data/**` in `cwd=<fixture>/root`, replaces the absolute fixture folder with `{fixture}` in the version, argv, cwd, stdout and stderr, and writes `tests/fixtures/scanner_runs/kubelinter_data_ignore_run.json` with those fields and the returncode. Extend the module docstring and the docstring of `tests/support/fakes/scanners.py` with the file and the command that writes it.
  - Verification: `$ uv run ruff check tests/support/scanner_recording.py tests/support/fakes/scanners.py` passes.
- [x] 4.2 Add the record test `test_record_the_kube_linter_run_over_the_data_folder_fixture` to `tests/security/test_scanner_record.py`, marked `@pytest.mark.record` and `@pytest.mark.live("kube-linter")`, which calls the recorder and asserts the file exists, and raise the count of the record tests in `tests/security/test_scanner_recording_route.py` from 4 to 5.
  - Verification: `$ uv run pytest -n 4 tests/security/test_scanner_recording_route.py` passes.
- [x] 4.3 Write the failing test `test_a_scan_of_the_fixture_reports_no_object_under_the_data_folder` in `tests/security/test_kube_linter_scan_ignores_the_data_folder.py`: it answers kube-linter with `kubelinter_data_ignore_run.json` where `{fixture}` stands for `FIXTURES / "kubelinter_data_ignore"`, runs `run_kubelinter_scan(fixture / "root")`, and asserts the whole tuple `(scanner_fake.runs, [finding.location for finding in outcome])` as `([ScannerRun(["kube-linter", "lint", str(fixture / "root"), "--format", "json", "--ignore-paths", f"{fixture}/root/.data/**"], str(fixture / "root"))], ["tests/fixtures/kubelinter_data_ignore/root/app/deploy.yaml:Deployment/root-app"] * 6)`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_kube_linter_scan_ignores_the_data_folder.py -k fixture` fails, because the transcript file is not there.
- [x] 4.4 Record the run of the tool.
  - Verification: `$ uv run pytest -m record tests/security/test_scanner_record.py -k data_folder` passes and writes `tests/fixtures/scanner_runs/kubelinter_data_ignore_run.json`, whose `argv` holds `--ignore-paths` and whose `stdout` holds no `.data`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_kube_linter_scan_ignores_the_data_folder.py` passes.

## 5. The recorded build count

- [x] 5.1 Write the failing test `test_a_scan_builds_no_kustomization_under_the_data_folder` in `tests/security/test_kube_linter_scan_ignores_the_data_folder.py`: it reads `tests/fixtures/scanner_runs/kubelinter_data_ignore_builds.json`, runs `run_kubelinter_scan` on a folder of `tmp_path` with the fake tool executor, and asserts that the command of the scan, with `tmp_path` written as `{scratch}`, is the recorded command of the run `with_ignore_paths` (0 `kustomize-*` folders, 0 `base-app` reports) and not that of the run `without_ignore_paths` (1 folder, 6 `base-app` reports).
  - Verification: `$ uv run pytest -n 4 tests/security/test_kube_linter_scan_ignores_the_data_folder.py -k builds` fails, because the record file is not there.
- [x] 5.2 Add `record_kube_linter_build_counts` to `tests/support/scanner_recording.py` and the record test `test_record_the_kube_linter_builds_under_the_data_folder` to `tests/security/test_scanner_record.py`. The recorder builds a scratch tree with a scratch git repository (a Deployment `base-app`) as the `file://` remote base of a `.data/agent/wt1/app/kustomization.yaml`, runs `kube-linter` twice, each time with its own private `TMPDIR`, and writes the record file. Raise the count of record tests in `tests/security/test_scanner_recording_route.py` from 5 to 6 and add a test of the recorder with a stub tool.
  - Verification: `$ uv run pytest -n 4 tests/security/test_scanner_recording_route.py` passes.
- [x] 5.3 Record the runs of the tool.
  - Verification: `$ uv run pytest -m record tests/security/test_scanner_record.py -k kube_linter_builds` passes and writes the record file, which holds `kustomize_folders` 0 and `base_app_reports` 0 for `with_ignore_paths`, and 1 and 6 for `without_ignore_paths`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_kube_linter_scan_ignores_the_data_folder.py` passes, and fails when `KubelinterScanner.build_command` passes no `ignore_paths`.

## Workflow follow-up

- Pending an agent: after the merge, at the root of the main checkout, run `time uv run devops scan report . --scanner kubelinter --format json` and count the findings whose `path` starts with `.data/` with `jq '[.findings[] | select(.path | startswith(".data/"))] | length'`. Post in one comment on #9856 that count, which must be 0, and the elapsed seconds of the command, which is the time that the builds under `.data/` no longer take.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`) and merge the pull request, which `SECURITY.md` Agent Steps leaves with a person.
