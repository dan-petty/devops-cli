"""Panel formatters and rich layout helpers."""

from __future__ import annotations

from typing import Any

from devops_cli.lang import MESSAGES
from devops_cli.output.formatters.scalars import (
    SEV_COLOR_MAP,
    format_finding_status_badge,
)
from devops_cli.output.markup import escape_text
from devops_cli.output.models import PanelPayload


def format_finding_panel(finding: Any, finding_index: int = 1) -> PanelPayload:
    """Build a structured PanelPayload with description and suggested remediation for a finding."""

    sev = getattr(finding, "severity", "INFO")
    sev_upper = str(sev).upper()
    color = SEV_COLOR_MAP.get(sev_upper, "status.info")
    status_badge = format_finding_status_badge(
        getattr(finding, "status", ""),
        verified=getattr(finding, "verified", False),
        mitigated=getattr(finding, "mitigated", False),
    )
    title_str = getattr(finding, "title", "")
    title_header = f"[bold][{color}]Finding #{finding_index}: [{sev_upper}] {escape_text(str(title_str))}[/{color}][/bold]  {status_badge}"
    loc_str = getattr(finding, "location", "-")
    panel_lines = [
        f"[bold]{MESSAGES.output.location_label}[/bold] [accent]{escape_text(str(loc_str))}[/accent]"
    ]
    desc = getattr(finding, "description", None)
    if desc:
        panel_lines.extend(
            [
                "",
                f"[bold]{MESSAGES.output.description_label}[/bold]",
                escape_text(str(desc).strip()),
            ]
        )
    fix = getattr(finding, "fix", None)
    if fix:
        panel_lines.extend(
            [
                "",
                f"[bold]{MESSAGES.output.suggested_fix_label}[/bold]",
                escape_text(str(fix).strip()),
            ]
        )
    references = getattr(finding, "references", None)
    if references:
        refs_list = references if isinstance(references, list) else [str(references)]
        refs_formatted = MESSAGES.output.references_label.format(
            refs=escape_text(", ".join(str(r) for r in refs_list))
        )
        panel_lines.extend(["", f"[muted]{refs_formatted}[/muted]"])
    return PanelPayload(
        content="\n".join(panel_lines),
        title=title_header,
        border_style=color,
    )


def format_argo_app_status_panel(
    name: str,
    sync_status: str,
    health_status: str,
    revision: str,
    error: str | None = None,
    images: list[tuple[bool, str]] | None = None,
) -> PanelPayload:
    """Build a structured PanelPayload for ArgoCD application status.

    `images` holds one line for each image the Application pins, with whether it is in step.
    """
    if error:
        err_msg = MESSAGES.output.argo_error_fetching.format(error=escape_text(error))
        return PanelPayload(
            content=f"[status.error]{err_msg}[/status.error]", title=escape_text(name)
        )
    sync_c = "green" if sync_status == "Synced" else "yellow"
    health_c = "green" if health_status == "Healthy" else "red"
    esc_name = escape_text(name)
    esc_sync = escape_text(sync_status)
    esc_health = escape_text(health_status)
    esc_rev = escape_text(revision)
    lines = [
        f"  [bold]{MESSAGES.output.argo_sync_label}[/bold]     [{sync_c}]{esc_sync}[/{sync_c}]",
        f"  [bold]{MESSAGES.output.argo_health_label}[/bold]   [{health_c}]{esc_health}[/{health_c}]",
        f"  [bold]{MESSAGES.output.argo_revision_label}[/bold] {esc_rev}",
    ]
    for in_step, text in images or []:
        colour = "green" if in_step else "red"
        lines.append(
            f"  [bold]{MESSAGES.output.argo_image_label}[/bold]    "
            f"[{colour}]{escape_text(text)}[/{colour}]"
        )
    return PanelPayload(content="\n".join(lines), title=f"[bold][accent]{esc_name}[/accent][/bold]")
