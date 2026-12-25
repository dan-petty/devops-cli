"""The contract between the brain endpoint and its clients (#9693, #9694, decision 6 of #9643).

The endpoint (`devops_cli.ai.mcp.brain_endpoint`) and the client (`devops_cli.roadmap.brain_client`)
are two releases of this package, so each names the contract that it speaks. The endpoint accepts
its own contract and the one before it. It refuses another one with `refusal_text`, and
`server_contract` reads that text on the client.
"""

from __future__ import annotations

import re
from typing import Final

# The contract of the MCP answers of the brain endpoint. A change that breaks a client raises it.
BRAIN_CONTRACT: Final = 1
CONTRACT_HEADER: Final = "X-Brain-Contract"
_REFUSAL: Final = re.compile(r"the server speaks contract (-?\d+) and -?\d+\.")


def refusal_text(contract: int) -> str:
    """What the endpoint of `contract` answers to a client of a contract that it does not speak."""
    return f"Upgrade the client: the server speaks contract {contract} and {contract - 1}."


def server_contract(text: str) -> int | None:
    """The contract that the refusal `text` names; None for a text that is no such refusal."""
    found = _REFUSAL.search(text)
    return None if found is None else int(found[1])


__all__ = ["BRAIN_CONTRACT", "CONTRACT_HEADER", "refusal_text", "server_contract"]
