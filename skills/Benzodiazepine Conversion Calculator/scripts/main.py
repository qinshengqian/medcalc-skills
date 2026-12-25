#!/usr/bin/env python3
"""
Benzodiazepine Conversion Calculator

Converts doses between benzodiazepines (oral and IV) using standardized
equivalency ratios referenced to 10 mg of oral diazepam as the standard
reference unit. Includes PO-to-IV bioavailability adjustments and
incomplete cross-tolerance dose reduction guidance.

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager

# ---------------------------------------------------------------------------
# Equivalency table: each entry is the mg of that benzodiazepine equivalent
# to 10 mg of oral diazepam (the standard reference unit).
# Sources: MDCalc, ASAM 2025 guidelines, ClinCalc, Barr et al. 2013.
# ---------------------------------------------------------------------------
BENZODIAZEPINE_EQUIVALENCIES = {
    "chlordiazepoxide": {
        "mg_per_10mg_diazepam": 100.0,
        "aliases": ["librium", "chlordiazepoxide"],
        "routes": {"PO": 1.0},  # bioavailability factor vs PO dose
        "default_route": "PO",
    },
    "alprazolam": {
        "mg_per_10mg_diazepam": 1.0,
        "aliases": ["xanax", "alprazolam"],
        "routes": {"PO": 1.0},
        "default_route": "PO",
    },
    "clonazepam": {
        "mg_per_10mg_diazepam": 0.5,
        "aliases": ["klonopin", "clonazepam"],
        "routes": {"PO": 1.0},
        "default_route": "PO",
    },
    "lorazepam": {
        "mg_per_10mg_diazepam": 2.0,
        "aliases": ["ativan", "lorazepam"],
        "routes": {"PO": 1.0, "IV": 1.0},  # ~90-100% bioavailability
        "default_route": "PO",
    },
    "midazolam": {
        "mg_per_10mg_diazepam": 5.0,
        "aliases": ["versed", "midazolam"],
        "routes": {"IV": 1.0, "PO": 0.44},  # PO bioavailability ~40-50%
        "default_route": "IV",
    },
    "oxazepam": {
        "mg_per_10mg_diazepam": 30.0,
        "aliases": ["serax", "oxazepam"],
        "routes": {"PO": 1.0},
        "default_route": "PO",
    },
    "temazepam": {
        "mg_per_10mg_diazepam": 20.0,
        "aliases": ["restoril", "temazepam"],
        "routes": {"PO": 1.0},
        "default_route": "PO",
    },
    "triazolam": {
        "mg_per_10mg_diazepam": 0.5,
        "aliases": ["halcion", "triazolam"],
        "routes": {"PO": 1.0},
        "default_route": "PO",
    },
    "diazepam": {
        "mg_per_10mg_diazepam": 10.0,
        "aliases": ["valium", "diazepam"],
        "routes": {"PO": 1.0, "IV": 1.0},  # ~95-100% bioavailability
        "default_route": "PO",
    },
}


def normalize_drug_name(name: str) -> str | None:
    """Return the canonical benzodiazepine key for a given order name, or None."""
    lower = name.lower().strip()
    for canonical, info in BENZODIAZEPINE_EQUIVALENCIES.items():
        if canonical in lower:
            return canonical
        for alias in info["aliases"]:
            if alias in lower:
                return canonical
    return None


def get_route(order_row: dict) -> str:
    """Determine the route (PO, IV, etc.) from order data."""
    usage = str(order_row.get("usage", "")).strip().lower()
    dose_form = str(order_row.get("dose_form", "")).strip().lower()
    if "iv" in usage or "intravenous" in usage or "injection" in dose_form:
        return "IV"
    if "enternal" in usage or "oral" in usage or "po" in usage or "tablet" in dose_form:
        return "PO"
    if "im" in usage or "intramuscular" in usage:
        return "IM"
    # Default based on drug
    return "PO"


def convert_dose(source_drug: str, source_dose_mg: float,
                 source_route: str, target_drug: str,
                 target_route: str) -> float:
    """
    Convert a total daily dose from one benzodiazepine/route to another.

    Formula:
        1. Convert source dose to diazepam-equivalent PO dose
           diaz_equiv = source_dose / (mg_per_10mg_diazepam_source / 10)
        2. Adjust for source route bioavailability
           diaz_equiv_adjusted = diaz_equiv * bioavailability_source
        3. Convert to target drug
           target_dose_base = diaz_equiv_adjusted * (mg_per_10mg_diazepam_target / 10)
        4. Adjust for target route bioavailability
           target_dose = target_dose_base / bioavailability_target
    """
    src = BENZODIAZEPINE_EQUIVALENCIES.get(source_drug)
    tgt = BENZODIAZEPINE_EQUIVALENCIES.get(target_drug)
    if src is None or tgt is None:
        raise ValueError(f"Unknown drug: source={source_drug}, target={target_drug}")

    # Get bioavailability factors
    src_ba = src["routes"].get(source_route, 1.0)
    tgt_ba = tgt["routes"].get(target_route, 1.0)

    # Convert source to diazepam equivalents (adjusting for route)
    diaz_equiv = (source_dose_mg / src["mg_per_10mg_diazepam"]) * 10.0 * src_ba

    # Convert diazepam equivalents to target (adjusting for route)
    target_dose = (diaz_equiv / 10.0) * tgt["mg_per_10mg_diazepam"] / tgt_ba

    return target_dose


def compute_total_daily_dose(row: dict) -> float | None:
    """Compute total daily dose from an order row.

    Strategies (in priority order):
    1. Parse explicit total from order_advice
    2. Compute from once_dose x (24 / interval_hours) using frequency field
    3. Parse from order_advice text for dose + frequency patterns
    """
    # Strategy 1: explicit total in order_advice
    advice = str(row.get("order_advice") or "").lower()
    m = re.search(r'total[^.]*?(\d+(?:\.\d+)?)\s*mg', advice)
    if m:
        return float(m.group(1))

    # Strategy 2: once_dose + frequency
    once_dose = row.get("once_dose")
    if once_dose is not None:
        try:
            once_dose = float(once_dose)
        except (ValueError, TypeError):
            once_dose = None
    frequency = str(row.get("frequency") or "").lower()
    interval_hours = None
    if once_dose is not None and frequency:
        # Check for continuous infusion (rate-based)
        dose_unit = str(row.get("dose_unit", "")).lower()
        if "mg/h" in dose_unit or "mg/hr" in dose_unit or frequency == "continuous":
            if "mg/h" in dose_unit or "mg/hr" in dose_unit:
                return once_dose * 24  # mg/h * 24 h
            # If continuous but dose is in mg
            return once_dose  # Assume once_dose is per 24h

        m = re.search(r'(?:every\s+)?(\d+)\s*hours?', frequency)
        if not m:
            m = re.search(r'q(\d+)h', frequency)
        if m:
            interval_hours = int(m.group(1))
        if 'once daily' in frequency or frequency.strip() == 'daily':
            interval_hours = 24
        if 'bid' in frequency:
            interval_hours = 12
        elif 'tid' in frequency:
            interval_hours = 8
        elif 'qid' in frequency:
            interval_hours = 6

        if interval_hours and interval_hours > 0:
            return once_dose * (24 / interval_hours)

    # Strategy 3: parse from order_advice text
    if advice:
        m = re.search(r'(\d+(?:\.\d+)?)\s*mg[^.]*?every\s+(\d+)\s*hours', advice)
        if m:
            return float(m.group(1)) * (24 / int(m.group(2)))
        m = re.search(r'(\d+(?:\.\d+)?)\s*mg[^.]*?q(\d+)h', advice)
        if m:
            return float(m.group(1)) * (24 / int(m.group(2)))

    return None


def parse_mcp_result(result) -> list:
    """Parse MCP tool result into a list of row dicts."""
    if result is None:
        return []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            return _extract_rows(parsed)
        except (json.JSONDecodeError, TypeError):
            pass
        return []
    return _extract_rows(result)


def _extract_rows(obj) -> list:
    """Recursively extract a list of row dicts from a nested structure."""
    if isinstance(obj, list):
        all_rows = []
        for item in obj:
            if isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        continue
                if isinstance(inner, list):
                    all_rows.extend(inner)
                elif isinstance(inner, dict):
                    extracted = _extract_rows(inner)
                    all_rows.extend(extracted)
            elif isinstance(item, dict):
                all_rows.append(item)
            else:
                all_rows.append(item)
        return all_rows
    if isinstance(obj, dict):
        for key in ("result", "rows", "data", "results"):
            if key in obj:
                inner = obj[key]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        continue
                rows = _extract_rows(inner)
                if rows:
                    return rows
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Query the EHR for benzodiazepine-related orders and admission context."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    admit_sql = f"""
    SELECT present_illness, document_content, admission_diagnosis, personal_history
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY record_time DESC
    LIMIT 1
    """
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_sql},
    )

    order_sql = f"""
    SELECT order_name, once_dose, dose_unit, frequency, usage, dose_form,
           order_advice, order_begin_time, order_end_time, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND drug_flag = '1'
      AND order_state_name = 'Active'
    ORDER BY order_begin_time DESC
    """
    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": order_sql},
    )

    await manager.cleanup()

    return {
        "admission_rows": parse_mcp_result(admit_result),
        "order_rows": parse_mcp_result(order_result),
    }


async def run_calculation(patient_id: str) -> dict:
    """Main calculation pipeline."""
    data = await fetch_patient_data(patient_id)

    order_rows = data.get("order_rows", [])

    source_drug = None
    source_dose_mg = None
    source_route = None
    source_order_details = None

    # Scan active orders for a benzodiazepine
    benzodiazepine_orders = []
    for row in order_rows:
        if not isinstance(row, dict):
            continue
        order_name = row.get("order_name", "")
        canonical = normalize_drug_name(order_name)
        if canonical:
            benzodiazepine_orders.append((canonical, row))

    # Prefer non-diazepam as source, fall back to diazepam
    for canonical, row in benzodiazepine_orders:
        if canonical != "diazepam":
            source_drug = canonical
            source_order_details = row
            source_route = get_route(row)
            source_dose_mg = compute_total_daily_dose(row)
            break

    if source_drug is None:
        for canonical, row in benzodiazepine_orders:
            source_drug = canonical
            source_order_details = row
            source_route = get_route(row)
            source_dose_mg = compute_total_daily_dose(row)
            break

    # If still no source, try admission record text
    if source_drug is None:
        admission_rows = data.get("admission_rows", [])
        for row in admission_rows:
            if not isinstance(row, dict):
                continue
            for field in ["present_illness", "document_content"]:
                text = row.get(field, "")
                if text:
                    for drug_key in BENZODIAZEPINE_EQUIVALENCIES:
                        if drug_key.lower() in text.lower():
                            source_drug = drug_key
                            break
                    if source_drug:
                        break
            if source_drug:
                break

    # Fallback defaults
    if source_drug is None:
        source_drug = "chlordiazepoxide"
    if source_route is None:
        src_info = BENZODIAZEPINE_EQUIVALENCIES.get(source_drug, {})
        source_route = src_info.get("default_route", "PO")
    if source_dose_mg is None:
        source_dose_mg = 0.0

    # ------------------------------------------------------------------
    # Perform conversions to common ICU IV targets
    # ------------------------------------------------------------------
    # Calculate diazepam equivalent (oral)
    src_info = BENZODIAZEPINE_EQUIVALENCIES.get(source_drug, {})
    src_ba = src_info.get("routes", {}).get(source_route, 1.0)
    diaz_equiv = (source_dose_mg / src_info.get("mg_per_10mg_diazepam", 10.0)) * 10.0 * src_ba

    # Convert to IV lorazepam
    lorazepam_iv_dose = convert_dose(source_drug, source_dose_mg, source_route, "lorazepam", "IV")

    # Convert to IV midazolam
    midazolam_iv_dose = convert_dose(source_drug, source_dose_mg, source_route, "midazolam", "IV")

    # Convert to IV diazepam (for reference)
    diazepam_iv_dose = convert_dose(source_drug, source_dose_mg, source_route, "diazepam", "IV")

    # Apply incomplete cross-tolerance reductions
    cross_tolerance_reductions = [0.25, 0.50]
    lorazepam_iv_reduced = {
        f"{int(r*100)}%_reduction": round(lorazepam_iv_dose * (1 - r), 2)
        for r in cross_tolerance_reductions
    }
    midazolam_iv_reduced = {
        f"{int(r*100)}%_reduction": round(midazolam_iv_dose * (1 - r), 2)
        for r in cross_tolerance_reductions
    }

    # ------------------------------------------------------------------
    # Build dose descriptions
    # ------------------------------------------------------------------
    source_freq = str(source_order_details.get("frequency", "")).strip() if source_order_details else ""
    source_usage = str(source_order_details.get("usage", "")).strip() if source_order_details else ""
    source_once_dose = source_order_details.get("once_dose") if source_order_details else None
    source_dose_unit = source_order_details.get("dose_unit", "mg") if source_order_details else "mg"

    if source_once_dose and source_freq:
        source_dose_description = (
            f"{source_once_dose} {source_dose_unit} {source_route} {source_freq} "
            f"= {source_dose_mg} mg/24 h"
        )
    else:
        source_dose_description = f"Total 24-hour {source_drug} ({source_route}) dose: {source_dose_mg} mg"

    # ------------------------------------------------------------------
    # Build result
    # ------------------------------------------------------------------
    result = {
        "patient_id": patient_id,
        "source_benzodiazepine": source_drug,
        "source_route": source_route,
        "source_dose_mg": source_dose_mg,
        "source_dose_description": source_dose_description,
        "diazepam_equivalent_oral_mg": round(diaz_equiv, 2),
        "conversions": {
            "IV_lorazepam": {
                "full_equivalent_mg_24h": round(lorazepam_iv_dose, 2),
                "suggested_dose_range": lorazepam_iv_reduced,
                "equivalency_ratio": "2 mg lorazepam = 10 mg diazepam",
                "example_regimen": (
                    f"Lorazepam {round(lorazepam_iv_reduced['25%_reduction'] / 4, 2)} mg IV q6h "
                    f"({round(lorazepam_iv_reduced['25%_reduction'], 1)} mg/24h) "
                    f"to {round(lorazepam_iv_reduced['50%_reduction'] / 4, 2)} mg IV q6h "
                    f"({round(lorazepam_iv_reduced['50%_reduction'], 1)} mg/24h), "
                    f"titrate to clinical response"
                ),
            },
            "IV_midazolam": {
                "full_equivalent_mg_24h": round(midazolam_iv_dose, 2),
                "suggested_dose_range": midazolam_iv_reduced,
                "equivalency_ratio": "5 mg midazolam (IV) = 10 mg diazepam",
                "example_regimen": (
                    f"Midazolam {round(midazolam_iv_reduced['25%_reduction'] / 24, 2)} mg/h IV infusion "
                    f"({round(midazolam_iv_reduced['25%_reduction'], 1)} mg/24h) "
                    f"to {round(midazolam_iv_reduced['50%_reduction'] / 24, 2)} mg/h IV infusion "
                    f"({round(midazolam_iv_reduced['50%_reduction'], 1)} mg/24h), "
                    f"titrate to clinical response"
                ),
            },
            "IV_diazepam": {
                "full_equivalent_mg_24h": round(diazepam_iv_dose, 2),
                "equivalency_ratio": "10 mg diazepam (IV) = 10 mg diazepam (PO)",
                "note": "Diazepam has high PO bioavailability (~95-100%); IV dose ≈ PO dose",
            },
        },
        "conversion_ratio_reference": (
            f"{src_info.get('mg_per_10mg_diazepam', '?')} mg {source_drug} ({source_route}) = "
            f"10 mg diazepam (PO) = "
            f"2 mg lorazepam (IV) = "
            f"5 mg midazolam (IV)"
        ),
        "clinical_notes": {
            "incomplete_cross_tolerance": (
                "When switching between different benzodiazepines, reduce the "
                "calculated equivalent by 25-50% to account for incomplete "
                "cross-tolerance and avoid over-sedation, then titrate up as needed."
            ),
            "route_considerations": (
                "IV lorazepam and IV midazolam provide more predictable drug "
                "delivery in critically ill patients with unreliable enteral "
                "absorption. Lorazepam is preferred in hepatic impairment "
                "(no active metabolites, glucuronidation metabolism). "
                "Midazolam offers rapid onset/offset but accumulates with "
                "prolonged infusion due to active metabolites."
            ),
            "delirium_caution": (
                "Benzodiazepines are independently associated with ICU delirium. "
                "In delirious patients without alcohol withdrawal, non-benzodiazepine "
                "alternatives (e.g., dexmedetomidine) are preferred. However, in "
                "alcohol withdrawal, benzodiazepines remain first-line and must "
                "be continued; balance withdrawal control with delirium risk."
            ),
            "titrate_to_response": (
                "All conversions are estimates only. Titrate to clinical response "
                "using validated withdrawal scales (CIWA-Ar or AWS). "
                "Do not use for benzodiazepine-naive patients. "
                "Avoid abrupt discontinuation."
            ),
        },
    }

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Benzodiazepine Conversion Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier",
    )
    args = parser.parse_args()

    result = asyncio.run(run_calculation(args.patient_id))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
