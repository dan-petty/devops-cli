# analogy-retrieval Specification

## Purpose

The nodes that the cross-domain analogy retriever of `devops ai research analogies` reads, and where those nodes come from.

## Requirements

### Requirement: The analogy retriever reads only the bundled articles

`AnalogicalPatternRetriever.retrieve_analogies` SHALL read the bundled knowledge-base articles under `src/devops_cli/ai/knowledge_base/`. It SHALL hold no Qdrant client and SHALL make no Qdrant query.

#### Scenario: A store that refuses a scroll

- **WHEN** `devops ai research analogies` runs while a `FakeQdrantClient` whose `scroll_points` raises `QdrantClientError` is installed
- **THEN** the command exits 0, returns at least one analogy of the bundled articles, and the fake records no `scroll_points` call
