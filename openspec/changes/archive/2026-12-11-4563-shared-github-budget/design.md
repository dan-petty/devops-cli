# Design

## Decisions

- **Two parts, cut at the push of the passwords.** Part 1 adds the module, the users and the command, and changes no pod. Part 2 moves the pods to the keys. The Service pod sends `brain`, whose ACL holds only `~roadmap:v1:brain-*` (`ROADMAP_STATE_VALKEY_ACL_TEMPLATE`), so a Service that read the new keys before the push would get `NOPERM` and, with a coordination key that fails closed, start no round.
- **`limits` on the pool of the client.** `RequestWindows` gives `ValkeyClient.connection_pool` to `RedisStorage("valkey://", connection_pool=..., key_prefix="roadmap:v1:limits")`. Each call of `limits` goes through `ValkeyClient.call`, so a failure of valkey-py is a `ValkeyError` as for each other command, and the connection is a vetted one.
- **A request reads all windows, then takes a place in each.** `admit` reads each window that counts the request (`get_window_stats`). When one is full, it waits until the last of the full windows has room, in slices of `CONST_ROADMAP_WINDOW_WAIT_SLICE_SECONDS`, and at least `CONST_ROADMAP_WINDOW_WAIT_FLOOR_SECONDS`. When each window has room, it takes a place in each (`hit`). Another pod can take the last place between the read and the take: the places that the call took stay spent, and the call reads again. So a window never holds more than its limit, and a race costs at most one place.
- **The windows are per installation.** The identifiers are the installation and the scope (`all` or `content`). `limits` writes `roadmap:v1:limits:LIMITER/<installation>/<scope>/<amount>/<multiples>/<granularity>`. This key holds `/`, which `service_key` does not allow. It holds no `:<owner>/<name>`, so no pattern of a repository (`RepoRef.valkey_patterns`) finds it.
- **The hold keeps the latest reset.** `hold_graphql` writes the key with `SET ... EXAT <reset> NX`. When the key exists, `EXPIREAT ... GT` moves the expiry only to a later reset. `graphql_hold` reads the end with `EXPIRETIME`.
- **The halt keeps the first reason.** `halt` writes with `SET ... NX` and no TTL. Only `clear_halt` deletes it, which `devops roadmap halt --clear --confirm` calls.
- **The sentinel is written on purpose.** `write_sentinel` writes `roadmap:v1:sentinel` with `NX`. No code writes it when it is missing: a store that lost its data is empty, as a new store is, and a write at each start would hide the loss of a halt. Part 2 names the step that writes it on a new store.
- **One read for the start of a round.** `round_hold` sends `EXISTS` of the sentinel and of the halt, and `EXPIRETIME` of the hold, in one pipeline.
- **The delivery marks fall back.** `DeliveryMarks` writes each mark to a local `TTLCache` of `CONST_SERVICE_DELIVERY_LRU_CAPACITY` entries and to the cache tier of the store, with `CONST_ROADMAP_DELIVERY_MARK_SECONDS`. A read checks the local cache, then the store. The tier fails soft and counts each failed command, so an outage costs a repeat, never an error. The key holds the consumer, as `DeliveryLRUCache` keys `(delivery, consumer)`.
- **`router` reaches the pause of the Service.** `devops roadmap pause` writes `roadmap:pause` (`CONST_ROADMAP_PAUSE_KEY`), and the Service reads it. No user of the store reaches that key now, so a read as `brain` gets `NOPERM`, which the tier counts as a miss. `router` holds `~roadmap:pause`.
- **`sweep` reads the brain index.** A stage Job and a runner Job read the brain index as `agent` now (`docs/CLUSTER.md`, valkey-roadmap). When they send `sweep` in part 2, they keep that read.

## Rejected alternatives

- **One pull request for the whole item.** Rejected: the body gives about 200,000 tokens and 9 hours, the stage plan of 2026-12-01 failed (`stage.failed_class: parser` in the record of the issue), and the pods cannot send the new users before the push.
- **A hand-built Lua window on the server clock.** Rejected: the issue and ADR 0047 reject it, and `limits` has the tested moving window (`acquire_moving_window.lua`).
- **Let `limits` dial `roadmap.state.url`.** Rejected: `RedisStorage` would build its own pool from the URL and skip `vet_addresses` of `_VettedConnection` (`src/devops_cli/valkey/client.py`).
- **Take a place in each window at once, with no read first.** Rejected: a request that waits for the hourly window would spend a place of the minute window at each try. The probe showed that `hit` takes the place when it returns `True`, and `limits` has no refund.
- **Write the sentinel at each start when it is missing.** Rejected: an empty store after a loss of data looks like a new store, and the write would hide a lost halt.
- **The `hex` generator for `router` and `sweep`.** Rejected: the owner decision of 2026-11-11 in #4563 names `token_urlsafe(32)`, as `mcp_token` uses (`SecretGenerator("urlsafe", 32)`).
- **The cache tier for the coordination keys.** Rejected: `ValkeyCacheTier` fails soft (`src/devops_cli/valkey/cache.py`), and a coordination key must fail closed (ADR 0047).

## Security

Each ACL user (`router`, `sweep`) gets a generated 32-byte URL-safe password stored in the workstation keyring (`valkey_roadmap_router`, `valkey_roadmap_sweep`) and pushed to Secret `devops/valkey-roadmap-auth` with `devops k8s push-secrets` without printing secret values. `router` and `sweep` hold least-privilege key patterns under `roadmap:v1:` and `+@all -@dangerous`, while `default` remains off. `RequestWindows` reuses `ValkeyClient.connection_pool` so `limits` only connects over `_VettedConnection` egress-vetted addresses, and `roadmap.state.url` holds no userinfo or credentials.
