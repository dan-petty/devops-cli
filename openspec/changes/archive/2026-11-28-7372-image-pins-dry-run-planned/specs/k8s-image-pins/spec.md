## MODIFIED Requirements

### Requirement: A dry run renders and resolves nothing
`devops k8s image-pins --dry-run` SHALL start no render, no fetch, and no resolve, SHALL send no request, SHALL print each planned `git` fetch command of another repository through the shared planned-command message before the resolution preview line, and SHALL name the request that a run sends for each image.

#### Scenario: A dry run
- **WHEN** a person runs `devops k8s image-pins --dry-run`
- **THEN** no request reaches a registry and the output names `HEAD https://<registry>/v2/<repository>/manifests/<reference>`

#### Scenario: One source of another repository
- **WHEN** a person runs `devops k8s image-pins --k8s-dir <tree>/k8s --dry-run` on a tree whose Application names `https://github.com/example/product` at `main`
- **THEN** the output prints a planned command line that names `git`, `fetch`, and `https://github.com/example/product` before the resolve-request preview line, prints each planned chart command once, and runs no `fetch`, `helm`, or `kustomize` subprocess

#### Scenario: A tree with no source of another repository
- **WHEN** a person runs `devops k8s image-pins --dry-run` on a tree whose Applications name only the origin
- **THEN** the output prints no line with `fetch`
