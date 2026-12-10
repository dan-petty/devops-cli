# Design

## Context

FastMCP 4 keeps visibility rules for each client in its session state store, and it sends `notifications/tools/list_changed` with the request that caused the change. The server had its own set of hydrated domains and a middleware that filtered the listing.

## Decisions

- **Tag each lazy tool with its domain, and disable the tags once.** The tag is the one fact that a hydration needs. The helper `domain_tags` in `generator.py` gives the tags of a generated tool, and the four hand-written tools carry theirs by hand.
- **Give a tool of no known domain the tag `withheld`.** A new prefix stays hidden until someone lists it as eager or lazy. A test lists the tools of a fresh session and compares them with the eager set.
- **Own the session state store.** The server passes a `MemoryStore` to FastMCP, so `reset_hydrated_domains` can delete the rules of every session. The reset runs its coroutine on a private loop. `asyncio.run` would reset the current loop of the thread, and that orphans a loop that another caller made current.
- **Leave `hydrate_tool_domain` out of the in-process bridge.** An agent gets every tool.

## Rejected alternatives

- **Keep the middleware and call `send_tool_list_changed` from the tool.** It keeps the process-wide set, so every session still shares its hydrated domains.
- **Tag the eager tools too and enable them with `only=True`.** It adds a tag to each eager tool in the published listing, for no gain.
