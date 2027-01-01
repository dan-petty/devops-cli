# Design

## Context

See `proposal.md` - Why. The RAG task page holds one Mermaid `flowchart` block. Its Qdrant node label at `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md:27` is `D[Vector Index (Qdrant)]` without quotes. Mermaid reads the unquoted `(` as a shape delimiter and reports a parse error.

`docs/DESIGN.md:426` gives the form for such a label: put a name with parentheses in quotes. The repository's docs site pins Mermaid 12.4.1 in `web/docs-site/package.json`, and GitHub draws the block with Mermaid 11. The quoted form is valid Mermaid syntax in both versions.

## Goals / Non-Goals

**Goals:**

- Make the Mermaid block of the RAG task page parse with no error in Mermaid 11.
- Keep the label text `Vector Index (Qdrant)` and the rest of the flowchart unchanged.
- Read the drawing against the drawing rules of `docs/DESIGN.md`.

**Non-Goals:**

- Add a Mermaid parser hook, test or dependency to the repository. The issue rejects a parser check because 1 error in 35 drawings does not pay for a new tool.
- Rename or resize the other boxes of the flowchart. The page is a text that only agents read, so D4 and D5 do not apply (`docs/DESIGN.md:505`); that work belongs to a different item.
- Change any prose, command, setting or source code.

## Decisions

### Decision 1: Quote the Qdrant label with double quotes

Change line 27 to `    C --> D["Vector Index (Qdrant)"]`.

Evidence for the fault and the fix: with Node 24.24.0 and Mermaid 11.17.2 in a scratch directory, `mermaid.parse` on the current block reported:

```text
Parse error on line 4: ... --> D[Vector Index (Qdrant)] ... Expecting ..., got 'PS'
```

In a scratch copy with `D["Vector Index (Qdrant)"]`, the same `mermaid.parse` call returned ok for the one block. `docs/DESIGN.md:426` names the same form: `cache["Cache (planned)"]`.

Alternatives considered:

- Escape each parenthesis with `#40;` and `#41;`: rejected because the drawing rule gives double quotes as the form (`docs/DESIGN.md:426`) and an escape is harder to read in the source text.
- Remove the parentheses and write `D[Vector Index Qdrant]`: rejected because the issue asks to keep the label text and quote it, and `Qdrant` is the proper name of the component.

### Decision 2: Change no other label in the block

Read the drawing against `docs/DESIGN.md`:

- D2 holds: the source is Mermaid `flowchart` text with no `init`, `classDef`, color or HTML; there is no `style` line.
- D9 holds: each edge is `-->` and goes from one box to the next.
- D4 and D5 do not apply: `docs/DESIGN.md:505` limits D4 and D5 to published documents and excludes a text that only agents read. This page is a knowledge base task page under `src/devops_cli/ai/knowledge_base/`, listed in the knowledge base catalog (`docs/KNOWLEDGE_BASE.md:47`).
- D6, D7, D8, D10, D11, D12 and D13 address pictures, dashes, ground, scale and text beside a picture and ask no change to this Mermaid block.

Alternatives considered:

- Rewrite the long box names to meet D4: rejected because D4 does not apply to this page and the issue scopes this change to the quoted label.

### Decision 3: Prove the document with repository checks and no new test

The change edits one sentence of a document. `docs/TESTING.md` ("Which change gets a test") excludes a sentence of a document from tests and names `uv run devops docs check` and the hook `rumdl-check` as its proof. The issue also rejects a parser check as a new tool. Verification runs `uv run devops docs check`, `uv run pre-commit run --files <path>` and `make lint`.

Alternatives considered:

- Add a pytest test or a pre-commit hook that parses every Mermaid block: rejected by the issue and by `docs/TESTING.md`, which forbids a test of a sentence of a document and a new scan that no standard tool states.

## Risks / Trade-offs

- The GitHub rendering cannot be read from the implementation checkout. The Mermaid 11.17.2 parse run confirms the syntax, and the GitHub render is a post-merge check.
- The docs site pins Mermaid 12.4.1 while GitHub uses Mermaid 11. The quoted label form is standard syntax in both; the 12.4.1 pin is not changed here.

## Open Questions

None.
