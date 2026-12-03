# Proposal: #8162

## Why

#8162: `devops argo cd applications bootstrap-gitops` applies the root Application of the environment tree and nothing else. That Application names the AppProject `root`, and only `argocd/bootstrap/appprojects.yaml` of the same folder declares it. Argo CD refuses an Application whose project does not exist (InvalidSpecError), so on a new or recovered cluster `bootstrap` cannot sync, and a person applies the projects file by hand first.

## What Changes

- `bootstrap_manifests` of `src/devops_cli/argo/argo_plans.py` gives the manifests of a bootstrap in order: `appprojects.yaml` beside the root Application, then the root Application. A folder with no `appprojects.yaml` gives the root Application alone.
- `plan_argocd_bootstrap_gitops` builds one `kubectl apply -f` request for each manifest of `bootstrap_manifests`, so the dry run lists the AppProjects apply before the Application apply.
- `cd_apps_bootstrap_gitops` of `src/devops_cli/commands/argo.py` applies each manifest of `bootstrap_manifests` through the Argo CD custom resource API, the AppProject before the Application, and prints one line for each applied resource.
- `_load_manifests` reads every YAML document of a file, so a projects file that declares several AppProjects applies them all, while `_load_manifest` keeps enforcing one document for `workflows_submit`.
- `CONST_ARGO_PLURAL_APP_PROJECTS` in `src/devops_cli/config/constants.py` names the plural `appprojects` of the API.
- The help of the command says that it applies the AppProjects of the tree before the root Application, and `docs/commands/argo.md` holds that help.
- The Bootstrap & Adoption section of `k8s/README.md` says that the command applies the AppProjects file of the folder before the root Application, so no person applies it by hand first.

The command changes what a user observes: the cluster holds the AppProject before the Application, and the dry run lists two applies. So the change carries a spec delta of the capability `k8s-environment-root`.

The change fits one pull request.

## Capabilities

`k8s-environment-root`: the bootstrap of a tree applies the AppProjects of the tree before the root Application, and the plan and the dry run list them in that order.

## Impact

- On a new or recovered cluster, `bootstrap` syncs in the run of the command, and no person applies `appprojects.yaml` by hand first.
- A tree that holds `appprojects.yaml` beside its root Application gains one more apply per run of the command, and one more line in its dry run.
- A tree without that file keeps one apply, the root Application.
- A projects file that declares several AppProjects applies each of them, as `kubectl apply -f` does.

## Feasibility

The premise holds on the base commit `a41f5c625`, and the probe of the item read the staging commit and gave these lines:

- The path `k8s/argocd/bootstrap/bootstrap.yaml` is no file of the staging commit. Commit 66cb933ee 2026-11-26 refactor(k8s): delete the environment files from devops-cli (#7317) deleted or renamed it.
- The path `k8s/argocd/bootstrap/appprojects.yaml` is no file of the staging commit. No commit in the history deleted or renamed it.
- The path `k8s/README.md` is a file of the staging commit.
- The path `src/devops_cli/argo/argo_plans.py` is a file of the staging commit.

The two manifests live in the environment tree of an infra repo, which this repository does not ship: `src/devops_cli/k8s/environment.py:28` names `argocd/bootstrap/bootstrap.yaml` under the root of that tree. So the change adds no manifest file here, and it reads the two files of the tree.

The ordering problem holds, with one correction of mechanism. This run built a copy of a tree that holds both files and ran `uv run devops argo cd applications bootstrap-gitops --dry-run` in it. It printed `Plan for bootstrapping GitOps root application` and `1. kubectl apply -f /tmp/env8162/repo/k8s/argocd/bootstrap/bootstrap.yaml`: one request, and the `appprojects.yaml` of the same folder appears nowhere. The real run sends no kubectl call: `git grep -n kubectl -- src/devops_cli/commands/argo.py` exited 1, and `src/devops_cli/commands/argo.py:458` applies through `get_argo_crd_service(context=context).apply_application(...)`. The plan line is the dry run's form of that apply, so the AppProject request belongs in `plan_argocd_bootstrap_gitops` and the apply belongs beside `apply_application`.

The first checks of the implementation against the real system, each with its command:

- `uv run devops ci test tests/argo/test_argo_plans.py` fails on the base: the plan of a folder that holds both files holds one request, and it names the root Application.
- `uv run devops ci test tests/commands/test_environment_root_commands.py` fails on the base: the cluster fake records `create_namespaced_custom_object` for `applications` alone.
- Pending a person, on a new cluster after the merge: `uv run devops argo cd applications bootstrap-gitops` exits 0, `kubectl -n argocd get appproject root` prints the project, and `kubectl -n argocd get application bootstrap -o jsonpath='{.status.sync.status}'` prints `Synced`.

## Existing Tool Considered

kubectl (`https://github.com/kubernetes/kubectl`, Apache-2.0, maintained) is the tool that the alternatives check of the issue records as in use, and the request of `src/devops_cli/argo/argo_plans.py:113` already names it. It applies named manifest files, so the change adds no library and builds no tool. It adds `bootstrap_manifests` and `BootstrapManifest` to `src/devops_cli/argo/argo_plans.py` (about 20 lines) and one constant to `src/devops_cli/config/constants.py`, and it keeps `_load_manifest` of `src/devops_cli/commands/argo.py:109` as a single-document wrapper over `_load_manifests` because `workflows_submit` at `src/devops_cli/commands/argo.py:730` calls it. It deletes no internal code. The cost of the change is about 45 lines and 10k tokens to build, keep and fix, and the elapsed time of one implementation step.
