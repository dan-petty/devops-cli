# ai-benchmark Specification

## Purpose
The servers that `devops ai benchmark` and its MCP tool `ai_benchmark` send requests to, the part that a caller has in choosing them, and what a dry run of the embedding benchmark prints.

## Requirements

### Requirement: The MCP benchmark tool takes no server URL
The MCP tool `ai_benchmark` SHALL publish no `servers` parameter, and SHALL refuse a `models` entry of the form `model@url` before any command runs. It SHALL send its requests only to the servers of `ai.ollama_urls`, at the configured egress level. The command `devops ai benchmark` SHALL keep `--servers` and the `model@url` form. A person types them, so the command sends its requests to the servers that they name.

#### Scenario: The tool schema
- **WHEN** an MCP client lists the tools
- **THEN** `ai_benchmark` publishes the parameters `models`, `provider`, `benchmark_type`, `tasks_filter`, `concurrency`, `format_type`, `dry_run`, `explain` and `samples`, and no other

#### Scenario: A call that gives servers
- **WHEN** a client calls `ai_benchmark` with `servers` set to a loopback URL, and `ai.allow_private_network` is false
- **THEN** the call fails, the socket gets no dial to that host, and no request is written

#### Scenario: A call that gives a model endpoint
- **WHEN** a client calls `ai_benchmark` with a `models` entry `model@url` whose URL is a loopback URL, and `ai.allow_private_network` is false
- **THEN** the call fails with an error that names `models`, the socket gets no dial to that host, and no request is written

#### Scenario: The configured server
- **WHEN** a client calls `ai_benchmark` with plain model names, and `ai.ollama_urls` names one server
- **THEN** that server receives `POST /api/chat`, and no other host receives a request

#### Scenario: The configured level
- **WHEN** `ai_benchmark` runs, and the one configured server is `127.0.0.1` or `192.0.2.10`
- **THEN** the tool dials `127.0.0.1` whatever `ai.allow_private_network` says, and dials `192.0.2.10` only when `ai.allow_private_network` is true

#### Scenario: A person types the server
- **WHEN** a person runs `devops ai benchmark --servers http://example.com:11435 --models m1`, or `--models m1@http://example.com:11435`
- **THEN** the command sends its requests to `example.com:11435` and exits 0

### Requirement: The MCP benchmark tool takes no file path
The MCP tool `ai_benchmark` SHALL publish no `output`, `document` or `code` parameter. A call that gives one SHALL fail before any command runs, with no file written, no file read and no request sent. The tool SHALL return its report in its reply. The command `devops ai benchmark` SHALL keep `--output`, `--document` and `--code`. A person types the paths, so the command writes and reads the paths that they name.

#### Scenario: A call that gives a path
- **WHEN** a client calls `ai_benchmark` with `output`, `document` or `code` set to a path in an existing directory
- **THEN** the call fails with an error that names that parameter, the directory holds the same files as before, and the socket gets no dial and no written byte

### Requirement: The MCP benchmark tool describes models by plain name
The MCP tool `ai_benchmark` SHALL publish a `models` description that gives plain model names only. The description SHALL hold no `model@url` form and no rule for the key or the server of such a form. The example in it SHALL be one that the tool accepts.

#### Scenario: Published description holds no model@url
- **WHEN** a client reads the published schema of `ai_benchmark` and inspects the description of `models`
- **THEN** the description holds no `@`, no `api_base_url`, no `gateway_url` and no word `key`

#### Scenario: The published example is accepted
- **WHEN** the `models` value of a call to `ai_benchmark` is the example that the published description quotes
- **THEN** the refusal check of the tool for a model endpoint passes the value

### Requirement: The benchmark command help keeps model@url
The help text of the option `--models` of `devops ai benchmark` SHALL keep the `model@url` form and the sentence that the MCP tool refuses it, for a person at the command line.

#### Scenario: Command help still shows model@url
- **WHEN** a person reads the help text of `--models` of `devops ai benchmark`
- **THEN** the text holds the example `llama3.1:8b@http://gpu2:11434` and the sentence `The MCP tool refuses a model@url.`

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

### Requirement: The benchmark runner redacts failed task text

The benchmark runner SHALL pass the text of a failed task through `redact_text()` before it logs that text, and SHALL return that redacted text in the response of the task.

#### Scenario: A failed task holds a credential

- **WHEN** the benchmark runner runs a task whose client raises an exception with a synthetic GitHub token in its text
- **THEN** the log record of the failure and the `response` of the returned task result hold the masked form of the token and no part of its value
