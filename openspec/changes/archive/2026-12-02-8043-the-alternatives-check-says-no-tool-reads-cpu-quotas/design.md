# Design

## Decisions
- **Enforce read-before-lack in both prompt and reply validation**: Update `src/devops_cli/ai/tasks/roadmap_alternatives.md` to require a `fetch_page` read cited in `sources` before writing `lacks` on `covers` or `partly` replies, and validate `reply.sources` against `tools.pages.fetched` in `validate_reply`.
- **Drop unverified `lacks` items rather than refusing the whole reply**: When a `covers` or `partly` reply omits any fetched URL from `reply.sources`, keep the verdict, tool, `covers`, and sources, drop `lacks` (`()`), and write a note line in the issue body block stating that the check did not verify the function on a fetched page.
- **Normalize URLs on both sides**: Normalize URLs from both `reply.sources` and `tools.pages.fetched` via `normalize_url` when verifying fetched sources.

## Rejected alternatives
- **Prompt rule alone**: Cannot be proven offline for reply handling and lets unverified `lacks` claims reach the issue block.
- **Refuse the entire reply on unverified `lacks`**: Discards valid verdicts and tool reads; dropping only unverified `lacks` preserves the verified result.
- **Add a live alternatives evaluation command here**: Deferred to #8051 because `devops roadmap eval` has no `alternatives` subcommand yet.
