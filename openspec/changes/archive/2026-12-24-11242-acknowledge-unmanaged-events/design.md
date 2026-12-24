# Design: #11242

## Decisions

- **Change the answer, not the row.** The row `redeliver` is correct: it asks again for each delivery that GitHub records as failed. The record is wrong, because the Service handled the event as intended: it read it and ignored it.
- **Keep HTTP 403 for an unknown installation.** That answer guards the App against a delivery of an installation that the config does not name, and it writes a warning. The log of 2026-12-24 holds no such warning, so it adds nothing to the backlog.
- **Keep the outcome `rejected`.** The alert `RoadmapServiceWebhookEventMissing` counts the `issues` events with each other outcome. With the outcome `ignored`, the about 200 events of unmanaged repositories in 6 hours would keep the alert quiet while no event of a managed repository comes, for example after a repository gets a new name.

## Rejected alternatives

- **Filter the delivery list by `repository_id` (the draft of refine).** Rejected: the row would read the repositories of each installation in each round, keep 2 more ids in the ledger, and still leave the failed records in GitHub. It costs more requests, not fewer.
- **Skip each delivery with status 403.** Rejected: a 403 of the Cloudflare edge can go away, and the row must ask for these again.
- **Raise the write window.** Rejected: the row would use the new places also.

## Risks / Trade-offs

- [The gauge of failed deliveries no longer shows a repository that the App has but `service.repos` does not.] → The metric `devops_cli_service_webhook_deliveries_total` counts these events under `rejected`, and the delivery page of the App shows the status `unmanaged_repository`.
