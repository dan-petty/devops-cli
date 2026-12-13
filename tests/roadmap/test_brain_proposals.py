"""The proposal queue of the project brain in `valkey-roadmap` (#4671, ADR 0072 item 3).

An add or an update writes a pending proposal with its author, its time, its source links and its
repository scope, and it refuses a title or a body that holds a secret. The accept step of the
brain upkeep decides each pending proposal: a proposal with no source link, or with a secret, is
refused, and one with a source link is accepted with a durable insight. Each decision writes the
state on the proposal hash and one `brain-events` entry with the reason. The store is the
in-memory Valkey, which a second client reads.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.github.repo_ref import RepoRef

pytestmark = pytest.mark.usefixtures("keyring_store", "roadmap_state_valkey")

REPO = "acme/widgets"
OTHER = "other/repo"
AUTHOR = "claude-code"
SOURCE = "https://github.com/acme/widgets/issues/7"
CREATED_AT = datetime(2026, 11, 29, 9, 30, tzinfo=UTC)
DECIDED_AT = datetime(2026, 11, 30, 3, 0, tzinfo=UTC)
TTL = 3888000
TITLE = "Token budget of the stage plan"
BODY = "The stage plan of item 7 keeps its token budget below 40k."
NO_SOURCE = "the proposal holds no source link"
SECRET = "the proposal holds a secret"
SOURCED = "the proposal holds a source link"


def _proposals() -> Any:
    """The brain proposals module. The import is here, so that a test of the base fails in its
    body and not at collection, and the test that the change adds fails there."""
    from devops_cli.roadmap import brain_proposals

    return brain_proposals


def _proposal(
    title: str = TITLE,
    *,
    body: str = BODY,
    sources: tuple[str, ...] = (SOURCE,),
    scope: str = REPO,
) -> Any:
    """A pending proposal of `AUTHOR` for `REPO`, with one source link unless `sources` is empty."""
    return _proposals().BrainProposal(
        title=title,
        body=body,
        author=AUTHOR,
        created_at=CREATED_AT,
        sources=sources,
        scope=scope,
    )


def _key(kind: str, ident: str) -> str:
    """The key of `kind` with `ident` in the brain keys of `REPO`."""
    return RepoRef(REPO).valkey_key(kind, ident)


def _events(reader: FakeValkey) -> list[dict[str, str]]:
    """Each entry of the audit stream of `REPO`, the oldest first."""
    return [
        {name: value for name, value in fields.items()}
        for _, fields in reader.xrange(RepoRef(REPO).valkey_key("brain-events"))
    ]


@pytest.fixture
def reader(valkey_server: FakeServer) -> FakeValkey:
    """A second client of the store, which reads what the proposals wrote."""
    return FakeValkey(server=valkey_server, decode_responses=True)


def test_accept_proposals_refuses_an_unsourced_proposal(reader: FakeValkey) -> None:
    """A pending proposal with no source link is refused: the accept step writes the state and the
    reason to the proposal and one `brain-events` entry with the reason, and writes no insight."""
    module = _proposals()
    stored = module.propose_entry(REPO, _proposal(sources=()))
    key = _key("brain-proposal", stored.proposal.id)

    decided = module.accept_proposals(REPO, DECIDED_AT)

    assert [(decision.state, decision.reason) for decision in decided] == [
        (module.ProposalState.REFUSED, NO_SOURCE)
    ]
    assert (reader.hget(key, "state"), reader.hget(key, "reason")) == ("refused", NO_SOURCE)
    assert [entry["reason"] for entry in _events(reader)] == [NO_SOURCE]
    assert reader.keys("roadmap:v1:brain-insight:acme/widgets:*") == []


def test_accept_proposals_accepts_a_sourced_proposal(reader: FakeValkey) -> None:
    """A pending proposal with one source link is accepted: the state and the reason go to the
    proposal and to `brain-events`, and a durable insight holds the text and the source link."""
    module = _proposals()
    stored = module.propose_entry(REPO, _proposal())
    key = _key("brain-proposal", stored.proposal.id)
    insight = _key("brain-insight", stored.proposal.id)

    decided = module.accept_proposals(REPO, DECIDED_AT)

    assert [(decision.state, decision.reason) for decision in decided] == [
        (module.ProposalState.ACCEPTED, SOURCED)
    ]
    assert (reader.hget(key, "state"), reader.hget(key, "reason")) == ("accepted", SOURCED)
    assert [entry["reason"] for entry in _events(reader)] == [SOURCED]
    assert (reader.hget(insight, "title"), reader.hget(insight, "body")) == (TITLE, BODY)
    assert reader.hget(insight, "sources") == SOURCE


def test_propose_entry_refuses_a_secret_and_writes_no_key(reader: FakeValkey) -> None:
    """A body with an AWS access key id of the documented example form, built at run time, is
    refused: the decision names a secret and the store holds no proposal."""
    module = _proposals()
    example = "AKIA" + "IOSFODNN7EXAMPLE"

    decision = module.propose_entry(
        REPO, _proposal(body=f"The documented key {example} is no secret.")
    )

    assert (decision.state, decision.reason) == (module.ProposalState.REFUSED, SECRET)
    assert reader.keys("roadmap:v1:brain-proposal:*") == []


def test_propose_entry_stores_a_pending_proposal_with_its_author_sources_and_scope(
    reader: FakeValkey,
) -> None:
    """The stored proposal holds the author, the time, the source link and the scope, its state is
    pending, and its hash expires with the TTL of the brain index."""
    module = _proposals()
    stored = module.propose_entry(REPO, _proposal())
    key = _key("brain-proposal", stored.proposal.id)

    assert (stored.state, stored.reason) == (module.ProposalState.PENDING, "")
    assert (reader.hget(key, "author"), reader.hget(key, "scope")) == (AUTHOR, REPO)
    assert (reader.hget(key, "sources"), reader.hget(key, "created_at")) == (
        SOURCE,
        CREATED_AT.isoformat(),
    )
    assert 0 < reader.ttl(key) <= TTL


def test_pending_proposals_gives_only_the_proposals_of_the_repository() -> None:
    """The store holds one proposal of `acme/widgets` and one of `other/repo`: the pending
    proposals of `acme/widgets` hold its own title only."""
    module = _proposals()
    module.propose_entry(OTHER, _proposal(title="Other repository insight", scope=OTHER))
    module.propose_entry(REPO, _proposal())

    pending = module.pending_proposals(REPO)

    assert [(proposal.scope, proposal.title) for proposal in pending] == [(REPO, TITLE)]


def test_accept_proposals_decides_a_proposal_once(reader: FakeValkey) -> None:
    """The first accept step decides the proposal, and the second finds none and keeps the state
    and the one entry of the audit stream."""
    module = _proposals()
    stored = module.propose_entry(REPO, _proposal())
    key = _key("brain-proposal", stored.proposal.id)
    first = module.accept_proposals(REPO, DECIDED_AT)

    second = module.accept_proposals(REPO, DECIDED_AT)

    assert ([decision.state for decision in first], second, reader.hget(key, "state")) == (
        [module.ProposalState.ACCEPTED],
        (),
        "accepted",
    )
    assert len(_events(reader)) == 1


def test_a_store_that_does_not_answer_gives_no_proposal_and_no_decision(
    valkey_server: FakeServer,
) -> None:
    """While the store is down, the proposal write, the scan and the accept step give None, with no
    error."""
    module = _proposals()
    module.propose_entry(REPO, _proposal())
    valkey_server.connected = False

    down = (
        module.propose_entry(REPO, _proposal()),
        module.pending_proposals(REPO),
        module.accept_proposals(REPO, DECIDED_AT),
    )
    valkey_server.connected = True

    assert down == (None, None, None)
