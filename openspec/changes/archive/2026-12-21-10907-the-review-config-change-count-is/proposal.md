# Proposal: #10907

## Why

The self-improvement section counted the changes of `kube_configmap_info` of the ConfigMap `devops-cli-config`. kube-state-metrics gives that gauge the value 1 at all times, so the count was always 0, and no effect row got the config confounder flag. The read also ran in the review of each repository.

## What Changes

- The count reads `kube_configmap_metadata_resource_version`, which changes at each update of the ConfigMap.
- The query adds `namespace=~"{namespaces}"` next to `namespace="devops"`, so only the review whose namespaces hold `devops` reads it. With no namespace, the review sends no ConfigMap read.
- The review gives its namespaces to the self-improvement section, as it does to the SRE section.

## Capabilities

- `roadmap-project-review-namespaces`

## Impact

The devops-cli review shows real ConfigMap changes (8 in the 7 days to 2026-12-21), and its effect rows can get the flag `config changed`. Other reviews show no ConfigMap change, as before.

## Feasibility

Live on 2026-12-21: `sum(changes(kube_configmap_info{namespace="devops", configmap="devops-cli-config"}[7d]))` gives 0, and `changes(kube_configmap_metadata_resource_version{...}[7d])` gives 8.

## Existing Tool Considered

The metric `kube_configmap_metadata_resource_version` of kube-state-metrics, and the namespace intersection of #10853. No new code path.
