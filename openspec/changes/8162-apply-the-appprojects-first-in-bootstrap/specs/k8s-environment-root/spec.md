## ADDED Requirements

### Requirement: The bootstrap applies the AppProjects of the tree first
`devops argo cd applications bootstrap-gitops` SHALL apply the file `appprojects.yaml` beside the root Application of the environment tree before that Application, through the apply path of the Application, when the folder holds it. A folder with no such file SHALL keep the single apply of the root Application.

#### Scenario: A tree with both files
- **WHEN** the command runs on a tree that holds `k8s/argocd/bootstrap/appprojects.yaml` and `k8s/argocd/bootstrap/bootstrap.yaml`, against the cluster fake that records each custom resource call
- **THEN** the cluster fake receives the AppProject apply before it receives the Application apply

#### Scenario: A tree without the projects file
- **WHEN** the command runs on a tree that holds `k8s/argocd/bootstrap/bootstrap.yaml` and no `k8s/argocd/bootstrap/appprojects.yaml`, against the cluster fake
- **THEN** the cluster fake receives one custom resource apply, and it is for the root Application

### Requirement: The bootstrap plan lists the AppProjects request first
`plan_argocd_bootstrap_gitops` SHALL build one `kubectl apply -f` request for each manifest that the bootstrap applies, the AppProjects file before the root Application. The dry run of the command SHALL list the requests in that order and send none of them.

#### Scenario: The plan of a folder with both files
- **WHEN** `plan_argocd_bootstrap_gitops` runs on a folder with both files
- **THEN** the plan holds two requests, and the request of `appprojects.yaml` comes first

#### Scenario: The plan of a folder without the projects file
- **WHEN** `plan_argocd_bootstrap_gitops` runs on a folder that holds `bootstrap.yaml` and no `appprojects.yaml`
- **THEN** the plan holds one request, and it names `bootstrap.yaml`

#### Scenario: The dry run of a tree with both files
- **WHEN** `devops argo cd applications bootstrap-gitops --dry-run` runs on a tree with both files
- **THEN** the output lists the AppProjects apply before the Application apply, and it sends no request
