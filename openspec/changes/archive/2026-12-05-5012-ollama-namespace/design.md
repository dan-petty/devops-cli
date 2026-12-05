# Design: Move Ollama references to the `ollama` Namespace (#5012)

## Decisions

1. Introduce `DEFAULT_OLLAMA_NAMESPACE = "ollama"` alongside `DEFAULT_LLM_NAMESPACE = "llm"` so only Ollama Services/pods target `ollama` while Open WebUI, Qdrant, Valkey, and the gateway remain in `llm`.
2. Rewrite `.llm.svc.cluster.local` Ollama URLs across defaults, `gpu_matrix.json`, devcontainer templates, specs, and test fixtures to `.ollama.svc.cluster.local`.
3. Verify no tracked non-archive file still matches `ollama[a-z0-9.-]*\.llm\.svc\.cluster\.local` or `OLLAMA[A-Z_]*_SERVICE}\.llm\.svc`.
