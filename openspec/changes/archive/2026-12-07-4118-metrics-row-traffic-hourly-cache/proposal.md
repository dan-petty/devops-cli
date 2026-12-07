# Read the repository traffic once an hour in the metrics row

## Why

Closes #4118. The `metrics` row of the roadmap Service is the second largest source of counted GitHub requests: 535.8 an hour, against a limit of 288. In each round it reads `repos/<repo>` and the four traffic endpoints of each repository with gh, and a gh read counts with status `none`. These 5 reads are about 35 % of the row. The row also reads the App-wide delivery list for each repository, and sends one detail read for each failed delivery.

## What Changes

- `get_repository_traffic_metrics` holds its last complete read of a repository for 1 hour (`cachetools.TTLCache`). A round inside the hour sends the values of the last read and sends no GitHub request. A read that failed in part is not held.
- The report of the traffic carries `repo_id`, the id that GitHub gives the repository.
- The list `GET /app/hook/deliveries` is held for the interval of the row, 13 minutes, so the repositories of one round share one read. The list names the repository of a delivery by `repository_id`, so the row sends no `GET /app/hook/deliveries/{id}` request. `report_delivery_failures` takes the id of the repository, and refuses an id of 0.
- A repository counts its failed deliveries from the time of the read that served it, so a delivery that a shared read did not see is counted by the next read.
- `docs/CLUSTER.md` step 12 gives the 24-hour status `none` check and states the delivery list reads.

## Capabilities

- `project-metrics-dashboard`: the traffic read is held for an hour.
- `roadmap-service-webhooks`: the delivery reader reads one list for each interval and no delivery detail.

## Impact

The status `none` requests of the row go down from about 27 to about 12 an hour for each repository. The traffic panels keep their data, because GitHub keeps traffic for 14 days. After a restart, the first round reads once more, because the hold lives in the process. A failed read of `repos/<repo>` now fails the row at the delivery step, because the failures cannot be told from those of another repository without the id.

## Feasibility

- GitHub documents `repository_id` in each item of the delivery list (`GET /app/hook/deliveries`, "Simple webhook delivery"), so the detail read is not needed to find the repository.
- `repos/<repo>` answers `id`, which the metadata read already fetches.
- `cachetools==8.0.5` is a dependency (`pyproject.toml`) and `src/devops_cli/roadmap/shared_state.py` uses `TTLCache`.

## Existing Tool Considered

`cachetools.TTLCache` covers both holds, with a time to live, a size limit and a mapping API. The project already uses it, so no library is added. It keeps nothing across a restart, so the first round after a restart reads once more. Build cost: about 80 lines, 40k tokens and 3 hours.
