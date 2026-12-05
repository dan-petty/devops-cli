# Tasks

## 1. The plan holds the objects of the build of the product base

Kind: behavior. Reads: `src/devops_cli/commands/k8s/stack_lifecycle.py`, `src/devops_cli/k8s/template.py`, `src/devops_cli/lang/en/errors.py`, `tests/commands/k8s/test_k8s_devops_stack.py`, `tests/commands/k8s/test_k8s_rag_ingest_manifests.py`, `tests/commands/k8s/test_k8s_mcp_server_check.py`, `tests/support/fakes/process.py`. Changes: `src/devops_cli/commands/k8s/stack_lifecycle.py`, `src/devops_cli/lang/en/errors.py`, `tests/commands/k8s/test_k8s_devops_stack.py`, `tests/commands/k8s/test_k8s_rag_ingest_manifests.py`, `tests/commands/k8s/test_k8s_mcp_server_check.py`.

- [ ] 1.1 In `tests/commands/k8s/test_k8s_devops_stack.py`, write the fixture helpers `_product_base(tmp_path, resources, *, order_first=())`, which writes a product base with a `kustomization.yaml` that names `resources` and, with `order_first`, `sortOptions.legacySortOptions.orderFirst`, and one file per resource whose object carries `metadata.namespace: devops`, and `_kustomize(call)`, which answers `kubectl kustomize <folder>` with the text of the files that `<folder>/kustomization.yaml` names, in the order of its `orderFirst` and then of its `resources`, and script it with `process_fake.answer(("kubectl", "kustomize"), _kustomize)`. Write six tests over a fixture product base and `--product-dir`: a dry run lists `ConfigMap devops/configmap-extra` under `details.product_base.before_helm` when only the `kustomization.yaml` of the fixture names that file; a dry run lists the Middleware before the Ingress under `before_helm` when the fixture names the Ingress first and puts `Middleware` first; a dry run lists the ConfigMap under `before_helm` and the WorkflowTemplate under `after_helm`; a dry run whose build fails exits 0 with no object and the error of kubectl as one line under `details.product_base_failure`; a dry run of a fixture whose kustomization names a remote base at `192.0.2.1` starts `kubectl kustomize` with the environment with no route to a host (the proxies on `127.0.0.1:9`) and the real run starts it with the normal environment; and a dry run on a `--product-dir` folder with no kustomization exits 1 and names the folder, `--product-dir` and `kustomization.yaml`. Rewrite the test of `tests/commands/k8s/test_k8s_rag_ingest_manifests.py` over a fixture product base that holds a WorkflowTemplate and a CronWorkflow, so it asserts `details.product_base.after_helm` and names no file of `k8s/devops`. Drop the file-name assertions of `test_deploy_stack_devops_dry_run` in `tests/commands/k8s/test_k8s_devops_stack.py` and assert `details["product_dir"]` and the two keys `before_helm` and `after_helm` of `details["product_base"]` instead, delete `test_the_devops_stack_applies_the_rate_limit_before_the_ingress_that_names_it` in the same file, and drop the product-base order assertions of `test_mcp_server_secrets_and_manifest_registration` in `tests/commands/k8s/test_k8s_mcp_server_check.py` while its Secret assertions stay. The six new tests and the rewritten test fail on the base, which holds no `details.product_base` key, builds no product base, and holds the two constants.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py tests/commands/k8s/test_k8s_rag_ingest_manifests.py tests/commands/k8s/test_k8s_mcp_server_check.py` fails on the base
- [ ] 1.2 In `src/devops_cli/commands/k8s/stack_lifecycle.py`, replace `PRODUCT_MANIFESTS_BY_STACK` and `PRODUCT_POST_HELM_BY_STACK` with `PRODUCT_BASE_STACKS = ("devops",)` and `PRODUCT_BASE_POST_HELM_KINDS = frozenset({"WorkflowTemplate", "CronWorkflow"})`. Add `_product_base_build(product, *, dry_run)`, which builds `product` with `build_manifest_path(product, local_read=True, offline=dry_run)`, keeps the error of a failed build as one line in a dry run, parses the text with `yaml.safe_load_all` and `YAML_SAFE_LOADER`, and returns the documents before the Helm step and the documents whose `kind` the constant names, plus the failure. Add `_apply_product_base` and `_delete_product_base`, which write the documents of a part with `yaml.safe_dump_all(..., sort_keys=False)` and call `kubectl apply -f -`, or `kubectl delete -f -` in the reverse of the part. Drop the two product lines of `_collect_deploy_targets` and of `_collect_teardown_targets`. In `_stack_roots`, take the product base from `resolve_product_root`, use `PRODUCT_BASE_STACKS` for the stacks that need it, and exit 1 with `ERRORS.k8s.product_base_not_kustomization` when `is_kustomization(product)` is false. Apply the before-Helm part in `_deploy_native_manifests` before the environment manifests and the path sources, and the after-Helm part in `deploy_stack` after `_apply_post_helm_paths`, with the warning of `MESSAGES.k8s.post_helm_apply_failed` and no apply for each kind that the cluster does not serve. Add `product_base` (with `before_helm` and `after_helm`) and `product_base_failure` to the details of the dry run of `deploy-stack`. Add `product_base_not_kustomization` to `ERRORS.k8s` in `src/devops_cli/lang/en/errors.py`, naming the folder, `--product-dir` and `kustomization.yaml`.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py tests/commands/k8s/test_k8s_rag_ingest_manifests.py tests/commands/k8s/test_k8s_mcp_server_check.py` passes
- [ ] 1.3 Run `uv run devops docs generate` for the new message, and keep the module green.
  - Verification: `$ uv run devops docs check`

## 2. The teardown deletes the build of the product base in reverse

Kind: behavior. Reads: `src/devops_cli/commands/k8s/stack_lifecycle.py`, `tests/commands/k8s/test_k8s_devops_stack.py`. Changes: `src/devops_cli/commands/k8s/stack_lifecycle.py`, `tests/commands/k8s/test_k8s_devops_stack.py`.

- [ ] 2.1 Write a test in `tests/commands/k8s/test_k8s_devops_stack.py` that runs `teardown-stack --stack devops --dry-run --product-dir <fixture>` on a fixture product base that holds a WorkflowTemplate, a ConfigMap, and an Ingress after a Middleware, and asserts that `details.product_base_deletes` is the reverse of the objects of `details.product_base` of the deploy dry run: the WorkflowTemplate first, then the ConfigMap, then the Ingress before the Middleware. The test fails on the base, whose plan holds no such key.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py` fails on the base
- [ ] 2.2 In `src/devops_cli/commands/k8s/stack_lifecycle.py`, delete the after-Helm part of the build in `teardown_stack` before `_delete_post_helm_paths`, and the before-Helm part after the manifest deletes, each in the reverse of its own order through `_delete_product_base`. Add `product_base_deletes` and `product_base_failure` to the details of the dry run of `teardown-stack`.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_devops_stack.py` passes

## 3. The order of the build of the real product base

Kind: manifests. Reads: `k8s/devops/kustomization.yaml`, `k8s/devops/roadmap-service/middleware.yaml`, `k8s/devops/roadmap-service/ingress.yaml`. Changes: `k8s/devops/kustomization.yaml`.

- [ ] 3.1 Add `sortOptions` with `order: legacy`, `legacySortOptions.orderFirst` and `legacySortOptions.orderLast` to `k8s/devops/kustomization.yaml`, as the design gives them. `orderFirst` lists the default first kinds of Kustomize with `NetworkPolicy` and `Middleware` after `PriorityClass`, and `orderLast` lists the two webhook kinds. Then the build puts each PriorityClass and each NetworkPolicy before the Deployments and the CronJobs, Middleware `roadmap-service-rate-limit` before Ingress `roadmap-service`, and ServiceAccount, ConfigMap, PersistentVolumeClaim and Service before the Deployments. The check needs access to github.com. It fails on the base, where the build puts the PriorityClasses after the Services, and the NetworkPolicies and the Middleware after the workloads and the Ingress.
  - Verification: `$ uv run python -c 'import subprocess,yaml; d=[x for x in yaml.safe_load_all(subprocess.run(["kubectl","kustomize","k8s/devops"],capture_output=True,text=True,check=True).stdout) if x]; k=[x["kind"] for x in d]; w=min(k.index("Deployment"), k.index("CronJob")); assert max(i for i,x in enumerate(k) if x in ("PriorityClass","NetworkPolicy","ServiceAccount","ConfigMap","PersistentVolumeClaim","Service")) < w and k.index("Middleware") < k.index("Ingress")'`
- [ ] 3.2 Validate the changed manifest with the hooks of the repository.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`

## 4. The build of the real product base holds the four files

Kind: other. Reads: `k8s/devops/kustomization.yaml`, `src/devops_cli/commands/k8s/stack_lifecycle.py`. Changes: none.

- [ ] 4.1 Build the real product base in a checkout with access to github.com, and read the build: it holds `PriorityClass batch`, `platform` and `service`, `CronJob service-probe`, `NetworkPolicy grade-check-loki-egress` and `WorkflowTemplate devops-cli-noop`. Each kind that the base holds is either in `PRODUCT_BASE_POST_HELM_KINDS` or one that no chart of the stack provides.
  - Verification: `$ uv run python -c 'import subprocess,yaml; d=[x for x in yaml.safe_load_all(subprocess.run(["uv","run","devops","kustomize","build","k8s/devops"],capture_output=True,text=True,check=True).stdout) if x]; n={(x["kind"],x["metadata"]["name"]) for x in d}; assert {("PriorityClass","batch"),("PriorityClass","platform"),("PriorityClass","service"),("CronJob","service-probe"),("NetworkPolicy","grade-check-loki-egress"),("WorkflowTemplate","devops-cli-noop")} <= n'`
- [ ] 4.2 Run the dry run of the real product base. It sends no request, so it exits 0, lists no object under `details.product_base`, and gives the failure of the remote base of `valkey-roadmap` as one line under `details.product_base_failure`. The teardown dry run does the same under `details.product_base_deletes`.
  - Verification: `$ uv run devops k8s deploy-stack --stack devops --dry-run`
  - Verification: `$ uv run devops k8s teardown-stack --stack devops --dry-run`

## 5. The documents name the build of the product base

Kind: documents. Reads: `k8s/README.md`, `docs/CLUSTER.md`. Changes: `k8s/README.md`, `docs/CLUSTER.md`.

- [ ] 5.1 In the paragraph of `k8s/README.md` that tells how to register a manifest, replace the clause that names `PRODUCT_MANIFESTS_BY_STACK` and `PRODUCT_POST_HELM_BY_STACK` with the rule that a file of the product base is a resource of `k8s/devops/kustomization.yaml`. `deploy-stack` builds that file with Kustomize, as Argo CD builds it. An object whose kind comes from the CRDs of a chart of the stack goes after the Helm step. Say that the dry run of a product base with a remote base lists the failure and no object, because a dry run sends no request.
  - Verification: `$ uv run devops docs check`
- [ ] 5.2 In `docs/CLUSTER.md`, say that `devops k8s deploy-stack` builds `k8s/devops/kustomization.yaml` with `kubectl kustomize` and applies each object of that build, as Argo CD does. The objects whose kind a chart provides go after the Helm step.
  - Verification: `$ uv run devops docs check`
- [ ] 5.3 Check that neither document names a removed constant, and that both name the kustomization.
  - Verification: `$ ! git grep -n "PRODUCT_MANIFESTS_BY_STACK\|PRODUCT_POST_HELM_BY_STACK" k8s/README.md docs/CLUSTER.md`
  - Verification: `$ git grep -n "k8s/devops/kustomization.yaml" k8s/README.md docs/CLUSTER.md`

## 6. The checks of the change

Kind: other. Reads: the tree. Changes: none.

- [ ] 6.1 Run the scoped tests and the hooks over the files of the change, and check that no file of the repository names a removed constant.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s tests/k8s`
  - Verification: `$ uv run pre-commit run --from-ref origin/main --to-ref HEAD`
  - Verification: `$ ! git grep -n "PRODUCT_MANIFESTS_BY_STACK\|PRODUCT_POST_HELM_BY_STACK" src/ tests/ k8s/ docs/ openspec/specs/`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
- Pending a person: decide whether the dry run of the real product base may build with the normal environment (one owner exception, see the proposal).
