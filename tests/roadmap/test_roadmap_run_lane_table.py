"""The table of lanes of the Service (#5553): one lane for each row of the due table by default,
named after the row, and the setting `service.lanes` that puts rows into a shared lane."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import pytest

from devops_cli.exceptions import ConfigurationError
from devops_cli.roadmap.run import (
    DEFAULT_DUE_TABLE,
    JobRow,
    lane_of_row,
    lane_specs,
    lanes_to_wake,
    service_jobs,
    service_lanes,
)

ROW_NAMES = [row.name for row in DEFAULT_DUE_TABLE]


def _names(lanes: Mapping[str, Sequence[JobRow]]) -> dict[str, list[str]]:
    return {lane: [row.name for row in rows] for lane, rows in lanes.items()}


def test_the_default_gives_each_row_of_the_due_table_a_lane_of_its_own() -> None:
    """With no setting, each row is a lane, named after the row, in the order of the table."""
    assert _names(service_lanes()) == {name: [name] for name in ROW_NAMES}


def test_a_group_puts_its_rows_into_one_lane_in_the_order_of_the_table() -> None:
    """A lane that names `refine` and `stage` runs `stage` first, as the table does (#4796). The
    lane takes the place of its first row, and each other row keeps a lane of its own."""
    lanes = _names(service_lanes({"model": ["refine", "stage"]}))

    expected_order = [name for name in ROW_NAMES if name != "refine"]
    assert (list(lanes), lanes["model"], lanes["intake"]) == (
        [("model" if name == "stage" else name) for name in expected_order],
        ["stage", "refine"],
        ["intake"],
    )


def test_a_lane_may_have_the_name_of_its_own_row() -> None:
    """A lane named `stage` that holds `stage` and `open` is the lane of both rows."""
    lanes = _names(service_lanes({"stage": ["stage", "open"]}))

    assert (lanes["stage"], "open" in lanes) == (["stage", "open"], False)


@pytest.mark.parametrize(
    ("groups", "named"),
    [
        ({"model": ["plan"]}, "plan"),
        ({"stage": ["refine"]}, "stage"),
    ],
    ids=["unknown-row", "lane-name-of-another-row"],
)
def test_a_group_with_an_unknown_row_or_the_name_of_another_row_is_refused(
    groups: dict[str, list[str]], named: str
) -> None:
    """An unknown row, and a lane name that is the name of a row in another lane, raise an error
    that names the setting and the name."""
    with pytest.raises(ConfigurationError) as raised:
        service_lanes(groups)

    assert (named in str(raised.value), "service.lanes" in str(raised.value)) == (True, True)


def test_the_lane_of_a_row_follows_the_groups() -> None:
    """A row that no group names is in its own lane; a grouped row is in the lane of its group."""
    groups = {"model": ["stage", "refine"]}

    assert (
        lane_of_row("intake"),
        lane_of_row("refine", groups),
        lane_of_row("intake", groups),
    ) == (
        "intake",
        "model",
        "intake",
    )


def test_the_wake_after_a_scoped_intake_skips_its_lane_only_when_intake_is_alone_there() -> None:
    """With the default lanes, the wake reaches each lane but `intake`. When `service.lanes` puts
    `refine` into the lane of `intake`, the wake reaches that lane too (#4412, #5553)."""
    groups = {"model": ["intake", "refine"]}

    assert (
        lanes_to_wake("intake", ROW_NAMES),
        lanes_to_wake("intake", ["metrics", "model"], groups),
    ) == (
        tuple(name for name in ROW_NAMES if name != "intake"),
        ("metrics", "model"),
    )


def test_service_jobs_builds_one_job_for_each_lane_of_the_setting(
    tmp_path: Path, config: Callable[..., Path]
) -> None:
    """`service_jobs` reads `service.lanes`: with no value each row has a job, and with a group the
    group has one job for its rows."""
    default = list(service_jobs(tmp_path))
    config(service={"lanes": {"model": ["stage", "refine"]}})
    grouped = service_jobs(tmp_path)

    assert (default, "model" in grouped, "stage" in grouped, len(grouped)) == (
        ROW_NAMES,
        True,
        False,
        len(ROW_NAMES) - 1,
    )


def test_each_lane_spec_holds_its_table_and_clone_directory(
    tmp_path: Path, config: Callable[..., Path]
) -> None:
    """`lane_specs` gives one `LaneSpec` for each lane of `service_lanes`, in the order of the due
    table, with the rows of its lane and the clone directory `lanes/<lane>`, and `service_jobs`
    builds one job for each spec (#3885)."""
    config(service={"lanes": {"model": ["stage", "refine"]}})
    lanes = service_lanes({"model": ["stage", "refine"]})
    specs = lane_specs({"model": ["stage", "refine"]})

    assert (
        list(specs),
        [spec.table for spec in specs.values()],
        [spec.clone_dirname for spec in specs.values()],
        list(service_jobs(tmp_path)),
    ) == (
        list(lanes),
        list(lanes.values()),
        [f"lanes/{lane}" for lane in lanes],
        list(specs),
    )


def test_routed_lanes_selects_only_lanes_whose_batch_keys_declare_the_key() -> None:
    """`routed_lanes` returns only lanes whose rows declare the given `(source, event, action)`
    key in `batch_keys`, and returns empty for unrouted events (#5555)."""
    from devops_cli.roadmap.run import routed_lanes

    groups = {"model": ["intake", "refine"]}
    grouped = list(service_lanes(groups))

    assert (
        routed_lanes(("webhook", "issues", "opened"), ROW_NAMES),
        routed_lanes(("webhook", "issues", "labeled"), ROW_NAMES),
        routed_lanes(("webhook", "issues", "closed"), ROW_NAMES),
        routed_lanes(("webhook", "pull_request", "closed"), ROW_NAMES),
        routed_lanes(("webhook", "issues", "assigned"), ROW_NAMES),
        routed_lanes(("webhook", "issues", "labeled"), grouped, groups),
    ) == (
        ("intake",),
        ("implement", "stage", "inherit", "refine"),
        ("implement", "stage", "cleanup"),
        ("implement", "stage", "cleanup"),
        (),
        ("implement", "stage", "inherit", "model"),
    )


def test_lanes_to_wake_filters_by_batch_keys_and_due_stamp() -> None:
    """When `key` is given, `lanes_to_wake` returns only lanes whose rows (other than `job`)
    declare `key` or receive a due stamp from `job` (#5555)."""
    assert (
        lanes_to_wake("intake", ROW_NAMES, key=("webhook", "issues", "opened")),
        lanes_to_wake("watch", ROW_NAMES, key=("webhook", "issues", "opened")),
        lanes_to_wake("intake", ROW_NAMES, key=("webhook", "issues", "edited")),
        lanes_to_wake("stage", ROW_NAMES, key=("webhook", "issues", "labeled")),
        lanes_to_wake(
            "intake",
            ["metrics", "model"],
            {"model": ["intake", "refine"]},
            key=("webhook", "issues", "opened"),
        ),
    ) == (
        (),
        ("stage", "intake"),
        ("retitle", "refine"),
        ("implement", "inherit", "refine"),
        (),
    )
