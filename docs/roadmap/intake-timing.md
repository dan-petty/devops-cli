# Intake phase timing report

`devops roadmap intake` records optional phase durations with `--timing-json <path>`, and `devops roadmap intake-timing <path>` prints a Markdown summary table across recorded runs.

## Measured phases

| Phase | What it covers |
| :--- | :--- |
| `read` | Reading GitHub issue listings, labels config, and item details |
| `parse` | Filtering candidates, normalization, comparison entries, and proposal checks |
| `embed` | Generating embeddings for candidates and comparison entries |
| `neighbour` | Selecting the nearest candidates from embedded vectors |
| `model` | Requesting the triage proposal from the model |
| `write` | Applying labels, fields, comments, and new issues on GitHub |

Each timed phase also sends a sample to `devops_cli_roadmap_step_seconds` under row `intake` so Prometheus captures per-step durations on both CLI and Service runs.

## Recording and viewing runs

```bash
uv run devops roadmap intake --timing-json .data/agent/intake-timing.jsonl
uv run devops roadmap intake-timing .data/agent/intake-timing.jsonl
```

The report prints one row per recorded run with `other` (unattributed elapsed time) and `total`, followed by a `median` row across all recorded runs. When 20 or more runs are present, it prints a nearest-rank `p95 (n=<N>)` row and the `started_at` window; below 20 runs, the p95 row shows `low sample (n=<N>)`. Failed `devops roadmap intake --timing-json` runs still append their completed phase durations before exiting. Without `--timing-json`, `devops roadmap intake` writes no timing file and prints no timing line.
