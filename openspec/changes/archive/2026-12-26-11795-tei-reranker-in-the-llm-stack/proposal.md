# Proposal: Apply the TEI reranker with the llm stack

## Why

`devops k8s deploy-stack --stack llm` applies only the paths that its tables name. No table named `llm/tei-reranker.yaml`, so a deploy on a cluster with no Argo CD left the rerank route of the gateway with no backend.

## What Changes

- `POST_HELM_BY_STACK` names `llm/tei-reranker.yaml`. The file holds a `PodMonitor`, whose CRD comes with a chart.
- The change `2026-12-26-7365-tei-servers-in-the-llm-stack` holds the design, the requirements and the tasks of both issues, because they edit the same table.

## Capabilities

The requirement changes are in the change of #7365.

## Impact

A deploy of the stack `llm` also applies the reranker.

## Existing Tool Considered

No tool covers the need: the change is one line in a table of this repository.
