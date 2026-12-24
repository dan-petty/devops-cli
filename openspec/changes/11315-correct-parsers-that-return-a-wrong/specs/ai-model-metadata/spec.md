# Spec Delta

## Purpose

Read the real size, embedding dimension and request name of an AI model from its name, so a model is never given another model's size or replaced by a different embedding model.

## ADDED Requirements

### Requirement: Parameter size of a model name

Model parameter-size extraction SHALL return the count in billions as a float. It SHALL multiply the two factors of an `NxM` name, SHALL read a `b` suffix as billions and a `m` suffix as one thousandth of a billion. A name with no size SHALL give `None`, not 0.

#### Scenario: Mixtral and Gemma names
- **WHEN** the test evaluates the model capability of `mixtral:8x22b`, `gemma3:270m` and a name with no size
- **THEN** the first two give 176.0 and 0.27 billion parameters, and the last gives `None`, not 0.

### Requirement: Qwen3 embedding dimensions

`CONST_KNOWN_EMBEDDING_DIMENSIONS` SHALL give 1024 for the 0.6B size of `qwen3-embedding`, 2560 for its 4B size and 4096 for its 8B size. The embedding engine SHALL resolve a model's dimension from its size suffix, not only from its shared model family name.

#### Scenario: Qwen3 embedding lookup
- **WHEN** the test `tests/ai/rag/test_embedding_dimension.py` looks up the `qwen3-embedding-4b`, `qwen3-embedding-8b` and `qwen3-embedding-0.6b` entries and asks `EmbeddingsEngine.dimension` for `qwen3-embedding:0.6b`, `qwen3-embedding:4b` and `qwen3-embedding:8b`
- **THEN** the table entries give 2560, 4096 and 1024, the engine gives 1024, 2560 and 4096, and the bare `qwen3-embedding` entry stays 1024.

### Requirement: No silent OpenAI model substitution

For a direct OpenAI-compatible embedding request with no gateway, devops-cli SHALL send the configured model name when that model has a known embedding dimension, and SHALL raise a `ConfigurationError` that names the model otherwise. It SHALL NOT substitute `text-embedding-3-small`. A gateway request SHALL send the configured model name.

#### Scenario: Non-OpenAI model with no gateway
- **WHEN** the test sends a direct OpenAI-compatible embedding request with `qwen3-embedding:0.6b`, with `all-minilm` and with an unknown model, and no gateway
- **THEN** the first two requests name the configured model, the third raises an error that names the unknown model, and no request sends `text-embedding-3-small`.
