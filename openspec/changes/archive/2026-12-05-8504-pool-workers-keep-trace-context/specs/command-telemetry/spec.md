## ADDED Requirements

### Requirement: A pool worker and a helper thread keep the trace context
A span that a pool worker or a helper thread of `src/devops_cli` opens SHALL be a child of the span that was current on the thread that started the work. A pool SHALL be a `ContextPropagatingThreadPoolExecutor`, and a thread SHALL pass `context=`. A plain `ThreadPoolExecutor` SHALL fail the Ruff rule `TID251`, unless its line carries `# noqa: TID251`.

#### Scenario: A fleet sync target under the fleet span
- **WHEN** `sync_fleet` syncs two clusters in its pool
- **THEN** each `argo.fleet.sync_target` span has the span id and the trace id of the `argo.fleet.sync` span as parent

#### Scenario: A domain lookup in a batch
- **WHEN** `CloudflareRadarClient.check_domains_batch` looks up an uncached domain in a pool worker
- **THEN** the `threat_intel.lookup.cloudflare` span is a child of the `threat_intel.lookup.cloudflare_batch` span

#### Scenario: The Ollama prewarm thread
- **WHEN** a span opens in the `on_complete` callback of a non-blocking prewarm that a span started
- **THEN** the span is a child of the span that started the prewarm

#### Scenario: The log stream reader
- **WHEN** the source of `LogPane.start_stream` opens a span on the reader thread
- **THEN** the span has no parent, even when a span called `start_stream`, so each poll is its own trace

#### Scenario: A thread with no context argument
- **WHEN** a thread that has no `context=` argument opens a span on this build
- **THEN** the span has no parent, because `sys.flags.thread_inherit_context` is 0
