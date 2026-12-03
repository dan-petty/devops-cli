# Design

## Decisions

- **The AppProjects file is the sibling of the root Application**: The command resolves one file, `EnvironmentTree.root_application` at `src/devops_cli/k8s/environment.py:69`, which is `argocd/bootstrap/bootstrap.yaml` under the tree root, and the option `--root-app` names any file. So `bootstrap_manifests` reads `appprojects.yaml` beside the file that the command applies, and one rule covers the tree and a copy of it, such as the `--root-app <temp-dir>/bootstrap.yaml` of `docs/HOMELAB_REPO_SWITCH.md:157`.
- **The plan holds one request for each manifest**: `plan_argocd_bootstrap_gitops` at `src/devops_cli/argo/argo_plans.py:105` builds the request list that the dry run prints, and `render_request_plan` at `src/devops_cli/dry_run/requests.py:49` numbers the requests in the order of the list, so two requests show the order in which the command applies the two files. The placeholder of the target is `<app-project>` for the projects file and `<root-app>` for the Application, so the line of the Application stays as it is.
- **The command applies each manifest through the custom resource API**: `src/devops_cli/commands/argo.py:458` calls `apply_application`, which is `apply_resource` of `src/devops_cli/argo/crd.py:279` with the plural `applications`. The loop calls `apply_resource` with the plural of each manifest, so the AppProject takes the same path as the Application and `git grep -n kubectl -- src/devops_cli/commands/argo.py` still exits 1.
- **Every YAML document of a file is applied**: a projects file may declare several AppProjects, and `kubectl apply -f` applies each document of a file. `_load_manifests` reads the documents with `yaml.safe_load_all`, and the root Application of one document loads unchanged.
- **The success line names the kind, the name and the path**: the command prints one line for each applied manifest with the kind that `BootstrapManifest` carries, so a person sees which file gave which resource.
- **The help names the AppProjects**: the docstring of `cd_apps_bootstrap_gitops` is the source of the section of `docs/commands/argo.md`, which `uv run devops docs generate` writes, so the help and the reference say the same sentence.
- **The workspace check stays on the root Application**: the AppProjects file sits in the same folder as the root Application, so the check at `src/devops_cli/commands/argo.py:440` that keeps the manifest inside the checkout, the current folder or the temporary folder covers the sibling file too.

## Rejected alternatives

- **One `kubectl apply -f` call with two files**: a plan test could not assert two requests, and the dry run would print one line for two files, so the order would be implicit in the call. The request list of `src/devops_cli/argo/argo_plans.py:114` is the only place that the dry run reads.
- **An `EnvironmentTree.app_projects` property**: the command with `--root-app` (the option at `src/devops_cli/commands/argo.py:388`) resolves no tree, so the property would serve one of the two paths only, and `docs/HOMELAB_REPO_SWITCH.md:157` points `--root-app` at a copy outside any tree.
- **Run `kubectl apply -f` in the real run**: it replaces the custom resource path that `src/devops_cli/argo/crd.py:282` documents as the apply "without `kubectl apply`", and the command would need the kubectl binary and its kubeconfig on the host.
- **A new option `--app-projects`**: the file sits beside the root Application in every tree that `src/devops_cli/k8s/environment.py:28` names, so an option would add a way to apply a project of a folder that the Application does not name.
- **A branch that calls `apply_application` for the Application and a new `apply_app_project` for the project**: `apply_application` is 4 lines over `apply_resource` (`src/devops_cli/argo/crd.py:279`), and a second method beside it splits one loop into two branches that differ in the plural alone.

## Security

The command reads one more file of the environment tree, `appprojects.yaml`, and applies it with the kubeconfig of the context that the run already uses, as it applies the root Application now. An AppProject narrows what an Application of that project may create, so the apply gives the cluster the rule that the tree declares and takes none away. The change adds no credential, opens no network endpoint, and the dry run sends no request.
