"""The sample report that the tests of the shared report template render (#4754, #7616).

`sample_context` holds the keyword arguments of `render_report`. `chart_svg` gives the SVG chart of
`render_svg_pair`, whose `<text>` elements the layout test in Google Chrome measures.
"""

from __future__ import annotations

import functools
from typing import Any, Final

from devops_cli.design import ThemeMode

_STUB_FIGURE_SVG: Final[str] = (
    '<svg role="img" width="640" height="200"><title>Burn rate</title><desc>Under target</desc></svg>'
)
_BURN_RATE_ROWS: Final[tuple[dict[str, object], ...]] = (
    {"time": "2026-11-01T00:00:00Z", "window": "1h", "burn_rate": 2.0},
    {"time": "2026-11-08T00:00:00Z", "window": "1h", "burn_rate": 1.4},
    {"time": "2026-11-15T00:00:00Z", "window": "1h", "burn_rate": 0.9},
    {"time": "2026-11-01T00:00:00Z", "window": "6h", "burn_rate": 1.6},
    {"time": "2026-11-08T00:00:00Z", "window": "6h", "burn_rate": 1.2},
    {"time": "2026-11-15T00:00:00Z", "window": "6h", "burn_rate": 1.0},
)


@functools.cache
def _chart_svg_pair() -> tuple[str, str]:
    """The `(light, dark)` SVG of a burn rate chart, rendered once for each test process."""
    from devops_cli.design.charts import burn_rate_chart, render_svg_pair

    chart = burn_rate_chart(
        _BURN_RATE_ROWS,
        window_days=28,
        title="Burn rate",
        subtitle="28 days, n = 120,000",
    )
    return render_svg_pair(chart)


def chart_svg(theme: ThemeMode) -> str:
    """The SVG chart of `render_svg_pair` for `theme`: `<text>` elements with embedded fonts, and
    no image."""
    light, dark = _chart_svg_pair()
    return light if theme == "light" else dark


def sample_context(
    *,
    include_postmortem: bool = False,
    theme: str | None = None,
    figure_svg: str | None = None,
) -> dict[str, Any]:
    """The keyword arguments of `render_report` for a one-section report with a margin note, a
    table, a code block and a figure. `figure_svg` replaces the SVG of the figure."""
    svg = figure_svg or _STUB_FIGURE_SVG
    context: dict[str, Any] = {
        "title": "Service reliability report",
        "period": "2026-11-01 to 2026-11-28",
        "commit": "abc1234",
        "generated_utc": "2026-11-28 18:00 UTC",
        "summary": [
            "Error budget burn stayed under 1x across all 28 days.",
            "Median latency was 42 ms over 120,000 requests.",
            "Zero paging alerts fired in the window.",
        ],
        "slo_tiles": [
            {"label": "SLO target", "value": "99.9 %", "status": "OK"},
            {"label": "SLI window", "value": "99.94 %", "status": "OK"},
            {"label": "Budget left", "value": "18 %", "status": "Warn"},
            {"label": "Burn rate", "value": "14.8×", "status": "Fail"},
            {"label": "Window sample", "value": "120,000", "status": "Info"},
        ],
        "sections": [
            {
                "number": 1,
                "title": "Latency and errors",
                "paragraphs": ["Service latency stayed within objective."],
                "margin_notes": ["Measured at the edge gateway over 28 days."],
                "tables": [
                    {
                        "caption": "Golden signal summary (2026-11-01 to 2026-11-28 UTC, n = 120,000, metrics store).",
                        "headers": ["Signal", "Value", "State"],
                        "numeric_columns": [False, True, False],
                        "rows": [
                            ["Latency, p95 (ms)", "42", "OK"],
                            ["Error ratio (%)", "0.06", "Warn"],
                            ["Queue depth", "-", "Not known"],
                        ],
                    }
                ],
                "code_blocks": [
                    {
                        "label": "Prometheus recording query",
                        "code": "rate(http_requests_total[5m])",
                    }
                ],
                "figures": [
                    {
                        "caption": "28-day burn rate against budget target.",
                        "svg": svg,
                    }
                ],
            }
        ],
        "appendix": "Values come from Prometheus over 28 days in UTC.",
        "postmortem": None,
        "theme": theme,
    }
    if include_postmortem:
        context["postmortem"] = {
            "summary": "One 4-minute gateway overload raised error ratio.",
            "impact": "420 failed requests (n = 12,000).",
            "timeline": [
                {"time": "14:00 UTC", "event": "Traffic spike began."},
                {"time": "14:04 UTC", "event": "Autoscaler stabilized pods."},
            ],
            "root_causes": "Burst exceeded cold worker count.",
            "resolution": "Scaled deployment replicas and verified recovery.",
            "action_items": [
                {
                    "item": "Raise warm worker floor",
                    "type": "Prevent",
                    "owner_role": "Platform lead",
                    "issue": "#42",
                    "state": "OK",
                }
            ],
            "lessons_learned": "Pre-warm before scheduled batch windows.",
        }
    return context
