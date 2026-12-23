"""The SRE template of the service dashboards (#5184).

`devops_cli.grafana.service_dashboard` builds the dashboard of a Kubernetes service from a spec
with the Grafana Foundation SDK, in the layout of docs/DESIGN.md ("Grafana layout", C12 and C14),
and `python -m devops_cli.grafana.service_dashboard <services.toml>`, which the owner of a spec
file runs, writes each spec of the file as `<uid>.json`. tests/fixtures/dashboard_queries/ holds
the cases that evaluate the SLO queries with promtool.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from coloraide import Color
from pydantic import ValidationError

from devops_cli.design import THEME_MODES, tokens
from devops_cli.grafana.linter import lint_dashboard, load_dashboard
from devops_cli.grafana.service_dashboard import (
    GRAFANA_COLOR_NAMES,
    ServiceSpec,
    _Queries,
    burn_rate_rules,
    burn_rate_rules_yaml,
    check_dashboards,
    dashboard_text,
    main,
    service_dashboard,
    write_dashboards,
)
from devops_cli.grafana.service_specs import SPEC_FILE_NAME, load_specs
from devops_cli.k8s import cluster_job
from devops_cli.prometheus.promql import grouping_labels, selectors
from tests.support.design_tokens import DESIGN_SPEC, GRAFANA_BACKGROUNDS
from tests.support.paths import REPO_ROOT

TEMPLATE = REPO_ROOT / "src" / "devops_cli" / "grafana" / "service_dashboard.py"
CPU_PROFILE = "process_cpu:cpu:nanoseconds:cpu:nanoseconds"
MEMORY_PROFILE = "memory:inuse_space:bytes:space:bytes"
# A constant reference line, such as `vector(14.4)` (C14).
REFERENCE = re.compile(r"vector\(\s*[0-9.]+\s*\)")
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
# The color modes of a field: one color, the thresholds, the shades of one color, and the ramp
# of a heatmap (docs/DESIGN.md, "Grafana").
COLOR_MODES = frozenset({"fixed", "thresholds", "shades", "continuous-cividis"})
UNIT_PANELS = frozenset({"timeseries", "stat"})
# The lowest contrast of a series color on each Grafana background (docs/DESIGN.md, C7).
SERIES_CONTRAST = 3.0
# The selectors of the requests of the cart of `_spec`, as the spec holds them, and as the
# dashboard and the rules put them with the namespace and the workload filled in.
RAW_REQUESTS = (
    'agentgateway_requests_total{backend=~"$workload.$namespace.svc.cluster.local:[0-9]+"}'
)
RAW_FAILED = 'agentgateway_requests_total{backend=~"$workload.$namespace.svc.cluster.local:[0-9]+", status=~"5.."}'
CART_REQUESTS = 'agentgateway_requests_total{backend=~"cart.shop.svc.cluster.local:[0-9]+"}'
CART_FAILED = (
    'agentgateway_requests_total{backend=~"cart.shop.svc.cluster.local:[0-9]+", status=~"5.."}'
)


def _spec(**changes: Any) -> ServiceSpec:
    """The spec of the cart of a shop, with the CPU profiles, and `changes` put in."""
    fields: dict[str, Any] = {
        "uid": "shop-cart",
        "title": "Cart: SLO and golden signals",
        "description": "The SLO and the golden signals of the cart.",
        "namespace": "shop",
        "workload": "cart",
        "profiles": (CPU_PROFILE,),
    }
    return ServiceSpec.model_validate(fields | changes)


def _panels(panels: list[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    """Each panel that is not a row, the panels of a collapsed row included."""
    for panel in panels:
        if panel["type"] == "row":
            yield from _panels(panel.get("panels", []))
        else:
            yield panel


def _by_title(dashboard: dict[str, Any], title: str) -> dict[str, Any]:
    (found,) = [panel for panel in _panels(dashboard["panels"]) if panel["title"] == title]
    return found


def _sentence_case(title: str) -> bool:
    """A title in sentence case: a capital first letter, then capitals only in acronyms."""
    words = [word.strip(",:()") for word in title.split()]
    return title[:1].isupper() and all(
        word.isupper() or not word[:1].isupper() for word in words[1:] if word
    )


def _panel_problems(panel: dict[str, Any]) -> list[str]:
    """One line for each rule of the "Grafana" row of docs/DESIGN.md that a panel breaks: a
    title in sentence case that names the signal and the measure, a description, and one unit
    for a panel of numbers."""
    title = panel["title"]
    problems = []
    if ": " not in title or not _sentence_case(title):
        problems.append(f"{title}: not a sentence-case title 'Signal: measure'")
    if not panel.get("description"):
        problems.append(f"{title}: no description")
    if panel["type"] in UNIT_PANELS:
        field_config = panel["fieldConfig"]
        override_units = [
            prop["value"]
            for override in field_config["overrides"]
            for prop in override["properties"]
            if prop["id"] == "unit"
        ]
        if not field_config["defaults"].get("unit") or override_units:
            problems.append(f"{title}: not one unit")
    return problems


def _data_targets(panel: dict[str, Any]) -> list[dict[str, Any]]:
    return [target for target in panel["targets"] if not REFERENCE.fullmatch(target["expr"])]


def _series_problems(panel: dict[str, Any]) -> list[str]:
    """A time series draws at most 3 series and "Other" (C7): at most 3 data targets, and each
    has a fixed legend, so it names one series."""
    data = _data_targets(panel)
    problems = [f"{panel['title']}: {len(data)} series"] if len(data) > 3 else []
    problems.extend(
        f"{panel['title']}: the legend {target['legendFormat']!r} names each series"
        for target in data
        if "{{" in target.get("legendFormat", "{{")
    )
    return problems


def _overrides(panel: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The override properties of each series of a panel, by the series name."""
    return {
        override["matcher"]["options"]: {
            prop["id"]: prop["value"] for prop in override["properties"]
        }
        for override in panel["fieldConfig"]["overrides"]
    }


def _reference_lines(panel: dict[str, Any]) -> list[tuple[str, str, str]]:
    """The constant of each reference line of a panel, with its color and its line fill."""
    styles = _overrides(panel)
    return [
        (
            target["expr"],
            styles[target["legendFormat"]]["color"]["fixedColor"],
            styles[target["legendFormat"]]["custom.lineStyle"]["fill"],
        )
        for target in panel["targets"]
        if REFERENCE.fullmatch(target["expr"])
    ]


def _passing_hex() -> frozenset[str]:
    """The token colors of both themes that pass 3:1 on the four Grafana backgrounds."""
    colors = {
        str(value).lower()
        for theme in THEME_MODES
        for name, value in tokens(theme).items()
        if name.startswith("color-") and HEX.fullmatch(str(value))
    }
    return frozenset(
        color
        for color in colors
        if all(
            Color(color).contrast(background, method="wcag21") >= SERIES_CONTRAST
            for background in GRAFANA_BACKGROUNDS.values()
        )
    )


def _colors(node: Any) -> Iterator[tuple[str, str]]:
    """Each color setting of a dashboard as (key, value): the mode and the fixed color of each
    field color, and the color of each threshold step."""
    if isinstance(node, list):
        for item in node:
            yield from _colors(item)
    if not isinstance(node, dict):
        return
    for key, value in node.items():
        if key == "color" and isinstance(value, str):
            yield key, value
        elif key == "color" and isinstance(value, dict):
            yield "mode", value["mode"]
            if "fixedColor" in value:
                yield "fixedColor", value["fixedColor"]
        else:
            yield from _colors(value)


def color_problems(dashboard: dict[str, Any]) -> list[str]:
    """One line for each color of a dashboard that is not a token hex that passes 3:1 on the
    four Grafana backgrounds, or a Grafana color name of docs/DESIGN.md, and for each hex text
    that is not such a token."""
    passing = _passing_hex()
    problems = [
        f"{key} {value}"
        for key, value in _colors(dashboard)
        if (key == "mode" and value not in COLOR_MODES)
        or (key != "mode" and value.lower() not in passing | GRAFANA_COLOR_NAMES)
    ]
    problems.extend(
        f"hex {value}"
        for value in HEX.findall(json.dumps(dashboard))
        if value.lower() not in passing
    )
    return problems


def test_the_layout_puts_the_slo_row_the_golden_signals_and_the_collapsed_rows_in_order() -> None:
    """Row 1 holds the 4 SLO tiles (`w6 h4`), row 2 the burn rate and the budget (`w12 h8`),
    then the golden signals in the order latency, traffic, errors and saturation (`w12 h8`, two
    to a line), then the collapsed rows of capacity, logs and profiles (docs/DESIGN.md, "Grafana
    layout")."""
    dashboard = service_dashboard(_spec())

    assert [
        (
            panel["type"],
            panel["title"].partition(":")[0],
            tuple(panel["gridPos"][key] for key in ("x", "y", "w", "h")),
            panel.get("collapsed"),
        )
        for panel in dashboard["panels"]
    ] == [
        ("row", "Service level objective", (0, 0, 24, 1), False),
        ("stat", "SLO", (0, 1, 6, 4), None),
        ("stat", "SLI", (6, 1, 6, 4), None),
        ("stat", "Error budget", (12, 1, 6, 4), None),
        ("stat", "Burn rate", (18, 1, 6, 4), None),
        ("timeseries", "Burn rate", (0, 5, 12, 8), None),
        ("timeseries", "Error budget", (12, 5, 12, 8), None),
        ("row", "Golden signals", (0, 13, 24, 1), False),
        ("timeseries", "Latency", (0, 14, 12, 8), None),
        ("timeseries", "Traffic", (12, 14, 12, 8), None),
        ("timeseries", "Errors", (0, 22, 12, 8), None),
        ("timeseries", "Saturation", (12, 22, 12, 8), None),
        ("row", "Capacity", (0, 30, 24, 1), True),
        ("row", "Logs", (0, 31, 24, 1), True),
        ("row", "Profiles", (0, 32, 24, 1), True),
    ]


def test_each_panel_has_one_unit_a_sentence_case_title_and_a_description() -> None:
    """Each panel names its signal and its measure in sentence case and has a description; each
    panel of numbers has one unit, which no override changes (docs/DESIGN.md, C2 and C4)."""
    panels = list(_panels(service_dashboard(_spec(variables=True)).get("panels", [])))

    assert (len(panels), [line for panel in panels for line in _panel_problems(panel)]) == (17, [])


def test_the_panel_rules_report_a_title_case_title_a_missing_description_and_two_units() -> None:
    """The rules report a title that is not in sentence case, a panel with no description, and
    a panel whose override sets a second unit."""
    panel = _by_title(service_dashboard(_spec()), "Traffic: requests per second")
    broken = panel | {"title": "Traffic: Requests Per Second", "description": ""}
    broken["fieldConfig"] = {
        "defaults": {"unit": "reqps"},
        "overrides": [{"matcher": {}, "properties": [{"id": "unit", "value": "s"}]}],
    }

    assert _panel_problems(broken) == [
        "Traffic: Requests Per Second: not a sentence-case title 'Signal: measure'",
        "Traffic: Requests Per Second: no description",
        "Traffic: Requests Per Second: not one unit",
    ]


def test_no_time_series_draws_more_than_three_series_and_other() -> None:
    """Each time series has at most 3 data series, each with a fixed name; a reference line is a
    constant and is not a series (C7)."""
    time_series = [
        panel
        for panel in _panels(service_dashboard(_spec()).get("panels", []))
        if panel["type"] == "timeseries"
    ]

    assert (
        len(time_series),
        [line for panel in time_series for line in _series_problems(panel)],
    ) == (
        8,
        [],
    )


def test_a_time_series_with_four_series_or_a_legend_of_each_series_is_reported() -> None:
    panel = {
        "title": "Latency: p95",
        "targets": [{"expr": "up", "legendFormat": "{{pod}}"}]
        + [{"expr": "up", "legendFormat": "One"}] * 3,
    }

    assert _series_problems(panel) == [
        "Latency: p95: 4 series",
        "Latency: p95: the legend '{{pod}}' names each series",
    ]


def test_the_burn_rate_chart_starts_at_zero_in_x_with_its_page_lines_and_the_pace() -> None:
    """The burn rate has y min 0 and the unit `x`; the 1 h line is drawn against its page line
    13.44, the 6 h line against 5.6, and the 1x pace is a line in `text` (C12 c, C14)."""
    panel = _by_title(service_dashboard(_spec()), "Burn rate: 1 h and 6 h windows")

    assert (
        panel["fieldConfig"]["defaults"]["min"],
        panel["fieldConfig"]["defaults"]["unit"],
        [target["legendFormat"] for target in _data_targets(panel)],
        _reference_lines(panel),
    ) == (
        0,
        "x",
        ["1 h burn rate", "6 h burn rate"],
        [
            ("vector(13.44)", "red", "dot"),
            ("vector(5.6)", "red", "dot"),
            ("vector(1)", "text", "dot"),
        ],
    )


def test_each_line_has_no_fill_and_each_reference_line_is_a_dotted_named_color() -> None:
    """Each time series has the fill opacity 0, and each constant line has a Grafana color
    name and the line style `dots` (C14)."""
    time_series = [
        panel
        for panel in _panels(service_dashboard(_spec()).get("panels", []))
        if panel["type"] == "timeseries"
    ]

    assert (
        {panel["fieldConfig"]["defaults"]["custom"]["fillOpacity"] for panel in time_series},
        sorted(
            {
                (color, fill)
                for panel in time_series
                for _expr, color, fill in _reference_lines(panel)
            }
        ),
    ) == ({0}, [("red", "dot"), ("semi-dark-orange", "dot"), ("text", "dot")])


def test_the_tiles_show_the_state_of_the_budget_and_the_burn_rate() -> None:
    """The budget tile is red under 0 % and orange under 25 %; the burn tile is orange from 1x
    and red from the page line 13.44x (C12 a)."""
    dashboard = service_dashboard(_spec())

    assert [
        [
            (step["value"], step["color"])
            for step in _by_title(dashboard, title)["fieldConfig"]["defaults"]["thresholds"][
                "steps"
            ]
        ]
        for title in ("Error budget: left over 28 days", "Burn rate: last hour")
    ] == [
        [(None, "red"), (0.0, "semi-dark-orange"), (0.25, "text")],
        [(None, "text"), (1.0, "semi-dark-orange"), (13.44, "red")],
    ]


def test_a_spec_with_variables_selects_the_namespace_and_the_workload() -> None:
    """A spec with variables gets single-value variables for the namespace and the workload, on
    the values of the spec, and its queries read them. A spec with none puts its values in
    place of the variables."""
    generic = service_dashboard(_spec(variables=True))
    fixed = service_dashboard(_spec())
    traffic = "Traffic: requests per second"

    assert (
        [
            (
                variable["name"],
                variable["multi"],
                variable["includeAll"],
                variable["current"]["value"],
            )
            for variable in generic["templating"]["list"]
        ],
        _by_title(generic, traffic)["targets"][0]["expr"],
        fixed["templating"]["list"],
        _by_title(fixed, traffic)["targets"][0]["expr"],
        "$namespace" in json.dumps(fixed) or "$workload" in json.dumps(fixed),
    ) == (
        [("namespace", False, False, "shop"), ("workload", False, False, "cart")],
        'sum(rate(agentgateway_requests_total{backend=~"$workload.$namespace.svc.cluster.local:[0-9]+"}'
        "[$__rate_interval]))",
        [],
        'sum(rate(agentgateway_requests_total{backend=~"cart.shop.svc.cluster.local:[0-9]+"}'
        "[$__rate_interval]))",
        False,
    )


DEPLOY_ANNOTATION = (
    'sum by (name) (increase(argocd_app_sync_total{phase="Succeeded", name=~"devops|llm"}[2m])) > 0'
)
INCIDENT_ANNOTATION = 'ALERTS{alertstate="firing", severity="critical"}'


@pytest.mark.parametrize("variables", [False, True])
def test_the_annotations_draw_the_syncs_and_the_critical_alerts(variables: bool) -> None:
    """Each service dashboard has two Prometheus annotation queries, the syncs of Argo CD
    and the critical alerts that fire (#5261), with or without the variables of the spec."""
    dashboard = service_dashboard(_spec(variables=variables))

    assert [
        (query["name"], query["expr"], query.get("step"), query["titleFormat"])
        for query in dashboard["annotations"]["list"]
        if query.get("builtIn") != 1
    ] == [
        ("Deploys", DEPLOY_ANNOTATION, "60s", "{{name}} sync"),
        ("Incidents", INCIDENT_ANNOTATION, None, "{{alertname}}"),
    ]
    assert {
        (query["datasource"]["type"], query["datasource"]["uid"], query["enable"])
        for query in dashboard["annotations"]["list"]
    } == {("prometheus", "prometheus", True)}


def test_the_devops_cli_dashboard_keeps_the_annotations_of_the_template() -> None:
    """The shipped devops-cli dashboard has the same annotation queries as the template, so the
    JSON file cannot drift from the code (#5261)."""
    shipped = json.loads(
        (REPO_ROOT / "k8s" / "devops" / "dashboards" / "devops-cli.json").read_text(
            encoding="utf-8"
        )
    )
    template = service_dashboard(_spec())

    def fields(dashboard: Any) -> list[tuple[Any, ...]]:
        return [
            (query["name"], query["expr"], query.get("step"), query["titleFormat"])
            for query in dashboard["annotations"]["list"]
            if query.get("builtIn") != 1
        ]

    assert fields(shipped) == fields(template)


def test_a_spec_with_a_repository_joins_the_structure_of_its_folder() -> None:
    """The field `repo` puts the repository first in the tags and adds the link by that tag, so
    the dashboard reaches the others of its folder (#9524). A spec without it is unchanged."""
    plain = service_dashboard(_spec())
    with_repo = service_dashboard(_spec(repo="shop"))

    assert plain["tags"] == ["sre", "service", "generated"]
    assert plain.get("links", []) == []
    assert with_repo["tags"] == ["shop", "slo", "sre", "service", "generated"]
    assert with_repo["links"] == [
        {
            "title": "shop dashboards",
            "type": "dashboards",
            "icon": "",
            "tooltip": "",
            "tags": ["shop"],
            "asDropdown": True,
            "targetBlank": False,
            "includeVars": True,
            "keepTime": True,
            "placement": "inControlsMenu",
        }
    ]
    assert {key: value for key, value in with_repo.items() if key not in {"tags", "links"}} == {
        key: value for key, value in plain.items() if key not in {"tags", "links"}
    }


def test_stat_tiles_state_their_empty_case() -> None:
    """Generated counter stat tiles state their empty case and pass lint with zero warnings (#9527)."""
    from devops_cli.grafana.linter import lint_dashboard, load_dashboard
    from devops_cli.prometheus.promql import has_identifier, selectors

    built = service_dashboard(_spec(repo="shop"))
    report = lint_dashboard(load_dashboard(built))
    assert report.warnings == []

    tiles = {
        panel["title"]: panel for panel in _panels(built["panels"]) if panel.get("type") == "stat"
    }
    for title, panel in tiles.items():
        exprs = [t.get("expr", "") for t in panel.get("targets", []) if t.get("expr")]
        reads_counter = any(
            (has_identifier(e, "increase") or has_identifier(e, "rate"))
            and any(sel.metric and sel.metric.endswith("_total") for sel in selectors(e))
            for e in exprs
        )
        no_value = panel.get("fieldConfig", {}).get("defaults", {}).get("noValue")
        if reads_counter:
            assert no_value, f"Expected noValue on counter tile {title!r}"

    assert (
        tiles["Headroom: CPU under the limit"]["fieldConfig"]["defaults"]["noValue"]
        == "No CPU usage in range"
    )
    assert (
        tiles["Headroom: memory under the limit"]["fieldConfig"]["defaults"]["noValue"]
        == "No data in the selected range."
    )


def test_every_generated_panel_states_its_empty_case() -> None:
    """Every visualisation panel generated by `service_dashboard` states a non-empty `noValue` (#9727)."""
    from devops_cli.grafana.linter import lint_dashboard, load_dashboard

    built = service_dashboard(_spec(repo="shop"))
    report = lint_dashboard(load_dashboard(built))
    assert report.warnings == []
    for panel in _panels(built["panels"]):
        no_value = panel.get("fieldConfig", {}).get("defaults", {}).get("noValue")
        assert isinstance(no_value, str), (
            f"Expected string noValue on generated panel {panel.get('title')!r}"
        )
        assert no_value.strip(), (
            f"Expected non-empty noValue on generated panel {panel.get('title')!r}"
        )

    with_jobs = service_dashboard(_spec(repo="shop", jobs=True))
    jobs_by_title = {panel["title"]: panel for panel in _panels(with_jobs["panels"])}
    for title in (
        "Service jobs: branch, worktree and state",
        "Work log: lines of the selected job",
    ):
        no_value = jobs_by_title[title].get("fieldConfig", {}).get("defaults", {}).get("noValue")
        assert isinstance(no_value, str), f"Expected string noValue on optional panel {title!r}"
        assert no_value.strip(), f"Expected non-empty noValue on optional panel {title!r}"


@pytest.mark.parametrize("repo", ["", "Shop", "a b", "-x"])
def test_a_repository_that_is_no_tag_name_is_refused(repo: str) -> None:
    with pytest.raises(ValidationError, match="repo"):
        _spec(repo=repo)


def test_a_service_without_logs_or_profiles_has_no_such_row() -> None:
    rows = [
        panel["title"]
        for panel in service_dashboard(_spec(logs=False, profiles=())).get("panels", [])
        if panel["type"] == "row"
    ]

    assert rows == [
        "Service level objective: 99.9\u00a0% over 28 days",
        "Golden signals",
        "Capacity",
    ]


def test_the_log_row_shows_the_warnings_above_all_lines_of_the_workload_pods() -> None:
    """The warnings panel is the query of all lines with the case-insensitive filter of the
    levels that Loki detects. The pod is a filter after the stream selector, because a pod log
    carries `pod` as structured metadata (#1357)."""
    dashboard = service_dashboard(_spec())
    suffix = "[bcdfghjklmnpqrstvwxz2456789]"
    pods = f'pod=~"cart-{suffix}+-{suffix}{{5}}"'

    assert [
        (
            panel["title"],
            panel["datasource"]["uid"],
            panel["targets"][0]["expr"],
            panel["gridPos"]["h"],
        )
        for panel in dashboard["panels"][13]["panels"]
    ] == [
        (
            "Logs: warnings and errors",
            "loki",
            f'{{namespace="shop"}} | {pods} | detected_level=~"(?i)(warn|warning|error|err|critical|fatal|panic)"',
            8,
        ),
        ("Logs: all lines", "loki", f'{{namespace="shop"}} | {pods}', 12),
    ]


def test_the_profile_row_shows_a_flame_graph_of_each_profile_type_of_the_spec() -> None:
    """Each profile type of the spec gets a flame graph of the Pyroscope `service_name` of the
    workload in its namespace, with no `created_by_name` (#1134)."""
    dashboard = service_dashboard(_spec(profiles=(CPU_PROFILE, MEMORY_PROFILE)))

    assert [
        (
            panel["type"],
            panel["title"],
            panel["targets"][0]["profileTypeId"],
            panel["targets"][0]["labelSelector"],
        )
        for panel in dashboard["panels"][14]["panels"]
    ] == [
        (
            "flamegraph",
            "Profiles: CPU time",
            CPU_PROFILE,
            '{service_namespace="shop", service_name="cart"}',
        ),
        (
            "flamegraph",
            "Profiles: memory in use",
            MEMORY_PROFILE,
            '{service_namespace="shop", service_name="cart"}',
        ),
    ]


def test_the_slo_target_and_window_of_the_spec_set_the_budget_and_the_page_lines() -> None:
    """An SLO of 99 % over 28 days gives a budget of 0.01 and the page lines 13.44 and 5.6."""
    dashboard = service_dashboard(_spec(slo_target="0.99", slo_window_days=28))
    burn = _by_title(dashboard, "Burn rate: 1 h and 6 h windows")

    assert (
        dashboard["panels"][0]["title"],
        _by_title(dashboard, "SLO: target over 28 days")["targets"][0]["expr"],
        [expr for expr, _color, _fill in _reference_lines(burn)],
        [target["expr"] for target in burn["targets"][:2]],
    ) == (
        "Service level objective: 99\u00a0% over 28 days",
        "vector(0.99)",
        ["vector(13.44)", "vector(5.6)", "vector(1)"],
        ["slo:shop_cart_burn_rate:1h", "slo:shop_cart_burn_rate:6h"],
    )


def test_a_spec_whose_requests_end_with_no_matchers_is_refused() -> None:
    """The failed requests add a matcher to the matchers of `requests`, so a selector with no
    matchers at its end is refused."""
    with pytest.raises(ValidationError, match="requests"):
        _spec(requests="agentgateway_requests_total")


def test_each_color_is_a_passing_token_hex_or_a_grafana_color_name() -> None:
    """A fixture build holds only the token hex of series 1 and 2, which pass 3:1 on the four
    Grafana backgrounds, and the Grafana names `text`, `semi-dark-orange` and `red`
    (docs/DESIGN.md, "Grafana")."""
    dashboard = service_dashboard(_spec(variables=True, profiles=(CPU_PROFILE, MEMORY_PROFILE)))

    assert color_problems(dashboard) == []


def test_a_color_that_is_no_passing_token_or_grafana_name_is_reported() -> None:
    """A Grafana palette hex, the token hex of series 3 in the light theme (2.0:1 on the dark
    panel), a palette name and the classic palette mode each fail the color check."""
    broken = {
        "panels": [
            {"fieldConfig": {"defaults": {"color": {"mode": "palette-classic"}}}},
            {"fieldConfig": {"defaults": {"color": {"mode": "fixed", "fixedColor": "#73bf69"}}}},
            {"thresholds": {"steps": [{"color": "green", "value": None}]}},
            {"description": f"Drawn in {tokens('light')['color-data-cat-3']}."},
        ]
    }

    assert color_problems(broken) == [
        "mode palette-classic",
        "fixedColor #73bf69",
        "color green",
        "hex #73bf69",
        f"hex {tokens('light')['color-data-cat-3']}",
    ]


def test_the_template_holds_no_color_literal() -> None:
    """The template reads the series colors from the token build, so its source holds no hex."""
    assert HEX.findall(TEMPLATE.read_text(encoding="utf-8")) == []


def test_each_grafana_color_name_of_the_template_is_in_the_design_spec() -> None:
    """The Grafana color names of the template are those that the paragraph "Grafana" of
    docs/DESIGN.md names."""
    spec_text = DESIGN_SPEC.read_text(encoding="utf-8")
    paragraph = spec_text.split("### Grafana\n", 1)[1].split("\n## ", 1)[0]

    assert sorted(GRAFANA_COLOR_NAMES - set(re.findall(r"`([a-z-]+)`", paragraph))) == []


def test_the_build_writes_the_dashboard_of_each_spec_next_to_the_spec_file(tmp_path: Path) -> None:
    folder = tmp_path / "dashboards"
    folder.mkdir()
    spec_file = folder / SPEC_FILE_NAME
    spec_file.write_text(
        "[[service]]\n"
        'uid = "shop-cart"\n'
        'title = "Cart: SLO and golden signals"\n'
        'description = "The SLO and the golden signals of the cart."\n'
        'namespace = "shop"\n'
        'workload = "cart"\n'
        'slo_target = "0.995"\n',
        encoding="utf-8",
    )

    main([str(spec_file)])

    assert (
        sorted(path.name for path in folder.iterdir()),
        (folder / "shop-cart.json").read_text(encoding="utf-8"),
        (folder / "shop-cart-rules.yaml").read_text(encoding="utf-8"),
    ) == (
        ["services.toml", "shop-cart-rules.yaml", "shop-cart.json"],
        dashboard_text(_spec(slo_target="0.995", profiles=())),
        burn_rate_rules_yaml(_spec(slo_target="0.995", profiles=())),
    )


def _rules(spec: ServiceSpec) -> dict[str, str]:
    return {rule["record"]: rule["expr"] for rule in burn_rate_rules(spec)["groups"][0]["rules"]}


def _targets(dashboard: dict[str, Any], title: str) -> list[str]:
    exprs = [target["expr"] for target in _by_title(dashboard, title)["targets"]]
    return [expr for expr in exprs if not REFERENCE.fullmatch(expr)]


def _counter_total(selector: str, window: str) -> str:
    """The counter total of the template (#10421): the increase of `selector` over `window` plus
    the first value of a series that the preceding window does not hold."""
    increase = f"increase({selector}[{window}])"
    first = f"first_over_time({selector}[{window}])"
    new = f"{first} unless last_over_time({selector}[{window}] offset {window})"
    return f"({increase} + ({new})) or ({new}) or {increase} or {first} * 0"


def test_the_rules_of_a_spec_with_variables_sum_the_requests_by_the_selected_labels() -> None:
    """A rule holds no Grafana variable, which Prometheus does not fill in. It keeps the labels
    that the variable matchers name, and only the other matchers (#7977). The rule counts the
    first value of a new counter series (#10421)."""
    spec = _spec(
        variables=True,
        requests=(
            'http_requests_total{cluster="prod", namespace="$namespace", app=~"${workload}-v[0-9]+$"}'
        ),
        errors='status=~"5.."',
    )
    requests = 'http_requests_total{cluster="prod"}'
    failed = 'http_requests_total{cluster="prod", status=~"5.."}'
    assert _rules(spec) == {
        f"slo:shop_cart_{kind}:{window}": (
            f"sum by (namespace, app) ({_counter_total(selector, window)})"
        )
        for window in ("1h", "6h", "28d")
        for kind, selector in (("requests", requests), ("failed_requests", failed))
    }


def test_the_error_ratio_counts_the_first_event_of_a_new_counter_series() -> None:
    """`increase()` gives 0 for the first sample of a counter series that starts at its first
    event. The error ratio adds the first value of a series that the preceding window does not
    hold, for the requests and for the failed requests (#10421)."""
    ratio = _Queries(_spec()).error_ratio("28d")

    for selector in (RAW_REQUESTS, RAW_FAILED):
        increase = f"increase({selector}[28d])"
        first = f"first_over_time({selector}[28d])"
        new = f"{first} unless last_over_time({selector}[28d] offset 28d)"
        assert f"sum(({increase} + ({new})) or ({new}) or {increase} or {first} * 0)" in ratio
    assert "present_over_time" not in ratio


def test_the_slo_tiles_and_rules_count_the_first_event_of_a_new_counter_series() -> None:
    """The SLI, the budget, the burn rate and the recording rules of a spec with `requests` and
    `errors` add the first value of a new counter series in their window (#10421)."""
    spec = _spec()
    dashboard = service_dashboard(spec)
    rules = {rule["record"]: rule["expr"] for rule in burn_rate_rules(spec)["groups"][0]["rules"]}
    exprs = (
        (_by_title(dashboard, "SLI: successful requests")["targets"][0]["expr"], "28d"),
        (_by_title(dashboard, "Error budget: left over 28 days")["targets"][0]["expr"], "28d"),
        (_by_title(dashboard, "Burn rate: last hour")["targets"][0]["expr"], "1h"),
        (rules["slo:shop_cart_burn_rate:1h"], "1h"),
        (rules["slo:shop_cart_burn_rate:6h"], "6h"),
        (rules["slo:shop_cart_budget_left:28d"], "28d"),
    )

    for expr, window in exprs:
        for selector in (CART_REQUESTS, CART_FAILED):
            assert f"sum({_counter_total(selector, window)})" in expr


def test_the_low_sample_guard_counts_the_first_event_of_a_new_counter_series() -> None:
    """The guard of the burn-rate alerts counts the requests of its long window with the
    first-event total, not with a plain `increase()` (#10421)."""
    spec = _spec(burn_rate_alerts=True)
    total = _Queries(spec).total_events("6h")
    alerts = {
        alert["alert"]: alert["expr"] for alert in burn_rate_rules(spec)["groups"][1]["rules"]
    }

    assert f"sum({_counter_total(RAW_REQUESTS, '6h')})" in total
    assert f"sum(increase({RAW_REQUESTS}[6h]))" not in total
    assert f"(sum({_counter_total(CART_REQUESTS, '6h')}) >= 20)" in alerts["ShopCartBurnRatePage6h"]
    for alert, expr in alerts.items():
        assert "first_over_time" in expr, alert
        assert "last_over_time" in expr, alert


def test_custom_good_and_valid_events_add_no_first_event_term() -> None:
    """The template substitutes the window in custom `good_events` and `valid_events` and does not
    rewrite them, because it cannot tell which part of the expression is a counter (#10421)."""
    good = "sum(increase(app_events_total[{{.window}}])) - sum(increase(app_errors_total[{{.window}}]))"
    valid = "sum(increase(app_events_total[{{.window}}]))"
    ratio = _Queries(_spec(good_events=good, valid_events=valid)).error_ratio("28d")
    guard = _Queries(_spec(good_events=good, valid_events=valid)).total_events("6h")

    assert ratio == (
        "(1 - (sum(increase(app_events_total[28d])) - "
        "sum(increase(app_errors_total[28d]))) / (sum(increase(app_events_total[28d]))))"
    )
    assert guard == "sum(increase(app_events_total[6h]))"
    for expr in (ratio, guard):
        assert "first_over_time" not in expr
        assert "offset" not in expr


def test_the_slo_charts_of_a_spec_with_variables_filter_the_records_by_the_variables() -> None:
    """The burn rate and the budget follow the selected namespace and workload, with no window in
    the query (#7977)."""
    dashboard = service_dashboard(_spec(variables=True))

    def ratio(window: str) -> str:
        selected = '{backend=~"$workload.$namespace.svc.cluster.local:[0-9]+"}'
        total = f"sum(slo:shop_cart_requests:{window}{selected})"
        failed = f"sum(slo:shop_cart_failed_requests:{window}{selected})"
        return f"({failed} or {total} * 0) / {total}"

    assert (
        _targets(dashboard, "Burn rate: 1 h and 6 h windows"),
        _targets(dashboard, "Error budget: left over the rolling 28 days"),
    ) == (
        [f"{ratio('1h')} / 0.001", f"{ratio('6h')} / 0.001"],
        [f"1 - {ratio('28d')} / 0.001"],
    )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        (
            {"good_events": "sum(good[{{.window}}])", "valid_events": "sum(valid[{{.window}}])"},
            "`variables` takes `requests` and `errors`",
        ),
        ({"requests": 'total{service="$workload" job="x"}'}, "cannot read the matchers"),
        ({"errors": "code=500"}, "cannot read the matchers"),
    ],
    ids=["good-events", "requests", "errors"],
)
def test_a_spec_with_variables_that_the_rules_cannot_sum_is_refused(
    changes: dict[str, str], message: str
) -> None:
    with pytest.raises(ValidationError, match=re.escape(message)):
        _spec(variables=True, **changes)


def test_good_and_valid_events_replace_gateway_requests_in_slo_and_burn_rate() -> None:
    """When `good_events` and `valid_events` are set, the SLI, budget, burn-rate rules, errors,
    and traffic queries use them and hold no agentgateway request metric (#5475)."""
    good = (
        "sum(increase(litellm_proxy_total_requests_metric_total[{{.window}}]))"
        " - sum(increase(litellm_proxy_failed_requests_metric_total[{{.window}}]))"
    )
    valid = "sum(increase(litellm_proxy_total_requests_metric_total[{{.window}}]))"
    spec = _spec(good_events=good, valid_events=valid, slo_target="0.995", slo_window_days=28)

    dashboard = service_dashboard(spec)
    rules = {rule["record"]: rule["expr"] for rule in burn_rate_rules(spec)["groups"][0]["rules"]}
    sli_expr = _by_title(dashboard, "SLI: successful requests")["targets"][0]["expr"]
    budget_tile_expr = _by_title(dashboard, "Error budget: left over 28 days")["targets"][0]["expr"]
    burn_tile_expr = _by_title(dashboard, "Burn rate: last hour")["targets"][0]["expr"]
    errors_expr = _by_title(dashboard, "Errors: share of failed requests")["targets"][0]["expr"]
    traffic_expr = _by_title(dashboard, "Traffic: requests per second")["targets"][0]["expr"]

    for expr in (
        sli_expr,
        budget_tile_expr,
        burn_tile_expr,
        errors_expr,
        traffic_expr,
        *rules.values(),
    ):
        assert "agentgateway_requests_total" not in expr
        assert "litellm_proxy_total_requests_metric_total" in expr

    assert "1 - (" in sli_expr
    assert "litellm_proxy_failed_requests_metric_total[28d]" in sli_expr
    assert "litellm_proxy_failed_requests_metric_total[1h]" in burn_tile_expr
    assert "litellm_proxy_failed_requests_metric_total[1h]" in rules["slo:shop_cart_burn_rate:1h"]
    assert "litellm_proxy_failed_requests_metric_total[6h]" in rules["slo:shop_cart_burn_rate:6h"]
    assert (
        "litellm_proxy_failed_requests_metric_total[28d]" in rules["slo:shop_cart_budget_left:28d"]
    )


def test_setting_only_one_of_good_and_valid_events_is_rejected() -> None:
    """`good_events` and `valid_events` form one pair and cannot be set individually (#5475)."""
    with pytest.raises(ValidationError, match="must both be set"):
        _spec(good_events="good_total")
    with pytest.raises(ValidationError, match="must both be set"):
        _spec(valid_events="valid_total")


def test_sloth_spec_loads_objective_and_window_into_dashboard(tmp_path: Path) -> None:
    """When `sloth_spec` is set, `ServiceSpec` and `load_specs` take objective and window from it
    (#5475)."""
    sloth_file = tmp_path / "llm-gateway-requests.yaml"
    sloth_file.write_text(
        'version: "prometheus/v1"\n'
        "service: llm-gateway\n"
        "slos:\n"
        "  - name: requests\n"
        "    objective: 99.5\n"
        "    description: Gateway requests\n"
        "    sli:\n"
        "      events:\n"
        '        error_query: "sum(increase(err_total[{{.window}}]))"\n'
        '        total_query: "sum(increase(tot_total[{{.window}}]))"\n',
        encoding="utf-8",
    )
    spec_file = tmp_path / SPEC_FILE_NAME
    spec_file.write_text(
        "[[service]]\n"
        'uid = "llm-gateway"\n'
        'title = "Gateway: SLO and golden signals"\n'
        'description = "The SLO of the gateway."\n'
        'namespace = "llm"\n'
        'workload = "llm-gateway"\n'
        f'sloth_spec = "{sloth_file.name}"\n',
        encoding="utf-8",
    )

    (loaded,) = load_specs(spec_file)
    dashboard = service_dashboard(loaded)
    burn = _by_title(dashboard, "Burn rate: 1 h and 6 h windows")

    assert (loaded.slo_target, loaded.slo_window_days) == (Decimal("0.995"), 28)
    assert (
        dashboard["panels"][0]["title"],
        _by_title(dashboard, "SLO: target over 28 days")["targets"][0]["expr"],
        [expr for expr, _color, _fill in _reference_lines(burn)],
    ) == (
        "Service level objective: 99.5\u00a0% over 28 days",
        "vector(0.995)",
        ["vector(13.44)", "vector(5.6)", "vector(1)"],
    )


def test_sloth_spec_rejects_duplicate_slo_target_or_window_days(tmp_path: Path) -> None:
    """Setting `slo_target` or `slo_window_days` alongside `sloth_spec` is rejected (#5475)."""
    sloth_file = tmp_path / "service-slo.yaml"
    sloth_file.write_text(
        'version: "prometheus/v1"\n'
        "service: shop-cart\n"
        "slos:\n"
        "  - name: availability\n"
        "    objective: 99\n"
        "    description: Availability\n"
        "    sli:\n"
        "      events:\n"
        '        error_query: "err[{{.window}}]"\n'
        '        total_query: "tot[{{.window}}]"\n',
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="slo_target"):
        _spec(sloth_spec=str(sloth_file), slo_target="0.99")
    with pytest.raises(ValidationError, match="slo_window_days"):
        _spec(sloth_spec=str(sloth_file), slo_window_days=30)


def test_sloth_spec_direct_path_and_validation_errors(tmp_path: Path) -> None:
    """Direct `sloth_spec` loading works without TOML context, and missing, malformed, or
    out-of-range Sloth specs fail validation (#5475)."""
    valid_sloth = tmp_path / "valid.yaml"
    valid_sloth.write_text(
        'version: "prometheus/v1"\n'
        "service: shop-cart\n"
        "slos:\n"
        "  - name: availability\n"
        "    objective: 99\n"
        "    description: Availability\n"
        "    sli:\n"
        "      events:\n"
        '        error_query: "err[{{.window}}]"\n'
        '        total_query: "tot[{{.window}}]"\n',
        encoding="utf-8",
    )
    direct = _spec(sloth_spec=str(valid_sloth))
    assert (direct.slo_target, direct.slo_window_days) == (Decimal("0.99"), 28)

    with pytest.raises(ValidationError, match="sloth_spec file not found"):
        _spec(sloth_spec=str(tmp_path / "missing.yaml"))

    malformed = tmp_path / "malformed.yaml"
    malformed.write_text("service: shop-cart\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="slos"):
        _spec(sloth_spec=str(malformed))

    bad_obj = tmp_path / "bad_objective.yaml"
    bad_obj.write_text(
        valid_sloth.read_text(encoding="utf-8").replace("objective: 99", "objective: 100"),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="outside \\(0, 1\\)"):
        _spec(sloth_spec=str(bad_obj))


# ── The Job panels (#4621) ────────────────────────────────────────────────────

JOBS_TABLE = "Service jobs: branch, worktree and state"
WORK_LOG = "Work log: lines of the selected job"


def _ksm(prefix: str, key: str) -> str:
    """The name that kube-state-metrics gives the Job label or annotation `key`: `label_` or
    `annotation_`, then the key with an underscore in place of each character that is no letter,
    digit or underscore."""
    return prefix + re.sub(r"[^A-Za-z0-9_]", "_", key)


def _the_keys_of_the_service() -> frozenset[str]:
    """The names of the four Job labels and the two Job annotations that the Service sets."""
    return frozenset(
        _ksm(prefix, getattr(cluster_job, constant))
        for prefix, constant in (
            ("label_", "COMPONENT_LABEL"),
            ("label_", "OWNER_LABEL"),
            ("label_", "REPO_LABEL"),
            ("label_", "ITEM_LABEL"),
            ("annotation_", "BRANCH_ANNOTATION"),
            ("annotation_", "WORKTREE_ANNOTATION"),
        )
    )


def _job_key_problems(panel: dict[str, Any]) -> list[str]:
    """One line `<panel title>: <name> is not exported` for each family that a Prometheus query
    of the panel reads and that does not start with `kube_job`, and for each Job label or
    annotation name that is not the name of a key that the Service sets."""
    exported = _the_keys_of_the_service()
    names: list[str] = []
    for target in panel["targets"]:
        expr = target["expr"]
        for found in selectors(expr):
            if found.metric is not None and not found.metric.startswith("kube_job"):
                names.append(found.metric)
            names.extend(sorted(found.labels))
        names.extend(sorted(grouping_labels(expr)))
    return [
        f"{panel['title']}: {name} is not exported"
        for name in dict.fromkeys(names)
        if (name.startswith(("label_", "annotation_")) and name not in exported)
        or (
            not name.startswith(("label_", "annotation_"))
            and name.startswith("kube_")
            and not name.startswith("kube_job")
        )
    ]


def _transformation(panel: dict[str, Any], name: str) -> dict[str, Any]:
    (found,) = [step for step in panel["transformations"] if step["id"] == name]
    options: dict[str, Any] = found["options"]
    return options


def _links(panel: dict[str, Any], column: str) -> list[dict[str, Any]]:
    """The data links of the column `column` of a table."""
    (override,) = [
        item for item in panel["fieldConfig"]["overrides"] if item["matcher"]["options"] == column
    ]
    (prop,) = [prop for prop in override["properties"] if prop["id"] == "links"]
    links: list[dict[str, Any]] = prop["value"]
    return links


def _link(panel: dict[str, Any], column: str) -> str:
    """The url of the one link of the column `column` of a table."""
    (override,) = [
        item for item in panel["fieldConfig"]["overrides"] if item["matcher"]["options"] == column
    ]
    (prop,) = [prop for prop in override["properties"] if prop["id"] == "links"]
    (link,) = prop["value"]
    url: str = link["url"]
    return url


def test_the_jobs_table_gives_each_column_its_source_and_its_links() -> None:
    """The nine columns read the labels, the annotations and the `kube_job_status` series of
    kube-state-metrics, and the item, the branch and the job link to GitHub and to the
    dashboard."""
    table = _by_title(service_dashboard(_spec(jobs=True)), JOBS_TABLE)
    queries = {target["refId"]: target["expr"] for target in table["targets"]}
    names = _transformation(table, "organize")["renameByName"]

    def source_of(column: str) -> str:
        (source,) = [source for source, name in names.items() if name == column]
        return source

    def reads(column: str) -> set[str | None]:
        source = source_of(column)
        if source.startswith("Value #"):
            return {found.metric for found in selectors(queries[source.removeprefix("Value #")])}
        (expr,) = [expr for expr in queries.values() if source in grouping_labels(expr)]
        return {found.metric for found in selectors(expr)} | {expr}

    label = _ksm
    assert {
        column: source_of(column) for column in ("job", "row", "repo", "item", "branch", "worktree")
    } == {
        "job": "job_name",
        "row": label("label_", cluster_job.COMPONENT_LABEL),
        "repo": label("label_", cluster_job.REPO_LABEL),
        "item": label("label_", cluster_job.ITEM_LABEL),
        "branch": label("annotation_", cluster_job.BRANCH_ANNOTATION),
        "worktree": label("annotation_", cluster_job.WORKTREE_ANNOTATION),
    }
    assert (
        sorted(names.values()),
        {"kube_job_labels", "kube_job_annotations"} <= reads("row") | reads("branch"),
        {
            "kube_job_status_active",
            "kube_job_status_succeeded",
            "kube_job_status_failed",
        }
        <= reads("state"),
        reads("start time") >= {"kube_job_status_start_time"},
        reads("duration") >= {"kube_job_status_completion_time", "kube_job_status_start_time"},
        "kube_job_annotations" in reads("branch") | reads("worktree"),
        source_of("owner"),
        table["datasource"]["uid"],
        [target["instant"] for target in table["targets"]],
        _transformation(table, "joinByField")["byField"],
    ) == (
        sorted(
            [
                "job",
                "row",
                "owner",
                "repo",
                "item",
                "branch",
                "worktree",
                "state",
                "start time",
                "duration",
            ]
        ),
        True,
        True,
        True,
        True,
        True,
        label("label_", cluster_job.OWNER_LABEL),
        "prometheus",
        [True] * 5,
        "job_name",
    )
    assert (
        _link(table, "item"),
        _link(table, "branch"),
        "var-job=${__value.raw}" in _link(table, "job"),
        "${__url_time_range}" in _link(table, "job"),
        _link(table, "job").startswith("/d/shop-cart"),
    ) == (
        "https://github.com/${__data.fields.owner}/${__data.fields.repo}/issues/${__value.raw}",
        "https://github.com/${__data.fields.owner}/${__data.fields.repo}/tree/${__value.raw}",
        True,
        True,
        True,
    )


def test_the_work_log_and_the_job_variables_filter_on_the_selected_job() -> None:
    """A spec with `variables` false still gets the variables repo, item and job, each with the
    option All. The table queries read the three, and the Work log reads the lines of the pods
    of the selected job."""
    fixed = service_dashboard(_spec(jobs=True))
    generic = service_dashboard(_spec(jobs=True, variables=True))
    table = _by_title(fixed, JOBS_TABLE)
    work_log = _by_title(fixed, WORK_LOG)

    assert (
        [
            (variable["name"], variable["includeAll"], variable["allValue"])
            for variable in fixed["templating"]["list"]
        ],
        [variable["name"] for variable in generic["templating"]["list"]],
        [
            variable["query"]
            for variable in fixed["templating"]["list"]
            if variable["name"] == "job"
        ],
        [
            all(f"${name}" in target["expr"] for target in table["targets"][2:])
            for name in ("repo", "item", "job")
        ],
        (work_log["type"], work_log["datasource"]["uid"]),
        [target["expr"] for target in work_log["targets"]],
        [
            panel["title"]
            for panel in _panels(service_dashboard(_spec())["panels"])
            if panel["type"] in ("table", "logs") and "job" in panel["title"]
        ],
    ) == (
        [("repo", True, ".*"), ("item", True, ".*"), ("job", True, ".*")],
        ["namespace", "workload", "repo", "item", "job"],
        ['label_values(kube_job_labels{namespace="devops"}, job_name)'],
        [True, True, True],
        ("logs", "loki"),
        ['{namespace="devops"} | pod=~"$job.*"'],
        [],
    )


def test_the_job_panels_read_only_the_keys_that_the_service_sets() -> None:
    """Each query of the two Job panels reads a `kube_job` family and the names of the keys that
    the Service sets, and the panels follow the panel rules of the template."""
    dashboard = service_dashboard(_spec(jobs=True))
    table = _by_title(dashboard, JOBS_TABLE)
    work_log = _by_title(dashboard, WORK_LOG)

    assert (
        _job_key_problems(table),
        _panel_problems(table),
        _panel_problems(work_log),
        "Service jobs table" in table["description"],
        "Work log panel" in work_log["description"],
        color_problems(dashboard),
    ) == ([], [], [], True, True, [])


def test_the_job_key_rule_names_the_panel_and_a_key_that_the_service_does_not_set() -> None:
    """A query that reads the annotation of a key that the Service does not set is reported with
    the title of its panel and the name that kube-state-metrics gives the key."""
    table = _by_title(service_dashboard(_spec(jobs=True)), JOBS_TABLE)
    secret = _ksm("annotation_", "roadmap.devops-cli/secret")
    broken = table | {
        "targets": [
            {
                **target,
                "expr": target["expr"].replace(
                    _ksm("annotation_", cluster_job.BRANCH_ANNOTATION), secret
                ),
            }
            for target in table["targets"]
        ]
    }

    assert _job_key_problems(broken) == [f"{JOBS_TABLE}: {secret} is not exported"]


def test_latency_panel_false_omits_latency_panel_and_queries() -> None:
    """`latency_panel=False` leaves out the Latency panel and latency queries, and passes lint (#8873)."""
    from devops_cli.grafana.linter import lint_dashboard, load_dashboard

    dashboard = service_dashboard(_spec(latency_panel=False))
    panels = list(_panels(dashboard["panels"]))
    titles = [panel["title"] for panel in panels]
    exprs = [
        target.get("expr", "")
        for panel in panels
        for target in panel.get("targets", [])
        if isinstance(target, dict)
    ]

    assert not any("Latency" in title for title in titles)
    assert not any(
        "duration_seconds_bucket" in expr or "histogram_quantile" in expr for expr in exprs
    )
    assert any(title.startswith("Traffic:") for title in titles)
    assert any(title.startswith("Errors:") for title in titles)
    assert any(title.startswith("Saturation:") for title in titles)
    assert lint_dashboard(load_dashboard(dashboard)).errors == []


def test_latency_panel_omitted_matches_true_and_passes_lint() -> None:
    """Omitting `latency_panel` gives identical output to `latency_panel=True` and passes lint (#8873)."""
    from devops_cli.grafana.linter import lint_dashboard, load_dashboard

    default_dashboard = service_dashboard(_spec())
    explicit_dashboard = service_dashboard(_spec(latency_panel=True))

    assert default_dashboard == explicit_dashboard
    assert any(
        panel["title"].startswith("Latency:") for panel in _panels(default_dashboard["panels"])
    )
    assert lint_dashboard(load_dashboard(default_dashboard)).errors == []


def test_burn_rate_alerts_emit_google_28d_multiwindow_alerts_with_runbook() -> None:
    """`burn_rate_alerts=True` emits four google-28d multiwindow burn-rate alerts with 20-event
    low-sample guards, severities, and optional `runbook_url` (#9141)."""
    spec = _spec(
        burn_rate_alerts=True,
        runbook_url="https://example.com/runbooks#shop-cart",
    )
    rules_doc = burn_rate_rules(spec)

    assert [group["name"] for group in rules_doc["groups"]] == [
        "shop_cart_burn_rate",
        "shop_cart_burn_rate_alerts",
    ]
    alerts = rules_doc["groups"][1]["rules"]
    assert [(a["alert"], a["labels"]["severity"], a["labels"]["service"]) for a in alerts] == [
        ("ShopCartBurnRatePage1h", "critical", "shop-cart"),
        ("ShopCartBurnRatePage6h", "critical", "shop-cart"),
        ("ShopCartBurnRateTicket1d", "warning", "shop-cart"),
        ("ShopCartBurnRateTicket3d", "warning", "shop-cart"),
    ]
    for alert in alerts:
        assert ">= 20)" in alert["expr"]
        assert alert["annotations"]["runbook_url"] == "https://example.com/runbooks#shop-cart"
        assert "$namespace" not in alert["expr"]
        assert "$workload" not in alert["expr"]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"burn_rate_alerts": True, "variables": True}, "burn_rate_alerts"),
        ({"burn_rate_alerts": True, "slo_window_days": 30}, "slo_window_days=28"),
    ],
    ids=["with-variables", "non-28d-window"],
)
def test_burn_rate_alerts_rejects_invalid_combinations(
    changes: dict[str, Any], message: str
) -> None:
    """`burn_rate_alerts=True` requires a fixed 28-day service spec (#9141)."""
    with pytest.raises(ValidationError, match=message):
        _spec(**changes)


def test_grafana_dashboards_generate_cli_writes_and_checks_drift(tmp_path: Path) -> None:
    """`devops grafana dashboards generate` writes dashboard/rules and `--check` detects drift
    (#9141)."""
    from typer.testing import CliRunner

    from devops_cli.commands.grafana import app

    spec_file = tmp_path / "dashboard.toml"
    spec_file.write_text(
        "[[service]]\n"
        'uid = "shop-cart"\n'
        'title = "Cart: SLO and golden signals"\n'
        'description = "The SLO and the golden signals of the cart."\n'
        'namespace = "shop"\n'
        'workload = "cart"\n'
        "burn_rate_alerts = true\n",
        encoding="utf-8",
    )
    runner = CliRunner()

    missing_check = runner.invoke(app, ["dashboards", "generate", "--check", str(spec_file)])
    assert missing_check.exit_code == 1

    generated = runner.invoke(app, ["dashboards", "generate", str(spec_file)])
    assert generated.exit_code == 0, generated.output
    assert (tmp_path / "shop-cart.json").is_file()
    assert (tmp_path / "shop-cart-rules.yaml").is_file()

    clean_check = runner.invoke(app, ["dashboards", "generate", "--check", str(spec_file)])
    assert clean_check.exit_code == 0, clean_check.output

    (tmp_path / "shop-cart-rules.yaml").write_text("# drifted\n", encoding="utf-8")
    drifted_check = runner.invoke(app, ["dashboards", "generate", "--check", str(spec_file)])
    assert drifted_check.exit_code == 1


def _two_table_spec() -> str:
    """The text of a spec file with the `shop-cart` and `shop-orders` tables."""
    return (
        "[[service]]\n"
        'uid = "shop-cart"\n'
        'title = "Cart: SLO and golden signals"\n'
        'description = "The SLO and golden signals of the cart."\n'
        'namespace = "shop"\n'
        'workload = "cart"\n'
        "\n"
        "[[service]]\n"
        'uid = "shop-orders"\n'
        'title = "Orders: SLO and golden signals"\n'
        'description = "The SLO and golden signals of the orders."\n'
        'namespace = "shop"\n'
        'workload = "orders"\n'
    )


def _cart_table_spec() -> str:
    """The text of a spec file with the `shop-cart` table only."""
    return (
        "[[service]]\n"
        'uid = "shop-cart"\n'
        'title = "Cart: SLO and golden signals"\n'
        'description = "The SLO and golden signals of the cart."\n'
        'namespace = "shop"\n'
        'workload = "cart"\n'
    )


def test_check_dashboards_returns_orphan_generated_files_of_a_removed_table(
    tmp_path: Path,
) -> None:
    """`check_dashboards` returns the 2 generated files of a removed table (#10530)."""
    spec_file = tmp_path / "services.toml"
    spec_file.write_text(_two_table_spec(), encoding="utf-8")
    write_dashboards(spec_file)
    spec_file.write_text(_cart_table_spec(), encoding="utf-8")

    result = check_dashboards(spec_file)

    assert result == [tmp_path / "shop-orders-rules.yaml", tmp_path / "shop-orders.json"]
    assert not any("shop-cart" in path.name for path in result)


def test_check_dashboards_ignores_hand_kept_dashboard_without_generated_tag(
    tmp_path: Path,
) -> None:
    """A dashboard JSON file without the `generated` tag is not reported (#10530)."""
    spec_file = tmp_path / "services.toml"
    spec_file.write_text(_cart_table_spec(), encoding="utf-8")
    write_dashboards(spec_file)
    (tmp_path / "hand-kept.json").write_text(
        json.dumps({"uid": "hand-kept", "title": "Hand kept", "tags": ["hand"]}),
        encoding="utf-8",
    )
    (tmp_path / "upstream.json").write_text(
        json.dumps({"uid": "upstream", "title": "Upstream", "tags": ["upstream"]}),
        encoding="utf-8",
    )
    (tmp_path / "not-json.json").write_text("{not json", encoding="utf-8")

    assert check_dashboards(spec_file) == []


def test_grafana_dashboards_generate_check_reports_orphan_generated_files(
    tmp_path: Path,
) -> None:
    """`--check` exits 1 and names each orphan generated file, and 0 when none exists (#10530)."""
    from typer.testing import CliRunner

    from devops_cli.commands.grafana import app

    spec_file = tmp_path / "services.toml"
    spec_file.write_text(_two_table_spec(), encoding="utf-8")
    runner = CliRunner()
    generated = runner.invoke(app, ["dashboards", "generate", str(spec_file)])
    assert generated.exit_code == 0, generated.output

    spec_file.write_text(_cart_table_spec(), encoding="utf-8")
    (tmp_path / "hand-kept.json").write_text(
        json.dumps({"uid": "hand-kept", "title": "Hand kept", "tags": ["hand"]}),
        encoding="utf-8",
    )
    orphan_check = runner.invoke(app, ["dashboards", "generate", "--check", str(spec_file)])
    assert orphan_check.exit_code == 1
    assert str(tmp_path / "shop-orders.json") in orphan_check.output
    assert str(tmp_path / "shop-orders-rules.yaml") in orphan_check.output
    assert "hand-kept.json" not in orphan_check.output

    (tmp_path / "shop-orders.json").unlink()
    (tmp_path / "shop-orders-rules.yaml").unlink()
    clean_check = runner.invoke(app, ["dashboards", "generate", "--check", str(spec_file)])
    assert clean_check.exit_code == 0, clean_check.output


def test_grafana_dashboards_generate_help_states_generated_file_rule() -> None:
    """The help text of `dashboards generate` states the generated-file rule (#10530)."""
    from typer.testing import CliRunner

    from devops_cli.commands.grafana import app

    result = CliRunner().invoke(app, ["dashboards", "generate", "--help"])
    assert result.exit_code == 0
    text = " ".join(result.output.split())
    assert "A dashboard JSON file is generated when its `tags` include `generated`" in text
    assert "a rule file is generated when its name ends with `-rules.yaml`" in text


def test_burn_rate_alerts_validate_promql_and_support_custom_valid_events() -> None:
    """Generated recording and burn-rate alert rules pass PromQL validation and support
    custom `good_events` / `valid_events` specs (#9141)."""
    from devops_cli.prometheus.promql import validate_promql

    good = "sum(increase(app_events_total[{{.window}}])) - sum(increase(app_errors_total[{{.window}}]))"
    valid = "sum(increase(app_events_total[{{.window}}]))"
    custom = _spec(
        good_events=good,
        valid_events=valid,
        burn_rate_alerts=True,
        runbook_url="https://example.com/runbooks#shop-cart",
    )
    rendered = burn_rate_rules_yaml(custom)
    assert "app_events_total[1h])) >= 20)" in rendered

    for spec in (_spec(burn_rate_alerts=True), custom):
        doc = burn_rate_rules(spec)
        for group in doc["groups"]:
            for rule in group["rules"]:
                validation = validate_promql(rule["expr"])
                assert validation.valid, f"invalid PromQL in {rule}: {validation.error}"


def test_grafana_dashboards_generate_cli_reports_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`devops grafana dashboards generate` exits 1 for missing files, invalid TOML, and lint
    errors (#9141)."""
    from typer.testing import CliRunner

    from devops_cli.commands.grafana import app
    from devops_cli.models.grafana import DashboardLintIssue, DashboardLintReport

    runner = CliRunner()

    missing = runner.invoke(app, ["dashboards", "generate", str(tmp_path / "nope.toml")])
    assert missing.exit_code == 1

    invalid = tmp_path / "bad.toml"
    invalid.write_text("[[service]\n", encoding="utf-8")
    bad_toml = runner.invoke(app, ["dashboards", "generate", str(invalid)])
    assert bad_toml.exit_code == 1

    valid = tmp_path / "dashboard.toml"
    valid.write_text(
        "[[service]]\n"
        'uid = "shop-cart"\n'
        'title = "Cart: SLO and golden signals"\n'
        'description = "The SLO and the golden signals of the cart."\n'
        'namespace = "shop"\n'
        'workload = "cart"\n',
        encoding="utf-8",
    )

    def _failing_lint(_files: object) -> list[DashboardLintReport]:
        return [
            DashboardLintReport(
                dashboard_uid="shop-cart",
                dashboard_title="Cart: SLO and golden signals",
                source_file=str(tmp_path / "shop-cart.json"),
                panel_count=1,
                issues=[
                    DashboardLintIssue(
                        severity="error",
                        message="synthetic lint failure",
                    )
                ],
            )
        ]

    monkeypatch.setattr("devops_cli.grafana.lint_dashboard_files", _failing_lint)
    lint_fail = runner.invoke(app, ["dashboards", "generate", str(valid)])
    assert lint_fail.exit_code == 1


def test_service_dashboard_passes_unit_and_axis_title_rules() -> None:
    """A dashboard generated from a service spec passes the C4 unit and axis-title rules (#8879)."""
    from devops_cli.grafana.linter import lint_dashboard, load_dashboard

    dash = load_dashboard(service_dashboard(_spec()))
    report = lint_dashboard(dash)
    unit_or_axis = [
        issue.message
        for issue in report.issues
        if "unit" in issue.message.lower() or "axis" in issue.message.lower()
    ]
    assert unit_or_axis == []


# Pods of one namespace, by the workload that makes them. Kubernetes writes a generated suffix
# with no vowel and no 0, 1 or 3.
_PODS_OF: dict[tuple[str, str], tuple[str, ...]] = {
    ("Deployment", "llm-gateway"): ("llm-gateway-7d9c8b6f5d-x2k4q",),
    ("Deployment", "llm-gateway-db-pooler"): ("llm-gateway-db-pooler-7d9c8b6f5d-x2k4q",),
    ("Cluster", "llm-gateway-db"): ("llm-gateway-db-1", "llm-gateway-db-2"),
    ("Cluster", "llm-gateway-db-restore"): ("llm-gateway-db-restore-1",),
    ("Job", "llm-gateway-db-1-initdb"): ("llm-gateway-db-1-initdb-x2k4q",),
    ("Job", "migrate"): ("migrate-x2k4q",),
    ("StatefulSet", "qdrant"): ("qdrant-0", "qdrant-12"),
    ("Deployment", "qdrant-web"): ("qdrant-web-7d9c8b6f5d-x2k4q",),
    ("DaemonSet", "llm-gateway-proxy"): ("llm-gateway-proxy-x2k4q",),
    ("CronJob", "backup"): ("backup-29123456-x2k4q",),
}


@pytest.mark.parametrize(("kind", "workload"), sorted(_PODS_OF))
def test_each_query_reads_exactly_the_pods_of_the_kind_of_the_workload(
    kind: str, workload: str
) -> None:
    """The saturation, capacity and log queries take one pod matcher, which the kind of the
    workload gives, and it matches no pod of another workload of the namespace (#10393)."""
    dashboard = service_dashboard(_spec(workload=workload, kind=kind))
    exprs = [
        target["expr"]
        for panel in _panels(dashboard["panels"])
        for target in panel.get("targets", [])
        if "expr" in target
    ]

    (pattern,) = {found for expr in exprs for found in re.findall(r'pod=~"([^"]*)"', expr)}
    matched = {pod for pods in _PODS_OF.values() for pod in pods if re.fullmatch(pattern, pod)}

    assert matched == set(_PODS_OF[kind, workload])


def test_variables_of_a_workload_that_is_not_a_deployment_are_refused() -> None:
    """The variables `namespace` and `workload` list Deployments, so a spec with variables takes
    no other kind."""
    with pytest.raises(ValidationError, match="kind"):
        _spec(kind="StatefulSet", variables=True)


@pytest.mark.parametrize(("unit", "divisor"), [("ms", " / 1000"), ("us", " / 1000000")])
def test_a_histogram_of_another_unit_draws_the_latency_in_seconds(unit: str, divisor: str) -> None:
    """A spec names the unit of its latency buckets, and each quantile is scaled to seconds, so
    the panel keeps the one unit of a duration (#10397)."""
    title = "Latency: p50, p95 and p99 of successful requests"
    seconds = _by_title(service_dashboard(_spec()), title)

    scaled = _by_title(service_dashboard(_spec(latency_unit=unit)), title)

    assert scaled["fieldConfig"]["defaults"]["unit"] == "s"
    assert [target["expr"] for target in scaled["targets"]] == [
        target["expr"] + divisor for target in seconds["targets"]
    ]


PRODUCT_SLO = "k8s/devops/monitoring/slos/llm-gateway-requests.yaml"


def test_a_table_of_an_infra_repository_reads_a_sloth_spec_of_the_product(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A table of another repository names a Sloth spec that devops-cli ships, and it loads from
    any folder of that repository, which holds no such file (#10399)."""
    spec_file = tmp_path / "k8s" / "monitoring" / "dashboards" / SPEC_FILE_NAME
    spec_file.parent.mkdir(parents=True)
    spec_file.write_text(
        '[[service]]\nuid = "llm-gateway"\ntitle = "Gateway"\ndescription = "Golden signals"\n'
        f'namespace = "llm"\nworkload = "llm-gateway"\nsloth_spec = "{PRODUCT_SLO}"\n',
        encoding="utf-8",
    )
    monkeypatch.chdir(spec_file.parent)

    (spec,) = load_specs(spec_file)

    (slo,) = yaml.safe_load((REPO_ROOT / PRODUCT_SLO).read_text(encoding="utf-8"))["slos"]
    assert spec.slo_target == Decimal(str(slo["objective"])) / 100


@pytest.mark.parametrize(
    "sloth_spec",
    ["k8s/devops/monitoring/slos/no-such-spec.yaml", "other/llm-gateway-requests.yaml"],
)
def test_a_sloth_spec_that_no_folder_holds_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sloth_spec: str
) -> None:
    """Only a path of the product base reads the specs that devops-cli ships."""
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ValidationError, match="sloth_spec file not found"):
        _spec(sloth_spec=sloth_spec)


def test_a_spec_that_names_its_pods_reads_them_in_each_pod_query() -> None:
    """A runner Job is named `<workload>-<repository>-<number>-<hash>`, so no kind gives its pod
    names. `pods` gives the pattern of the pod names to each saturation, capacity and log query
    (#10458)."""
    pattern = "devops-cli-(implement|fix-conflict)-.*"
    dashboard = service_dashboard(_spec(kind="CronJob", workload="devops-cli-runner", pods=pattern))

    exprs = [
        target["expr"]
        for panel in _panels(dashboard["panels"])
        for target in panel.get("targets", [])
        if "pod=~" in target.get("expr", "")
    ]
    matchers = {found for expr in exprs for found in re.findall(r'pod=~"([^"]*)"', expr)}
    assert matchers == {pattern}, exprs


def test_a_pod_pattern_reads_the_workload_of_the_spec() -> None:
    """`$workload` in `pods` is the workload of the spec, as in each other query (#10458)."""
    dashboard = service_dashboard(_spec(pods="$workload-.*"))

    assert 'pod=~"cart-.*"' in json.dumps(dashboard).replace('\\"', '"')


@pytest.mark.parametrize(
    "changes",
    [
        {"pods": 'a"}'},
        {"pods": "a\\d+"},
        {"pods": ""},
        {"pods": "a\n.*"},
        {"pods": "a-.*", "variables": True},
    ],
)
def test_a_pod_pattern_that_the_queries_cannot_hold_is_refused(changes: dict[str, Any]) -> None:
    """A quote or a backslash ends or escapes the PromQL string, and a spec with `variables`
    reads the pods of the selected Deployment (#10458)."""
    with pytest.raises(ValidationError, match="pods"):
        _spec(**changes)


RUNNER_PODS = "devops-cli-(implement|fix-checks)-.*"


def _runner_job() -> ServiceSpec:
    """The spec of the table of the runner Jobs, whose work runs in the init container `agent`
    (#10493)."""
    return _spec(namespace="devops", workload="devops-cli-runner", kind="Job", pods=RUNNER_PODS)


def _exprs(dashboard: dict[str, Any], title: str) -> dict[str, str]:
    """The query of each target of the panel `title`, by its refId."""
    return {target["refId"]: target["expr"] for target in _by_title(dashboard, title)["targets"]}


def _resource_branches(kind: str, resource: str) -> tuple[str, str]:
    """The regular and the init branch of the `kind` of `resource` of the runner Jobs (#10493)."""
    selector = f'namespace="devops", pod=~"{RUNNER_PODS}", resource="{resource}"'
    return (
        f"kube_pod_container_resource_{kind}{{{selector}}} and on (namespace, pod, container) "
        "(kube_pod_container_status_running == 1)",
        f"kube_pod_init_container_resource_{kind}{{{selector}}} and on (namespace, pod, container) "
        "(kube_pod_init_container_status_running == 1)",
    )


def test_each_resource_query_reads_the_running_containers_and_the_init_containers() -> None:
    """A runner Job does its work in the init container `agent`, so each request, limit and
    saturation query reads both kube-state-metrics families and keeps the containers that run
    (#10493)."""
    dashboard = service_dashboard(_runner_job())
    queries = [
        ("Saturation: highest share of a container limit", "A", "limits", "memory"),
        ("Saturation: highest share of a container limit", "B", "limits", "cpu"),
        ("Memory: use, request and limit", "B", "requests", "memory"),
        ("Memory: use, request and limit", "C", "limits", "memory"),
        ("CPU: use, request and limit", "B", "requests", "cpu"),
        ("CPU: use, request and limit", "C", "limits", "cpu"),
        ("Headroom: memory under the limit", "A", "limits", "memory"),
        ("Headroom: CPU under the limit", "A", "limits", "cpu"),
    ]

    for title, ref_id, kind, resource in queries:
        expr = _exprs(dashboard, title)[ref_id]
        regular, init = _resource_branches(kind, resource)
        assert regular in expr, (title, ref_id)
        assert init in expr, (title, ref_id)
        assert expr.index(regular) < expr.index(" or ") < expr.index(init), (title, ref_id)


def test_saturation_limit_and_headroom_count_the_limits_of_the_running_containers() -> None:
    """The saturation, the Limit line and the headroom tile count the limits of the regular and
    the init containers that run, and the Request line counts their requests (#10493)."""
    dashboard = service_dashboard(_runner_job())
    containers = f'namespace="devops", pod=~"{RUNNER_PODS}", container!=""'
    use = f"container_memory_working_set_bytes{{{containers}}}"
    regular, init = _resource_branches("limits", "memory")
    limits = f"{regular} or {init}"
    requests_regular, requests_init = _resource_branches("requests", "memory")
    requests = f"{requests_regular} or {requests_init}"
    saturation = _exprs(dashboard, "Saturation: highest share of a container limit")
    capacity = _exprs(dashboard, "Memory: use, request and limit")
    headroom = _exprs(dashboard, "Headroom: memory under the limit")

    assert saturation["A"] == (
        f"max(sum by (pod, container) ({use}) / sum by (pod, container) ({limits}))"
    )
    assert capacity["C"] == f"sum({limits})"
    assert capacity["B"] == f"sum({requests})"
    assert headroom["A"] == f"sum({limits}) - sum({use})"


def test_a_spec_with_a_mean_latency_reads_the_sum_and_the_count_of_the_histogram() -> None:
    """A histogram whose series leave out their empty buckets gives a false quantile. Its sum and
    count give an exact mean (#10457)."""
    selector = 'redis_commands_latencies_usec_bucket{namespace="$namespace", cmd!~"info|config.*"}'
    dashboard = service_dashboard(_spec(latency=selector, latency_unit="us", latency_mean=True))
    panel = _by_title(dashboard, "Latency: mean of successful requests")
    matchers = '{namespace="shop", cmd!~"info|config.*"}'

    assert [target["expr"] for target in panel["targets"]] == [
        f"sum(rate(redis_commands_latencies_usec_sum{matchers}[$__rate_interval]))"
        f" / sum(rate(redis_commands_latencies_usec_count{matchers}[$__rate_interval]))"
        " / 1000000"
    ]
    assert panel["fieldConfig"]["defaults"]["unit"] == "s"
    assert "histogram_quantile" not in json.dumps(dashboard)
    assert lint_dashboard(load_dashboard(dashboard)).errors == []


@pytest.mark.parametrize(
    ("mean", "title"),
    [
        (False, "Latency: p50, p95 and p99 of requests"),
        (True, "Latency: mean of requests"),
    ],
)
def test_a_latency_that_holds_failed_requests_does_not_say_successful(
    mean: bool, title: str
) -> None:
    """A `latency` selector can hold failed requests, so the fixed title was false (#10500)."""
    dashboard = service_dashboard(_spec(latency_holds_failed=True, latency_mean=mean))
    panel = _by_title(dashboard, title)

    assert "successful" not in panel["title"] + panel["description"]
    assert "did not fail" not in panel["description"]
    assert "failed requests included" in panel["description"]


def test_a_mean_latency_of_a_metric_that_is_no_histogram_is_refused() -> None:
    """The template finds the sum and the count by the `_bucket` name of the histogram (#10457)."""
    with pytest.raises(ValidationError, match="_bucket"):
        _spec(latency='request_seconds{namespace="shop"}', latency_mean=True)


def test_the_job_column_links_to_the_run_record_when_the_api_url_is_set() -> None:
    """The job column holds the run id, and the `repo` query comes from the owner and repo fields (#7272)."""
    table = _by_title(
        service_dashboard(_spec(jobs=True, roadmap_api_url="https://example.com")), JOBS_TABLE
    )

    links = {link["title"]: link["url"] for link in _links(table, "job")}

    assert links["Open the run record"] == (
        "https://example.com/api/v1/roadmap/runs/${__value.raw}"
        "?repo=${__data.fields.owner}/${__data.fields.repo}"
    )
    assert "Show the work log of this job" in links


def test_the_job_column_has_no_run_link_when_the_api_url_is_empty() -> None:
    """With no base URL the table shows the work log link only: no dead link (#7272)."""
    table = _by_title(service_dashboard(_spec(jobs=True)), JOBS_TABLE)

    assert [link["title"] for link in _links(table, "job")] == ["Show the work log of this job"]
