# Proposal: #11567

## Why
`CATALOG.md` of an environment tree does not say which repository holds a service, so a reader cannot see where to change it (#11567). The environment tree cannot add a field for it: `CatalogServiceEntry` refuses each field that it does not know. The Argo CD Applications hold the repository already, in the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo`.

## What Changes
- `devops k8s catalog` shows the repositories of each service in the new column `Repository` of `CATALOG.md` and in the field `repositories` of the JSON output. They come from the labels of the Applications of the service, sorted, one time each.
- `devops k8s catalog --check` exits 1 when an Application of a service does not have the two labels with a value. The error names the service and the Application.
- An entry of `catalog.toml` can have `applications = []`, for a service that no Application of the tree deploys. Its repository is empty.

The change fits one pull request.

## Capabilities
- `k8s-service-catalog`: the repositories of a service, and the check of the labels.

## Impact
`CATALOG.md` gets one more column, so `--check` fails in an environment tree until `devops k8s catalog` writes the file again. homelab does it with `make k8s-catalog` in the pull request that updates devops-cli.

## Feasibility
The command of this change ran on the tree of homelab on 2026-12-25: 50 services, 43 with `dan-petty/homelab`, 6 with `dan-petty/devops-cli` and 1 with both. No Application of a service is without its labels.

## Existing Tool Considered
The alternatives check of #11567 found no tool. ADR 0072 refuses a catalog platform such as Backstage. The labels are the ones of `OWNER_LABEL` and `REPO_LABEL` in `src/devops_cli/k8s/cluster_job.py`, so the change adds no second name for them.
