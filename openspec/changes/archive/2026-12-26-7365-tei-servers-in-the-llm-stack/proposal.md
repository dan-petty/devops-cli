# Proposal: #7365

## Why

`devops k8s deploy-stack --stack llm` applies only the paths of the environment tree that its tables name. The gateway routes embeddings and reranking to two Text Embeddings Inference (TEI) servers. No table names their files, so on a cluster with no Argo CD both routes have no backend. ADR 0073 records that the update waited on the environment repository, which now has both files.

## What Changes

- The stack `llm` applies `llm/tei-embedding.yaml` before the charts.
- The stack `llm` applies `llm/tei-reranker.yaml` after the charts, because the file also holds a `PodMonitor` (#11795). Its CRD comes with a chart.
- `k8s/README.md` no longer lists the Secret `llm/valkey-runs-auth`. The secret registry of `push-secrets` lost this row with #8999.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-helm-deploy`: the two files of the TEI servers.

## Impact

- `teardown-stack --stack llm` also deletes both servers and the claim of the reranker, which holds only a model cache.
- An environment tree of another project needs both files, or `deploy-stack --stack llm` stops and names the missing file. It does the same for each other path of the table.

## Feasibility

The dry run on the environment tree of 2026-12-26 lists both files, and exits 0.

## Existing Tool Considered

No tool covers the need: the change adds two lines to a table of this repository. Cost: about 10,000 tokens and 20 minutes.
