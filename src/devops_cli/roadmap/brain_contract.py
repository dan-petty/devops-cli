"""The contract between the brain endpoint and its clients (#9693, #9694, #11655, decision 6 of
#9643).

The endpoint (`devops_cli.ai.mcp.brain_endpoint`) and the client (`devops_cli.roadmap.brain_client`)
are two releases of this package, so each names the contract that it speaks. The endpoint accepts
its own contract and the one before it. It refuses another one with `refusal_text`, and
`server_contract` reads that text on the client.

An answer names the highest record schema of the server in `max_schema`. A tool that fails gives a
text and no field, so the refusal of a proposal names it in the text: `proposal_refusal_text`
writes that text, and `refused_schema` reads it. A server that is older than an argument refuses the
call before its command runs, and `unknown_argument` reads that refusal.
"""

from __future__ import annotations

import re
from typing import Final

# The contract of the MCP answers of the brain endpoint. A change that breaks a client raises it.
BRAIN_CONTRACT: Final = 1
CONTRACT_HEADER: Final = "X-Brain-Contract"
_REFUSAL: Final = re.compile(r"the server speaks contract (-?\d+) and -?\d+\.")
# The answer of `propose` for a record that the server does not read (`ProposeResult.answer`).
SCHEMA_REFUSED: Final = "refused:schema"
_SCHEMA_REFUSAL: Final = re.compile(
    rf"^The brain refused the proposal: {SCHEMA_REFUSED}(?: \(max_schema (\d+)\))?\."
)
_REFUSED_ANSWER: Final = re.compile(
    r"^The brain refused the proposal: (.+?)(?: \(max_schema \d+\))?\.$"
)


# How the argument contract of an MCP server refuses an argument that its tool does not have
# (`devops_cli.ai.mcp`), after the client folded the spaces.
_UNKNOWN_ARGUMENT: Final = re.compile(
    r"^Refused `\w+` before it ran: .*?Remove `(\w+)`; it is not a parameter of"
)


def refusal_text(contract: int) -> str:
    """What the endpoint of `contract` answers to a client of a contract that it does not speak."""
    return f"Upgrade the client: the server speaks contract {contract} and {contract - 1}."


def server_contract(text: str) -> int | None:
    """The contract that the refusal `text` names; None for a text that is no such refusal."""
    found = _REFUSAL.search(text)
    return None if found is None else int(found[1])


def proposal_refusal_text(answer: str, max_schema: int) -> str:
    """What a write command prints for a proposal that got the refusal `answer`. The refusal of a
    schema names `max_schema`, the highest one that the server reads."""
    highest = f" (max_schema {max_schema})" if answer == SCHEMA_REFUSED else ""
    return f"The brain refused the proposal: {answer}{highest}."


def refused_schema(text: str) -> int | None:
    """The highest schema of the server that refused the schema of a record with `text`; None for
    another text. A server that names none is older than #11655, and it reads schema 1."""
    found = _SCHEMA_REFUSAL.search(text)
    return None if found is None else int(found[1] or 1)


def refused_answer(text: str) -> str | None:
    """The answer of `propose` that a write command printed as `text`; None for another text."""
    found = _REFUSED_ANSWER.search(text)
    return None if found is None else found[1]


def unknown_argument(text: str) -> str | None:
    """The first argument that the tool of the server does not have, when `text` refuses a call for
    it; None for another text."""
    found = _UNKNOWN_ARGUMENT.search(text)
    return None if found is None else found[1]


__all__ = [
    "BRAIN_CONTRACT",
    "CONTRACT_HEADER",
    "SCHEMA_REFUSED",
    "proposal_refusal_text",
    "refusal_text",
    "refused_answer",
    "refused_schema",
    "server_contract",
    "unknown_argument",
]
