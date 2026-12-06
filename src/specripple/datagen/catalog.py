"""Domain catalog, synthetic vendor pool, and 5 independent document template families."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ParameterSpec:
    """Canonical definition of an engineering parameter and its valid phrasing templates."""

    parameter: str
    rating_semantic: str
    display_name: str
    operator: str
    base_unit: str
    alt_unit: str | None
    scale_to_alt: float
    categories: tuple[str, ...]
    qualifiers: dict[str, Any]


PRIMARY_ELECTRICAL_PARAMS: list[ParameterSpec] = [
    ParameterSpec(
        parameter="short_circuit_current_rating",
        rating_semantic="assembly_sccr",
        display_name="Short-Circuit Current Rating (SCCR)",
        operator=">=",
        base_unit="kA",
        alt_unit="A",
        scale_to_alt=1000.0,
        categories=("switchgear", "distribution"),
        qualifiers={"standard": "UL 1558"},
    ),
    ParameterSpec(
        parameter="interrupting_rating",
        rating_semantic="device_interrupting_capacity",
        display_name="Breaker Interrupting Rating (AIC)",
        operator=">=",
        base_unit="kA",
        alt_unit="kAIC",
        scale_to_alt=1.0,
        categories=("circuit_breakers", "switchgear"),
        qualifiers={"standard": "IEEE C37.20.1"},
    ),
    ParameterSpec(
        parameter="short_time_withstand_rating",
        rating_semantic="bus_short_time_withstand_30cycle",
        display_name="Bus Short-Time Withstand Rating (30-Cycle)",
        operator=">=",
        base_unit="kA",
        alt_unit="A",
        scale_to_alt=1000.0,
        categories=("switchgear",),
        qualifiers={"duration_cycles": 30, "standard": "IEEE C37.20.1"},
    ),
    ParameterSpec(
        parameter="nominal_voltage",
        rating_semantic="nominal_system_voltage",
        display_name="Nominal System Voltage",
        operator="==",
        base_unit="V",
        alt_unit="kV",
        scale_to_alt=0.001,
        categories=("switchgear", "transformers", "circuit_breakers", "distribution"),
        qualifiers={},
    ),
    ParameterSpec(
        parameter="continuous_current",
        rating_semantic="continuous_bus_ampacity",
        display_name="Continuous Bus Current Rating",
        operator=">=",
        base_unit="A",
        alt_unit="kA",
        scale_to_alt=0.001,
        categories=("switchgear", "distribution", "circuit_breakers"),
        qualifiers={},
    ),
    ParameterSpec(
        parameter="transformer_capacity",
        rating_semantic="transformer_kva_rating",
        display_name="Transformer Continuous kVA Rating",
        operator=">=",
        base_unit="kVA",
        alt_unit="MVA",
        scale_to_alt=0.001,
        categories=("transformers",),
        qualifiers={},
    ),
    ParameterSpec(
        parameter="power_quality_metering",
        rating_semantic="obligation_flag",
        display_name="Integrated Power Quality & Modbus TCP Metering",
        operator="required",
        base_unit="",
        alt_unit=None,
        scale_to_alt=1.0,
        categories=("switchgear", "distribution"),
        qualifiers={},
    ),
    ParameterSpec(
        parameter="enclosure_nema_type",
        rating_semantic="categorical_enclosure",
        display_name="Enclosure NEMA Protection Class",
        operator="in",
        base_unit="",
        alt_unit=None,
        scale_to_alt=1.0,
        categories=("switchgear", "transformers", "distribution"),
        qualifiers={},
    ),
]

GENERALIZATION_MEP_PARAMS: list[ParameterSpec] = [
    ParameterSpec(
        parameter="ups_capacity",
        rating_semantic="ups_continuous_kw",
        display_name="UPS Continuous Output Capacity",
        operator=">=",
        base_unit="kW",
        alt_unit="MW",
        scale_to_alt=0.001,
        categories=("ups_systems",),
        qualifiers={},
    ),
    ParameterSpec(
        parameter="battery_runtime",
        rating_semantic="ups_battery_runtime",
        display_name="Full-Load Battery Autonomy",
        operator=">=",
        base_unit="min",
        alt_unit="hr",
        scale_to_alt=1.0 / 60.0,
        categories=("ups_systems",),
        qualifiers={},
    ),
    ParameterSpec(
        parameter="generator_prime_power",
        rating_semantic="generator_kw_rating",
        display_name="Standby Generator Electrical Rating",
        operator=">=",
        base_unit="kW",
        alt_unit="MW",
        scale_to_alt=0.001,
        categories=("generators",),
        qualifiers={},
    ),
    ParameterSpec(
        parameter="fuel_autonomy",
        rating_semantic="generator_fuel_hours",
        display_name="On-Site Fuel Tank Autonomy",
        operator=">=",
        base_unit="hr",
        alt_unit="min",
        scale_to_alt=60.0,
        categories=("generators",),
        qualifiers={},
    ),
    ParameterSpec(
        parameter="cooling_capacity",
        rating_semantic="chiller_cooling_capacity",
        display_name="Net Sensible Cooling Capacity",
        operator=">=",
        base_unit="tons",
        alt_unit="kW",
        scale_to_alt=3.51685,
        categories=("chillers", "crah_units"),
        qualifiers={},
    ),
    ParameterSpec(
        parameter="ambient_temperature",
        rating_semantic="operating_ambient_temp",
        display_name="Maximum Operating Ambient Temperature",
        operator=">=",
        base_unit="degC",
        alt_unit="degF",
        scale_to_alt=1.0,  # handled explicitly for C<->F
        categories=("ups_systems", "generators", "chillers", "crah_units"),
        qualifiers={},
    ),
]

SYNTHETIC_VENDORS: list[str] = [
    "SynthVolt Power Systems (Synthetic)",
    "ApexGrid Electrical Mfg (Synthetic)",
    "Meridian Switchgear Co (Synthetic)",
    "Cascadia Breaker Works (Synthetic)",
    "Kestrel Critical Power (Synthetic)",
    "Northstar Thermal & Power (Synthetic)",
    "Helios Busway Corp (Synthetic)",
    "Vanguard Substation Supply (Synthetic)",
]

# Held-in vs Held-out document template families to prevent template leakage
DEV_TEMPLATE_FAMILIES = ("family_ufgs_tabular", "family_csi_narrative", "family_engineer_memo")
TEST_A_TEMPLATE_FAMILY = "family_heldout_modular"
TEST_B_TEMPLATE_FAMILY = "family_mep_generalization"


def format_clause_sentence(
    family: str,
    clause_num: str,
    spec: ParameterSpec,
    value_str: str,
    unit_str: str,
    operator: str,
    editorial_variant: int = 0,
    condition_text: str = "",
) -> str:
    """Render a realistic engineering requirement clause in the specified template family."""
    cond_prefix = f"{condition_text}, " if condition_text else ""
    qual_note = ""
    if "duration_cycles" in spec.qualifiers:
        qual_note = f" for {spec.qualifiers['duration_cycles']} cycles"
    if "standard" in spec.qualifiers:
        qual_note += f" tested per {spec.qualifiers['standard']}"

    op_phrase = {
        ">=": "shall be not less than",
        "<=": "shall not exceed",
        "==": "shall be",
        "in": "shall conform to",
        "required": "shall be mandatory",
        "optional": "is optional",
    }.get(operator, "shall meet")

    if family == "family_ufgs_tabular":
        if operator in ("required", "optional"):
            state = "MANDATORY (Required)" if operator == "required" else "OPTIONAL (Not Required)"
            return f"{clause_num} {spec.display_name}: {cond_prefix}{state} for all specified assemblies."
        return (
            f"{clause_num} {spec.display_name}: {cond_prefix}Equipment {op_phrase} "
            f"{value_str} {unit_str}{qual_note}.".replace("  ", " ")
        )

    if family == "family_csi_narrative":
        if operator in ("required", "optional"):
            verb = "must include integrated" if operator == "required" else "may optionally omit"
            return (
                f"Section {clause_num} - {spec.display_name}: {cond_prefix}"
                f"Furnished units {verb} {spec.display_name.lower()}."
            )
        if editorial_variant % 2 == 1:
            if operator == ">=":
                return (
                    f"Section {clause_num} ({spec.display_name}): {cond_prefix}"
                    f"Provide assemblies rated at a minimum of {value_str} {unit_str}{qual_note} "
                    "under full operational load."
                )
            return (
                f"Section {clause_num} ({spec.display_name}): {cond_prefix}"
                f"Rated performance {op_phrase} {value_str} {unit_str}{qual_note}."
            )
        return (
            f"Section {clause_num} - {spec.display_name}: {cond_prefix}The furnished equipment {op_phrase} "
            f"{value_str} {unit_str}{qual_note}."
        )

    if family == "family_engineer_memo":
        if operator in ("required", "optional"):
            req_word = "REQUIRED" if operator == "required" else "OPTIONAL"
            return f"[{clause_num}] {spec.display_name} -> Obligation: {req_word}."
        sym = {"==": "=", ">=": ">=", "<=": "<=", "in": "IN"}.get(operator, ">=")
        return f"[{clause_num}] {spec.display_name}: {cond_prefix}Required {sym} {value_str} {unit_str}{qual_note}."

    if family == "family_heldout_modular":
        # Unseen wording & structure exclusively for Test A generalization
        if operator in ("required", "optional"):
            flag = "mandatory inclusion" if operator == "required" else "discretionary provision"
            return f"Clause {clause_num} | {spec.display_name} :: Designated as {flag} across scope."
        if operator == ">=":
            phrase = "minimum threshold of"
        elif operator == "==":
            phrase = "nominal target of"
        else:
            phrase = "specification class"
        return (
            f"Clause {clause_num} | {spec.display_name} :: {cond_prefix}Assemblies shall verify a "
            f"{phrase} {value_str} {unit_str}{qual_note}."
        )

    # family_mep_generalization (Test B)
    if operator in ("required", "optional"):
        status = "Mandatory" if operator == "required" else "Optional"
        return f"MEP-{clause_num} {spec.display_name}: {status}."
    return (
        f"MEP-{clause_num} {spec.display_name}: {cond_prefix}Specified rating {op_phrase} "
        f"{value_str} {unit_str}{qual_note}."
    )
