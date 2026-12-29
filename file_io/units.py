"""
Units of the samples while a file is read: the program works in g, files also hold m/s^2.

Standard gravity is exactly 9.80665 m/s^2 (3rd General Conference on Weights and Measures, 1901; BIPM SI brochure).
"""
import re

__all__ = ["acceleration_in_g", "unit_note"]

G0_M_S2 = 9.80665
ACCELERATION_SI = ("m/s2", "m/sec2", "m/s/s", "ms-2")
SPEED_UNITS = ("rpm", "1/min", "r/min", "rev/min", "min-1")  # no acceleration, and nobody takes it for one
MAX_NAMES = 3  # in a note


def _plain(unit: str) -> str:
    return re.sub(r"\s|\^|\*\*", "", unit).replace("²", "2").lower()


def acceleration_in_g(unit: str) -> tuple[str, float]:
    """Unit to show and the number to divide the samples by; every unit but m/s^2 stays as the file has it."""
    if _plain(unit) in ACCELERATION_SI:
        return "g", G0_M_S2
    return "g" if _plain(unit) == "g" else unit, 1.0


def unit_note(units: dict[str, str]) -> str:
    """Sentences for the user on `units` (channel name: unit in the file, "" if none) that are not simply g."""
    def listed(names: list[str]) -> str:
        more = len(names) - MAX_NAMES
        return ", ".join(names[:MAX_NAMES]) + (f" and {more} more" if more > 0 else "")

    changed = [name for name, unit in units.items() if _plain(unit) in ACCELERATION_SI]
    missing = [name for name, unit in units.items() if not unit.strip()]
    other = [f"{name} ({unit})" for name, unit in units.items()
             if name not in changed + missing and _plain(unit) not in ("g", *SPEED_UNITS)]
    return " ".join(sentence for names, sentence in (
        (changed, f"Changed from m/s² to g: {listed(changed)}."),
        (missing, f"The file gives no unit for {listed(missing)}: the axes say g."),
        (other, f"Not in g, although the axes say so: {listed(other)}."),
    ) if names)
