"""Unit tests for OpenTofu DOT graph, plan JSON blast radius, state introspection, and drift (#7503)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.models import tf as tf_models
from devops_cli.telemetry.instruments import TF_DRIFT_CHANGES
from devops_cli.tf import analysis as tf_analysis
from devops_cli.tf.analysis import (
    compute_blast_radius,
    detect_drift,
    holds_local_resource_state,
)
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import ProcessAnswer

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


def test_an_empty_state_file_counts_unless_the_caller_leaves_it_out(tmp_path: Path) -> None:
    """OpenTofu keeps `terraform.tfstate` at zero bytes while a first apply runs, so the file
    counts as state by default."""
    (tmp_path / "terraform.tfstate").touch()

    counted = (
        holds_local_resource_state(tmp_path),
        holds_local_resource_state(tmp_path, count_empty=False),
    )
    assert counted == (True, False)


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
    assert "1 drifted, 0 ignored, 1 in sync" in result.output


def test_cli_drift_warns_when_state_absent(tmp_path: Path, cli: Callable[..., Any]) -> None:
    """An uninitialized directory reports that state is unavailable, names `tofu init`, and exits
    1. The command did no drift check, so exit 0 would report no drift (#9738)."""
    result = cli("tf", "drift", str(tmp_path))
    assert result.exit_code == 1
    assert "state unavailable (run tofu init)" in result.output.lower()


def test_cli_drift_json_without_state_exits_one(tmp_path: Path, cli: Callable[..., Any]) -> None:
    """With `--json`, an uninitialized directory writes a report with `state_present` false and
    exits 1 (#9738)."""
    result = cli("tf", "drift", str(tmp_path), "--json")
    assert result.exit_code == 1
    assert json.loads(result.output)["state_present"] is False


def test_cli_drift_exits_one_when_tofu_show_writes_no_state(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """A `tofu show -json` that exits 0 and writes no output in an initialized directory reads no
    state, so the command exits 1 (#9738)."""
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) == 3,
        ProcessAnswer(stdout=""),
    )

    result = cli("tf", "drift", str(tf_dir))

    assert result.exit_code == 1
    assert "state unavailable (run tofu init)" in result.output.lower()
    assert not any("plan" in c.argv for c in process_fake.calls)


def test_cli_commands_support_dry_run(
    tf_dir: Path, tmp_path: Path, cli: Callable[..., Any]
) -> None:
    """Both analysis commands run locally in dry run as no-external-request commands."""
    uninit = tmp_path / "uninit"
    uninit.mkdir()
    graph_result = cli("tf", "graph", str(tf_dir), env={"DEVOPS_CLI_DRY_RUN": "true"})
    drift_result = cli("tf", "drift", str(uninit), env={"DEVOPS_CLI_DRY_RUN": "true"})

    assert (graph_result.exit_code, drift_result.exit_code) == (0, 1)
    assert "IaC Resource Dependency Graph" in graph_result.output
    assert "state unavailable" in drift_result.output.lower()


def test_read_plan_drift_flags_and_saved_plan_checks(tmp_path: Path, process_fake: Any) -> None:
    """`read_plan_drift` runs unlocked saved refresh plan and reads `checks` from `tofu show -json`."""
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


def test_cli_drift_show_exit_two_shows_the_plan_error_and_exits_one(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """A `tofu show -json <plan file>` that exits 2 gives `plan_returncode == 2` with a plan error.
    The command exits 1 and shows the stderr text in the table and in `plan_error` of `--json`."""
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=2),
    )
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(returncode=2, stderr="corrupt plan file\n"),
    )

    table = cli("tf", "drift", str(tf_dir))
    serialized = cli("tf", "drift", str(tf_dir), "--json")

    assert table.exit_code == 1, table.output
    assert "corrupt plan file" in table.output
    assert serialized.exit_code == 1, serialized.output
    assert json.loads(serialized.output)["plan_error"] == "corrupt plan file"


def test_cli_drift_plan_returncode_two_alone_is_no_drift(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """Exit 2 from `tofu plan` with no `resource_drift` entry and no output change is no drift.
    The exit code comes from the saved plan, not from the plan exit code alone (#9748)."""
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(stdout=json.dumps({"resource_drift": [], "checks": []})),
    )
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=2),
    )

    result = cli("tf", "drift", str(tf_dir))
    assert result.exit_code == 0, result.output
    assert "agree on all 2 resource(s)" in result.output


def test_cli_drift_json_preserves_exit_codes(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """`--format json` emits the report payload and preserves clean, drift, and error exit codes."""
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
    error = "Error: unable to load in-cluster configuration"
    process_fake.answer("tofu", ProcessAnswer(returncode=show_exit, stderr=f"{error}\n"))

    result = cli("tf", "drift", str(tf_dir))

    assert result.exit_code == 1, result.output
    assert error in result.output
    assert "state unavailable" not in result.output.lower()


# ─────────────────────────────────────────────────────────────────────────────
# 6. Changed attributes and the ignored etag drift of integrations/github (#9748)
# ─────────────────────────────────────────────────────────────────────────────

_GITHUB_PROVIDER = "registry.opentofu.org/integrations/github"
_AWS_PROVIDER = "registry.opentofu.org/hashicorp/aws"
_RULESET_ETAG_ONLY = 'module.repository["dotfiles"].github_repository_ruleset.main'
_RULESET_RULES = 'module.repository["infra"].github_repository_ruleset.main'
_OBJECT_ETAG = "aws_s3_object.readme"


def _drift_entry(address: str, provider: str, **after: Any) -> dict[str, Any]:
    """A `resource_drift` entry of `tofu show -json` whose `after` differs from its `before` in the
    fields of `after`. Each value starts with `VALUE-`, so a test can find a value in the output."""
    before = {
        "name": "VALUE-name",
        "etag": "VALUE-etag-old",
        "rules": [{"type": "VALUE-rule-old"}],
    }
    return {
        "address": address,
        "mode": "managed",
        "type": address.rsplit(".", 2)[-2],
        "provider_name": provider,
        "change": {"actions": ["update"], "before": before, "after": {**before, **after}},
    }


def _drift_plan(*entries: dict[str, Any], outputs: str = "no-op") -> dict[str, Any]:
    """The saved refresh-only plan of `tofu show -json` with `entries` and one output change."""
    return {
        "format_version": "1.2",
        "resource_drift": list(entries),
        "output_changes": {
            "vpc_id": {"actions": [outputs], "before": "VALUE-out-old", "after": "VALUE-out-new"}
        },
        "checks": [],
    }


_ETAG_ONLY = _drift_entry(_RULESET_ETAG_ONLY, _GITHUB_PROVIDER, etag="VALUE-etag-new")
_ETAG_AND_RULES = _drift_entry(
    _RULESET_RULES, _GITHUB_PROVIDER, etag="VALUE-etag-new", rules=[{"type": "VALUE-rule-new"}]
)
_OTHER_PROVIDER_ETAG = _drift_entry(_OBJECT_ETAG, _AWS_PROVIDER, etag="VALUE-etag-new")

_DRIFT_STATE = {
    "format_version": "1.0",
    "values": {
        "root_module": {
            "resources": [
                {"address": address, "mode": "managed", "type": kind, "name": name}
                for address, kind, name in (
                    (_RULESET_ETAG_ONLY, "github_repository_ruleset", "main"),
                    (_RULESET_RULES, "github_repository_ruleset", "main"),
                    (_OBJECT_ETAG, "aws_s3_object", "readme"),
                    ("aws_vpc.main", "aws_vpc", "main"),
                )
            ]
        }
    },
}


def _answer_drift_run(process_fake: Any, plan: dict[str, Any], *, plan_exit: int = 2) -> None:
    """A fake `tofu` whose state holds the drift addresses, whose refresh-only plan exits
    `plan_exit` and whose saved plan is `plan`."""
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) == 3,
        ProcessAnswer(stdout=json.dumps(_DRIFT_STATE)),
    )
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(stdout=json.dumps(plan)),
    )
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=plan_exit),
    )


@pytest.mark.parametrize(
    "provider",
    ["registry.opentofu.org/integrations/github", "registry.terraform.io/integrations/github"],
)
def test_parse_plan_drift_skips_an_etag_only_github_entry(provider: str) -> None:
    """A `resource_drift` entry of integrations/github whose only changed attribute is `etag` is
    no drift (#9748)."""
    entry = _drift_entry(_RULESET_ETAG_ONLY, provider, etag="VALUE-etag-new")
    assert parse_plan_drift(_drift_plan(entry)) == []


def test_a_github_entry_with_no_changed_attribute_counts_as_drift(
    tf_dir: Path, process_fake: Any
) -> None:
    """An entry of integrations/github whose `before` and `after` are equal, such as a moved entry
    with the action `no-op`, counts as drift. The ignore rule needs at least one changed
    attribute (#9748)."""
    entry = _drift_entry(_RULESET_ETAG_ONLY, _GITHUB_PROVIDER)
    entry["change"]["actions"] = ["no-op"]
    plan = _drift_plan(entry)
    _answer_drift_run(process_fake, plan)

    result = read_plan_drift(tf_dir)

    assert parse_plan_drift(plan) == [_RULESET_ETAG_ONLY]
    assert result.drifted == [_RULESET_ETAG_ONLY]
    assert result.changed_attributes == {_RULESET_ETAG_ONLY: []}
    assert result.ignored == []


def test_read_plan_drift_names_changed_attributes_and_ignores_etag_only_github_drift(
    tf_dir: Path, process_fake: Any
) -> None:
    """`read_plan_drift` names the changed top-level attributes of each counted entry. It counts an
    entry with `etag` and `rules`, and an `etag`-only entry of another provider. It reports the
    `etag`-only entry of integrations/github as ignored, with a reason (#9748)."""
    _answer_drift_run(process_fake, _drift_plan(_ETAG_ONLY, _ETAG_AND_RULES, _OTHER_PROVIDER_ETAG))

    result = read_plan_drift(tf_dir)

    assert result.drifted == [_OBJECT_ETAG, _RULESET_RULES]
    assert result.changed_attributes == {
        _OBJECT_ETAG: ["etag"],
        _RULESET_RULES: ["etag", "rules"],
    }
    assert [(item.address, item.attributes) for item in result.ignored] == [
        (_RULESET_ETAG_ONLY, ["etag"])
    ]
    assert result.ignored[0].reason
    assert result.output_changes == []
    assert result.plan_returncode == 2


def test_cli_drift_json_names_attributes_and_ignored_entries_and_no_values(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """The JSON report names the changed attributes of each drifted entry and the ignored entry
    with its reason, and holds no attribute value (#9748)."""
    _answer_drift_run(process_fake, _drift_plan(_ETAG_ONLY, _ETAG_AND_RULES, _OTHER_PROVIDER_ETAG))

    result = cli("tf", "drift", str(tf_dir), "--json")
    report = json.loads(result.output)

    assert result.exit_code == 2
    assert report["drifted"] == [_OBJECT_ETAG, _RULESET_RULES]
    assert report["changed_attributes"] == {
        _OBJECT_ETAG: ["etag"],
        _RULESET_RULES: ["etag", "rules"],
    }
    assert [(item["address"], item["attributes"]) for item in report["ignored"]] == [
        (_RULESET_ETAG_ONLY, ["etag"])
    ]
    assert "etag" in report["ignored"][0]["reason"]
    assert "keeps a different value for each token" in report["ignored"][0]["reason"]
    assert "integrations/terraform-provider-github#3694" in report["ignored"][0]["reason"]
    assert report["in_sync"] == ["aws_vpc.main"]
    assert "VALUE-" not in result.output


def test_cli_drift_table_names_attributes_and_counts_ignored_entries(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """The table names the changed attributes of each row, with no attribute value. The summary
    counts the ignored entries apart from the drifted ones (#9748)."""
    _answer_drift_run(process_fake, _drift_plan(_ETAG_ONLY, _ETAG_AND_RULES, _OTHER_PROVIDER_ETAG))

    result = cli("tf", "drift", str(tf_dir))
    normalized = " ".join(result.output.split())

    assert result.exit_code == 2
    assert "etag, rules" in normalized
    assert _RULESET_ETAG_ONLY in normalized
    assert "2 drifted, 1 ignored, 1 in sync" in normalized
    assert "VALUE-" not in result.output


def test_cli_drift_exits_zero_when_each_entry_is_ignored_and_the_plan_exits_two(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """An `etag`-only refresh makes `tofu plan` exit 2. With each entry ignored, no output change
    and no failed check, the command exits 0 and still names the ignored entry (#9748)."""
    _answer_drift_run(process_fake, _drift_plan(_ETAG_ONLY), plan_exit=2)

    table = cli("tf", "drift", str(tf_dir))
    serialized = cli("tf", "drift", str(tf_dir), "--json")
    report = json.loads(serialized.output)

    assert (table.exit_code, serialized.exit_code) == (0, 0), table.output
    assert "0 drifted, 1 ignored, 3 in sync" in " ".join(table.output.split())
    assert _RULESET_ETAG_ONLY in " ".join(table.output.split())
    assert [item["address"] for item in report["ignored"]] == [_RULESET_ETAG_ONLY]
    assert (report["drifted"], report["drift_detected"]) == ([], False)


def test_cli_drift_output_change_exits_two(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """An output change that is not `no-op` is drift, also when each resource entry is ignored."""
    _answer_drift_run(process_fake, _drift_plan(_ETAG_ONLY, outputs="update"))

    result = cli("tf", "drift", str(tf_dir))

    assert result.exit_code == 2
    assert "vpc_id" in result.output
    assert "VALUE-" not in result.output


def test_cli_drift_json_reports_output_changes(
    tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """The JSON report names each output change that is not `no-op` and exits 2."""
    _answer_drift_run(process_fake, _drift_plan(outputs="update"))

    result = cli("tf", "drift", str(tf_dir), "--json")

    assert result.exit_code == 2
    assert json.loads(result.output)["output_changes"] == ["vpc_id"]


def _settings_root(
    checkout: Path,
    process_fake: Any,
    path: str,
    *,
    origin: str = "https://github.com/Example-Org/settings.git",
) -> Path:
    """An initialized OpenTofu root at `path` of a checkout with the remote `origin`."""
    (checkout / ".git").mkdir()
    process_fake.answer(("git", "remote", "get-url"), ProcessAnswer(stdout=f"{origin}\n"))
    root = checkout / path
    (root / ".terraform").mkdir(parents=True)
    return root


def test_cli_drift_sets_the_gauge_of_the_stack_to_the_counted_changes(
    tmp_path: Path,
    process_fake: Any,
    cli: Callable[..., Any],
    config: Callable[..., Path],
    otlp: FakeCollector,
) -> None:
    """The gauge holds the drifted resources and the changed outputs, and no ignored entry. A later
    check with no drift sets zero. The case of the names does not count (#11630)."""
    config(tf={"stacks": [{"repo": "Example-org/Settings", "path": "tf/example"}]})
    tf_dir = _settings_root(tmp_path, process_fake, "tf/example")
    _answer_drift_run(process_fake, _drift_plan(_ETAG_ONLY, _ETAG_AND_RULES, outputs="update"))
    first = cli("tf", "drift", str(tf_dir))
    _answer_drift_run(process_fake, _drift_plan(_ETAG_ONLY))
    second = cli("tf", "drift", str(tf_dir))

    assert (first.exit_code, second.exit_code) == (2, 0)
    assert [
        (point["repo"], point["stack"], value)
        for point, value in otlp.points(TF_DRIFT_CHANGES.name)
    ] == [
        ("example-org/settings", "tf/example", 2.0),
        ("example-org/settings", "tf/example", 0.0),
    ]


@pytest.mark.parametrize(
    ("path", "check", "exit_code"),
    [
        pytest.param("tf/example", "fail", 1, id="a-failed-check"),
        pytest.param("tf/another", "pass", 2, id="a-root-that-the-setting-does-not-name"),
    ],
)
def test_cli_drift_sets_no_gauge_for_a_failed_check_or_an_unnamed_root(
    path: str,
    check: str,
    exit_code: int,
    tmp_path: Path,
    process_fake: Any,
    cli: Callable[..., Any],
    config: Callable[..., Path],
    otlp: FakeCollector,
) -> None:
    """A failed check has its own alert, and `tf.stacks` bounds the labels of the gauge (#11630)."""
    config(tf={"stacks": [{"repo": "example-org/settings", "path": "tf/example"}]})
    tf_dir = _settings_root(tmp_path, process_fake, path)
    checks = [{"address": {"to_display": "check.x"}, "status": check}]
    _answer_drift_run(process_fake, {**_drift_plan(_ETAG_AND_RULES), "checks": checks})

    result = cli("tf", "drift", str(tf_dir))

    assert result.exit_code == exit_code
    assert otlp.points(TF_DRIFT_CHANGES.name) == []


@pytest.mark.parametrize(
    ("origin", "entry_repo"),
    [
        pytest.param("https://git.example.com/settings.git", None, id="an-origin-of-another-host"),
        pytest.param(
            "https://github.com/example-org/settings.git",
            "https://github.com/example-org/other",
            id="an-entry-with-a-url",
        ),
    ],
)
def test_cli_drift_keeps_its_report_with_a_repository_name_that_is_no_owner_and_name(
    origin: str,
    entry_repo: str | None,
    tmp_path: Path,
    process_fake: Any,
    cli: Callable[..., Any],
    config: Callable[..., Path],
    otlp: FakeCollector,
) -> None:
    """The gauge only compares the names, so no form of a name ends the check (#11630)."""
    stacks = [{"repo": entry_repo, "path": "tf/other"}] if entry_repo else []
    config(tf={"stacks": stacks})
    tf_dir = _settings_root(tmp_path, process_fake, "tf/example", origin=origin)
    _answer_drift_run(process_fake, _drift_plan(_ETAG_AND_RULES))

    result = cli("tf", "drift", str(tf_dir), "--json")

    assert result.exit_code == 2
    assert len(json.loads(result.output)["drifted"]) == 1
    assert otlp.points(TF_DRIFT_CHANGES.name) == []


@pytest.mark.parametrize("stdout", ["", "not json", "[]"])
def test_read_plan_drift_refuses_a_saved_plan_that_is_no_json_object(
    stdout: str, tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """The exit code comes from the saved plan. Thus a `tofu show -json` output that is no JSON
    object is a plan error and not a clean stack (#9748)."""
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv and len(call.argv) > 3,
        ProcessAnswer(stdout=stdout),
    )
    process_fake.answer(
        lambda call: "plan" in call.argv and "-refresh-only" in call.argv,
        ProcessAnswer(returncode=2),
    )

    result = read_plan_drift(tf_dir)

    assert result.plan_returncode == 1
    assert "JSON" in result.plan_error
    assert cli("tf", "drift", str(tf_dir)).exit_code == 1


_LONG_GITHUB_REPO = 'module.repository["github-workflows"].github_repository.this'


def _joined_first_column(rendered: str, first_header: str, second_header: str) -> str:
    """Join the non-header text of the first Rich table column across folded lines."""
    lines = rendered.splitlines()
    header_idx = next(
        i for i, line in enumerate(lines) if first_header in line and second_header in line
    )
    cut = lines[header_idx].index(second_header)
    parts: list[str] = []
    for line in lines[header_idx + 1 :]:
        stripped = line.strip()
        if not stripped or set(stripped) <= {"─", "━", " "}:
            continue
        if stripped.startswith("ℹ"):
            break
        cell = line[:cut].strip()
        if cell:
            parts.append(cell)
    return "".join(parts)


def test_cli_drift_table_folds_long_addresses_at_80_columns(
    tf_dir: Path,
    process_fake: Any,
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """At width 80, `devops tf drift` folds long addresses instead of cutting them with '…',
    while JSON output stays unchanged (#9823)."""
    import io

    from rich.console import Console

    from devops_cli.output.console import ensure_output_theme

    entry = _drift_entry(_LONG_GITHUB_REPO, _GITHUB_PROVIDER, description="VALUE-description")
    _answer_drift_run(process_fake, _drift_plan(entry))

    buf = io.StringIO()
    with monkeypatch.context() as mp:
        mp.setattr(
            "devops_cli.output.console._CONSOLE",
            ensure_output_theme(Console(width=80, file=buf, color_system=None)),
        )
        table_result = cli("tf", "drift", str(tf_dir))
    rendered = buf.getvalue()

    assert table_result.exit_code == 2
    assert "…" not in rendered
    assert _joined_first_column(rendered, "Address", "Changed Attributes") == _LONG_GITHUB_REPO

    json_result = cli("tf", "drift", str(tf_dir), "--json")
    payload = json.loads(json_result.output)
    assert json_result.exit_code == 2
    assert payload["drifted"] == [_LONG_GITHUB_REPO]
    assert payload["changed_attributes"] == {_LONG_GITHUB_REPO: ["description"]}


def test_cli_graph_and_blast_radius_tables_fold_long_addresses_at_80_columns(
    tf_dir: Path,
    process_fake: Any,
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """At width 80, `devops tf graph` and `devops tf graph --resource` fold long resource
    addresses across lines with no ellipsis (#9823)."""
    import io

    from rich.console import Console

    from devops_cli.output.console import ensure_output_theme

    dep_address = 'module.network["production-cluster"].aws_vpc.main'
    dot_output = (
        "digraph {\n"
        f'  "[root] {_LONG_GITHUB_REPO.replace(chr(34), chr(92) + chr(34))} (expand)"'
        f' -> "[root] {dep_address.replace(chr(34), chr(92) + chr(34))} (expand)"\n'
        "}\n"
    )
    plan_show = json.dumps(
        {
            "format_version": "1.2",
            "configuration": {
                "root_module": {
                    "resources": [
                        {"address": "aws_vpc.main", "expressions": {}},
                        {
                            "address": _LONG_GITHUB_REPO,
                            "expressions": {"vpc_id": {"references": ["aws_vpc.main.id"]}},
                        },
                    ]
                }
            },
        }
    )
    process_fake.answer(
        lambda call: len(call.argv) >= 2 and call.argv[1] == "graph",
        ProcessAnswer(stdout=dot_output),
    )
    process_fake.answer(
        lambda call: "show" in call.argv and "-json" in call.argv,
        ProcessAnswer(stdout=plan_show),
    )

    graph_buf = io.StringIO()
    monkeypatch.setattr(
        "devops_cli.output.console._CONSOLE",
        ensure_output_theme(Console(width=80, file=graph_buf, color_system=None)),
    )
    graph_result = cli("tf", "graph", str(tf_dir))
    graph_rendered = graph_buf.getvalue()

    assert graph_result.exit_code == 0
    assert "…" not in graph_rendered
    assert _LONG_GITHUB_REPO in _joined_first_column(graph_rendered, "Address", "Depends On")

    for width in (80, 50):
        blast_buf = io.StringIO()
        monkeypatch.setattr(
            "devops_cli.output.console._CONSOLE",
            ensure_output_theme(Console(width=width, file=blast_buf, color_system=None)),
        )
        blast_result = cli("tf", "graph", str(tf_dir), "--resource", "aws_vpc.main")
        blast_rendered = blast_buf.getvalue()

        assert blast_result.exit_code == 0
        assert "…" not in blast_rendered
        assert (
            _joined_first_column(blast_rendered, "Impacted Address", "Relationship")
            == _LONG_GITHUB_REPO
        )


# ─────────────────────────────────────────────────────────────────────────────
# 7. The stale vulnerability_alerts copy of github_repository (#9821)
# ─────────────────────────────────────────────────────────────────────────────

_REPO_ADDRESS = 'module.repository["github-workflows"].github_repository.this'
_SECRET_ADDRESS = 'module.repository["github-workflows"].github_actions_secret.token'
_ALERTS_ADDRESS = (
    'module.repository["github-workflows"].github_repository_vulnerability_alerts.this'
)
_ALERTS_PROVIDERS = (
    "registry.opentofu.org/integrations/github",
    "registry.terraform.io/integrations/github",
)


@pytest.mark.parametrize("provider", _ALERTS_PROVIDERS)
def test_detect_drift_ignores_a_stale_alerts_copy_of_github_repository(provider: str) -> None:
    """A `resource_drift` entry of type `github_repository` of integrations/github whose only
    changed attribute is the deprecated copy `vulnerability_alerts` is no drift (#9821)."""
    entry = _drift_entry(_REPO_ADDRESS, provider, vulnerability_alerts=True)

    report = detect_drift(_drift_plan(entry))

    assert (report.drifted, report.drift_detected) == ([], False)
    assert [(item.address, item.attributes) for item in report.ignored] == [
        (_REPO_ADDRESS, ["vulnerability_alerts"])
    ]
    assert report.ignored[0].reason


@pytest.mark.parametrize("provider", _ALERTS_PROVIDERS)
def test_cli_drift_json_lists_a_stale_alerts_copy_as_ignored(
    provider: str, tf_dir: Path, process_fake: Any, cli: Callable[..., Any]
) -> None:
    """The JSON report lists the `github_repository` entry whose only changed attribute is
    `vulnerability_alerts` in `ignored`, with its reason, and the command exits 0 (#9821)."""
    entry = _drift_entry(_REPO_ADDRESS, provider, vulnerability_alerts=True)
    _answer_drift_run(process_fake, _drift_plan(entry))

    result = cli("tf", "drift", str(tf_dir), "--json")
    report = json.loads(result.output)

    assert result.exit_code == 0
    assert report["drifted"] == []
    assert [(item["address"], item["attributes"]) for item in report["ignored"]] == [
        (_REPO_ADDRESS, ["vulnerability_alerts"])
    ]
    assert report["ignored"][0]["reason"]


def test_detect_drift_counts_a_stale_alerts_copy_with_a_second_changed_attribute() -> None:
    """The same entry with `description` changed too is drift, because the rule needs each changed
    attribute (#9821)."""
    entry = _drift_entry(
        _REPO_ADDRESS, _GITHUB_PROVIDER, vulnerability_alerts=True, description="VALUE-description"
    )

    report = detect_drift(_drift_plan(entry))

    assert report.drifted == [_REPO_ADDRESS]
    assert report.changed_attributes == {_REPO_ADDRESS: ["description", "vulnerability_alerts"]}
    assert report.ignored == []


def test_detect_drift_counts_a_stale_alerts_copy_of_another_resource_type() -> None:
    """`vulnerability_alerts` alone is drift on a resource type other than `github_repository`
    (#9821)."""
    entry = _drift_entry(_SECRET_ADDRESS, _GITHUB_PROVIDER, vulnerability_alerts=True)

    report = detect_drift(_drift_plan(entry))

    assert report.drifted == [_SECRET_ADDRESS]
    assert report.changed_attributes == {_SECRET_ADDRESS: ["vulnerability_alerts"]}
    assert report.ignored == []


def test_detect_drift_counts_an_enabled_change_of_the_alerts_resource() -> None:
    """A change of `enabled` on `github_repository_vulnerability_alerts` is a change of the setting
    itself, so it is drift (#9821)."""
    entry = _drift_entry(_ALERTS_ADDRESS, _GITHUB_PROVIDER, enabled=True)

    report = detect_drift(_drift_plan(entry))

    assert report.drifted == [_ALERTS_ADDRESS]
    assert report.changed_attributes == {_ALERTS_ADDRESS: ["enabled"]}
    assert report.ignored == []


def test_the_stale_alerts_copy_reason_names_the_deprecated_copy() -> None:
    """The reason of the ignored `vulnerability_alerts` entry names the attribute, the deprecated
    copy, the resource that holds the setting and the stale state until the next apply. It holds
    neither `etag` nor the per-token issue (#9821)."""
    entry = _drift_entry(_REPO_ADDRESS, _GITHUB_PROVIDER, vulnerability_alerts=True)

    reason = detect_drift(_drift_plan(entry)).ignored[0].reason

    assert "vulnerability_alerts" in reason
    assert "deprecated copy" in reason
    assert "github_repository_vulnerability_alerts" in reason
    assert "stays stale until the next apply" in reason
    assert "etag" not in reason
    assert "3694" not in reason


def test_every_ignored_attribute_has_a_stale_alerts_copy_reason() -> None:
    """Each attribute that an ignore rule names has a reason, so a later entry cannot leave the
    reason of its entry undefined (#9821)."""
    from devops_cli.config.constants import (
        CONST_TF_DRIFT_IGNORED_ATTRIBUTES,
        CONST_TF_DRIFT_IGNORED_RESOURCE_ATTRIBUTES,
    )

    entries = [
        _drift_entry(
            'module.repository["x"].github_repository_ruleset.main', provider, **{attribute: True}
        )
        for provider, names in CONST_TF_DRIFT_IGNORED_ATTRIBUTES.items()
        for attribute in names
    ] + [
        _drift_entry(f'module.repository["x"].{kind}.main', provider, **{attribute: True})
        for (provider, kind), names in CONST_TF_DRIFT_IGNORED_RESOURCE_ATTRIBUTES.items()
        for attribute in names
    ]

    for entry in entries:
        report = detect_drift(_drift_plan(entry))

        assert [item.address for item in report.ignored] == [entry["address"]]
        assert report.ignored[0].reason
