# Tasks

## 1. The plan of a bootstrap holds the AppProjects request first

Kind: behavior. Reads: `src/devops_cli/argo/argo_plans.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/dry_run/requests.py`, `tests/argo/test_argo_crd.py`, `tests/commands/test_api_command_names.py`, `tests/commands/test_argo_dry_run.py`. Changes: `src/devops_cli/argo/argo_plans.py`, `src/devops_cli/config/constants.py`, `tests/argo/test_argo_plans.py` (new).

Adds: `BootstrapManifest`, `bootstrap_manifests`, `CONST_ARGO_PLURAL_APP_PROJECTS`.

New lines: `tests/argo/test_argo_plans.py` 70

- [ ] 1.1 Write `tests/argo/test_argo_plans.py` with three cases of `plan_argocd_bootstrap_gitops`. The first builds a folder that holds `appprojects.yaml` beside `bootstrap.yaml`, whose plan holds two requests, names the projects file in the first and the root Application in the second, and carries `kubectl apply -f` in both. The second builds a folder that holds `bootstrap.yaml` alone, whose plan holds one request, and it names the root Application. The third builds the two-file folder again with `context="minikube"`, whose two requests both carry `--context minikube`. The first case fails on the base, where the plan holds one request.
  - Verification: `$ uv run devops ci test tests/argo/test_argo_plans.py` fails on the base
- [ ] 1.2 In `src/devops_cli/argo/argo_plans.py`, add `BootstrapManifest`, which holds the kind, the plural and the path of one manifest, and `bootstrap_manifests`, which gives `appprojects.yaml` beside the root Application before the Application when that file is there and the Application alone otherwise. Build one `PlannedRequest` for each manifest with `build_kubectl_cmd(["apply", "-f", str(item.path)], context=context)` and a target of `argoproj.io/v1alpha1/namespaces/argocd/<plural>/<placeholder>`. Add `CONST_ARGO_PLURAL_APP_PROJECTS` to `src/devops_cli/config/constants.py` beside `CONST_ARGO_PLURAL_APPLICATIONS`.
  - Verification: `$ uv run devops ci test tests/argo/test_argo_plans.py` passes

## 2. The command applies the AppProjects of the tree first

Kind: behavior. Reads: `src/devops_cli/commands/argo.py`, `src/devops_cli/argo/argo_plans.py`, `src/devops_cli/argo/crd.py`, `src/devops_cli/models/argo.py`, `tests/commands/test_environment_root_commands.py`, `tests/commands/test_argo.py`, `tests/commands/test_argo_dry_run.py`, `tests/support/fakes/kubernetes.py`, `docs/commands/argo.md`. Changes: `src/devops_cli/commands/argo.py`, `tests/commands/test_environment_root_commands.py`, `docs/commands/argo.md`.

Adds: `_load_manifests`.

- [ ] 2.1 Write two cases in `tests/commands/test_environment_root_commands.py` using the `cluster` (`FakeCluster`) fixture. The first writes `bootstrap.yaml` and `appprojects.yaml` with valid `metadata.name` values into the tree of `environment_repo`, runs `devops argo cd applications bootstrap-gitops`, and asserts exit 0 with `[kwargs["plural"] for method, kwargs in cluster.custom_objects.calls if method == "create_namespaced_custom_object"] == ["appprojects", "applications"]`. The second runs the same command with `--dry-run` on that tree, asserts the output holds the `appprojects.yaml` request on a line before the `bootstrap.yaml` request, and asserts `cluster.custom_objects.calls == []`. The first case fails on the base, where the recorded plurals list is `["applications"]`.
  - Verification: `$ uv run devops ci test tests/commands/test_environment_root_commands.py` fails on the base
- [ ] 2.2 In `src/devops_cli/commands/argo.py`, add `_load_manifests`, which reads every non-null YAML document of a file and refuses empty files or non-mapping documents, and make `_load_manifest` delegate to `_load_manifests` while requiring a single document so `workflows_submit` stays intact. In `cd_apps_bootstrap_gitops`, apply each manifest of `bootstrap_manifests(root_app_path)` (checking `item.path.resolve()` against the allowed workspace or temporary roots and loading it) with `get_argo_crd_service(context=context).apply_resource(item.plural, manifest, namespace=namespace)`, reading the applied name via `ArgoResourceState.from_manifest(applied).name` and printing one line for each applied resource with its kind, its name and its path. Keep the existence, suffix and workspace checks on the root Application path.
  - Verification: `$ uv run devops ci test tests/commands/test_environment_root_commands.py` passes
- [ ] 2.3 Say in the docstring of `cd_apps_bootstrap_gitops` that the command applies the AppProjects of the tree before the root Application, and run `uv run devops docs generate`
  - Verification: `$ uv run devops ci docs`

## 3. The k8s README says what the bootstrap applies

Kind: other. Reads: `k8s/README.md`, `src/devops_cli/commands/argo.py`. Changes: `k8s/README.md`.

- [ ] 3.1 Say in the Bootstrap & Adoption section of `k8s/README.md` that the command applies the `appprojects.yaml` beside the root Application before the root Application, so the AppProject `root` exists when Argo CD admits Application `bootstrap` and no hand apply of the projects file comes first.
  - Verification: `$ uv run devops ci docs`

## Criteria

The part of the issue body that a person wrote holds no list under the heading `Acceptance criteria`: the four criteria of the item sit in the block of the refine job, which the check cuts off. So no entry maps a criterion.

## Workflow follow-up

- Pending a person: run `uv run devops argo cd applications bootstrap-gitops` on a new cluster, then `kubectl -n argocd get appproject root` and `kubectl -n argocd get application bootstrap -o jsonpath='{.status.sync.status}'`, which print the project and `Synced` with no hand apply of `appprojects.yaml`.
- Pending a person: review the diff in tuicr (tuicr -r a41f5c625049e26489ed67fd66d9a63b6f8739e5..HEAD).
