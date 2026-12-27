# Proposal: #9698

## Why

The archived OpenSpec changes hold the decisions of the project and the alternatives that each plan rejected, with evidence. A brain search cannot find them: the index gives each file one class, and a search leaves out each point below `openspec/changes/`. An agent that plans a change then proposes an option again that an earlier plan rejected. ADR 0072 item 7 lets these sections join the brain search as doc class `decision`.

## What Changes

- The index gives the class `decision` to the sections `Decisions` and `Rejected alternatives` of an archived `design.md` or `proposal.md`. A default RAG search does not change.
- The first ingest pass after the release writes the new class on the points that the store holds. It embeds nothing. The version of the class rule is in the recorded state of the repository, beside the version of the chunker, so a later change of the rule uses the same path.
- `devops brain search` gets the tier `decisions`: at most `roadmap.brain.decision_k` passages (default 3). Each hit names its change folder and its section.
- The docs tier and the decisions tier share one embedding of the text. Each one sends its own query to Qdrant, so each one can fail or stall alone.
- The search names a failed `decisions` tier in `unavailable`, by the rules of the docs tier (#11847).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-ingest`: the class of a decision section, the label writes of a pass, and the recorded version of the class rule.
- `project-brain/rag-provenance`: `doc_class` is the class of the section.
- `project-brain/citation`: the folder and the section of a decision hit.
- `project-brain/service`: the decisions tier.

## Impact

- The first pass after the release reads four short keys of each point and writes the class of 9,613 points in all repositories, in 26 payload writes. No later pass does this until the rule changes.
- The ingest has no new command and no new option. Its dry run names the read and the write of the labels.
- The JSON of a `decisions` hit has two fields more than a docs hit, `folder` and `section`. The citation of ADR 0025 does not change.
- A client of an earlier release takes a `decisions` hit of the endpoint for a private record and leaves it out of a public session.
- A failure that both tiers share logs one warning with both names. The text of the alert row in `k8s/README.md` follows it.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds. Read on 2026-12-27 on e1b4280ad, with read-only requests to the live store.

- 3,193 archived `design.md` files hold one of the two level-2 headings, and no archived `proposal.md` does. Both headings together give 8,074 of 41,884 heading sections.
- The live collection has 215,242 points and none of the class `decision`. A read of all points finds 9,613 whose class differs from the new rule, 8,074 of them in this repository. No other class differs. The read took 23 seconds for the 184,005 points of this repository.
- #9695 (jobs read a brain digest) does not change the docs tier, the retriever or the index, so this change does not wait for it. #9636 and #9692 are in the archive. #5496 measures the count and the weight later.

## Existing Tool Considered

The heading chunker, the payload filters and `set_payload` of the Qdrant client, the access filter of #9636 and the rerank route do the work. The change adds no parser, no collection and no store. pytrec_eval measures the tier in #5496. Internal code that it deletes: none. Cost: about 1,000,000 tokens and 1 day.
