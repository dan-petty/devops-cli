---
status: accepted
date: 2026-12-13
decision-makers: [owner]
issue: 9643
tracker: 4624
supersedes: ["0023"]
body-hash: 9582c6dc16fe9f47e3901c35f1be624f8d8196039ee078534a6e0cf07411afe0
---

# The check reads a brain digest through two cache tiers

## Context and Problem Statement

ADR 0023 set the project context of the alternatives check, the cache tiers, the row `brain`, the canonical tool id and the brain decision points. It has three amendments, and the owner decisions of 2026-12-13 change its data classes and its access (#9643). This record keeps the rules of ADR 0023 that stay in force. ADR 0072 sets the hosted shared brain.

## Decision Drivers

- The check of one item must see the tools in use and the verdicts of near items.
- A slow or missing store must not stop a check.
- GitHub answers vary by token, and some Service repositories are private.

## Considered Options

- **The check reads project context through a digest and two cache tiers**: chosen.
- **An event stream with a fold**: rejected, because a unit pod ends after its one event, so a spooled event is lost.
- **A radar file in git, written by a pull request after each run**: rejected, because AGENTS.md rule 8 forbids a pull request that only updates tracking.
- **An area check that replaces the check of one item**: rejected, because most tools are on one item only, so those items get no check.
- **A vector store for the index entries**: rejected, because the open items fit an in-memory cosine, as intake does.
- **One store for the read model of #4582 and the listing snapshot**: rejected, because the router user would then read private bodies.
- **The brain runs as rows of the sweep**: rejected, because schedules are CronWorkflows (ADR 0052).
- **hishel as the cache of GitHub answers**: rejected, because GitHub answers vary by token, and hishel is a shared cache by default.

## Decision Outcome

Chosen option: "The check reads project context through a digest and two cache tiers", because the check gets the project view with no generative call.

1. **Context of one check.** The check of one item stays the main path. Before its one model call, the check reads the tools in use. These are the SPDX export of the dependency graph and a `git grep` of the deployed paths. It also reads the ADR index at the head commit and the brain digest. The digest gives each fact with its date, under a fixed token cap (`CONST_ROADMAP_BRAIN_DIGEST_MAX_TOKENS`). A tool with the verdict `covers` or `partly` that the project uses becomes `in-use`. The verdict `rejected` needs an ADR in force that names the tool under a rejected option. When the store is slow or down, or the index is missing, the digest is empty and the check runs as before. The check adds no generative call.
2. **Area check.** It runs once for a need area of 2 or more open items with different tools. A weekly count that is a hard setting limits it (ADR 0048). Its verdict goes to the digest of each member. It never writes the block of a member.
3. **Tiers.** The local tier holds the in-process stores, the file listing snapshot and the embedding disk cache. The shared tier holds the caches in `valkey-devops` and the brain in `valkey-roadmap`, each behind one circuit breaker. A content-addressed read goes to memory, Valkey, disk, then the source, and a hit fills the tiers above it. The listing snapshot reader drops a copy of another schema or a copy older than its age limit, and it takes the newer watermark. A cache write goes to the source first, then Valkey, then the local tier. A failed cache write is a later miss, and a value over the size limit stays local.
4. **Slow or down.** A connect and a command each wait at most their limit, and one failure opens the breaker for a set time. While the breaker is open, a cache read is a miss, and a cache write is skipped and counted. The shared-cache spec holds the limits. Each bound is shorter than the bound of the call around it.
5. **GitHub answers.** The stored answers of gidgethub stay in the process until a new installation token gets 304 for the ETag of another token (ADR 0047). The cache of `run_gh` output stays local, because it answers with no request, so GitHub checks no token.
6. **Row and tool id.** The row `brain` takes the labels, the service name `roadmap-brain` and the key forms of ADR 0022. Its unit name has no item number. A tool has one canonical id: its deps.dev project key, else a PyPI purl with the name from `canonicalize_name`. Old names stay as aliases, and the key id of a tool is a hash of its canonical id.
7. **Decision point.** `brain.reference_relevance` follows ADR 0044 and the catalogue of decision points. It stays in `shadow` until a fit and the merge of a person turn it on. A bar for `on` needs no loss in 30 cases (the rule of three). For a private repository, the check digest and the evidence of the point hold counts only, so the point does not run for it.
8. **Shared caches.** The default user of `valkey-devops` is off. The shared tier holds the data of a public repository. It holds the data of a private repository only for a role user whose key patterns allow it, and an unknown visibility counts as private. For a private repository, the reference step uses the two GitHub providers only, so no item text leaves GitHub.

### Consequences

- Good, because the rules that the code and the specs cite stay in one record in force.
- Bad, because two records replace one, so a reader follows two links.

### Confirmation

`tests/roadmap/test_brain_digest.py`, `tests/roadmap/test_brain_index.py`, `tests/valkey/test_tiered.py`, `tests/valkey/test_valkey_cache_tier.py` and `tests/roadmap/stores/test_listing_shared.py` confirm this record.

## More Information

- design.md decision 15 of the OpenSpec change of #9643 maps each section of ADR 0023 to its new place.
- The limits of the shared tier: `openspec/specs/project-brain/shared-cache/spec.md`.
- The catalogue of decision points: [docs/roadmap/decision-points.md](../roadmap/decision-points.md).

## Status History

2026-12-13: Supersedes ADR 0023 (#9643).
2026-12-23: Item 2 (area verdict in the brain digest) is not built: no area-check runner or verdict store exists, and the unused `check_area` parameter is removed from `run_improve` (#11169).
