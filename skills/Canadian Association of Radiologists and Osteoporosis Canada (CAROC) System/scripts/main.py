#!/usr/bin/env python3
"""
CAROC (Canadian Association of Radiologists and Osteoporosis Canada) System
Estimates 10-year absolute fracture risk for adults aged 50+ without previous
osteoporotic fractures, using age, sex, femoral neck T-score, fragility
fracture history, and glucocorticoid use.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import date
from mymcp.manager import MCPManager


# ---------- CAROC lookup tables (2010) ----------
# Format: {age_band: (low_threshold, high_threshold)}
# Low risk:  T-score > low_threshold
# Moderate:  high_threshold <= T-score <= low_threshold
# High risk: T-score < high_threshold

CAROC_WOMEN = {
    50: (-2.5, -3.8),
    55: (-2.5, -3.8),
    60: (-2.3, -3.7),
    65: (-1.9, -3.5),
    70: (-1.7, -3.2),
    75: (-1.2, -2.9),
    80: (-0.5, -2.6),
    85: (0.1, -2.2),
}

CAROC_MEN = {
    50: (-2.5, -3.9),
    55: (-2.5, -3.9),
    60: (-2.5, -3.7),
    65: (-2.4, -3.7),
    70: (-2.3, -3.7),
    75: (-2.3, -3.8),
    80: (-2.1, -3.8),
    85: (-2.0, -3.8),
}


def parse_mcp_result(raw_result) -> list:
    """Parse MCP SQL result into a list of row dicts."""
    if isinstance(raw_result, str):
        data = json.loads(raw_result)
    else:
        data = raw_result
    # Handle nested structure: [{'sql_id': 0, 'result': [...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and 'result' in first:
            inner = first['result']
            # Result can be a list of row dicts, or a string like "Query executed successfully."
            if isinstance(inner, list):
                return inner
            else:
                return []  # No actual data rows
    return data if isinstance(data, list) else []


def closest_age_band(age: int) -> int:
    """Round to the nearest 5-year band used in the CAROC tables."""
    bands = [50, 55, 60, 65, 70, 75, 80, 85]
    return min(bands, key=lambda b: abs(b - age))


def basal_risk_category(sex: str, age: int, t_score: float) -> str:
    """Look up the basal risk category from the CAROC 2010 tables."""
    table = CAROC_WOMEN if sex.lower() in ("female", "f", "woman") else CAROC_MEN
    band = closest_age_band(age)
    low_thresh, high_thresh = table[band]

    if t_score > low_thresh:
        return "Low"
    elif t_score >= high_thresh:
        return "Moderate"
    else:
        return "High"


def apply_override(category: str, femoral_neck_tscore: float,
                   total_hip_tscore=None, spine_tscore=None) -> str:
    """If any T-score <= -2.5, patient is at least Moderate risk."""
    if category == "Low":
        if femoral_neck_tscore <= -2.5:
            return "Moderate"
        if total_hip_tscore is not None and total_hip_tscore <= -2.5:
            return "Moderate"
        if spine_tscore is not None and spine_tscore <= -2.5:
            return "Moderate"
    return category


def apply_clinical_factors(category: str,
                           fragility_fracture_after_40: bool,
                           prolonged_glucocorticoid: bool) -> str:
    """Upgrade risk based on clinical risk factors."""
    if fragility_fracture_after_40 and prolonged_glucocorticoid:
        return "High"

    levels = ["Low", "Moderate", "High"]
    idx = levels.index(category)

    if fragility_fracture_after_40:
        idx = min(idx + 1, 2)
    if prolonged_glucocorticoid:
        idx = min(idx + 1, 2)

    return levels[idx]


def risk_percentage(category: str) -> str:
    return {"Low": "<10%", "Moderate": "10-20%", "High": ">20%"}[category]


def parse_tscore_value(text: str, pattern: str) -> float:
    """Parse a T-score value from text using the given pattern.
    Uses a precise number pattern that won't capture trailing periods.
    """
    match = re.search(pattern + r'[:\s]*([-]?\d+\.?\d*)', text, re.IGNORECASE)
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            return None
    return None


async def calculate_caroc(patient_id: str) -> dict:
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # ---- 1. Demographics ----
        demo_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT p.gender, p.birth_date, e.patient_age
                FROM patient_information p
                LEFT JOIN (
                    SELECT patient_id, MAX(patient_age) as patient_age
                    FROM examination_report
                    WHERE patient_id = '{patient_id}'
                    GROUP BY patient_id
                ) e ON p.patient_id = e.patient_id
                WHERE p.patient_id = '{patient_id}'
            """}
        )
        demo_rows = parse_mcp_result(demo_result)
        if not demo_rows:
            print(json.dumps({"error": f"No patient found with ID {patient_id}"}))
            return None

        row = demo_rows[0]
        sex = row.get("gender", "")
        birth_date = row.get("birth_date")
        patient_age = row.get("patient_age")

        # Calculate age
        age = None
        if birth_date:
            if isinstance(birth_date, str):
                bd = date.fromisoformat(birth_date)
            else:
                bd = birth_date
            age = (date.today() - bd).days // 365
        if age is None and patient_age:
            age = int(float(patient_age))
        if age is None:
            print(json.dumps({"error": "Could not determine patient age"}))
            return None

        # ---- 2. DXA results (femoral neck T-score required, total hip and spine optional) ----
        dxa_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT exam_findings, exam_conclusion
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (exam_item_name ILIKE '%DXA%' OR exam_type ILIKE '%Bone Densitometry%'
                       OR exam_item_name ILIKE '%densit%' OR exam_item_name ILIKE '%bone%')
            """}
        )
        dxa_rows = parse_mcp_result(dxa_result)

        femoral_neck_tscore = None
        total_hip_tscore = None
        spine_tscore = None

        for dxa_row in dxa_rows:
            findings = dxa_row.get("exam_findings", "") or ""
            conclusion = dxa_row.get("exam_conclusion", "") or ""
            combined = findings + " " + conclusion

            if femoral_neck_tscore is None:
                femoral_neck_tscore = parse_tscore_value(combined, r'[Ff]emoral neck[^.]*?T-score')
            if total_hip_tscore is None:
                total_hip_tscore = parse_tscore_value(combined, r'[Tt]otal hip[^.]*?T-score')
            if spine_tscore is None:
                spine_tscore = parse_tscore_value(combined, r'[Ll]umbar spine[^.]*?T-score')

        if femoral_neck_tscore is None:
            print(json.dumps({"error": "Femoral neck T-score not found. CAROC requires femoral neck T-score."}))
            return None

        # ---- 3. Diagnostic records for fragility fractures ----
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT diagnosis_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                AND diagnosis_name ILIKE '%fracture%'
            """}
        )
        diag_rows = parse_mcp_result(diag_result)

        fragility_fracture_after_40 = False
        for drow in diag_rows:
            if isinstance(drow, dict):
                name = drow.get("diagnosis_name", "").lower()
            elif isinstance(drow, str):
                name = drow.lower()
            else:
                continue
            excluded = any(x in name for x in ["skull", "face", "facial", "craniofacial",
                                                 "hand", "ankle", "foot", "toe", "finger",
                                                 "family history"])
            if not excluded and "fracture" in name:
                fragility_fracture_after_40 = True

        # ---- 4. Glucocorticoid use ----
        gc_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""
                SELECT order_name
                FROM order_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (order_name ILIKE '%prednisone%'
                       OR order_name ILIKE '%prednisolone%'
                       OR order_name ILIKE '%dexamethasone%'
                       OR order_name ILIKE '%methylprednisolone%'
                       OR order_name ILIKE '%hydrocortisone%'
                       OR order_name ILIKE '%cortisone%'
                       OR order_name ILIKE '%glucocorticoid%')
            """}
        )
        gc_rows = parse_mcp_result(gc_result)
        prolonged_glucocorticoid = False
        for grow in gc_rows:
            if isinstance(grow, dict):
                if grow.get("order_name"):
                    prolonged_glucocorticoid = True
                    break
            elif isinstance(grow, str) and grow.strip():
                prolonged_glucocorticoid = True
                break

        # ---- 5. Calculate CAROC ----
        # Step 1: Basal risk from lookup table
        basal = basal_risk_category(sex, age, femoral_neck_tscore)

        # Step 2: Override rule (any T-score <= -2.5 → at least Moderate)
        basal_after_override = apply_override(basal, femoral_neck_tscore,
                                              total_hip_tscore, spine_tscore)

        # Step 3: Clinical factor adjustments
        final = apply_clinical_factors(basal_after_override,
                                       fragility_fracture_after_40,
                                       prolonged_glucocorticoid)

        # ---- 6. Output ----
        result = {
            "patient_id": patient_id,
            "age": age,
            "sex": sex,
            "closest_caroc_age_band": closest_age_band(age),
            "femoral_neck_tscore": femoral_neck_tscore,
            "total_hip_tscore": total_hip_tscore,
            "spine_tscore": spine_tscore,
            "fragility_fracture_after_40": fragility_fracture_after_40,
            "prolonged_glucocorticoid_use": prolonged_glucocorticoid,
            "basal_risk_category": basal,
            "basal_risk_10yr_probability": risk_percentage(basal),
            "risk_after_override": basal_after_override,
            "final_risk_category": final,
            "final_10yr_fracture_probability": risk_percentage(final),
        }

        print(json.dumps(result, indent=2, ensure_ascii=False))
        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="CAROC System Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient identifier")
    args = parser.parse_args()
    asyncio.run(calculate_caroc(args.patient_id))


if __name__ == "__main__":
    main()
