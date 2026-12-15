# Design: Batch OpenSpec delta reads (#10006)

## Approach

`@fission-ai/openspec` ships `dist/core/converters/json-converter.js`, which `openspec show --json --deltas-only` calls via `JsonConverter.convertChangeToJson(proposalPath)`. Starting Node once and calling `convertChangeToJson` for every archived change removes N-1 Node.js cold starts while keeping exact parity with the pinned OpenSpec parser.

## Resolution and Security (#9966)

1. `isolated_openspec()` resolves `openspec` from `PATH` only (`tool.path`), never from the reviewed checkout.
2. `_converter_module(tool)` resolves symlinks on `tool.path` and checks `<package_root>/dist/core/converters/json-converter.js`.
3. When both `node` on `PATH` and `json-converter.js` exist, `_shown_batch` runs one `node --input-type=module -e ...` process with `tool.environment` (isolated config home and telemetry opt-outs), `cwd=root`, and the ordered list of change names on stdin.
4. For each change, missing `proposal.md` or any parser error records `{"id": name, "reason": message}` in `unread` and continues with the remaining changes.
5. If `node` or `json-converter.js` is absent, or the batch run fails or returns invalid JSON, `_shown` falls back to the existing per-change `openspec show` thread pool.
