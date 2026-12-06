"""Deterministic unit normalization and parameter-semantic guards using Pint."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import pint

_UREG = pint.UnitRegistry()
# Define refrigeration ton and standard electrical aliases cleanly
try:
    _UREG.define("ton_refrigeration = 3.5168528421 * kilowatt = TR = tons_refrigeration")
except pint.errors.RedefinitionError:
    pass

_UNIT_ALIASES: dict[str, str] = {
    "v": "volt",
    "vdc": "volt",
    "vac": "volt",
    "kv": "kilovolt",
    "kvrms": "kilovolt",
    "a": "ampere",
    "amps": "ampere",
    "ka": "kiloampere",
    "kaic": "kiloampere",
    "kva": "kilovolt * ampere",
    "mva": "megavolt * ampere",
    "kw": "kilowatt",
    "mw": "megawatt",
    "kwth": "kilowatt",
    "w": "watt",
    "hz": "hertz",
    "c": "degC",
    "degc": "degC",
    "°c": "degC",
    "f": "degF",
    "degf": "degF",
    "°f": "degF",
    "min": "minute",
    "mins": "minute",
    "hr": "hour",
    "hrs": "hour",
    "h": "hour",
    "s": "second",
    "sec": "second",
    "cycles": "count",
    "cycle": "count",
    "ton": "ton_refrigeration",
    "tons": "ton_refrigeration",
    "tr": "ton_refrigeration",
    "pa": "pascal",
    "kpa": "kilopascal",
    "dba": "dimensionless",
    "%": "percent",
    "percent": "percent",
    "ohm": "ohm",
    "mohm": "milliohm",
}

CANONICAL_TARGET_UNITS: dict[str, str] = {
    "short_circuit_current_rating": "ampere",
    "interrupting_rating": "ampere",
    "short_time_withstand_rating": "ampere",
    "continuous_current": "ampere",
    "nominal_voltage": "volt",
    "max_design_voltage": "volt",
    "transformer_capacity": "kilovolt * ampere",
    "ups_capacity": "kilowatt",
    "generator_prime_power": "kilowatt",
    "cooling_capacity": "kilowatt",
    "battery_runtime": "minute",
    "fuel_autonomy": "hour",
    "acoustic_level": "dimensionless",
    "thd_input": "percent",
    "efficiency": "percent",
    "ambient_temperature": "degC",
    "static_pressure": "pascal",
    "frequency": "hertz",
}


@dataclass(frozen=True)
class NormalizedQuantity:
    """Result of normalizing a numerical measurement."""

    value: float
    unit: str
    canonical_value: float
    canonical_unit: str


def _resolve_unit_expr(unit_str: str) -> str:
    cleaned = unit_str.strip().lower().replace("rms", "").replace("symmetrical", "").replace("sym.", "").strip()
    if cleaned in _UNIT_ALIASES:
        return _UNIT_ALIASES[cleaned]
    return unit_str.strip()


@lru_cache(maxsize=512)
def _cached_unit(expr: str) -> Any:
    return _UREG.Unit(expr)


@lru_cache(maxsize=4096)
def _cached_convert(value: float, unit: str, parameter: str) -> NormalizedQuantity | None:
    expr = _resolve_unit_expr(unit)
    try:
        qty = _UREG.Quantity(value, _cached_unit(expr))
    except Exception:
        return None

    target_unit = CANONICAL_TARGET_UNITS.get(parameter, "")
    if target_unit:
        try:
            converted = qty.to(_cached_unit(target_unit))
            return NormalizedQuantity(
                value=value,
                unit=unit,
                canonical_value=round(float(converted.magnitude), 6),
                canonical_unit=target_unit,
            )
        except Exception:
            pass

    try:
        if qty.check("[current]"):
            converted = qty.to(_cached_unit("ampere"))
            return NormalizedQuantity(value, unit, round(float(converted.magnitude), 6), "ampere")
        if qty.check("[voltage]") or expr in {"volt", "kilovolt"}:
            converted = qty.to(_cached_unit("volt"))
            return NormalizedQuantity(value, unit, round(float(converted.magnitude), 6), "volt")
        if qty.check("[power]"):
            converted = qty.to(_cached_unit("kilowatt"))
            return NormalizedQuantity(value, unit, round(float(converted.magnitude), 6), "kilowatt")
        if qty.check("[time]"):
            converted = qty.to(_cached_unit("minute"))
            return NormalizedQuantity(value, unit, round(float(converted.magnitude), 6), "minute")
    except Exception:
        pass

    return NormalizedQuantity(
        value=value,
        unit=unit,
        canonical_value=round(float(qty.magnitude), 6),
        canonical_unit=str(qty.units),
    )


def normalize_quantity(value: float, unit: str | None, parameter: str | None = None) -> NormalizedQuantity | None:
    """Convert a numeric value + unit to its canonical unit for comparison.

    Returns None if value is non-finite or unit conversion fails.
    """
    if not math.isfinite(value):
        return None
    if not unit:
        return NormalizedQuantity(value=value, unit="", canonical_value=value, canonical_unit="")
    return _cached_convert(float(value), unit, parameter or "")


def quantities_equivalent(
    val_a: float,
    unit_a: str | None,
    val_b: float,
    unit_b: str | None,
    parameter: str | None = None,
    rel_tol: float = 1e-4,
) -> bool:
    """Check whether two measurements represent the same physical quantity."""
    norm_a = normalize_quantity(val_a, unit_a, parameter)
    norm_b = normalize_quantity(val_b, unit_b, parameter)
    if norm_a is None or norm_b is None:
        return False
    if norm_a.canonical_unit != norm_b.canonical_unit:
        return False
    return math.isclose(norm_a.canonical_value, norm_b.canonical_value, rel_tol=rel_tol, abs_tol=1e-6)


# Canonical NEMA enclosure compatibility hierarchy (strict subset of protected environments)
NEMA_COMPATIBILITY: dict[str, set[str]] = {
    "NEMA 1": {"NEMA 1", "NEMA 12", "NEMA 3R", "NEMA 4", "NEMA 4X"},
    "NEMA 12": {"NEMA 12", "NEMA 4", "NEMA 4X"},
    "NEMA 3R": {"NEMA 3R", "NEMA 4", "NEMA 4X"},
    "NEMA 4": {"NEMA 4", "NEMA 4X"},
    "NEMA 4X": {"NEMA 4X"},
}


def check_qualifiers_compatible(req_qualifiers: dict[str, Any], obs_qualifiers: dict[str, Any]) -> tuple[bool, str]:
    """Ensure rating qualifiers (e.g. test duration, standard, ambient temp) match before comparing."""
    if not req_qualifiers:
        return True, "No restrictive qualifiers on requirement."
    for key, req_val in req_qualifiers.items():
        if key not in obs_qualifiers:
            return False, f"Missing required qualifier '{key}' (expected '{req_val}') on equipment evidence."
        obs_val = obs_qualifiers[key]
        if str(obs_val).strip().lower() != str(req_val).strip().lower():
            return False, f"Qualifier mismatch for '{key}': required '{req_val}', observed '{obs_val}'."
    return True, "All qualifiers match."


def evaluate_numeric_operator(
    observed_canonical: float,
    operator: str,
    required_canonical: float,
    rel_tol: float = 1e-4,
) -> bool | None:
    """Deterministically evaluate a numerical requirement operator."""
    if not (math.isfinite(observed_canonical) and math.isfinite(required_canonical)):
        return None
    if operator == ">=":
        return observed_canonical >= required_canonical * (1.0 - rel_tol)
    if operator == "<=":
        return observed_canonical <= required_canonical * (1.0 + rel_tol)
    if operator == "==":
        return math.isclose(observed_canonical, required_canonical, rel_tol=rel_tol, abs_tol=1e-6)
    if operator == "!=":
        return not math.isclose(observed_canonical, required_canonical, rel_tol=rel_tol, abs_tol=1e-6)
    return None


def extract_numbers_from_text(text: str) -> list[float]:
    """Extract finite numbers from text for independent quote consistency checks."""
    nums: list[float] = []
    for match in re.findall(r"(?<![A-Za-z])[-+]?\d+(?:,\d{3})*(?:\.\d+)?", text):
        try:
            val = float(match.replace(",", ""))
            if math.isfinite(val):
                nums.append(val)
        except ValueError:
            continue
    return nums
