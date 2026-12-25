# ai-model-metadata Specification

## Purpose

Read the real size and embedding dimension of an AI model from its name, and send the configured embedding model, so that no model gets the size, the dimension or the vectors of another model.

## Requirements

### Requirement: Parameter size of a model name

The parameter size of a model name SHALL be a float count in billions. The two factors of an `NxM` name SHALL be multiplied. A `b` suffix is billions. An `m` suffix after two digits or more is one thousandth of a billion. A name with no size SHALL give `None`, not 0.

#### Scenario: Mixtral and Gemma names
- **WHEN** the capability of `mixtral:8x22b`, `gemma3:270m` and `phi3:3.8b-mini-4k` is evaluated
- **THEN** the results are 176.0, 0.27 and 3.8

#### Scenario: A context length is no size
- **WHEN** the capability of `glm-4-9b-chat-1m`, `qwen2.5-turbo-1m` and `bge-m3:latest` is evaluated
- **THEN** the results are 9.0, `None` and `None`

### Requirement: Qwen3 embedding dimensions

The known dimension of `qwen3-embedding` SHALL be 1024 for the 0.6B size, 2560 for the 4B size, 4096 for the 8B size and 1024 for a name with no size. When a probe gives no dimension, the embedding engine SHALL use the known dimension of the longest known name that the model name holds.

#### Scenario: Qwen3 embedding lookup
- **WHEN** an engine with no node to probe gives the dimension of `qwen3-embedding`, `qwen3-embedding:0.6b`, `qwen3-embedding:4b`, `qwen3-embedding:8b` and `Qwen/Qwen3-Embedding-8B`
- **THEN** the dimensions are 1024, 1024, 2560, 4096 and 4096

### Requirement: No silent OpenAI model substitution

Each OpenAI-compatible embedding request SHALL name the configured model, with a gateway and with no gateway, also when the dimension of the model is not known. It SHALL NOT name another model in its place. When the endpoint refuses the model, the error SHALL name the model.

#### Scenario: Non-OpenAI model with no gateway
- **WHEN** direct requests with no gateway embed a text with `qwen3-embedding:0.6b`, `all-minilm` and `my-own-model`
- **THEN** each request names its configured model, and no request names `text-embedding-3-small`
