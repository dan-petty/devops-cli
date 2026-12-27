# Design: #9698

## Decisions

### 1. The class is the one of a section
`section_class(path, section_path)` in `src/devops_cli/docs/inventory.py` gives `decision` or the class of the file. The indexer and the label writes of the ingest call the same function, so a stored point and a new point cannot get different classes. The chunker puts the title of the document first and the level-2 heading second in `section_path`, so the first two names decide. Over the archive, this rule finds the same 8,074 sections as a count of the level-2 headings. The docs inventory does not list the class, so `devops docs check` does not change.

### 2. The ingest pass labels the stored points
The pass compares `doc_class_version` in the recorded state with `SECTION_CLASS_VERSION`. When the stored one is older, it reads the class, the file, the headings and the content hash of each point, and writes the class of each point that differs. One write names at most 500 points by file and content hash. The pass records the version after the index run, so a pass that fails or ends early repeats the label writes, and a repeated run writes only what is left. The labels come after the checkout, where a pass with no time left has already stopped (#11750). The function compares each class, and not only `decision`, so a later rule raises the version and needs no new code.

### 3. Two tiers share one vector
One task opens the retriever and embeds the text. The docs tier and the decisions tier wait for it, and each one sends its own Qdrant query with that vector. A refused embedding is one request, one warning and two names in `unavailable`. A query that fails or stalls names its own tier only. The check of the embedding model of the collection also runs one time for both. Each request keeps the limit of its client, and the budget of the search ends the wait for both tiers.

### 4. The decisions join the ranked list
The rerank route gets the decisions with the docs, the index entries and the durable entries. With no route, reciprocal rank fusion gives each list the same weight, with the decisions last on a tie: an archived decision is history. #5496 measures the count and the weight.

### 5. A decision hit is a passage of a public repository on a workstation
The endpoint has no task repository, so its searches read public points only. The client treats a `decisions` record as a docs record, and not as a private one.

## Rejected alternatives

- **A forced index of each repository.** `_prepare_force_projects` (`src/devops_cli/ai/rag/indexer.py`) deletes all points of the project first. This repository would have no RAG answer until the run embedded its 184,005 points again.
- **A higher `SemanticChunker.version`.** The chunks did not change. The run would write 215,242 points again for 9,613 new labels.
- **A command for the label writes.** An agent would start it one time in each installation, and the command, its help and its MCP tool would stay.
- **A Qdrant filter by the heading text only.** It matches the heading at each level: 6 sections `### Rejected alternatives` of one file are below another level-2 heading. It also needs a list of each spelling.
- **One worker for both queries.** A decisions query that stalls would take the docs passages with it.
- **The count of points in the dry run.** A dry run sends no request (#412), so the plan names the read and the write. `stale_labels` gives the count without a write.
