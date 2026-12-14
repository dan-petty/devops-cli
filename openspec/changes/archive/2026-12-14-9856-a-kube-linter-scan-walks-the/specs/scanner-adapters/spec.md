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

#### Scenario: The live proof of the build of a data folder

- **WHEN** an agent runs the live proof of this change: a scratch base that is a git repository with a `kustomization.yaml` and a Deployment named `base-app`, a scratch `root` with the `app` folder of the fixture and a `.data/agent/wt1/app/kustomization.yaml` that names the base as `file://<scratch base>`, then `TMPDIR=<scratch>/tmp kube-linter lint <scratch>/root --format json --ignore-paths '<scratch>/root/.data/**'` and `uv run devops scan report <scratch>/root --scanner kubelinter --format json`
- **THEN** the `kube-linter` command leaves no `kustomize-*` folder in `<scratch>/tmp`, and the report holds no finding of `Deployment/base-app`, while the same command without `--ignore-paths` leaves one `kustomize-*` folder and a report that holds `Deployment/base-app`
