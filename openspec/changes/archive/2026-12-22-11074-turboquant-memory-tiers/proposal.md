# Proposal: #11074

## Why
`QdrantClient.ensure_collection` makes a collection with `int8` scalar quantization and the flag `always_ram` (#11074). Qdrant 1.19 replaced the flag with the memory tier `pinned`. Qdrant 1.20 added 8-bit TurboQuant, which has the same 4x compression and a better recall.

## What Changes
- A new collection holds a TurboQuant `bits8` copy of each vector in the memory tier `pinned`.
- The creation of each collection checks the minimum server version 1.20.0. Before, only the text index had this check.
- The constant `DEFAULT_QDRANT_QUANTIZATION_QUANTILE` is gone, because only scalar quantization reads a quantile.
- `qdrant-client` is 1.21.0, the version of the server.
- The docstrings do not say that a search rescores against the full vectors, or that `ensure_collection` makes a collection again when the dimension differs.

The change fits one pull request.

## Capabilities
- `rag-dense-bm25-fusion`: The quantization of a new collection and the server version check.

## Impact
An existing collection keeps its quantization, and a caller that finds one without a text index request needs no minimum version. A server below 1.20.0 gets no new collection.

## Feasibility
- `TurboQuantization`, `TurboQuantQuantizationConfig`, `TurboQuantBitSize.BITS8` and `Memory.PINNED` are in `qdrant_client/http/models/models.py` of `qdrant-client` 1.21.0.
- A scratch Qdrant 1.21.0 took a collection from `ensure_collection(text_index=True)` and gave back `{"turbo": {"memory": "pinned", "bits": "bits8"}}`. An upsert and a hybrid `search_points` passed. A collection made with `int8` scalar kept its settings after `ensure_collection`.
- The issue holds the measurement: recall@10 is 0.9950 for `bits8` and 0.9887 for `int8` scalar on 15,704 vectors.

## Existing Tool Considered
The change uses the quantization of Qdrant through the official client `qdrant-client`. It builds no code of its own, and it deletes the quantile setting.
