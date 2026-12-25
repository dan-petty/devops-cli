"""Which authors the roadmap jobs trust (#2478, #3502).

The repository is public, and a job gives the text of an item to a model that writes into the
roadmap. So a job takes an item only when its author is a person with write access (GitHub's
`author_association` is OWNER, MEMBER or COLLABORATOR), or a bot whose login is exactly the login
of the Service App's bot (`service.github_app.bot_login`) or `github-actions[bot]`. GitHub gives
both bots the association CONTRIBUTOR, so the login is the only proof of who wrote the item.

An item of a bot is also text that a person did not write, so a job takes it only after the review
of refine approved it (`JudgeVerdict`). The approval covers the text that the review read: it holds
while the body hashes as refine recorded with the verdict (`body_hash`). A body edit ends it, and a
refine round reviews the item again. The review is a model, so it is no security control: the login
is the control, and refine's model reads only the replies of trusted authors (`trusted_replies`).

A comment is new input for a job that failed its rounds only when a person with write access made
it (`is_person_comment`, #2754): no bot and no outside account can start a job with a comment.

The stage job reads other issues and pull requests for its model. The same rule decides those
reads: `is_trusted` decides whose title, body and patch text the model gets, and `trusted_replies`
decides whose comments it gets. So each rule takes any record that holds the relation and the login
of an author (`Authored`), not only an item of the store. A quoted title of a Dependencies section
names an issue only when `is_trusted` takes its author (`refine.title_dependencies`, #11483).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final, Protocol

from devops_cli.config.constants import (
    CONST_ROADMAP_ACTIONS_BOT_LOGIN,
    CONST_ROADMAP_TRUSTED_AUTHORS,
)
from devops_cli.config.settings import load_settings
from devops_cli.roadmap.body_hash import is_unchanged
from devops_cli.roadmap.stores.comment_registry import is_registered_job_comment
from devops_cli.roadmap.stores.store import IssueComment, Item, JudgeVerdict, RefineRecordKey

_BOT_LOGIN_SUFFIX = "[bot]"
"""How GitHub ends the login of every bot account."""

TITLE_LEFT_OUT: Final[str] = "(title left out: an account with no write access opened the item)"
"""The text that a job gives its model in place of the title of an issue or a pull request that
`is_trusted` refuses. Each job uses this one wording."""


class Authored(Protocol):
    """A record of GitHub that holds who wrote it: an item, an issue, a pull request or a
    comment. `author_association` is the relation of the author to the repository as GitHub gives
    it, and `author_login` is the login of the author. Each is None when it is not known."""

    @property
    def author_association(self) -> str | None:
        """The relation of the author to the repository, such as `OWNER` or `NONE`."""
        ...

    @property
    def author_login(self) -> str | None:
        """The login of the author."""
        ...


def bot_logins() -> frozenset[str]:
    """The logins of the bots whose items the jobs take: the Service App's bot, when
    `service.github_app.slug` is set, and `github-actions[bot]`."""
    app = load_settings().service.github_app.bot_login
    return frozenset({CONST_ROADMAP_ACTIONS_BOT_LOGIN} | ({app} if app else set()))


def is_bot_filed(item: Authored) -> bool:
    """Whether the author of `item` is a bot that the jobs trust. The login must be equal to one
    of `bot_logins()`, so a login that only resembles it is not trusted."""
    return item.author_login in bot_logins()


def is_trusted(item: Authored) -> bool:
    """Whether the jobs take the text of `item`: a person with write access or a trusted bot
    opened it. An item with no association and no login is not trusted."""
    return item.author_association in CONST_ROADMAP_TRUSTED_AUTHORS or is_bot_filed(item)


def is_approved(item: Item) -> bool:
    """Whether a job that takes `item` after refine may take it: a person opened it, or the review
    of refine approved the item that a bot opened, and its body is still the one that the review
    read."""
    if not is_bot_filed(item):
        return True
    approved = item.job_record.get(RefineRecordKey.JUDGE) == JudgeVerdict.APPROVED.value
    return approved and is_unchanged(item, item.body)


def is_person_comment(comment: IssueComment, actor: str | None) -> bool:
    """Whether a person with write access made `comment` on an issue: only such a comment is new
    input for a roadmap job that failed its rounds (#2754). The author's association is OWNER,
    MEMBER or COLLABORATOR, as the repository is public and no other account may start a job. The
    login does not end in `[bot]`, since a bot with write access is no person, and it is not
    `actor`, the account that the process acts as, whose own comments never start its own jobs.
    A comment on a pull request is not one, since the items of the jobs are issues."""
    login = comment.author_login
    return (
        comment.author_association in CONST_ROADMAP_TRUSTED_AUTHORS
        and login is not None
        and login != actor
        and not login.endswith(_BOT_LOGIN_SUFFIX)
        and not comment.on_pull_request
        and not is_registered_job_comment(comment.body)
    )


def trusted_replies[CommentT: Authored](comments: Sequence[CommentT]) -> list[CommentT]:
    """The comments whose author a person with write access or the Service App's bot is: the only
    comments that reach the model of a roadmap job. A comment of any other account, a bot
    included, does not."""
    app = load_settings().service.github_app.bot_login
    return [
        comment
        for comment in comments
        if comment.author_association in CONST_ROADMAP_TRUSTED_AUTHORS
        or (app is not None and comment.author_login == app)
    ]
