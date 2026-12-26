# k8s-helm-deploy Specification Delta

## ADDED Requirements

### Requirement: deploy-stack applies the TEI servers with stack llm
The stack `llm` SHALL apply `llm/tei-embedding.yaml` of the environment tree before the Helm releases. It SHALL apply `llm/tei-reranker.yaml` as a post-Helm path, because the file also holds a `PodMonitor`.

#### Scenario: The dry run lists both files
- **WHEN** `devops k8s deploy-stack --stack llm --k8s-dir <tree> --dry-run` runs on an environment tree that holds both files
- **THEN** the command exits 0, `details.manifests` lists `<tree>/llm/tei-embedding.yaml`, and the list of the post-Helm paths holds `<tree>/llm/tei-reranker.yaml`
