# rag-search-model-check Specification

## Purpose

Define how a RAG search compares the embedding model recorded in a Qdrant collection with the configured model, and how it treats a collection that a rebuild changed.

## ADDED Requirements

### Requirement: A rebuilt collection with a new model is accepted

When the cached model of a collection differs from the configured model, the retriever SHALL read the model that the collection records again, replace the cached model with that value, and compare again. It SHALL raise no `EmbeddingsError` when the model that it reads again equals the configured model.

#### Scenario: A rebuilt collection with a new model is accepted

- **WHEN** a search with model A caches model A, the Qdrant double then records model B, and a search runs with model B
- **THEN** the second search raises no `EmbeddingsError`, and the double records a second `scroll_points` call and a second `search_points` call

### Requirement: The cache takes the re-read model

The retriever SHALL store the model that it reads again from the collection as the cached model of that collection.

#### Scenario: A later search with the old model raises

- **WHEN** a search with model A caches model A, the Qdrant double then records model B, a search with model B accepts the re-read, and a search runs with model A
- **THEN** the third search raises `EmbeddingsError` with collection model B and configured model A

### Requirement: A real mismatch still raises

The retriever SHALL raise the model mismatch error when the model that it reads again still differs from the configured model.

#### Scenario: The collection still records the cached model

- **WHEN** a search caches model A, the Qdrant double still records model A, and a search runs with model B
- **THEN** the second search raises `EmbeddingsError` with collection model A and configured model B

### Requirement: A matching cached model reads no collection

The retriever SHALL skip the collection read when its cached model equals the configured model.

#### Scenario: Two searches with the same model

- **WHEN** two searches run with model A and the Qdrant double records model A
- **THEN** the double records one `scroll_points` call

### Requirement: A collection with no model raises no error

The retriever SHALL cache an empty model and raise no error when the collection that it reads again holds no recorded model.

#### Scenario: A cleared collection is accepted

- **WHEN** a search caches model A, the Qdrant double then holds no points, and a search runs with model B
- **THEN** the second search raises no `EmbeddingsError`

### Requirement: One re-read for each mismatched search

The retriever SHALL read the collection one time on each search whose cached model differs from the configured model.

#### Scenario: Two mismatched searches read the collection twice

- **WHEN** two searches run with model B and the Qdrant double records model A
- **THEN** each search raises `EmbeddingsError` and the double records two `scroll_points` calls
