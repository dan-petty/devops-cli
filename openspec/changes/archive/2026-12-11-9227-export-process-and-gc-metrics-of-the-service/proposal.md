# Proposal: #9227

## Why
The Service exports no `process_*` and no `python_gc_*` series. No alert can find a file descriptor leak, and no panel shows the garbage collector load or the process start time. The Service has a private metrics registry, and prometheus-client registers its process, garbage collector and platform collectors only on its default registry.

## What Changes
`start_metrics_server` registers `ProcessCollector`, `GCCollector` and `PlatformCollector` on the registry that it serves, before it starts the server. The Service starts this server one time for each process. A CLI process starts none, so it gets no new series.

## Capabilities
Modified: `roadmap-service-counters`, requirement "The Service serves its counters on a port of its own".

## Impact
Each Service pod exports 16 more series: 6 `process_*`, 9 `python_gc_*` and `python_info`. The scrape holds about 30,000 samples today. No setting, manifest or dependency changes.

## Feasibility
`git grep -n "ProcessCollector\|GCCollector\|PlatformCollector" -- src` found no line on the base. The test of this change failed on the base: a scrape held none of `process_open_fds`, `python_gc_collections_total` and `python_info`. It passes after the change.

## Existing Tool Considered
prometheus-client already has the three collectors, and each takes a `registry` argument. The change writes no collector.
