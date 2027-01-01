---
applies_to:
  - "python>=3.14"
sources:
  - "https://ollama.com/library/qwen3-embedding"
  - "https://github.com/dan-petty/devops-cli/blob/main/docs/KNOWLEDGE_BASE.md"
reviewed: "2026-12-13"
tags:
  - "tasks"
  - "rag"
---

# Knowledge Base Task: RAG Semantic Context Indexing & Knowledge Retrieval

## 1. Overview & Purpose

Retrieval-Augmented Generation (RAG) in `devops-cli` indexes codebase documentation, architecture decisions, CLI commands, and operational procedures into a local vector database. A natural language query retrieves the chunks that best match its text, by meaning and by exact terms, and injects them into the prompt context. All repositories share one collection, `devops_rag`. A search reads the public points and the points of the task repository, and no other private point. A code review asks the index in one place: each page's persona prompt gets up to three chunks retrieved with the page's file path and symbol names, not with what a finding names, marked as untrusted context. A review writes nothing to the index. It gets only what an index run (`devops ai rag index` or the `rag-ingest` run) put there. It gets nothing when the index is empty or RAG is off.

---

## 2. Architecture & RAG Pipeline

```mermaid
flowchart TD
    A[Markdown Docs & Python Source] --> B[Text Chunking & Token Sizing]
    B --> C[Vector Embedding qwen3-embedding:0.6b / Ollama]
    C --> D["Vector Index (Qdrant)"]
    D --> E[Hybrid Query: dense + content text + identifier boost, weighted RRF, access filter]
    E --> F[Top-K Context Chunks]
    F --> G[Query & Chat Prompt]
    F --> H[Review Page Prompts: untrusted context]
```

- **Vector Storage**: Connects to a Qdrant server (version `1.20.0` or later for a new collection and for the `content` text index; `devops ai rag status` prints `Qdrant Version`) by URL (`qdrant.url`, or the in-cluster `llm/qdrant` service via the Kubernetes API proxy); no embedded mode is used; `.data/rag/` holds only the local index cache.
- **Embeddings**: Utilizes local Ollama (`qwen3-embedding:0.6b`; override via the rag embedding task model) or external providers to generate normalized vectors.
- **Query Ranking**: One hybrid query on Qdrant over the `dense` vector and the `content` full-text index (`code` tokenizer, BM25 scoring). A dense prefetch, a lexical text prefetch on `content`, and — when the query holds a code identifier — an identifier text prefetch on `content` with a higher RRF weight (`CONST_RAG_IDENTIFIER_RRF_WEIGHT`) each give a ranked list. Weighted reciprocal rank fusion (RRF, `k = 61`) merges them, so an exact symbol or identifier match is not lost to embedding smoothing. A hybrid search asks Qdrant for `top_k + CONST_RAG_RRF_TIE_MARGIN` hits and orders equal-score ties stably by `(file_path, start_line, id)` before cutting to `top_k`. A fused score has no absolute meaning, so there is no score threshold. `--top-k` and the setting `ai.rag.top_k` set the number of results.
- **Access Filter**: The same filter is in each prefetch: a point is read when `visibility = public`, or when its `project_name` is the task repository. A point with no `visibility` stays hidden. The task repository comes from the run (a worker of the Service or a Job sets it) or from the setting `service.github_app.token_repository`. In a cluster Job, the setting comes from the pinned config file and from the environment, and never from the working copy. A local run that pins no config file also reads the project config of its working directory. There the person who runs the command owns the key and the repositories. The task repository never comes from a model or a tool argument. With no task repository, a search reads public points only. `--project` and the other filters narrow the result and never widen it.

---

## 3. Useful Usage Information & Common Commands

### RAG Commands
```bash
# Index workspace documentation and architecture guides into local vector store
devops ai rag index docs/

# Query indexed knowledge base with natural language (public points, plus the task repository of the process)
devops ai rag query "How do I deploy the Prometheus and Grafana stack?"

# Inspect each collection and its indexed point count
devops ai rag status

# Delete the RAG collection (re-run `devops ai rag index` to rebuild)
devops ai rag clear
```

---

## 4. Best Practice Guidance

1. **Optimal Chunk Sizing**: Use sliding window chunking (1000–1500 tokens with 100 token overlap) to preserve semantic coherence across headings and code blocks.
2. **Include Structural Metadata**: Attach file path, heading hierarchy, and source repository names as metadata attributes on each indexed chunk. `devops ai rag index` keeps the heading path of a Markdown section on each piece of a section that it splits at the token limit.
3. **Re-index After Documentation Updates**: Re-run `devops ai rag index` whenever major documentation or architectural changes are merged.
4. **Grounded Inferences**: Instruct LLM prompts to cite specific document paths when answering queries based on retrieved context.
5. **Serve the Embedding Model, or Turn RAG Off**: Embeddings come from the model configured under `ai.tasks.embedding`, or not at all. A failed request raises `EmbeddingsError`, naming the model, the endpoint or Ollama nodes, and the HTTP status or error. No stand-in vector is made. In a review, chat or analysis run, an error from an unknown or unserved embedding model turns RAG off for the rest of the run and logs one warning that says how to fix it. Transient errors (timeouts, connection resets, rate limits, 5xx) skip that lookup, and after three consecutive transient failures a circuit breaker (pybreaker) pauses RAG lookups for 60 seconds; afterwards, a single lookup probes to resume lookups once healthy, and a probe that fails pauses them for 60 seconds more. Lookups that arrive concurrently while no lookup has succeeded wait for the probe's outcome, running concurrently on success and skipping on failure. Later lookups during a pause send no request, so a node that keeps one model loaded does not swap out the review model for the embedding model. `devops ai rag index`, `query` and `drift --auto-sync` exit with the error (75 for a transient fault, 1 for the others), and indexing stores no vector for a text the model did not embed. To fix it, serve the model on a backend, point `ai.tasks.embedding` at a backend that serves it, or set `ai.rag.enabled: false`.
6. **A Failed Batch Does Not Stop the Index**: An index run sorts a failed batch by the HTTP status of the reply. A transient error (a timeout, a connect error, a 429 or a 5xx reply) gets one more attempt after a wait of about 10 seconds. The batch HTTP transport retries only network errors within a 30-second budget (plus 429 and 5xx for a direct OpenAI-compatible API); gateway 429 and 5xx replies fail after one POST in an engine that does not wait for the rate limit, and direct Ollama nodes fail over with no sleep between nodes. The new attempt splits the batch at the smaller batch size that the embedder uses after a timeout. When the second attempt also fails, the run skips the batch. `devops ai rag index` and a query do not wait for the rate limit of the gateway. `devops ai rag ingest`, which the scheduled pass runs, and the comparison of intake wait: their engine sends a batch again after a gateway 429, when the `Retry-After` delay or a window of 60 seconds ends, with at most five requests within 300 seconds. A reply that refuses the input of the batch (HTTP 400, 413 or 422, such as a text that is too long) gets no new attempt: the run skips the batch at once. After a skip, the run indexes the other batches, and then exits 75 (`EX_TEMPFAIL`, a job retries) with the first error and each file that it did not index. It exits 1 when a skipped batch had a refused input, because a new run gets the same reply. The next run tries those files again. The run stops early when the embedding endpoint is not available. A circuit breaker (pybreaker) counts the batches in a row that fail each attempt with a transient error. The run stops after 3 such batches, or after the first one when no batch of the run got vectors. It then exits 75 with the last error and the files of the skipped batches, and sends no request for the later batches. A batch that gets vectors, or whose input the endpoint refuses, sets the count back to 0. Any other error, such as a refused key (401 or 403), a model that the endpoint does not serve (404) or a malformed reply, ends the run at once, because no later batch can succeed. The LiteLLM proxy also answers an unknown model with HTTP 400. Thus a second refused batch before the first embedded batch also ends the run.
7. **Index Text, Not Data**: The indexer leaves out lock files, hidden files, files that git ignores, files over 50 MB, and each file that the `.gitattributes` of the work tree mark `linguist-vendored`. One `git check-attr` call reads the marks of all files. Mark a data file of a third party, such as a tokenizer vocabulary, or a built and minified bundle `linguist-vendored`, so that it gives no chunks. A `linguist-generated` file stays in the index: the generated command reference is a document to search.
8. **Last Indexed Is the Newest Point**: The "Last Indexed" column of `devops ai rag status` shows the `indexed_at` time of the newest point of each collection. An index run writes only the chunks that changed, so the first point of a collection can come from an older run. Qdrant orders the points by a datetime payload index of `indexed_at`. Each `devops ai rag index` run creates that index on a collection that does not have it. Until that run, the column shows `—`. Status writes nothing to the store.
9. **A Missing Index Is an Error, No Match Is an Answer**: A search of a collection that does not exist raises `QdrantCollectionNotFoundError`. The HTTP 404 status of Qdrant decides this. The message is one fixed text for every collection. It says that Qdrant answered 404 for the collection, and that the collection does not exist or the Qdrant address is wrong. Then it names `devops ai rag index` for the RAG index and the setting `qdrant.url` for the address. It does not pick the fix for the kind of collection, because a 404 can come from a wrong address. The tool `rag_search` replies "RAG index unavailable: run devops ai rag index". `devops ai rag query` exits 1 with the same text. The project brain reports that it did not answer. The investigator does not count a missing index toward its breaker. It remembers the missing index for the pause time. It warns once for each process of a missing index, with the whole text of the error, and it warns once for each process of a failed lookup of another kind. The order of the two failures hides neither warning. The sweep judge logs a failed RAG search as a warning and answers no hit. A collection with no matching point gives an empty list and a message of no match. A refused or failed search is an error and never an empty list.
10. **A Visibility Change Waits for a Pass**: Ingest stores the GitHub visibility of a repository on each point. It rewrites the value when a pass reaches the repository. A pass indexes the repositories one after another. Normally the pass reaches the repository within about 4 minutes. A long reindex of an earlier repository, or the backoff of a retry after exit 75, makes the wait longer. A failed write of the visibility, a failed write of the stored state and a failed read of the stored state fail the pass of that repository. The pass exits 75 when the cause is transient. A failed read of the GitHub visibility fails nothing: it stores `private`, and the pass goes on.
11. **Local Index Visibility**: `devops ai rag index` asks GitHub for the visibility only when the origin is on a GitHub host: `github.com`, `www.github.com` or `ssh.github.com`. It compares a host in lower case, with one trailing dot removed. It stores the visibility that GitHub reports. An origin in SSH form can name an alias of the SSH configuration of the user. For such an origin on another host, the command runs `ssh -G -- <host>`, which uses no network. The `hostname` line of its output gives the real host. A GitHub host asks GitHub, and another host is foreign. A web, git or path origin has no alias, so a host that is not on GitHub is foreign at once. A foreign origin stores `public`, and the command asks GitHub nothing. A failed git call inside a path that holds a `.git` entry stores `private`. `ssh -G` that cannot answer also stores `private`, and a warning names the cause. A path with no `.git` entry, and a checkout with no origin, store `public`. A `private` stamp on a project name with no slash prints a warning that names the project, because no task repository has that name. A search by a person does not read a `private` point.

---

## 5. Security Recommendations & Zero-Trust Policies

- **100% Local Vectors**: Vector embeddings and similarity lookups run locally without sending source content to third-party embedding APIs when using Ollama.
- **Filter Sensitive Files**: Exclude `.env`, `.pem`, `id_rsa`, `.key`, and secret files from the indexing scanner pipeline.

---

## 6. General Standards & Reference Guidelines

- **Index Cache Path**: `.data/rag/`.
- **Default Embedding Model**: `qwen3-embedding:0.6b` (Ollama).

---

## 7. Official References & Published Artifacts

- **Ollama Embedding Model**: [ollama.com/library/qwen3-embedding](https://ollama.com/library/qwen3-embedding)
- **DevOps CLI RAG Subsystem**: [src/devops_cli/ai/rag/](../../../../ai/rag/)
- **RAG Command Module**: [src/devops_cli/commands/ai.py](../../../../commands/ai.py)
