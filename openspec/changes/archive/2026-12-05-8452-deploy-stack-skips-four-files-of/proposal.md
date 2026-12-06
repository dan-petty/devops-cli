# Proposal: #8452

## Why

`devops k8s deploy-stack --stack devops` applies only the files of the product base `k8s/devops` that two hand lists name: `PRODUCT_MANIFESTS_BY_STACK` and `PRODUCT_POST_HELM_BY_STACK` in `src/devops_cli/commands/k8s/stack_lifecycle.py`. Argo CD builds the full kustomization `k8s/devops/kustomization.yaml`. Four of its resources are in neither list: `priorityclasses.yaml` (#8384), `service-probe.yaml` (#6958), `networkpolicy-grade-check.yaml` (#8391) and `workflowtemplate-devops-cli-noop.yaml` (#7871).

A cluster without Argo CD then holds no PriorityClass. The Priority admission controller rejects each pod that names one. Deployment `roadmap-service` names `service` (`k8s/devops/roadmap-service/deployment.yaml`). The runner, stage and planner Jobs name `batch`. So these pods do not start. The service probe reads the missing CronJob `service-probe` and fails with `MESSAGES.k8s.job_cronjob_missing` (`src/devops_cli/k8s/service_probe.py`). The grade-check pods get no network rules, and WorkflowTemplate `devops-cli-noop` is not there.

`k8s/README.md` requires each file of the product base in one of the two lists. So a hand list drifts each time a file comes. Two of the four files came on 2026-12-04. #8452.

The counts in this change are a snapshot of `origin/main` at d7d9156d4. The implement step measures them again after a rebase.

## What Changes

- `deploy-stack` builds the product base with `kubectl kustomize` and applies each object of that build, as Argo CD does. `teardown-stack` deletes those objects in reverse. The two hand lists go, with the 47 paths that they hold: 35 and 12.
- `PRODUCT_BASE_STACKS = ("devops",)` names the stacks whose product base is a kustomization. The folder is the one that `--product-dir` names, else `k8s/devops` of the checkout, which `resolve_product_root` already returns. The command stops with `ERRORS.k8s.product_base_not_kustomization` when that folder holds no kustomization.
- `PRODUCT_BASE_POST_HELM_KINDS = frozenset({"WorkflowTemplate", "CronWorkflow"})` names the kinds that the chart `argo-workflows` of the `infra` stack provides. The code splits the build by kind. The objects of those kinds go after the Helm step. Each other object goes before the charts.
- `k8s/devops/kustomization.yaml` sets `sortOptions.legacySortOptions` so that the build puts the PriorityClasses and the NetworkPolicies before the workloads, and Middleware `roadmap-service-rate-limit` before Ingress `roadmap-service` (#2476). The block repeats the default first kinds of Kustomize, because a custom `orderFirst` replaces them. Argo CD builds the same file, so the two paths hold one order.
- The dry run of `deploy-stack` lists the objects of the build under `details.product_base.before_helm` and `details.product_base.after_helm`. `details.product_base_failure` gives the error of a build that failed, as one line. The dry run of `teardown-stack` lists the objects under `details.product_base_deletes`, in the order of the deletes, and gives that error under `details.product_base_failure`.
- The dry run builds the product base with no route to a host, as it builds each path source. It sends no request. The real product base names a remote base, so its dry run lists the failure and no object (see Impact).
- `k8s/README.md` and `docs/CLUSTER.md` name `k8s/devops/kustomization.yaml` as the source of the product base.
- The delta of `k8s-environment-root` MODIFIES the requirement "deploy-stack reads the product base apart from the tree" and ADDS six requirements: the build, the order of the build, the order of the kustomization, the chart kinds after the Helm step, the teardown in reverse, and the module without a list of the base. It also ADDS the requirement for the documents. The delta of `argo-workflow-templates` MODIFIES "The devops stack applies both files after the charts". The delta of `research-sweep` MODIFIES "CronJob manifest joins the devops stack". The delta of `searxng-service` REMOVES "The deploy stack and the kustomizations list every file" and MODIFIES "A ServiceMonitor scrapes the engine metrics". Each of these names a removed constant.
- The change alters what a command prints and applies, so it carries a delta. No setting, no command and no option is new.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-environment-root`: MODIFIES "deploy-stack reads the product base apart from the tree", so the command builds the folder instead of reading a list of files. ADDS "The product base is built with Kustomize", "The deploy keeps the order of the Kustomize build", "The kustomization orders the base for the two order rules", "The objects of a chart kind go after the Helm step", "The teardown deletes the build of the product base in reverse", "The module holds no list of the files of the product base" and "The documents name the build of the product base".
- `argo-workflow-templates`: MODIFIES "The devops stack applies both files after the charts", so ConfigMap `artifact-repositories` goes before the Helm step and WorkflowTemplate `argo-artifacts-test` after it, because of its kind.
- `research-sweep`: MODIFIES "CronJob manifest joins the devops stack", so the CronJob is a resource of the kustomization.
- `searxng-service`: REMOVES "The deploy stack and the kustomizations list every file" and MODIFIES "A ServiceMonitor scrapes the engine metrics", because both name a removed constant.

## Impact

- Code: `src/devops_cli/commands/k8s/stack_lifecycle.py` and `src/devops_cli/lang/en/errors.py` (one message).
- Manifests: `k8s/devops/kustomization.yaml`.
- Documents: `k8s/README.md`, `docs/CLUSTER.md`, and `docs/CLI_REFERENCE.md` if `devops docs generate` writes a change.
- Tests: `tests/commands/k8s/test_k8s_devops_stack.py`, `tests/commands/k8s/test_k8s_rag_ingest_manifests.py`, `tests/commands/k8s/test_k8s_mcp_server_check.py`.
- Overlap: open PR #8652 edits `PRODUCT_POST_HELM_BY_STACK`, `k8s/devops/kustomization.yaml` and `tests/commands/k8s/test_k8s_devops_stack.py`. The PR that merges second rebases. If #8652 merges first, the implement step deletes the entries that it adds.
- Dry run of the real base: `k8s/devops/valkey-roadmap/kustomization.yaml` names a remote base of dan-petty/infra. A build with no route to a host fails at that fetch. So `devops k8s deploy-stack --stack devops --dry-run` lists no object of the real base and gives the failure under `details.product_base_failure`. Today it lists 47 file paths. Acceptance criteria 3 and 4 of #8452 ask for a dry run that lists the objects of the real base. That needs a request to github.com, and the rule "a dry run sends no request" (owner, 2026-10-04) and the requirement of `k8s-helm-deploy` forbid it. This plan keeps the rule. The proof of the real base is `uv run devops kustomize build k8s/devops`, which is not a dry run. The owner can allow one exception for this build. That exception needs a delta that MODIFIES the requirement of `k8s-helm-deploy`.
- A real deploy stops with exit 1 when the API server refuses an object of the product base. Today a per-file apply of the product base ignores that failure (`check=False`). The after-Helm part keeps the warning and the skip of `_apply_post_helm_paths` for a kind that the cluster does not serve. So `--stack devops` on a cluster without Argo Workflows still applies the rest.
- Two requirements of `searxng-service` name the two removed constants and the folder `k8s/devops/searxng/`, which #7816 moved to dan-petty/infra and dan-petty/homelab. The delta of this change fixes the two names of the constants, as AGENTS.md rule 8 asks. The other mentions of the moved folder in that spec are stale before this change, and this change does not rewrite them.
- No dependency and no new setting. The message `ERRORS.k8s.product_base_not_kustomization` is new, so `uv run devops docs generate` runs.

## Feasibility

The premise holds on `origin/main` at d7d9156d4, with `kubectl` and Kustomize v5:

- `kubectl kustomize k8s/devops` renders 70 objects, with access to github.com. It holds the objects of the four files: `PriorityClass` `batch`, `platform` and `service`, `CronJob` `devops/service-probe`, `NetworkPolicy` `devops/grade-check-loki-egress`, and `WorkflowTemplate` `devops/devops-cli-noop`.
- The default build order does not meet the two order rules of the hand list. The PriorityClasses come after the Services, the NetworkPolicies come after the workloads, and Middleware `roadmap-service-rate-limit` comes after Ingress `roadmap-service`.
- A probe of the plan run copies `k8s/devops` to a scratch folder, removes the folder `valkey-roadmap` and adds the `sortOptions` block of the design. The copy renders 63 objects. ServiceAccount, PersistentVolumeClaim, ConfigMap and Service come first. Then come the 3 PriorityClasses, the 17 NetworkPolicies and the Middleware, then the 2 Deployments and the 8 CronJobs, and Ingress comes after them. A block that lists only `PriorityClass`, `NetworkPolicy` and `Middleware` in `orderFirst` puts ServiceAccount, ConfigMap, PersistentVolumeClaim and Service after the Deployments, so the design repeats the default kinds.
- The constants are `PRODUCT_MANIFESTS_BY_STACK` and `PRODUCT_POST_HELM_BY_STACK`. `_collect_deploy_targets` adds them to `all_manifests` and `all_post_helm`. `_collect_teardown_targets` reverses them. `_stack_roots` requires the product folder.
- The kustomization names 35 resources: 32 files and 3 folders (`mcp-server`, `roadmap-service` and `valkey-roadmap`). The two lists name 47 paths: 35 and 12. A probe of the plan run compares the files of the kustomization with the two lists. It prints exactly four files in neither list: `priorityclasses.yaml`, `service-probe.yaml`, `networkpolicy-grade-check.yaml` and `workflowtemplate-devops-cli-noop.yaml`.
- The four files came from four merged changes: `git log --diff-filter=A --oneline -1 -- k8s/devops/priorityclasses.yaml` gives #8384, and the same command gives #6958 for `service-probe.yaml`, #8391 for `networkpolicy-grade-check.yaml` and #7871 for `workflowtemplate-devops-cli-noop.yaml`.
- `_path_build` builds a path source with `build_manifest_path(folder, local_read=True, offline=True)`. `run_subprocess` lets a call with `local_read=True` run in a dry run (`src/devops_cli/core/process.py`). `build_manifest_path` (`src/devops_cli/k8s/template.py`) builds a folder that holds a kustomization. It falls back to a plain concatenation of its YAML files when it holds none, so the command must refuse a product base with no kustomization.
- The tests that read the constants: `git grep -n "PRODUCT_MANIFESTS_BY_STACK\|PRODUCT_POST_HELM_BY_STACK" tests/` gives `tests/commands/k8s/test_k8s_devops_stack.py` and `tests/commands/k8s/test_k8s_mcp_server_check.py`. A third test reads the real base without the constants: `tests/commands/k8s/test_k8s_rag_ingest_manifests.py` asserts that the dry run of `--stack all` prints `k8s/devops/workflowtemplate-rag-ingest.yaml` and `k8s/devops/cronworkflow-rag-ingest.yaml`.
- Unverified: the objects of the remote base of `valkey-roadmap`, because the plan run has no access to github.com. The kind split holds for them only if they have no kind of a chart. The implement step builds the real base and checks this.
- The checks of the plan are `uv run pytest -n 4 <path>`, `uv run pre-commit run <hook> --hook-stage manual --all-files`, `uv run devops docs check` and `uv run devops kustomize build k8s/devops`.

## Existing Tool Considered

Kustomize (`kubectl kustomize`, `kubectl apply -k`), Apache-2.0, maintained. The alternatives check of 2026-12-04 in the issue gives it as `in-use`: the repository builds `k8s/devops` with it for Argo CD, for the hooks `kube-linter` and `kubeconform`, for `devops k8s lint`, `devops k8s image-pins`, `devops kustomize build` and the path sources of each Application. The change builds no code of its own. It calls `kubectl kustomize` on the product base and applies the build, so it costs 0 tokens and 0 minutes to keep and fix. It deletes the two constants, the 47 paths that they hold, the two product branches of `_collect_deploy_targets` and `_collect_teardown_targets`, and the tests that read the two lists or the file names of the base. One split stays in code, the post-Helm kinds, because the tool covers no split of an apply around a Helm step. It names kinds, not files, so a new file of the base adds no line.
