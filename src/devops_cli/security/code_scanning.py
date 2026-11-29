"""Code scanning alert reader for GitHub REST alerts."""

from __future__ import annotations

from pydantic import AliasPath, BaseModel, ConfigDict, Field

from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.github.session import GitHubSession


class CodeScanningAlert(BaseModel):
    """The fields of one GitHub code scanning alert."""

    model_config = ConfigDict(populate_by_name=True)

    number: int
    tool_name: str = Field(validation_alias=AliasPath("tool", "name"))
    rule_id: str = Field(validation_alias=AliasPath("rule", "id"))
    rule_description: str = Field(default="", validation_alias=AliasPath("rule", "description"))
    severity_level: str | None = Field(
        default=None, validation_alias=AliasPath("rule", "security_severity_level")
    )
    severity_label: str | None = Field(default=None, validation_alias=AliasPath("rule", "severity"))
    path: str = Field(
        validation_alias=AliasPath("most_recent_instance", "location", "path"),
    )

    @property
    def severity(self) -> str:
        """The severity in capitals, falling back to the coarse GitHub rule severity."""
        return (self.severity_level or self.severity_label or "UNKNOWN").upper()


def read_alert(session: GitHubSession, repo: str, number: int) -> CodeScanningAlert | None:
    """Read one code scanning alert of `repo` by its alert number."""
    path = f"/repos/{repo}/code-scanning/alerts/{number}"
    try:
        data = session.rest("GET", path)
        return CodeScanningAlert.model_validate(data)
    except GitHubOperationError, ValueError:
        return None
