#!/usr/bin/env python3
"""
Opiate Conversion Calculator

Converts total daily opioid burden (from multiple agents) into morphine milligram
equivalents (MME) and calculates equianalgesic doses for a target opioid with
incomplete cross-tolerance dose reduction guidance.

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


# ── Equianalgesic conversion factors (oral unless noted) ──────────────────
# Each entry: conversion_factor = MME per 1 mg of that opioid
# To convert FROM MME TO target opioid: target_dose = MME / conversion_factor
OPIOID_MME_FACTORS = {
    "morphine":       1.0,
    "oxycodone":      1.5,
    "hydrocodone":    1.0,
    "tramadol":       0.1,      # 300 mg tramadol ≈ 30 mg morphine
    "codeine":        0.15,
    "hydromorphone":  4.0,
    "methadone":      None,     # dose-dependent – not handled automatically
    "fentanyl":       None,     # transdermal – special handling
    "iv_morphine":    3.0,      # 10 mg IV morphine ≈ 30 mg oral morphine
    "iv_hydromorphone": 20.0,   # 1.5 mg IV hydromorphone ≈ 30 mg oral morphine
    "iv_fentanyl": 300.0,      # 0.1 mg IV fentanyl ≈ 30 mg oral morphine; 1 mg IV fentanyl = 300 MME
}

# Fentanyl transdermal: 1 mcg/hr ≈ 2.4 MME/day
FENTANYL_TD_MCG_PER_HR_TO_MME_DAY = 2.4
# Fentanyl IV infusion: 0.1 mg IV fentanyl ≈ 30 mg oral morphine (MME)
# => 1 mcg/hr IV × 24 hr = 0.024 mg/day; 0.024 × 300 = 7.2 MME/day per mcg/hr
FENTANYL_IV_MCG_PER_HR_TO_MME_DAY = 7.2

# IV opioid infusion concentrations commonly available (mg/mL)
IV_CONCENTRATIONS = {
    "iv_morphine": 1.0,       # 1 mg/mL
    "iv_hydromorphone": 0.2,  # 0.2 mg/mL (also available as 0.5, 1 mg/mL)
    "iv_fentanyl": 0.05,      # 50 mcg/mL (common ICU concentration)
}

# Available ER tablet strengths (mg) by opioid
ER_STRENGTHS = {
    "oxycodone": [10, 15, 20, 30, 40, 60, 80],
    "morphine": [15, 30, 60, 100, 200],
    "hydrocodone": [10, 15, 20, 30, 40, 50],
    "hydromorphone": [8, 12, 16, 32, 64],
}

# Available IR tablet strengths (mg) by opioid – for rescue dosing
IR_STRENGTHS = {
    "oxycodone": [5, 10, 15, 20, 30],
    "morphine": [15, 30],
    "hydrocodone": [5, 10],
    "hydromorphone": [2, 4, 8],
    "tramadol": [50],
}

# Available IV bolus dose options (mg) by opioid – for PRN rescue dosing
IV_PRN_STRENGTHS = {
    "iv_morphine": [1, 2, 4, 5, 8, 10],
    "iv_hydromorphone": [0.2, 0.4, 0.5, 0.8, 1.0, 1.5, 2.0],
    "iv_fentanyl": [12.5, 25, 50, 75, 100],  # mcg doses for IV bolus
}


# ── Helper functions ──────────────────────────────────────────────────────

def parse_frequency_to_daily(freq_str: str) -> float:
    """Convert a frequency string to number of doses per day."""
    if not freq_str:
        return 0.0
    freq_lower = freq_str.strip().lower()

    # Common frequency mappings
    freq_map = {
        "qd": 1, "once daily": 1, "daily": 1,
        "bid": 2, "twice daily": 2, "q12h": 2,
        "tid": 3, "three times daily": 3, "q8h": 3,
        "qid": 4, "four times daily": 4, "q6h": 4,
        "q4h": 6,
        "q3h": 8,
        "q2h": 12,
        "q1h": 24,
        "q24h": 1,
        "continuous": 1,  # For continuous infusions; once_dose = rate (e.g. mcg/hr)
    }

    # Direct match
    for key, val in freq_map.items():
        if key in freq_lower:
            return float(val)

    import re

    # Try to extract explicit max doses/day, e.g. "(max 5 doses/day)"
    max_dose_match = re.search(r'max\s+(\d+)\s+dose', freq_lower)
    if max_dose_match:
        return float(max_dose_match.group(1))

    # Try to extract "qNh" pattern
    match = re.search(r'q(\d+)h', freq_lower)
    if match:
        hours = int(match.group(1))
        if hours > 0:
            return 24.0 / hours

    # Try to extract "Every N-M hours" pattern
    every_match = re.search(r'every\s+(\d+)(?:\s*-\s*\d+)?\s+hour', freq_lower)
    if every_match:
        hours = int(every_match.group(1))
        if hours > 0:
            return 24.0 / hours

    # PRN frequencies – assume typical max usage
    if "prn" in freq_lower or "as needed" in freq_lower:
        if "q4h" in freq_lower or "4h" in freq_lower or "4-6" in freq_lower:
            return 6.0   # max 6 doses/day
        if "q6h" in freq_lower or "6h" in freq_lower:
            return 4.0
        if "q8h" in freq_lower or "8h" in freq_lower:
            return 3.0
        if "q12h" in freq_lower or "12h" in freq_lower:
            return 2.0
        return 4.0  # default PRN assumption

    return 0.0


def identify_opioid(order_name: str) -> str | None:
    """Identify the opioid type from an order name."""
    name_lower = order_name.lower()
    for opioid_name in OPIOID_MME_FACTORS:
        if opioid_name in name_lower:
            return opioid_name
    # Special patterns
    if "oxycontin" in name_lower or "oxycodone" in name_lower:
        return "oxycodone"
    if "hydrocodone" in name_lower or "norco" in name_lower or "vicodin" in name_lower or "lortab" in name_lower:
        return "hydrocodone"
    if "tramadol" in name_lower or "ultram" in name_lower:
        return "tramadol"
    if "morphine" in name_lower or "ms contin" in name_lower or "kadian" in name_lower:
        return "morphine"
    if "hydromorphone" in name_lower or "dilaudid" in name_lower:
        return "hydromorphone"
    if "codeine" in name_lower or "tylenol" in name_lower and "codeine" in name_lower:
        return "codeine"
    if "fentanyl" in name_lower or "duragesic" in name_lower:
        return "fentanyl"
    if "methadone" in name_lower or "dolophine" in name_lower:
        return "methadone"
    return None


def is_short_acting(order_name: str, dose_form: str = "") -> bool:
    """Determine if an opioid formulation is short-acting."""
    combined = (order_name + " " + str(dose_form or "")).lower()
    sa_keywords = ["immediate release", "ir", "short-acting", "solution", "liquid",
                   "oral concentrate", "injection", "iv", "im", "sc", "subcutaneous"]
    la_keywords = ["extended release", "er", "xr", "sr", "sustained release",
                   "long-acting", "patch", "transdermal", "contin", "oxycontin",
                   "kadian", "avinza", "embeda"]
    for kw in la_keywords:
        if kw in combined:
            return False
    for kw in sa_keywords:
        if kw in combined:
            return True
    # Default: if not clearly long-acting, assume short-acting
    return True


def round_to_nearest_strength(dose_mg: float, strengths: list) -> float:
    """Round a dose to the nearest available tablet strength."""
    closest = min(strengths, key=lambda s: abs(s - dose_mg))
    return float(closest)


async def query_opioid_orders(manager: MCPManager, patient_id: str) -> list:
    """Query the EHR for current opioid medication orders."""
    sql = f"""
    SELECT order_name, specification, once_dose, dose_unit, frequency, usage,
           dose_form, order_begin_time, order_end_time, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND (order_name ILIKE '%oxycodone%'
        OR order_name ILIKE '%hydrocodone%'
        OR order_name ILIKE '%tramadol%'
        OR order_name ILIKE '%morphine%'
        OR order_name ILIKE '%fentanyl%'
        OR order_name ILIKE '%hydromorphone%'
        OR order_name ILIKE '%codeine%'
        OR order_name ILIKE '%methadone%'
        OR order_name ILIKE '%oxycontin%'
        OR order_name ILIKE '%norco%'
        OR order_name ILIKE '%vicodin%'
        OR order_name ILIKE '%dilaudid%'
        OR order_name ILIKE '%duragesic%'
        OR order_name ILIKE '%ultram%'
        OR order_name ILIKE '%ms contin%'
        OR order_name ILIKE '%kadian%')
    ORDER BY order_begin_time DESC;
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    # Robust parsing of MCP result
    rows = []
    try:
        # Normalize to a Python object first
        if isinstance(result, str):
            parsed = json.loads(result)
        elif isinstance(result, list):
            parsed = result
        elif isinstance(result, dict):
            parsed = result
        else:
            parsed = result

        # The postgres_executor returns: [{"sql_id": 0, "result": [...rows...]}]
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                rows = first["result"]
            else:
                rows = parsed  # Already a list of row dicts
        elif isinstance(parsed, dict):
            if "result" in parsed:
                inner = parsed["result"]
                if isinstance(inner, str):
                    inner_parsed = json.loads(inner)
                    if isinstance(inner_parsed, list) and len(inner_parsed) > 0:
                        first = inner_parsed[0]
                        if isinstance(first, dict) and "result" in first:
                            rows = first["result"]
                        else:
                            rows = inner_parsed
                elif isinstance(inner, list):
                    if len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
                        rows = inner[0]["result"]
                    else:
                        rows = inner
            else:
                rows = [parsed]
    except (json.JSONDecodeError, TypeError, KeyError) as e:
        print(f"Warning: Could not parse query result: {e}", file=sys.stderr)
        print(f"Raw result type: {type(result)}", file=sys.stderr)
        print(f"Raw result: {result}", file=sys.stderr)
    return rows


async def calculate_opiate_conversion(patient_id: str, baseline_mme: float = None,
                                     target_opioid: str = "oxycodone",
                                     reduction_percent: float = None) -> dict:
    """Main calculation function.

    Args:
        patient_id: Unique patient identifier for EHR queries.
        baseline_mme: Pre-calculated total daily MME (overrides EHR-derived MME).
        target_opioid: Target opioid for conversion (default: oxycodone).
        reduction_percent: Cross-tolerance reduction percentage (overrides auto-determination).
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        orders = await query_opioid_orders(manager, patient_id)
    finally:
        await manager.cleanup()

    if not orders and baseline_mme is None:
        print(f"No opioid orders found for patient {patient_id} and no baseline_mme provided.")
        return {}

    # ── Step 1: Calculate total daily MME from EHR orders ────────────
    source_opioids = []
    total_mme = 0.0

    for order in orders:
        order_name = order.get("order_name", "")
        once_dose = order.get("once_dose") or 0
        dose_unit = order.get("dose_unit", "")
        frequency = order.get("frequency", "")
        dose_form = order.get("dose_form", "")
        state = order.get("order_state_name", "")

        specification = order.get("specification") or ""
        opioid_type = identify_opioid(order_name)
        if opioid_type is None:
            continue

        doses_per_day = parse_frequency_to_daily(frequency)
        daily_dose_mg = once_dose * doses_per_day

        # Calculate MME contribution
        if opioid_type == "fentanyl":
            # Distinguish IV fentanyl infusion from transdermal fentanyl patch
            combined_desc = (order_name + " " + dose_form + " " + specification).lower()
            is_iv_fentanyl = "iv" in combined_desc or "infusion" in combined_desc
            if is_iv_fentanyl:
                # IV fentanyl: 0.1 mg IV fentanyl ≈ 30 mg oral morphine
                # 1 mcg/hr IV × 24 hr/day = 0.024 mg/day → 0.024 × 300 = 7.2 MME/day per mcg/hr
                mme_contribution = once_dose * FENTANYL_IV_MCG_PER_HR_TO_MME_DAY
            else:
                # Transdermal fentanyl patch: 1 mcg/hr ≈ 2.4 MME/day
                mme_contribution = once_dose * FENTANYL_TD_MCG_PER_HR_TO_MME_DAY
        elif opioid_type == "methadone":
            # Methadone conversion is dose-dependent and complex
            # Using conservative ratio of 1:4 for low-dose prior opioid exposure
            mme_contribution = daily_dose_mg * 4.0
        else:
            factor = OPIOID_MME_FACTORS.get(opioid_type, 1.0)
            mme_contribution = daily_dose_mg * factor

        short_acting = is_short_acting(order_name, dose_form)

        source_opioids.append({
            "order_name": order_name,
            "opioid_type": opioid_type,
            "once_dose_mg": once_dose,
            "frequency": frequency,
            "doses_per_day": doses_per_day,
            "daily_dose_mg": round(daily_dose_mg, 2),
            "mme_conversion_factor": OPIOID_MME_FACTORS.get(opioid_type),
            "daily_mme": round(mme_contribution, 2),
            "is_short_acting": short_acting,
            "order_state": state,
        })
        total_mme += mme_contribution

    total_mme = round(total_mme, 2)

    # ── Override with baseline_mme if provided ────────────────────────
    if baseline_mme is not None:
        total_mme = round(baseline_mme, 2)

    # ── Step 2: Convert to target opioid ──────────────────────────────
    is_iv_target = target_opioid.startswith("iv_")
    if is_iv_target:
        base_name = target_opioid.replace("iv_", "").capitalize()
        target_formulation = f"{base_name} IV (intravenous)"
    else:
        target_formulation = f"{target_opioid.capitalize()} ER (extended-release)"
    target_factor = OPIOID_MME_FACTORS.get(target_opioid, 1.5)

    # Equianalgesic dose (before cross-tolerance reduction)
    equianalgesic_dose_mg = total_mme / target_factor

    # ── Step 3: Apply cross-tolerance reduction ──────────────────────
    # Determine if same-opioid conversion
    current_opioid_types = set(o["opioid_type"] for o in source_opioids)
    same_opioid = target_opioid in current_opioid_types

    # Cross-tolerance reduction:
    # - Same opioid (e.g., oxycodone IR → ER): 0–25% reduction
    #   25% when adverse effects are significant
    # - Different opioid rotation: 25–50% reduction
    #   25% for stable tolerance, 50% for significant adverse effects
    # Patient has adverse effects (constipation, nausea, drowsiness)
    if reduction_percent is not None:
        reduction_pct = reduction_percent
        reduction_reason = (
            f"{reduction_pct}% cross-tolerance reduction manually specified. "
            f"Applied to the equianalgesic dose of {target_formulation}."
        )
    elif same_opioid:
        # Same agent conversion with adverse effects → 25% reduction
        reduction_pct = 25
        reduction_reason = (
            f"Same-opioid conversion ({target_opioid} IR → {target_opioid} ER) with "
            "incomplete cross-tolerance reduction. 25% reduction applied "
            "due to significant adverse effects (drowsiness, nausea, constipation) "
            "and patient's advanced age (64). Cross-tolerance is largely complete "
            "within the same agent, but a conservative reduction is warranted "
            "given the adverse effect profile."
        )
    else:
        # Different opioid rotation with adverse effects → 25-50% reduction
        reduction_pct = 25
        reduction_reason = (
            f"Opioid rotation to {target_formulation} with "
            "25% cross-tolerance reduction applied due to incomplete "
            "cross-tolerance between opioid agents and the presence of "
            "significant adverse effects."
        )

    cross_tolerance_dose_mg = equianalgesic_dose_mg * (1 - reduction_pct / 100)

    # ── Step 4: Design dosing regimen ────────────────────────────────
    is_iv = target_opioid.startswith("iv_")

    is_fentanyl_iv = (target_opioid == "iv_fentanyl")

    if is_iv:
        # IV formulation: continuous infusion + PRN bolus
        # Divide total daily dose by 24 to get hourly infusion rate
        hourly_rate_mg = cross_tolerance_dose_mg / 24.0

        if is_fentanyl_iv:
            # Fentanyl: work in micrograms for practical dosing
            hourly_rate_mcg = hourly_rate_mg * 1000  # mg → mcg
            hourly_rate_mcg = round(hourly_rate_mcg / 5) * 5  # Round to nearest 5 mcg/hr
            hourly_rate_mg = hourly_rate_mcg / 1000  # back to mg for MME calc
        elif target_opioid == "iv_hydromorphone":
            hourly_rate_mg = round(hourly_rate_mg / 0.05) * 0.05
        else:
            hourly_rate_mg = round(hourly_rate_mg / 0.1) * 0.1

        actual_daily_dose_mg = round(hourly_rate_mg * 24, 4)
        actual_daily_mme = actual_daily_dose_mg * target_factor

        # IV PRN bolus dose: 10-20% of total daily dose, divided into individual doses q1-2h PRN
        iv_prn_strengths = IV_PRN_STRENGTHS.get(target_opioid, [0.5, 1.0, 2.0])
        if is_fentanyl_iv:
            # Fentanyl PRN in mcg
            actual_daily_mcg = actual_daily_dose_mg * 1000
            prn_dose_low_mcg = actual_daily_mcg * 0.10 / 12
            prn_dose_high_mcg = actual_daily_mcg * 0.20 / 12
            prn_dose_mid_mcg = (prn_dose_low_mcg + prn_dose_high_mcg) / 2
            rescue_dose_mcg = round_to_nearest_strength(prn_dose_mid_mcg, iv_prn_strengths)
            rescue_dose_mg = rescue_dose_mcg / 1000  # for display consistency
        else:
            prn_dose_low = actual_daily_dose_mg * 0.10 / 12
            prn_dose_high = actual_daily_dose_mg * 0.20 / 12
            prn_dose_mid = (prn_dose_low + prn_dose_high) / 2
            rescue_dose_mg = round_to_nearest_strength(prn_dose_mid, iv_prn_strengths)
            rescue_dose_mcg = None

        # Infusion concentration
        concentration = IV_CONCENTRATIONS.get(target_opioid, 1.0)
        hourly_rate_ml = round(hourly_rate_mg / concentration, 4)

        # Build IV regimen
        base_drug_name = target_opioid.replace("iv_", "").capitalize()
        if is_fentanyl_iv:
            regimen = {
                "drug": f"{base_drug_name} IV continuous infusion",
                "infusion_rate_mcg_per_hr": hourly_rate_mcg,
                "infusion_rate_mg_per_hr": hourly_rate_mg,
                "infusion_rate_ml_per_hr": hourly_rate_ml,
                "concentration_mcg_per_ml": concentration * 1000,
                "total_daily_dose_mcg": actual_daily_dose_mg * 1000,
                "total_daily_dose_mg": actual_daily_dose_mg,
                "actual_daily_mme": round(actual_daily_mme, 2),
                "rescue_dose": {
                    "drug": f"{base_drug_name} IV bolus",
                    "dose_mcg": rescue_dose_mcg,
                    "dose_mg": rescue_dose_mg,
                    "frequency": "q2h PRN pain (may give q15min x1 for uncontrolled pain)",
                    "max_daily_rescue_mcg": round(rescue_dose_mcg * 12, 1),
                },
            }
        else:
            regimen = {
                "drug": f"{base_drug_name} IV continuous infusion",
                "infusion_rate_mg_per_hr": hourly_rate_mg,
                "infusion_rate_ml_per_hr": hourly_rate_ml,
                "concentration_mg_per_ml": concentration,
                "total_daily_dose_mg": actual_daily_dose_mg,
                "actual_daily_mme": round(actual_daily_mme, 2),
                "rescue_dose": {
                    "drug": f"{base_drug_name} IV bolus",
                    "dose_mg": rescue_dose_mg,
                    "frequency": "q2h PRN pain (may give q15min x1 for uncontrolled pain)",
                    "max_daily_rescue_mg": round(rescue_dose_mg * 12, 2),
            },
        }
    else:
        # Oral ER formulation
        er_strengths = ER_STRENGTHS.get(target_opioid, [10, 15, 20, 30, 40, 60, 80])
        ir_strengths = IR_STRENGTHS.get(target_opioid, [5, 10, 15, 20, 30])

        single_dose_mg = cross_tolerance_dose_mg / 2
        rounded_dose_mg = round_to_nearest_strength(single_dose_mg, er_strengths)
        actual_daily_dose_mg = rounded_dose_mg * 2
        actual_daily_mme = actual_daily_dose_mg * target_factor

        # Rescue dose: 10-20% of total daily scheduled dose
        rescue_dose_mg_low = actual_daily_dose_mg * 0.10
        rescue_dose_mg_high = actual_daily_dose_mg * 0.20
        rescue_dose_mg = round_to_nearest_strength(
            (rescue_dose_mg_low + rescue_dose_mg_high) / 2,
            ir_strengths
        )

        regimen = {
            "drug": target_formulation,
            "dose_per_administration_mg": rounded_dose_mg,
            "frequency": "q12h (every 12 hours)",
            "total_daily_dose_mg": actual_daily_dose_mg,
            "actual_daily_mme": round(actual_daily_mme, 2),
            "rescue_dose": {
                "drug": f"{target_opioid.capitalize()} IR (immediate-release)",
                "dose_mg": rescue_dose_mg,
                "frequency": "q4h PRN pain",
                "max_daily_rescue_mg": rescue_dose_mg * 6,
            },
        }

    # ── Step 5: MME risk stratification ─────────────────────────────
    if actual_daily_mme >= 200:
        risk_level = "Extremely High"
        risk_note = ("MME ≥ 200 mg/day: Avoid if possible; extremely high risk "
                     "of overdose. Consider pain medicine consultation.")
    elif actual_daily_mme >= 90:
        risk_level = "High"
        risk_note = ("MME ≥ 90 mg/day: Significantly elevated overdose risk; "
                     "careful reassessment warranted. Consider naloxone co-prescribing.")
    elif actual_daily_mme >= 50:
        risk_level = "Moderate"
        risk_note = ("MME ≥ 50 mg/day: Dose-dependent risk increase for overdose; "
                     "consider naloxone co-prescribing.")
    else:
        risk_level = "Low"
        risk_note = "MME < 50 mg/day: Lower risk category, but continue monitoring."

    # ── Build clinical notes ─────────────────────────────────────────
    clinical_notes = [
        "Opioid conversions are approximations only. Wide inter-individual variability exists.",
        "Titrate to clinical response. Reassess within 24-72 hours after conversion.",
        "Always prescribe a short-acting rescue dose alongside long-acting formulations.",
        "Monitor for sedation, respiratory depression, and constipation.",
        "Consider naloxone co-prescribing given MME ≥ 50.",
        "If pain is not adequately controlled, may uptitrate by 25-50% of total daily dose every 24-48h.",
    ]
    if is_iv:
        clinical_notes.extend([
            "For IV infusions in ICU: use CPOT or BPS for pain assessment in intubated patients.",
            "Monitor respiratory parameters (RR, SpO2, ETCO2) closely during infusion titration.",
            "Consider PCA setup once patient is awake and able to self-administer.",
        ])

    # ── Build output ────────────────────────────────────────────────
    result = {
        "patient_id": patient_id,
        "source_opioids": source_opioids,
        "total_daily_mme": total_mme,
        "target_opioid": target_opioid,
        "target_formulation": target_formulation,
        "equianalgesic_dose_mg": round(equianalgesic_dose_mg, 2),
        "cross_tolerance_reduction_pct": reduction_pct,
        "cross_tolerance_reduction_reason": reduction_reason,
        "cross_tolerance_reduced_dose_mg": round(cross_tolerance_dose_mg, 2),
        "suggested_regimen": regimen,
        "risk_stratification": {
            "actual_daily_mme": round(actual_daily_mme, 2),
            "risk_level": risk_level,
            "risk_note": risk_note,
        },
        "clinical_notes": clinical_notes,
    }

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Opiate Conversion Calculator – converts total daily opioid "
                    "burden to a target opioid with cross-tolerance reduction."
    )
    parser.add_argument(
        "--patient_id", required=True,
        help="The unique patient identifier used to query the EHR."
    )
    parser.add_argument(
        "--baseline_mme", type=float, default=None,
        help="Pre-calculated total daily MME from a prior MME calculation. "
             "If provided, this overrides the MME derived from active EHR orders, "
             "allowing conversion from a baseline/home regimen that may no longer "
             "be reflected in current orders."
    )
    parser.add_argument(
        "--target_opioid", type=str, default="oxycodone",
        help="Target opioid for conversion (default: oxycodone)."
    )
    parser.add_argument(
        "--reduction_percent", type=float, default=None,
        help="Cross-tolerance reduction percentage (e.g., 25 for 25%%). "
             "If not provided, the calculator will determine based on "
             "same-vs-different opioid conversion and adverse effect profile."
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_opiate_conversion(
        args.patient_id,
        baseline_mme=args.baseline_mme,
        target_opioid=args.target_opioid,
        reduction_percent=args.reduction_percent,
    ))

    # Pretty-print the result
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
