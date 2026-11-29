"""The table of the decision points (ADR 0044, #4501): the settings check `roadmap.decisions`
against it, and it gives the same names and cuts files as `REGISTRY`."""

from __future__ import annotations

import ast
import re
from typing import TYPE_CHECKING

import pytest

from devops_cli.roadmap.decision_registry import REGISTRY
from devops_cli.roadmap.decision_table import POINT_CUTS, check_modes
from tests.support.paths import REPO_ROOT

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

_CATALOGUE = REPO_ROOT / "docs" / "roadmap" / "decision-points.md"
_ROADMAP_SRC = REPO_ROOT / "src" / "devops_cli" / "roadmap"
_CUT_KEYS = frozenset({"continue_below", "flag_at"})
_CUT_TYPES = frozenset({"Cut", "Thresholds"})


def test_the_table_gives_the_names_and_the_cuts_files_of_the_registry() -> None:
    assert dict(POINT_CUTS) == {name: REGISTRY.point(name).cuts for name in REGISTRY.names}


def test_a_key_that_names_no_point_is_refused_and_the_points_are_named(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"demo\.typo.*demo\.point"):
        check_modes({"demo.typo": "shadow"}, {"demo.point": tmp_path / "cuts.json"})


@pytest.mark.parametrize("mode", ("on", "shadow"))
def test_on_is_refused_for_a_point_with_no_cuts_file_and_shadow_is_not(
    tmp_path: Path, mode: str
) -> None:
    """Both fitted modes need a cuts file (#5272). The name records the rule of the base commit,
    where `shadow` needed none, and the case pins the rule of the change: a point with no cuts file
    takes neither mode, and only `off` runs without one."""
    cuts = {"stage.unfitted": tmp_path / "not_fitted.json"}

    with pytest.raises(ValueError, match=r"stage\.unfitted.*not_fitted\.json"):
        check_modes({"stage.unfitted": mode}, cuts)


def test_each_point_of_the_table_has_its_cuts_file_so_it_takes_on() -> None:
    """Fitted points take `on`; `implement.extension` stays unfitted and takes `rule` (#4847)."""
    from devops_cli.roadmap.decision_table import FIT_BAR_POINTS

    fitted = {name: path for name, path in POINT_CUTS.items() if name not in FIT_BAR_POINTS}
    assert all(path.is_file() for path in fitted.values())

    check_modes(dict.fromkeys(fitted, "on"))
    check_modes(dict.fromkeys(FIT_BAR_POINTS & POINT_CUTS.keys(), "rule"))

    assert not POINT_CUTS["implement.extension"].is_file()
    with pytest.raises(ValueError, match="rule"):
        check_modes({"implement.extension": "on"})
    # The start cuts of `brain.reference_relevance` hold no labelled case (#4672): `shadow` loads,
    # and the fit bar refuses `on`.
    check_modes({"brain.reference_relevance": "shadow"})
    with pytest.raises(ValueError, match=r"brain\.reference_relevance do not satisfy the fit bar"):
        check_modes({"brain.reference_relevance": "on"})


def _catalogue_entries(markdown: str) -> dict[str, str]:
    """Extract `<area>.<name>` catalogue sections and their body text from `decision-points.md`."""
    entries: dict[str, list[str]] = {}
    current: str | None = None
    heading = re.compile(r"^###\s+`([a-z][a-z0-9_]*\.[a-z][a-z0-9_]*)`\s*$")
    for line in markdown.splitlines():
        match = heading.match(line)
        if match:
            current = match.group(1)
            entries[current] = []
        elif line.startswith("## "):
            current = None
        elif current is not None:
            entries[current].append(line)
    return {name: "\n".join(lines) for name, lines in entries.items()}


def _has_cut_literal(node: ast.AST) -> bool:
    if isinstance(node, ast.Call) and (
        (isinstance(node.func, ast.Name) and node.func.id in _CUT_TYPES)
        or (isinstance(node.func, ast.Attribute) and node.func.attr in _CUT_TYPES)
    ):
        return True
    if isinstance(node, ast.Dict):
        keys = {
            k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)
        }
        return bool(keys & _CUT_KEYS) or any(_has_cut_literal(v) for v in node.values)
    return False


def _is_numeric_literal(node: ast.AST) -> bool:
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
    ):
        return True
    return isinstance(node, ast.Dict) and any(_is_numeric_literal(v) for v in node.values)


def _module_assignments(path: Path) -> list[tuple[list[str], ast.expr]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    pairs: list[tuple[list[str], ast.expr]] = []
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            targets = [t.id for t in stmt.targets if isinstance(t, ast.Name)]
            if targets:
                pairs.append((targets, stmt.value))
        elif (
            isinstance(stmt, ast.AnnAssign)
            and isinstance(stmt.target, ast.Name)
            and stmt.value is not None
        ):
            pairs.append(([stmt.target.id], stmt.value))
    return pairs


def _dict_cut_violations(path: Path, value: ast.expr, point_set: set[str]) -> list[str]:
    if not isinstance(value, ast.Dict):
        return []
    return [
        f"{path}: {key_node.value} sets a cut constant"
        for key_node, val_node in zip(value.keys, value.values, strict=True)
        if isinstance(key_node, ast.Constant)
        and key_node.value in point_set
        and (_has_cut_literal(val_node) or _is_numeric_literal(val_node))
    ]


def _assignment_violations(
    path: Path,
    targets: list[str],
    value: ast.expr,
    point_set: set[str],
    stem_to_point: dict[str, str],
) -> list[str]:
    found = _dict_cut_violations(path, value, point_set)
    if _has_cut_literal(value):
        found.append(f"{path}: {targets[0]} holds a Cut/Thresholds constant")
        return found
    if not _is_numeric_literal(value):
        return found
    for name in targets:
        upper = name.upper()
        if "CUT" not in upper and "THRESHOLD" not in upper:
            continue
        found.extend(
            f"{path}: {name} sets a cut constant for {point}"
            for stem, point in stem_to_point.items()
            if stem in upper
        )
    return found


def _find_cut_constants(root: Path, points: Iterable[str]) -> list[str]:
    """Return violations for module-level cut constants targeting a registered point (#5239)."""
    registered = tuple(points)
    stem_to_point = {point.split(".", 1)[1].upper(): point for point in registered}
    point_set = set(registered)
    return [
        violation
        for path in sorted(root.rglob("*.py"))
        for targets, value in _module_assignments(path)
        for violation in _assignment_violations(path, targets, value, point_set, stem_to_point)
    ]


def test_each_registered_point_has_a_catalogue_entry_with_its_bar() -> None:
    """Every registered point appears in `docs/roadmap/decision-points.md` with a non-empty bar
    (#5239)."""
    assert _CATALOGUE.is_file(), f"missing {_CATALOGUE}"
    entries = _catalogue_entries(_CATALOGUE.read_text(encoding="utf-8"))
    missing = [name for name in REGISTRY.names if name not in entries]
    assert missing == [], f"registered points missing from {_CATALOGUE}: {missing}"
    no_bar = [
        name
        for name in REGISTRY.names
        if not re.search(r"\*\*Bar(?:\s+for\s+`on`)?\.\*\*\s+\S+", entries[name])
    ]
    assert no_bar == [], f"catalogue entries missing a bar statement: {no_bar}"


def test_no_roadmap_module_holds_a_cut_constant_and_synthetic_violation_is_refused(
    tmp_path: Path,
) -> None:
    """No `src/devops_cli/roadmap/` module holds a module-level cut constant for a registered
    point, and a synthetic module doing so is refused naming the module and point (#5239)."""
    assert _find_cut_constants(_ROADMAP_SRC, REGISTRY.names) == []

    bad = tmp_path / "verify_screen_guess.py"
    bad.write_text(
        'VERIFY_SCREEN_CUT = 0.25\nCUTS = {"stage.verify_screen": {"continue_below": 0.2, "flag_at": 0.8}}\n',
        encoding="utf-8",
    )
    found = _find_cut_constants(tmp_path, REGISTRY.names)
    assert any(str(bad) in msg and "stage.verify_screen" in msg for msg in found), found
