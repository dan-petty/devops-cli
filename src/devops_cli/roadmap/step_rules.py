"""The rules of the repository that the refine judge reads in the checkout (#3097).

`AGENTS.md` holds the rules of every task. A person in the devcontainer reads it, so the agent
reads it too: the message holds its text, verbatim, under its own heading. A checkout with no
`AGENTS.md` gets the generic rules of the kit, rendered from the toolchain that its manifests
detect, under a heading that states that they are generic.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from devops_cli.ai.context_budget import truncate_to_token_limit
from devops_cli.config.constants import CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS

RULES_HEADING: Final[str] = "Rules of the repository (AGENTS.md)"
GENERIC_RULES_HEADING: Final[str] = "Generic rules of the kit (no AGENTS.md)"


def rules_section(heading: str, text: str) -> str:
    """The section of the rules `text` under `heading`, with the text cut to
    `CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS` tokens, so a large file in a branch cannot fill the
    window."""
    cut = truncate_to_token_limit(text, CONST_ROADMAP_IMPLEMENT_FILE_MAX_TOKENS)
    return f"# {heading}\n\n{cut}"


def generic_rules(source: Path) -> str:
    """The generic rules of the kit for the checkout `source`, rendered from the toolchain that
    its manifests detect. The imports sit in the function so a command that loads this module does
    not load the template stack."""
    from devops_cli.ai.instruction_generator import (
        generate_agents_md,
        parse_project_metadata,
    )

    return generate_agents_md(parse_project_metadata(source)).strip()
