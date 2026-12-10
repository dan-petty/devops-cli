"""Unit tests for OpenTofu DOT graph, plan JSON blast radius, state introspection, and drift (#7503)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.models import tf as tf_models
from devops_cli.tf import analysis as tf_analysis
from devops_cli.tf.analysis import (
    compute_blast_radius,
    detect_drift,
    holds_local_resource_state,
)

PlanDriftResult: Any = getattr(tf_models, "PlanDriftResult", None)
blast_radius_from_plan: Any = getattr(tf_analysis, "blast_radius_from_plan", None)
is_directory_initialized: Any = getattr(tf_analysis, "is_directory_initialized", None)
parse_dot_graph: Any = getattr(tf_analysis, "parse_dot_graph", None)
parse_plan_checks: Any = getattr(tf_analysis, "parse_plan_checks", None)
parse_plan_drift: Any = getattr(tf_analysis, "parse_plan_drift", None)
parse_plan_graph: Any = getattr(tf_analysis, "parse_plan_graph", None)
parse_show_state: Any = getattr(tf_analysis, "parse_show_state", None)
read_dot_graph: Any = getattr(tf_analysis, "read_dot_graph", None)
read_plan_drift: Any = getattr(tf_analysis, "read_plan_drift", None)
read_plan_graph: Any = getattr(tf_analysis, "read_plan_graph", None)
read_state: Any = getattr(tf_analysis, "read_state", None)

_DOT_FIXTURE = """
digraph {
\tcompound = "true"
\tnewrank = "true"
\tsubgraph "root" {
\t\t"[root] aws_instance.web (expand)" [label = "aws_instance.web", shape = "box"]
\t\t"[root] aws_subnet.app (expand)" [label = "aws_subnet.app", shape = "box"]
\t\t"[root] aws_vpc.main (expand)" [label = "aws_vpc.main", shape = "box"]
\t\t"[root] provider[\\"registry.opentofu.org/hashicorp/aws\\"]" [label = "provider", shape = "diamond"]
\t\t"[root] aws_subnet.app (expand)" -> "[root] aws_vpc.main (expand)"
\t\t"[root] aws_instance.web (expand)" -> "[root] aws_subnet.app (expand)"
\t\t"[root] aws_instance.web (expand)" -> "[root] aws_vpc.main (expand)"
\t\t"[root] aws_vpc.main (expand)" -> "[root] provider[\\"registry.opentofu.org/hashicorp/aws\\"]"
\t\t"[root] root" -> "[root] aws_instance.web (expand)"
\t}
}
"""

_SHOW_STATE = {
    "format_version": "1.0",
    "terraform_version": "1.9.0",
    "serial": 12,
    "lineage": "abc-123",
    "values": {
        "root_module": {
            "resources": [
                {
                    "address": "aws_vpc.main",
                    "mode": "managed",
                    "type": "aws_vpc",
                    "name": "main",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "values": {"cidr_block": "10.0.0.0/16"},
                },
                {
                    "address": "aws_subnet.app",
                    "mode": "managed",
                    "type": "aws_subnet",
                    "name": "app",
                    "provider_name": "registry.terraform.io/hashicorp/aws",
                    "values": {"cidr_block": "10.0.1.0/24"},
                },
            ]
        },
        "outputs": {"vpc_id": {"value": "vpc-1"}},
    },
}

_PLAN_SHOW_JSON = {
    "format_version": "1.2",
    "terraform_version": "1.13.0",
    "configuration": {
        "root_module": {
            "resources": [
                {
                    "address": "aws_vpc.main",
                    "mode": "managed",
                    "type": "aws_vpc",
                    "name": "main",
                    "expressions": {"cidr_block": {"constant_value": "10.0.0.0/16"}},
                },
                {
                    "address": "aws_subnet.app",
                    "mode": "managed",
                    "type": "aws_subnet",
                    "name": "app",
                    "expressions": {"vpc_id": {"references": ["aws_vpc.main.id", "aws_vpc.main"]}},
                },
                {
                    "address": "aws_instance.web",
                    "mode": "managed",
                    "type": "aws_instance",
                    "name": "web",
                    "expressions": {
                        "subnet_id": {"references": ["aws_subnet.app.id", "aws_subnet.app"]}
                    },
                    "depends_on": ["aws_vpc.main"],
                },
            ],
            "module_calls": {
                "db": {
                    "source": "./modules/db",
                    "expressions": {"vpc_id": {"references": ["aws_vpc.main.id", "aws_vpc.main"]}},
                    "module": {
                        "resources": [
                            {
                                "address": "aws_db_instance.primary",
                                "mode": "managed",
                                "type": "aws_db_instance",
                                "name": "primary",
                                "expressions": {"vpc_id": {"references": ["var.vpc_id"]}},
                            }
                        ]
                    },
                }
            },
        }
    },
}


@pytest.fixture
def tf_dir(tmp_path: Path) -> Path:
    """Provide an initialized empty configuration directory (without HCL parsing)."""
    (tmp_path / ".terraform").mkdir(parents=True, exist_ok=True)
    return tmp_path


@pytest.fixture(autouse=True)
def _stub_tf_show_for_state(process_fake: Any) -> None:
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        lambda call: "graph" in call.argv,
        ProcessAnswer(stdout=_DOT_FIXTURE),
    )
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) == 3,
        ProcessAnswer(stdout=json.dumps(_SHOW_STATE)),
    )
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(stdout=json.dumps(_PLAN_SHOW_JSON)),
    )
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" not in call.argv,
        ProcessAnswer(returncode=0),
    )
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=0),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 1. Removal invariants (#7503)
# ─────────────────────────────────────────────────────────────────────────────


def test_notify_plan_command_and_regex_removed() -> None:
    """`devops tf notify-plan`, `_PLAN_ACTION_COUNT`, and `tf_notify_plan` MCP tool are gone."""
    import asyncio

    from devops_cli.ai.mcp.server import mcp
    from devops_cli.commands import tf as tf_cmd

    tf_source = Path(tf_cmd.__file__).read_text(encoding="utf-8")
    assert "notify-plan" not in tf_source
    assert "_PLAN_ACTION_COUNT" not in tf_source

    registered_names = {cmd.name or cmd.callback.__name__ for cmd in tf_cmd.app.registered_commands}
    assert "notify-plan" not in registered_names

    mcp_names = {tool.name for tool in asyncio.run(mcp.list_tools(run_middleware=False))}
    assert "tf_notify_plan" not in mcp_names


def test_hcl_configuration_parser_removed() -> None:
    """`src/devops_cli/tf/analysis.py` keeps no HCL parser or declared-vs-state compare."""
    analysis_source = Path(tf_analysis.__file__).read_text(encoding="utf-8")
    for forbidden in (
        "parse_hcl_directory",
        "IaCConfiguration",
        "extract_references",
        "hcl2.load",
        "missing_from_state",
        "orphaned_in_state",
    ):
        assert forbidden not in analysis_source


# ─────────────────────────────────────────────────────────────────────────────
# 2. DOT dependency graph & plan JSON blast radius
# ─────────────────────────────────────────────────────────────────────────────


def test_parse_dot_graph_extracts_resources_and_edges() -> None:
    """A `tofu graph` DOT fixture maps resource nodes and edges while dropping meta-nodes."""
    simple_dot = 'digraph {\n  "aws_instance.web" -> "aws_vpc.main"\n}\n'
    simple_graph = parse_dot_graph(simple_dot)
    assert simple_graph == {"aws_instance.web": ["aws_vpc.main"], "aws_vpc.main": []}

    full_graph = parse_dot_graph(_DOT_FIXTURE)
    assert full_graph["aws_vpc.main"] == []
    assert full_graph["aws_subnet.app"] == ["aws_vpc.main"]
    assert full_graph["aws_instance.web"] == ["aws_subnet.app", "aws_vpc.main"]
    assert "root" not in full_graph
    assert not any(key.startswith("provider[") for key in full_graph)


def test_parse_plan_graph_and_blast_radius_open_no_hcl_files() -> None:
    """Blast radius reads `configuration` from `tofu show -json` and opens no HCL file."""
    plan_json = {
        "configuration": {
            "root_module": {
                "resources": [
                    {"address": "aws_vpc.main", "expressions": {}},
                    {
                        "address": "aws_instance.web",
                        "expressions": {"vpc_id": {"references": ["aws_vpc.main.id"]}},
                    },
                ]
            }
        }
    }
    graph = parse_plan_graph(plan_json)
    assert graph == {"aws_instance.web": ["aws_vpc.main"], "aws_vpc.main": []}

    radius = blast_radius_from_plan(plan_json, "aws_vpc.main")
    assert (radius.direct_dependents, radius.transitive_dependents, radius.impact_count) == (
        ["aws_instance.web"],
        ["aws_instance.web"],
        1,
    )


def test_blast_radius_traverses_transitive_dependents_from_plan_json() -> None:
    """Impact propagates through dependency chains and module calls without touching `.tf`."""
    graph = parse_plan_graph(_PLAN_SHOW_JSON)
    assert graph["aws_subnet.app"] == ["aws_vpc.main"]
    assert graph["aws_instance.web"] == ["aws_subnet.app", "aws_vpc.main"]
    assert graph["module.db"] == ["aws_vpc.main"]

    radius = compute_blast_radius(graph, "aws_vpc.main")
    assert (radius.direct_dependents, radius.transitive_dependents, radius.impact_count) == (
        ["aws_instance.web", "aws_subnet.app", "module.db"],
        ["aws_instance.web", "aws_subnet.app", "module.db"],
        3,
    )


def test_blast_radius_of_a_leaf_is_empty() -> None:
    """A leaf resource has no dependents while preserving its own dependencies."""
    graph = parse_plan_graph(_PLAN_SHOW_JSON)
    radius = compute_blast_radius(graph, "aws_instance.web")

    assert (radius.direct_dependents, radius.impact_count, radius.depends_on) == (
        [],
        0,
        ["aws_subnet.app", "aws_vpc.main"],
    )


def test_blast_radius_terminates_on_a_dependency_cycle() -> None:
    """A cyclic graph terminates without looping forever."""
    graph = {"aws_a.one": ["aws_b.two"], "aws_b.two": ["aws_a.one"]}
    radius = compute_blast_radius(graph, "aws_a.one")
    assert radius.transitive_dependents == ["aws_b.two"]


# ─────────────────────────────────────────────────────────────────────────────
# 3. State introspection
# ─────────────────────────────────────────────────────────────────────────────


def test_parse_show_state_projects_typed_records() -> None:
    """State metadata and resource records project into typed models."""
    state = parse_show_state(_SHOW_STATE)

    assert (state.version, state.terraform_version, state.serial, state.lineage) == (
        1,
        "1.9.0",
        12,
        "abc-123",
    )
    assert [r.address for r in state.resources] == ["aws_vpc.main", "aws_subnet.app"]
    assert state.outputs == {"vpc_id": {"value": "vpc-1"}}


def test_parse_show_state_tolerates_malformed_json() -> None:
    """Malformed JSON yields an empty state projection without raising."""
    assert parse_show_state("{not json").resources == []


def test_holds_local_resource_state_distinguishes_backend_cache_from_resources(
    tmp_path: Path,
) -> None:
    """A backend config cache under `.terraform/` is not local resource state (#6679)."""
    tf_dir_path = tmp_path / ".terraform"
    tf_dir_path.mkdir()
    (tf_dir_path / "terraform.tfstate").write_text(
        json.dumps({"version": 3, "backend": {"type": "s3", "config": {"bucket": "b"}}}),
        encoding="utf-8",
    )
    assert holds_local_resource_state(tmp_path) is False

    (tmp_path / "terraform.tfstate").write_text(
        json.dumps({"version": 4, "resources": []}), encoding="utf-8"
    )
    assert holds_local_resource_state(tmp_path) is True


def test_parse_show_state_projects_child_modules_and_providers() -> None:
    """Recorded `tofu show -json` output projects root and child module resources with provider names."""
    show_payload = {
        "format_version": "1.0",
        "terraform_version": "1.9.0",
        "values": {
            "root_module": {
                "resources": [
                    {
                        "address": "aws_vpc.main",
                        "mode": "managed",
                        "type": "aws_vpc",
                        "name": "main",
                        "provider_name": "registry.terraform.io/hashicorp/aws",
                    }
                ],
                "child_modules": [
                    {
                        "address": "module.db",
                        "resources": [
                            {
                                "address": "module.db.aws_db_instance.primary",
                                "mode": "managed",
                                "type": "aws_db_instance",
                                "name": "primary",
                                "provider_name": "registry.terraform.io/hashicorp/aws",
                            }
                        ],
                    }
                ],
            }
        },
    }
    state = parse_show_state(show_payload)
    assert [r.address for r in state.resources] == [
        "aws_vpc.main",
        "module.db.aws_db_instance.primary",
    ]
    assert state.resources[1].module == "module.db"


def test_parse_show_state_recovers_encrypted_state_resources() -> None:
    """Decrypted state output from `tofu show -json` populates resources."""
    show_payload = {
        "format_version": "1.0",
        "values": {
            "root_module": {
                "resources": [
                    {
                        "address": "aws_vpc.secure",
                        "mode": "managed",
                        "type": "aws_vpc",
                        "name": "secure",
                    }
                ]
            }
        },
    }
    state = parse_show_state(show_payload)
    assert [r.address for r in state.resources] == ["aws_vpc.secure"]


# ─────────────────────────────────────────────────────────────────────────────
# 4. Drift detection via `resource_drift`
# ─────────────────────────────────────────────────────────────────────────────


def test_detect_drift_reports_resource_drift_from_show_json_fixture() -> None:
    """Passing a `tofu show -json` fixture with `resource_drift` reports the drifted address."""
    show_fixture = {
        "resource_drift": [
            {
                "address": "aws_vpc.main",
                "change": {"actions": ["update"]},
            }
        ]
    }
    report = detect_drift(show_fixture)
    assert report.drifted == ["aws_vpc.main"]
    assert report.drift_detected is True


def test_detect_drift_without_state_reports_unavailable(tmp_path: Path) -> None:
    """With no state file, state_present is False and no drift is synthesized."""
    report = detect_drift(None, directory=str(tmp_path / "absent"))
    assert (report.state_present, report.state_count, report.drift_detected) == (False, 0, False)


def test_detect_drift_with_module_and_clean_state_reports_in_sync() -> None:
    """State with root and module resources and no `resource_drift` reports all in sync."""
    state = parse_show_state(
        {
            "values": {
                "root_module": {
                    "resources": [
                        {
                            "address": "aws_vpc.main",
                            "mode": "managed",
                            "type": "aws_vpc",
                            "name": "main",
                        }
                    ],
                    "child_modules": [
                        {
                            "address": "module.db",
                            "resources": [
                                {
                                    "address": "module.db.aws_db_instance.primary",
                                    "mode": "managed",
                                    "type": "aws_db_instance",
                                    "name": "primary",
                                }
                            ],
                        }
                    ],
                }
            }
        }
    )
    report = detect_drift(state)
    assert set(report.in_sync) == {"aws_vpc.main", "module.db.aws_db_instance.primary"}
    assert report.drift_detected is False


def test_detect_drift_with_attribute_drift_marks_resource_drifted() -> None:
    """Drifted addresses move from `in_sync` into `drifted`."""
    state = parse_show_state(
        {
            "values": {
                "root_module": {
                    "resources": [
                        {
                            "address": "aws_vpc.main",
                            "mode": "managed",
                            "type": "aws_vpc",
                            "name": "main",
                        }
                    ]
                }
            }
        }
    )
    report = detect_drift(state, drifted_addresses=["aws_vpc.main"])
    assert report.drifted == ["aws_vpc.main"]
    assert "aws_vpc.main" not in report.in_sync
    assert report.drift_detected is True


def test_parse_plan_drift_extracts_drifted_addresses() -> None:
    """`tofu plan -refresh-only -json` streams or `resource_drift` dicts yield addresses."""
    event_stream = (
        '{"@level":"info","@message":"aws_vpc.main: Drift detected","type":"resource_drift",'
        '"change":{"resource":{"addr":"aws_vpc.main","resource_type":"aws_vpc","resource_name":"main"},"action":"update"}}\n'
        '{"@level":"info","@message":"random_pet.name: Planned change","type":"planned_change"}\n'
    )
    assert parse_plan_drift(event_stream) == ["aws_vpc.main"]

    plan_obj = {
        "resource_drift": [
            {
                "address": "module.db.aws_db_instance.primary",
                "change": {"actions": ["update"]},
            }
        ]
    }
    assert parse_plan_drift(plan_obj) == ["module.db.aws_db_instance.primary"]


def test_read_plan_drift_returns_empty_when_uninitialized(
    tmp_path: Path, process_fake: Any
) -> None:
    """`read_plan_drift` returns an empty `PlanDriftResult` without running `tofu`."""
    calls_before = process_fake.call_count
    assert read_plan_drift(tmp_path) == PlanDriftResult()
    assert process_fake.call_count == calls_before


# ─────────────────────────────────────────────────────────────────────────────
# 5. CLI commands
# ─────────────────────────────────────────────────────────────────────────────


def test_cli_graph_renders_dependency_table(tf_dir: Path, cli: Callable[..., Any]) -> None:
    """`devops tf graph` renders resources and edges from `tofu graph` DOT output."""
    result = cli("tf", "graph", str(tf_dir))
    assert result.exit_code == 0
    assert "aws_subnet.app" in result.output
    assert "dependency edge" in result.output


def test_cli_graph_json_emits_the_graph(tf_dir: Path, cli: Callable[..., Any]) -> None:
    """`devops tf graph --json` emits the raw adjacency mapping from `tofu graph`."""
    result = cli("tf", "graph", str(tf_dir), "--json")
    payload = json.loads(result.output)

    assert result.exit_code == 0
    assert payload["graph"]["aws_subnet.app"] == ["aws_vpc.main"]


def test_cli_graph_blast_radius_for_resource(tf_dir: Path, cli: Callable[..., Any]) -> None:
    """`devops tf graph --resource` computes blast radius from `tofu show -json` configuration."""
    result = cli("tf", "graph", str(tf_dir), "--resource", "aws_vpc.main", "--json")
    payload = json.loads(result.output)

    assert result.exit_code == 0
    assert payload["impact_count"] == 3


def test_cli_graph_rejects_unknown_resource(tf_dir: Path, cli: Callable[..., Any]) -> None:
    """An address absent from the plan JSON configuration exits non-zero."""
    result = cli("tf", "graph", str(tf_dir), "--resource", "aws_vpc.absent")
    assert result.exit_code == 1
    assert "not declared" in result.output


def test_cli_drift_replays_recorded_show_and_plan_with_process_fake(
    tmp_path: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """CLI drift detection replays recorded `tofu show -json` and `tofu plan -refresh-only`."""
    (tmp_path / ".terraform").mkdir(parents=True, exist_ok=True)
    from tests.support.fakes.process import ProcessAnswer

    show_json = json.dumps(
        {
            "format_version": "1.0",
            "values": {
                "root_module": {
                    "resources": [
                        {
                            "address": "aws_vpc.main",
                            "mode": "managed",
                            "type": "aws_vpc",
                            "name": "main",
                        }
                    ],
                    "child_modules": [
                        {
                            "address": "module.db",
                            "resources": [
                                {
                                    "address": "module.db.aws_db_instance.primary",
                                    "mode": "managed",
                                    "type": "aws_db_instance",
                                    "name": "primary",
                                }
                            ],
                        }
                    ],
                }
            },
        }
    )
    saved_plan_json = json.dumps(
        {
            "resource_drift": [
                {
                    "address": "module.db.aws_db_instance.primary",
                    "change": {"actions": ["update"]},
                }
            ],
            "checks": [],
        }
    )

    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) == 3,
        ProcessAnswer(stdout=show_json),
    )
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(stdout=saved_plan_json),
    )
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=2),
    )

    result = cli("tf", "drift", str(tmp_path))
    assert result.exit_code == 2
    assert "module.db.aws_db_instance.primary" in result.output
    assert "attribute changed" in result.output
    assert "1 drifted, 1 in sync" in result.output


def test_cli_drift_warns_when_state_absent(tmp_path: Path, cli: Callable[..., Any]) -> None:
    """An uninitialized directory reports that state is unavailable and names `tofu init`."""
    result = cli("tf", "drift", str(tmp_path))
    assert result.exit_code == 0
    assert "state unavailable (run tofu init)" in result.output.lower()


def test_cli_commands_support_dry_run(
    tf_dir: Path, tmp_path: Path, cli: Callable[..., Any]
) -> None:
    """Both analysis commands run locally in dry run as no-external-request commands."""
    uninit = tmp_path / "uninit"
    uninit.mkdir()
    graph_result = cli("tf", "graph", str(tf_dir), env={"DEVOPS_CLI_DRY_RUN": "true"})
    drift_result = cli("tf", "drift", str(uninit), env={"DEVOPS_CLI_DRY_RUN": "true"})

    assert (graph_result.exit_code, drift_result.exit_code) == (0, 0)
    assert "IaC Resource Dependency Graph" in graph_result.output
    assert "state unavailable" in drift_result.output.lower()


def test_read_plan_drift_flags_and_saved_plan_checks(tmp_path: Path, process_fake: Any) -> None:
    """`read_plan_drift` runs unlocked saved refresh plan and reads `checks` from `tofu show -json`."""
    from tests.support.fakes.process import ProcessAnswer

    (tmp_path / ".terraform").mkdir(parents=True, exist_ok=True)
    saved_plan = {
        "resource_drift": [],
        "checks": [
            {"address": {"to_display": "check.healthy"}, "status": "pass"},
            {"address": {"to_display": "check.endpoint"}, "status": "fail"},
            {"address": {"to_display": "check.latency"}, "status": "error"},
            {"address": {"to_display": "check.pending"}, "status": "unknown"},
        ],
    }
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=0),
    )
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(stdout=json.dumps(saved_plan)),
    )

    result = read_plan_drift(tmp_path)

    plan_call = next(c for c in process_fake.calls if "plan" in c.argv)
    assert "-refresh-only" in plan_call.argv
    assert "-detailed-exitcode" in plan_call.argv
    assert "-lock=false" in plan_call.argv
    assert "-json" not in plan_call.argv
    out_args = [a for a in plan_call.argv if a.startswith("-out=")]
    assert len(out_args) == 1
    plan_file = out_args[0].removeprefix("-out=")

    show_call = next(c for c in process_fake.calls if "show" in c.argv)
    assert show_call.argv == ("tofu", "show", "-json", plan_file)
    assert result == PlanDriftResult(
        drifted=[],
        failed_checks=["check.endpoint", "check.latency"],
        unknown_checks=["check.pending"],
        plan_returncode=0,
        plan_error="",
    )


def test_read_plan_drift_plan_error_skips_show(tmp_path: Path, process_fake: Any) -> None:
    """A plan exit code outside 0/2 captures stderr and skips `tofu show`."""
    from tests.support.fakes.process import ProcessAnswer

    (tmp_path / ".terraform").mkdir(parents=True, exist_ok=True)
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=1, stderr="Error: backend unavailable\n"),
    )

    result = read_plan_drift(tmp_path)

    assert result.plan_returncode == 1
    assert result.plan_error == "Error: backend unavailable"
    assert not any("show" in c.argv for c in process_fake.calls)


def test_cli_drift_clean_stack_exits_zero(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """Clean state, exit 0 plan, and passing checks return exit code 0."""
    from tests.support.fakes.process import ProcessAnswer

    saved_plan = {
        "resource_drift": [],
        "checks": [{"address": {"to_display": "check.ok"}, "status": "pass"}],
    }
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(stdout=json.dumps(saved_plan)),
    )
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=0),
    )

    result = cli("tf", "drift", str(tf_dir))
    assert result.exit_code == 0
    assert "agree on all 2 resource(s)" in result.output


@pytest.mark.parametrize(
    ("checks", "expected_names"),
    [
        (
            [
                {"address": {"to_display": "check.endpoint"}, "status": "fail"},
                {"address": {"to_display": "check.bucket"}, "status": "error"},
            ],
            ("check.endpoint", "check.bucket"),
        ),
        (
            [{"address": {"to_display": "check.tls_cert"}, "status": "unknown"}],
            ("check.tls_cert",),
        ),
    ],
    ids=["fail-and-error", "unknown"],
)
def test_cli_drift_check_failure_or_unknown_exits_one(
    tf_dir: Path,
    process_fake: Any,
    cli: Callable[..., Any],
    checks: list[dict[str, Any]],
    expected_names: tuple[str, ...],
) -> None:
    """Failed, error, or unknown saved-plan checks print addresses and exit 1."""
    from tests.support.fakes.process import ProcessAnswer

    saved_plan = {"resource_drift": [], "checks": checks}
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(stdout=json.dumps(saved_plan)),
    )
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=0),
    )

    result = cli("tf", "drift", str(tf_dir))
    assert result.exit_code == 1
    for name in expected_names:
        assert name in result.output


def test_cli_drift_plan_error_exits_one(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """Plan exit code 1 skips saved-plan show, surfaces stderr, and exits 1."""
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=1, stderr="Error: backend unavailable\n"),
    )

    result = cli("tf", "drift", str(tf_dir))
    assert result.exit_code == 1
    assert "Error: backend unavailable" in result.output
    assert not any("show" in c.argv and len(c.argv) > 3 for c in process_fake.calls)


def test_cli_drift_failed_check_wins_over_drift(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """Exit code 1 wins over drift exit code 2 while still surfacing check and drift output."""
    from tests.support.fakes.process import ProcessAnswer

    saved_plan = {
        "resource_drift": [{"address": "aws_vpc.main", "change": {"actions": ["update"]}}],
        "checks": [{"address": {"to_display": "check.health"}, "status": "fail"}],
    }
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(stdout=json.dumps(saved_plan)),
    )
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=2),
    )

    result = cli("tf", "drift", str(tf_dir))
    assert result.exit_code == 1
    assert "check.health" in result.output
    assert "aws_vpc.main" in result.output


def test_parse_plan_checks_handles_edge_shapes() -> None:
    """`parse_plan_checks` extracts `fail`, `error`, and `unknown` across shapes safely."""
    assert parse_plan_checks("") == ([], [])
    assert parse_plan_checks("{bad json") == ([], [])
    assert parse_plan_checks([]) == ([], [])
    assert parse_plan_checks({"checks": "invalid"}) == ([], [])
    payload = {
        "checks": [
            "skip",
            {"address": {}, "status": "fail"},
            {"address": "check.str_addr", "status": "fail"},
            {"address": {"name": "fallback_name"}, "status": "error"},
            {"address": {"to_display": "check.u"}, "status": "unknown"},
            {"address": {"to_display": "check.ok"}, "status": "pass"},
        ]
    }
    assert parse_plan_checks(payload) == (["check.str_addr", "fallback_name"], ["check.u"])


def test_read_plan_drift_show_error_captures_stderr(tmp_path: Path, process_fake: Any) -> None:
    """A non-zero `tofu show -json <plan>` exit surfaces `plan_returncode` and `plan_error`."""
    from tests.support.fakes.process import ProcessAnswer

    (tmp_path / ".terraform").mkdir(parents=True, exist_ok=True)
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=2),
    )
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(returncode=1, stderr="corrupt plan file\n"),
    )

    result = read_plan_drift(tmp_path)
    assert result.plan_returncode == 1
    assert result.plan_error == "corrupt plan file"


def test_cli_drift_plan_returncode_two_without_resource_drift_exits_two(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """Exit 2 from `tofu plan` still exits 2 with a warning even when `resource_drift` is empty."""
    from tests.support.fakes.process import ProcessAnswer

    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(stdout=json.dumps({"resource_drift": [], "checks": []})),
    )
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=2),
    )

    result = cli("tf", "drift", str(tf_dir))
    assert result.exit_code == 2
    assert "reported changes" in result.output


def test_cli_drift_json_preserves_exit_codes(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """`--format json` emits the report payload and preserves clean, drift, and error exit codes."""
    from tests.support.fakes.process import ProcessAnswer

    # Clean -> exit 0
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(stdout=json.dumps({"resource_drift": [], "checks": []})),
    )
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=0),
    )
    clean_res = cli("tf", "drift", str(tf_dir), "--format", "json")
    assert clean_res.exit_code == 0
    assert json.loads(clean_res.output)["drift_detected"] is False

    # Drift -> exit 2
    saved_drift = {
        "resource_drift": [{"address": "aws_vpc.main", "change": {"actions": ["update"]}}],
        "checks": [],
    }
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(stdout=json.dumps(saved_drift)),
    )
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=2),
    )
    drift_res = cli("tf", "drift", str(tf_dir), "--format", "json")
    assert drift_res.exit_code == 2
    assert json.loads(drift_res.output)["drifted"] == ["aws_vpc.main"]

    # Plan error -> exit 1
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=1, stderr="Error: backend unavailable\n"),
    )
    err_res = cli("tf", "drift", str(tf_dir), "--format", "json")
    assert err_res.exit_code == 1
    assert json.loads(err_res.output)["plan_error"] == "Error: backend unavailable"


def test_cli_drift_help_documents_exit_codes(cli: Callable[..., Any]) -> None:
    """`devops tf drift --help` states the meanings of exit codes 0, 1, and 2."""
    result = cli("tf", "drift", "--help")
    normalized = " ".join(result.output.split())
    assert result.exit_code == 0
    for token in ("0", "1", "2", "drift", "check"):
        assert token in normalized.lower()


def test_parse_dot_graph_handles_empty_standalone_and_meta_nodes() -> None:
    """Empty DOT, isolated nodes, and module-scoped provider/var vertices are handled safely."""
    assert parse_dot_graph("") == {}
    dot = (
        "digraph {\n"
        '  "[root] aws_vpc.isolated (expand)" [label = "aws_vpc.isolated"]\n'
        '  "[root] module.net.provider[\\"aws\\"]" [shape = "diamond"]\n'
        '  "[root] var.region" -> "[root] meta.count"\n'
        "}\n"
    )
    assert parse_dot_graph(dot) == {"aws_vpc.isolated": []}


def test_parse_plan_graph_handles_invalid_json_lists_and_data_sources() -> None:
    """Malformed JSON, nested lists, data sources, and single-segment refs parse safely."""
    assert parse_plan_graph("{bad json") == {}
    assert parse_plan_graph({"configuration": {"root_module": "invalid"}}) == {}

    plan_json = {
        "configuration": {
            "root_module": {
                "resources": [
                    {"address": "data.aws_ami.ubuntu", "expressions": {}},
                    {
                        "address": "aws_instance.app",
                        "expressions": {
                            "items": [
                                {
                                    "references": [
                                        "data.aws_ami.ubuntu.id",
                                        "data.bad",
                                        "x",
                                        "var.y",
                                    ]
                                },
                                {"references": ["module.net.id"]},
                            ]
                        },
                    },
                ],
                "module_calls": {
                    "net": {
                        "expressions": {},
                        "module": {
                            "resources": [
                                {
                                    "address": "aws_subnet.priv",
                                    "expressions": {"id": {"references": ["var.vpc"]}},
                                }
                            ],
                            "module_calls": {},
                        },
                    }
                },
            }
        }
    }
    graph = parse_plan_graph(plan_json)
    assert graph["aws_instance.app"] == ["data.aws_ami.ubuntu", "module.net"]
    assert "module.net.aws_subnet.priv" in graph
    assert parse_plan_graph(
        {"root_module": {"resources": [{"address": "aws_vpc.main"}], "module_calls": {"bad": "x"}}}
    ) == {"aws_vpc.main": []}


def test_read_dot_and_plan_graph_error_and_uninit_paths(tmp_path: Path, process_fake: Any) -> None:
    """Uninitialized directories, non-zero exits, and subprocess errors return empty graphs."""
    from tests.support.fakes.process import ProcessAnswer

    assert read_dot_graph(tmp_path) == {}
    assert read_plan_graph(tmp_path) == {}

    (tmp_path / ".terraform").mkdir()

    process_fake.answer(
        lambda call: "graph" in call.argv, ProcessAnswer(returncode=1, stderr="bad")
    )
    assert read_dot_graph(tmp_path) == {}

    process_fake.answer(
        lambda call: "graph" in call.argv,
        ProcessAnswer(side_effect=OSError("missing binary")),
    )
    assert read_dot_graph(tmp_path) == {}

    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" not in call.argv,
        ProcessAnswer(returncode=1, stderr="plan err"),
    )
    assert read_plan_graph(tmp_path) == {}

    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" not in call.argv,
        ProcessAnswer(side_effect=OSError("missing binary")),
    )
    assert read_plan_graph(tmp_path) == {}

    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" not in call.argv,
        ProcessAnswer(returncode=0),
    )
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(returncode=1, stderr="show err"),
    )
    assert read_plan_graph(tmp_path) == {}

    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(side_effect=OSError("show fail")),
    )
    assert read_plan_graph(tmp_path) == {}


def test_cli_graph_and_drift_uninitialized_and_state_error(
    tmp_path: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """CLI `tf graph` and `tf drift` handle uninitialized dirs and state read failures cleanly."""
    from tests.support.fakes.process import ProcessAnswer

    res_table = cli("tf", "graph", str(tmp_path))
    assert res_table.exit_code == 0
    assert "state unavailable" in res_table.output.lower()

    res_json = cli("tf", "graph", str(tmp_path), "--json")
    assert res_json.exit_code == 0
    assert json.loads(res_json.output)["graph"] == {}

    res_unknown = cli("tf", "graph", str(tmp_path), "--resource", "aws_vpc.main")
    assert res_unknown.exit_code == 1

    (tmp_path / ".terraform").mkdir()
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) == 3,
        ProcessAnswer(returncode=1, stderr="no state"),
    )
    res_drift = cli("tf", "drift", str(tmp_path), "--json")
    assert res_drift.exit_code == 1
    report = json.loads(res_drift.output)
    assert report["state_present"] is False
    assert "no state" in report["state_error"]


@pytest.mark.parametrize("show_exit", [1, 2])
def test_cli_drift_state_read_error_shows_the_tofu_error_and_exits_one(
    show_exit: int, tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """A fake tofu that writes an error line to stderr and exits non-zero makes `tofu show -json`
    fail; drift shows the line and exits 1, not 0 with "state unavailable" and not 2, the drift
    exit code (#9323)."""
    from tests.support.fakes.process import ProcessAnswer

    error = "Error: unable to load in-cluster configuration"
    process_fake.answer("tofu", ProcessAnswer(returncode=show_exit, stderr=f"{error}\n"))

    result = cli("tf", "drift", str(tf_dir))

    assert result.exit_code == 1, result.output
    assert error in result.output
    assert "state unavailable" not in result.output.lower()
