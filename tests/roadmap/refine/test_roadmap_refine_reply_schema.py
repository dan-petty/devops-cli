"""The refine reply schema lists both of its keys as required, so a model gives `proposal` or
`cannot_build` and never omits one (#9175).

Both keys have a default, so the JSON schema of `RefineReply` once listed no required key. The
model of the Service then answered `{"cannot_build": null}` with no proposal, twice in a row.
"""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from devops_cli.roadmap.refine.refine import CannotBuild, RefinementProposal, RefineReply
from tests.support.roadmap_refine import CRITERION_JSON, NO_OPEN_TOOL

PROPOSAL: dict[str, Any] = {
    "existing_tool": NO_OPEN_TOOL,
    "problem_statement": "The item needs a design.",
    "acceptance_criteria": [CRITERION_JSON],
}
VERDICT: dict[str, Any] = {"reason": "The premise is false.", "evidence": "README.md:1 shows it."}


def test_schema_lists_both_keys_as_required() -> None:
    assert RefineReply.model_json_schema()["required"] == ["proposal", "cannot_build"]
    assert "json_schema_extra" not in RefineReply.model_config


@pytest.mark.parametrize(
    ("reply", "variant"),
    [
        ({"proposal": PROPOSAL, "cannot_build": None}, RefinementProposal),
        ({"proposal": PROPOSAL}, RefinementProposal),
        (PROPOSAL, RefinementProposal),
        ({"proposal": None, "cannot_build": VERDICT}, CannotBuild),
        ({"cannot_build": VERDICT}, CannotBuild),
        (VERDICT, CannotBuild),
    ],
    ids=["both keys", "proposal key", "flat proposal", "both keys verdict", "verdict key", "flat"],
)
def test_validation_still_takes_a_reply_with_one_variant(
    reply: dict[str, Any], variant: type
) -> None:
    parsed = RefineReply.model_validate(reply)
    assert type(parsed.proposal or parsed.cannot_build) is variant


@pytest.mark.parametrize(
    ("reply", "set_keys"),
    [
        ({"proposal": None, "cannot_build": None}, "neither"),
        ({"cannot_build": None}, "neither"),
        ({"proposal": PROPOSAL, "cannot_build": VERDICT}, "both"),
    ],
    ids=["both null", "one key", "both set"],
)
def test_validator_message_names_the_keys_that_the_reply_set(
    reply: dict[str, Any], set_keys: str
) -> None:
    with pytest.raises(ValidationError) as caught:
        RefineReply.model_validate(reply)
    message = caught.value.errors()[0]["msg"]
    assert "must set exactly one of proposal or cannot_build" in message
    assert f"set {set_keys}" in message
