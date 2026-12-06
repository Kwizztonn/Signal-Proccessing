"""Fail unless test code is larger than source code (non-blank, non-comment lines).

Directories come from [tool.test-ratio] in pyproject.toml (source = [...], tests = [...]),
defaulting to src/ and tests/. Fails on a missing directory, an empty source or a malformed
setting, so a wrong layout cannot pass silently. --report-only prints the ratio but exits 0
when the only problem is a ratio not above 1.
"""

import argparse
import sys
import tomllib
from pathlib import Path
from typing import Any

DEFAULT_ROOTS = {"source": ["src"], "tests": ["tests"]}
MIN_RATIO = 1.0


def count_lines(roots: list[Path]) -> int:
    """Count non-blank, non-comment lines in all .py files under the given roots."""
    total = 0
    for root in roots:
        for path in root.rglob("*.py"):
            for line in path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped and not stripped.startswith("#"):
                    total += 1
    return total


def _roots(section: dict[str, Any], key: str) -> list[Path]:
    value = section.get(key, DEFAULT_ROOTS[key])
    if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
        raise ValueError(f"[tool.test-ratio] {key} must be a non-empty list of directories")
    return [Path(v) for v in value]


def load_roots(path: Path) -> tuple[list[Path], list[Path]]:
    """Return (source roots, test roots) from pyproject.toml, or the defaults without one."""
    section: dict[str, Any] = {}
    if path.is_file():
        section = (
            tomllib.loads(path.read_text(encoding="utf-8")).get("tool", {}).get("test-ratio", {})
        )
    return _roots(section, "source"), _roots(section, "tests")


def main(argv: list[str] | None = None) -> int:
    """Run the check on ./pyproject.toml; return the process exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="exit 0 when the ratio is not above 1 (layout and configuration errors still fail)",
    )
    args = parser.parse_args(argv)
    try:
        source, tests = load_roots(Path("pyproject.toml"))
    except (ValueError, tomllib.TOMLDecodeError) as err:
        print(f"ERROR {err}")
        return 1
    missing = [str(p) for p in source + tests if not p.is_dir()]
    if missing:
        print(f"missing directories: {missing}; set [tool.test-ratio] paths")
        return 1
    src_lines, test_lines = count_lines(source), count_lines(tests)
    if src_lines == 0:
        print(f"no countable source lines in {[str(p) for p in source]}")
        return 1
    ratio = test_lines / src_lines
    print(f"test/source lines: {test_lines}/{src_lines} = {ratio:.2f}")
    if ratio > MIN_RATIO:
        return 0
    if args.report_only:
        print(f"report-only: ratio not above {MIN_RATIO:.0f}, not blocking")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
