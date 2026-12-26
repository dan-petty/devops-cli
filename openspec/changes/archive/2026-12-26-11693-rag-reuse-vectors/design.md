# Design

## Decisions

### The payload must prove the vector

A vector is reused only by `vector_key`. `EmbeddingsEngine.vector_key` makes it from each input of the vector that devops-cli knows: the service (the gateway, or the provider of a direct request), the model name, the text that the request sends, and the context length of a direct Ollama request, which cuts a longer text. The Valkey tier uses the same digest, so one function defines when two vectors are the same.

### The points of an older release are embedded again

A point of an older release holds the whole text of its chunk and `embedding_model`. This does not prove the vector. The payload does not name the service, and the gateway and a direct request can answer one name with different models (#4569). A request to an OpenAI-compatible endpoint could also name another model than the configured one until #11535. So the first run after the release embeds each chunk once and writes the key.

### The lookup is by file and key

One scroll for each batch selects the points of the project, of the files of the batch, and with a key of the batch. The index of `file_path` finds the points, so the collection needs no new index. A chunk that moved to other lines has another id and the same key, so an edit reuses it. A file with no points before the run is not looked up, and a run with `--force` deletes the points first, so it embeds each chunk.

### The order of the writes stays

The new points of a file are stored first, and the old ones go after its last chunk (#11649). When the run cannot embed the missing chunks of a batch, it still stores the chunks that took a stored vector. The file stays incomplete, and the next run embeds only what is missing.

## Limits

- The key holds the name of the model. When an operator puts another model behind the same name, the key does not change, as the check of the collection does not see it. `devops ai rag clear` deletes the collection, and the next pass embeds each chunk again.
- Qdrant stores a vector of a cosine collection with length 1. Six rewrites over the native client in local mode changed no value by more than 0.00000006.

## Rejected alternatives

- **Reuse the points of an older release by `content` and `embedding_model`.** It would save the first run, but the payload does not name the service that answered.
- **Read the vectors by the id of the chunk.** The id comes from the lines, so an edit that moves a chunk loses its vector. The probe took 0.4 seconds for each batch, against 0.8 seconds by file and key.
- **Add a payload index for the key.** It would find a chunk in a renamed file too. It holds one key for each point in memory, and the index of `file_path` is enough for a new version of the chunker.
- **Raise the 7 days of the Valkey tier.** It would hold each vector two times, and a cache that evicts an entry gives no bound for the cost of a new version.
