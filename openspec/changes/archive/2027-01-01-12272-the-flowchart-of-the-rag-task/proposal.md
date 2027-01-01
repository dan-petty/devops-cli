# Proposal

## Why

Issue #12272: the Mermaid flowchart in the RAG task page does not draw on GitHub. Line 27 of `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md` has round brackets in a node label without quotes, so the Mermaid parser reads `(` as the start of a shape and reports a parse error in place of the drawing.

## What Changes

- Quote the Qdrant node label in the flowchart of `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md` as `D["Vector Index (Qdrant)"]`. The label text stays the same.
- Leave the rest of the flowchart and the prose of the page unchanged. The drawing was read against the drawing rules of `docs/DESIGN.md`: D2 holds for this `flowchart` block (no `init`, `classDef`, color or HTML) and D9 holds for its `-->` edges. D4 and D5 do not apply, because this page is a knowledge base text that agents read, and `docs/DESIGN.md:505` excludes a text that only agents read from D4 and D5.
- Add no test and no parser hook. This change edits only a sentence of a document, which `docs/TESTING.md` ("Which change gets a test") excludes from tests; its proof is `uv run devops docs check`. The issue also rejects a parser check because 1 error in 35 drawings does not pay for a new tool.
- The change alters no behavior that a consumer observes, so `.openspec.yaml` sets `skip_specs: true`.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- Changed document: `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md` line 27.
- No source code, test, dependency, setting, manifest or workflow changes.
- No internal code is deleted.

## Feasibility

**Premise verdict:** holds

- The checkout has the unquoted label at `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md:27`: `C --> D[Vector Index (Qdrant)]`. The page's section "2. Architecture & RAG Pipeline" holds the one `mermaid` block.
- Run with Node 24.24.0 and Mermaid 11.17.2 in a scratch directory outside the repository, `mermaid.parse` on the block reported `Parse error on line 4: ... --> D[Vector Index (Qdrant)] ... Expecting ..., got 'PS'`. After the label was quoted as `D["Vector Index (Qdrant)"]` in a scratch copy, the same parser returned ok for the block.
- `docs/DESIGN.md:426` states the rule that a name with parentheses is in quotes, with the example `cache["Cache (planned)"]`.
- The drawing rules were read against the block. D2 holds: the source is Mermaid `flowchart` text with no `init`, `classDef`, color or HTML. D9 holds: the edges use `-->` with data flow from one box to the next. D4 and D5 apply to published documents and not to a text that only agents read (`docs/DESIGN.md:505`); this knowledge base task page is such a text, catalogued by `docs/KNOWLEDGE_BASE.md:47`. The other box names that exceed the D4 length limit are therefore outside this change.
- The GitHub draw itself is a live read after the merge; the parser run above confirms the block reads with no error.
- No test is planned. The document edit is proved by `uv run devops docs check` and `make lint`.

## Existing Tool Considered

The Mermaid 11 parser is the open, maintained tool that GitHub uses to read the block, and its rule for a label with parentheses is in `docs/DESIGN.md:426`. The issue already rejects a permanent parser hook as too costly for one error in 35 drawings, so this change adds no tool, library or hook. It changes only the label text in the existing Mermaid source; no internal code is built or deleted.
