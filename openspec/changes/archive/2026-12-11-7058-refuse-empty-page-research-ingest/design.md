# Design: #7058

## Architecture

Extend `_check_page` in `src/devops_cli/ai/research/store.py` with one guard after the `source_url` check:

```python
if not page.text.strip():
    raise ValidationError(
        "The research index needs text from the fetched page", field="text"
    )
```

Because `ResearchStore.upsert` calls `_check_page(page)` before `_payload`, `_stored_payload`, `embed_texts`, `ensure_collection`, `upsert_points`, or `set_payload`, empty or whitespace-only pages write no point and perform zero Qdrant or embedder calls. The six payload fields of `_payload` stay unchanged.
