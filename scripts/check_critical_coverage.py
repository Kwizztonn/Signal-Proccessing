"""Fail if any critical function is below its per-function line or branch coverage floor.

Reads coverage.json (run `coverage json` after the tests) and [tool.critical-coverage] in
pyproject.toml:

    targets = [                                    # new or changed critical code
        "src/pkg/core/solver.py::solve",           # one function (file::function)
        "src/pkg/core/model.py::Model.check",      # a method (file::Class.method)
        "src/pkg/common/units.py",                 # every function in the file
    ]
    min_line = 100.0                               # defaults: 100 / 100
    min_branch = 100.0
    legacy_targets = ["src/pkg/core/old.py::fit"]  # legacy critical code being raised to 100
    legacy_min_line = 98.0                         # defaults: 98 / 98
    legacy_min_branch = 98.0

A target's file part is a path to a .py file, matched against report paths on whole path
segments ("src/a.py" matches "src/a.py" and "/abs/src/a.py", never "backupsrc/a.py"). Lines and
branches are judged separately for every function; a function without branches has no branch
requirement. Fails closed: on a missing or unreadable report, a report without branch data, a
function breakdown (coverage.py >= 7.6) or per-function branch counters, a floor outside 0-100,
a target that matches nothing, and a function selected by both groups.

--report-only prints everything but exits 0 when the only problem is coverage below a floor;
configuration and report errors still exit 1. --report PATH reads the report from PATH instead of
./coverage.json (pyproject.toml is always read from the current directory).
"""

import argparse
import json
import math
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

STRICT_FLOOR_PERCENT = 100.0
LEGACY_FLOOR_PERCENT = 98.0
GROUP_KEYS = (
    ("targets", "min_line", "min_branch", STRICT_FLOOR_PERCENT),
    ("legacy_targets", "legacy_min_line", "legacy_min_branch", LEGACY_FLOOR_PERCENT),
)
MODULE_UNIT = "<module>"
COUNTERS = {
    "line": ("covered_lines", "num_statements"),
    "branch": ("covered_branches", "num_branches"),
}


class CheckError(Exception):
    """A configuration or report problem; fails the check even in report-only mode."""


@dataclass(frozen=True)
class Target:
    """One critical-coverage target: a .py file and, optionally, one function in it."""

    raw: str
    file: str
    func: str | None


@dataclass(frozen=True)
class Group:
    """Targets that share one pair of floors (percent)."""

    name: str
    targets: tuple[Target, ...]
    min_line: float
    min_branch: float


def parse_target(raw: str) -> Target:
    """Split "path/file.py::function" into its parts; reject anything that is not a .py file."""
    file_part, sep, func = normalize(raw).partition("::")
    if not file_part.endswith(".py") or file_part == ".py" or "::" in func or (sep and not func):
        raise CheckError(f"target {raw!r} must name a .py file, optionally followed by ::function")
    return Target(raw, file_part, func if sep else None)


def normalize(path: str) -> str:
    """Use "/" separators and drop a leading "./"."""
    return path.replace("\\", "/").removeprefix("./")


def matches_file(report_path: str, file_part: str) -> bool:
    """Return True if the report path is the target file or ends with it on a segment boundary."""
    norm = normalize(report_path)
    return norm == file_part or norm.endswith("/" + file_part)


def percent(covered: int, total: int) -> float:
    """Return covered/total in percent; an empty total counts as fully covered."""
    return 100.0 * covered / total if total else 100.0


def _floor(section: dict[str, Any], key: str, default: float) -> float:
    value = section.get(key, default)
    valid = isinstance(value, int | float) and not isinstance(value, bool)
    if not valid or not math.isfinite(value) or not 0.0 <= value <= 100.0:
        raise CheckError(f"{key} = {value!r} must be a number from 0 to 100")
    return float(value)


def _target_list(section: dict[str, Any], key: str) -> list[str]:
    value = section.get(key, [])
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise CheckError(f"{key} must be a list of strings, got {value!r}")
    return value


def load_config(path: Path) -> list[Group]:
    """Read and validate both target groups from [tool.critical-coverage]."""
    if not path.is_file():
        raise CheckError(f"{path} not found; run from the project root")
    try:
        cfg = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as err:
        raise CheckError(f"{path} is not valid TOML: {err}") from err
    section = cfg.get("tool", {}).get("critical-coverage", {})
    groups = [
        Group(
            name,
            tuple(parse_target(raw) for raw in _target_list(section, name)),
            _floor(section, line_key, default),
            _floor(section, branch_key, default),
        )
        for name, line_key, branch_key, default in GROUP_KEYS
    ]
    if not any(group.targets for group in groups):
        raise CheckError("[tool.critical-coverage] needs targets or legacy_targets")
    shared = {t.raw for t in groups[0].targets} & {t.raw for t in groups[1].targets}
    if shared:
        raise CheckError(f"{sorted(shared)} listed in both targets and legacy_targets")
    return groups


def load_report(path: Path) -> dict[str, Any]:
    """Return the report's files; reject reports without branch data or function breakdown."""
    if not path.is_file():
        raise CheckError(f"{path} not found; run `coverage json` after the test run")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise CheckError(f"{path} is not valid JSON: {err}") from err
    meta = report.get("meta", {})
    if not meta.get("branch_coverage"):
        raise CheckError("report has no branch data; set branch = true in [tool.coverage.run]")
    files: dict[str, Any] = report.get("files", {})
    if any("functions" not in data for data in files.values()):
        version = meta.get("version", "?")
        raise CheckError(f"report has no function breakdown (coverage {version}); need >= 7.6")
    return files


def _units(data: dict[str, Any], func: str | None) -> dict[str, Any]:
    """Functions of one file selected by a target; module-level code if the file has none."""
    functions: dict[str, Any] = data["functions"]
    named = {name: entry for name, entry in functions.items() if name}
    if not named and "" in functions:
        named = {MODULE_UNIT: functions[""]}
    if func is None:
        return named
    return {func: named[func]} if func in named else {}


def _judge(unit: str, entry: dict[str, Any], group: Group) -> list[str]:
    """Return failure lines for one function against its group's floors."""
    summary = entry.get("summary", {})
    for kind, keys in COUNTERS.items():
        if any(key not in summary for key in keys):
            raise CheckError(f"{unit} has no {kind} counters in the report")
    line_pct = percent(summary["covered_lines"], summary["num_statements"])
    branch_pct = percent(summary["covered_branches"], summary["num_branches"])
    failures = []
    if line_pct < group.min_line:
        failures.append(f"{unit} lines {line_pct:.1f}% < {group.min_line:.1f}% ({group.name})")
    if branch_pct < group.min_branch:
        failures.append(
            f"{unit} branches {branch_pct:.1f}% < {group.min_branch:.1f}% ({group.name})"
        )
    return failures


def evaluate(files: dict[str, Any], groups: list[Group]) -> tuple[int, list[str], list[str]]:
    """Check every selected function once; return (count, failures, unmatched targets)."""
    owner: dict[str, str] = {}
    failures: list[str] = []
    unmatched: list[str] = []
    for group in groups:
        for target in group.targets:
            selected = {
                f"{normalize(name)}::{unit}": entry
                for name, data in files.items()
                if matches_file(name, target.file)
                for unit, entry in _units(data, target.func).items()
            }
            if not selected:
                unmatched.append(target.raw)
            for unit, entry in selected.items():
                previous = owner.get(unit)
                if previous is None:
                    owner[unit] = group.name
                    failures.extend(_judge(unit, entry, group))
                elif previous != group.name:
                    raise CheckError(f"{unit} is selected by both targets and legacy_targets")
    return len(owner), failures, unmatched


def main(argv: list[str] | None = None) -> int:
    """Run the check on ./pyproject.toml and the report; return the process exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="exit 0 when coverage is below a floor (configuration and report errors still fail)",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("coverage.json"),
        help="coverage JSON report to read (default: coverage.json)",
    )
    args = parser.parse_args(argv)
    try:
        groups = load_config(Path("pyproject.toml"))
        checked, failures, unmatched = evaluate(load_report(args.report), groups)
    except CheckError as err:
        print(f"  ERROR {err}")
        return 1
    for raw in unmatched:
        print(f"  ERROR critical target matched nothing in the report: {raw!r}")
    floors = "; ".join(
        f"{g.name} lines {g.min_line:.1f}% / branches {g.min_branch:.1f}%"
        for g in groups
        if g.targets
    )
    print(f"critical coverage: {checked} functions; floors: {floors}")
    for line in failures:
        print("  FAIL", line)
    if unmatched:
        return 1
    if failures and args.report_only:
        print(f"report-only: {len(failures)} floor failure(s) reported, not blocking")
        return 0
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
