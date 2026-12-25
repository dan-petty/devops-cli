## ADDED Requirements

### Requirement: A dry run of the embedding benchmark prints its planned requests only
A dry run of the embedding benchmark SHALL print the requests that the run would send, in the table, Markdown and JSON formats, and SHALL send none. Its output SHALL hold no score. It SHALL write no report to the benchmark folder and no file to the path of `--output`.

#### Scenario: A dry run in each format
- **WHEN** `devops ai benchmark --type embedding --dry-run --output report.json` runs with one model and two Ollama servers, in the table, Markdown or JSON format
- **THEN** the output names `/api/embed` on both servers and holds no score, recall, MRR or NDCG
- **AND** no request is sent, `report.json` does not exist and the benchmark folder holds no new file

#### Scenario: A corpus with nothing to query
- **WHEN** a dry run gets a `--code` folder whose files name no symbol
- **THEN** the command exits 1 with the error of the run and prints no plan

### Requirement: The plan of the embedding benchmark holds the requests of the run
The JSON plan of an embedding dry run SHALL hold the keys `is_dry_run` and `requests`, with no other text on standard output. It SHALL plan a `model@endpoint` entry only on its endpoint, with the plain model name. On each server it SHALL plan the path that the run posts to: `/api/embed` on an Ollama server, and `/v1/embeddings` on the gateway or an OpenAI-compatible server.

#### Scenario: The plan and the run agree
- **WHEN** the same options, with a plain model and a `model@endpoint` entry, run first with `--dry-run --format json` and then with no `--dry-run`
- **THEN** the plan holds each URL and model that the run sends a request for, and no other
- **AND** the run saves its report to the benchmark folder and to the path of `--output`

#### Scenario: A server of another provider
- **WHEN** a dry run gets `--provider openai --servers https://example.com/v1`, or `--provider gateway` with a `model@endpoint` entry whose endpoint is in `ai.ollama_urls`
- **THEN** the plan holds `https://example.com/v1/embeddings` for the first, and `/api/embed` on that endpoint for the second, as the run does
