## ADDED Requirements

### Requirement: The kube-linter command builder passes each ignore pattern

`build_kubelinter_cmd` SHALL add one `--ignore-paths <pattern>` option for each pattern of its `ignore_paths` argument, after `--format json` and before `--config`, and SHALL add no `--ignore-paths` when the caller gives no pattern.

#### Scenario: The builder adds and omits the ignore option

- **WHEN** a test builds the command of the target `k8s` with the pattern `/srv/tree/k8s/.data/**`, and again with no pattern
- **THEN** the first command is `kube-linter lint k8s --format json --ignore-paths /srv/tree/k8s/.data/**`, and the second is `kube-linter lint k8s --format json`

### Requirement: The kube-linter scan ignores the data folder of its target

`KubelinterScanner` SHALL give kube-linter the pattern `<resolved target>/.data/**` through the `--ignore-paths` option of the tool when its target is a folder, and SHALL add no `--ignore-paths` when its target is a file. The scan SHALL add no folder walk of its own.

#### Scenario: The scan joins the data folder to the resolved target

- **WHEN** a test scans the folder `root` and the file `root/app.yaml` with the fake tool executor
- **THEN** the first command holds `--ignore-paths` with the absolute path of `root/.data/**`, and the second holds no `--ignore-paths`

### Requirement: A scan of a folder that holds a data folder reports no object under it

A kube-linter scan of a folder that holds a `.data` folder SHALL report no object of that folder.

#### Scenario: A scan of the fixture reports no object under the data folder

- **WHEN** a test runs `run_kubelinter_scan` on the folder `tests/fixtures/kubelinter_data_ignore/root` with the recorded run of kube-linter over that folder
- **THEN** each finding names `tests/fixtures/kubelinter_data_ignore/root/app/deploy.yaml`, and the command holds `--ignore-paths` with the absolute path of `root/.data/**`

### Requirement: A scan of a folder that holds a data folder builds no kustomization under it

A kube-linter scan of a folder that holds a `.data` folder SHALL build no kustomization of that folder, so it starts no clone of a remote base there.

#### Scenario: The recorded builds of a data folder

- **WHEN** a test reads `tests/fixtures/scanner_runs/kubelinter_data_ignore_builds.json`, which a `record` test wrote from real runs of kube-linter in a private `TMPDIR` over a scratch tree whose `.data/agent/wt1/app/kustomization.yaml` names a scratch git repository with a Deployment `base-app` as a `file://` remote base, and runs `run_kubelinter_scan` on a folder with the fake tool executor
- **THEN** the command of the scan is the recorded command of the run with `--ignore-paths`, which left no `kustomize-*` folder and reported no `base-app` object, while the recorded run without that option left one `kustomize-*` folder and reported 6 `base-app` objects
