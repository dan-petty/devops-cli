# Design

## Decisions
- `_build_quantization_config` returns `TurboQuantization` with `bits8` and `Memory.PINNED`. Both values are explicit, because the default of `memory` follows the original vectors (`TurboQuantQuantizationConfig` in `qdrant_client/http/models/models.py`).
- `ensure_collection` calls `_require_minimum_server_version` before each `create_collection`, also when `quantize` is false. One rule for each new collection is simple, and Qdrant 1.20.0 is already the minimum of the RAG index.
- An existing collection gets the check only before the build of its `content` text index, as in #9901.
- The move of `qdrant-client` to 1.21.0 needs no code change. `create_native_qdrant_client` sends no `User-Agent` and no `api-key` in `headers`, it uses REST, and the new per-call timeout rules are for gRPC.

## Rejected alternatives
- `bits4`: recall@10 is 0.9778 in the table of #11074, and `bits8` has 0.9950 at the same p50 of 4.2 ms.
- `turbo16` vectors with `int8`: recall@10 is 0.9892 in the same table, so it gives no gain.
- Keep `int8` scalar and change only the flag to `memory: pinned`: recall@10 is 0.9890, and the p50 is 6.0 ms.
- Change the live collection in `ensure_collection`: a new quantization starts an index build on the server, so it is a separate operation.
