#!/usr/bin/env python3
"""
CLL-IPI (International Prognostic Index for Chronic Lymphocytic Leukemia) Calculator

Calculates the CLL-IPI score based on:
- Age (>=65 = 1 point)
- TP53 disruption (del(17p) or TP53 mutation = 4 points)
- IGHV mutation status (unmutated = 2 points)
- Beta-2 microglobulin (>3.5 mg/L = 2 points)
- Clinical stage (Rai I-IV = 1 point)

Risk Categories:
- Low: 0-1 points
- Intermediate: 2-3 points
- High: 4-6 points
- Very High: 7-10 points
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the result from MCP SQL executor into a list of row dicts."""
    if raw_result is None:
        return []
    
    if isinstance(raw_result, list):
        if len(raw_result) > 0 and isinstance(raw_result[0], dict) and "result" in raw_result[0]:
            return raw_result[0]["result"]
        return raw_result
    
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
            if isinstance(parsed, list):
                if len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
                    return parsed[0]["result"]
                return parsed
            return []
        except json.JSONDecodeError:
            return []
    
    if isinstance(raw_result, dict):
        if "result" in raw_result:
            inner = raw_result["result"]
            if isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                    if isinstance(parsed, list):
                        if len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
                            return parsed[0]["result"]
                        return parsed
                except json.JSONDecodeError:
                    return []
            elif isinstance(inner, list):
                if len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
                    return inner[0]["result"]
                return inner
    
    return []


def check_tp53_disruption(text: str) -> bool:
    """Check if TP53 is disrupted based on text report.
    Returns True if disrupted, False if not disrupted, None if undetermined.
    """
    text_lower = text.lower()
    
    # Patterns that indicate TP53 disruption (positive findings)
    positive_patterns = [
        r'del\(17p\)\s+detected',
        r'tp53\s+mutation\s+detected',
        r'tp53\s+mutated',
        r'tp53\s+abnormal',
        r'tp53\s+disruption',
        r'17p\s+deletion\s+present',
        r'17p\s+deleted',
    ]
    
    # Patterns that indicate NO TP53 disruption (negative findings)
    negative_patterns = [
        r'no\s+del\(17p\)',
        r'no\s+tp53\s+mutation',
        r'no\s+tp53\s+abnormality',
        r'tp53\s+wild[\s-]?type',
        r'tp53\s+normal',
        r'without\s+tp53',
        r'no\s+17p\s+deletion',
    ]
    
    has_positive = any(re.search(p, text_lower) for p in positive_patterns)
    has_negative = any(re.search(p, text_lower) for p in negative_patterns)
    
    # Negative patterns take precedence - if negation is found, TP53 is not disrupted
    # This handles cases like "No TP53 mutation detected" where both patterns match
    if has_negative:
        return False
    elif has_positive:
        return True
    
    return None


async def get_patient_data(patient_id: str) -> dict:
    """Fetch all required data from the EHR database for CLL-IPI calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {
        "age": None,
        "tp53_disruption": None,
        "ighv_unmutated": None,
        "beta2_microglobulin": None,
        "clinical_stage": None,
    }

    # 1. Get patient age
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT patient_age FROM visit_inpatient WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 1;"
        }
    )
    rows = parse_sql_result(age_result)
    if rows and len(rows) > 0:
        data["age"] = rows[0].get("patient_age")

    # 2. Get beta-2 microglobulin from lab results
    b2m_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT test_result FROM laboratory_result WHERE patient_id = '{patient_id}' AND (test_item_name ILIKE '%beta-2%' OR test_item_name ILIKE '%microglobulin%') ORDER BY report_time DESC LIMIT 1;"
        }
    )
    rows = parse_sql_result(b2m_result)
    if rows and len(rows) > 0:
        try:
            data["beta2_microglobulin"] = float(rows[0].get("test_result"))
        except (ValueError, TypeError):
            data["beta2_microglobulin"] = None

    # 3. Get TP53 and IGHV status from examination reports
    molecular_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT exam_conclusion, exam_findings FROM examination_report WHERE patient_id = '{patient_id}' AND (exam_item_name ILIKE '%TP53%' OR exam_item_name ILIKE '%IGHV%' OR exam_item_name ILIKE '%FISH%' OR exam_item_name ILIKE '%gene%' OR exam_conclusion ILIKE '%TP53%' OR exam_conclusion ILIKE '%IGHV%' OR exam_findings ILIKE '%TP53%' OR exam_findings ILIKE '%IGHV%') ORDER BY report_time DESC LIMIT 5;"
        }
    )
    rows = parse_sql_result(molecular_result)
    combined_text = ""
    for row in rows:
        if row.get("exam_conclusion"):
            combined_text += " " + str(row["exam_conclusion"])
        if row.get("exam_findings"):
            combined_text += " " + str(row["exam_findings"])

    if combined_text.strip():
        # Check TP53 status
        tp53_status = check_tp53_disruption(combined_text)
        if tp53_status is not None:
            data["tp53_disruption"] = tp53_status

        # Check IGHV mutation status
        combined_text_lower = combined_text.lower()
        if "ighv" in combined_text_lower:
            if "unmutated" in combined_text_lower:
                data["ighv_unmutated"] = True
            elif "mutated" in combined_text_lower and "unmutated" not in combined_text_lower:
                data["ighv_unmutated"] = False

    # 4. Determine clinical stage (Rai stage)
    # First check if there's an explicit Rai stage in diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT diagnosis_name FROM diagnostic_record WHERE patient_id = '{patient_id}' AND (diagnosis_name ILIKE '%CLL%' OR diagnosis_name ILIKE '%lymphocytic%') ORDER BY diagnosis_time DESC LIMIT 5;"
        }
    )
    rows = parse_sql_result(diag_result)
    rai_stage_from_diagnosis = None
    for row in rows:
        diag_name = str(row.get("diagnosis_name", "")).lower()
        # Look for Rai stage in diagnosis name
        rai_match = re.search(r'rai\s+stage\s+([iv0-9]+)', diag_name)
        if rai_match:
            stage_str = rai_match.group(1)
            # Convert Roman numerals or Arabic
            stage_map = {"0": 0, "i": 1, "ii": 2, "iii": 3, "iv": 4}
            if stage_str in stage_map:
                rai_stage_from_diagnosis = stage_map[stage_str]
                break
            try:
                rai_stage_from_diagnosis = int(stage_str)
                break
            except ValueError:
                pass

    # Also check diagnostic records for lymphadenopathy
    lymph_diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT diagnosis_name FROM diagnostic_record WHERE patient_id = '{patient_id}' AND (diagnosis_name ILIKE '%lymph%' OR diagnosis_name ILIKE '%lymphaden%') ORDER BY diagnosis_time DESC LIMIT 5;"
        }
    )
    rows = parse_sql_result(lymph_diag_result)
    has_lymphadenopathy_diag = False
    has_splenomegaly_diag = False
    has_hepatomegaly_diag = False
    for row in rows:
        diag_name = str(row.get("diagnosis_name", "")).lower()
        if "lymphaden" in diag_name or "lymph node" in diag_name or "enlarged lymph" in diag_name:
            has_lymphadenopathy_diag = True
        if "splenomegaly" in diag_name or "enlarged spleen" in diag_name:
            has_splenomegaly_diag = True
        if "hepatomegaly" in diag_name or "enlarged liver" in diag_name:
            has_hepatomegaly_diag = True

    # Get lab values for Hgb and platelets
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT test_item_name, test_result FROM laboratory_result WHERE patient_id = '{patient_id}' AND (test_item_name ILIKE '%hemoglobin%' OR test_item_name ILIKE '%hgb%' OR test_item_name ILIKE '%hb%' OR test_item_name ILIKE '%platelet%' OR test_item_name ILIKE '%plt%') ORDER BY report_time DESC LIMIT 10;"
        }
    )

    hgb = None
    platelets = None
    rows = parse_sql_result(lab_result)
    for row in rows:
        item_name = row.get("test_item_name", "").lower()
        try:
            value = float(row.get("test_result"))
        except (ValueError, TypeError):
            continue
        if "hemoglobin" in item_name or "hgb" in item_name or item_name == "hb":
            if hgb is None:
                hgb = value
        elif "platelet" in item_name or "plt" in item_name:
            if platelets is None:
                platelets = value

    # Check examination reports for organomegaly/lymphadenopathy
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT exam_conclusion, exam_findings FROM examination_report WHERE patient_id = '{patient_id}' AND (exam_conclusion ILIKE '%lymph%' OR exam_findings ILIKE '%lymph%' OR exam_conclusion ILIKE '%spleen%' OR exam_findings ILIKE '%spleen%' OR exam_conclusion ILIKE '%hepat%' OR exam_findings ILIKE '%hepat%') ORDER BY report_time DESC LIMIT 5;"
        }
    )

    has_lymphadenopathy = has_lymphadenopathy_diag
    has_splenomegaly = has_splenomegaly_diag
    has_hepatomegaly = has_hepatomegaly_diag
    rows = parse_sql_result(exam_result)
    for row in rows:
        text = (str(row.get("exam_conclusion", "")) + " " + str(row.get("exam_findings", ""))).lower()
        if "lymphadenopathy" in text or "lymph node" in text or "lymphaden" in text:
            has_lymphadenopathy = True
        if "splenomegaly" in text or "enlarged spleen" in text:
            has_splenomegaly = True
        if "hepatomegaly" in text or "enlarged liver" in text:
            has_hepatomegaly = True

    # Determine Rai stage
    # Priority: explicit diagnosis > lab/exam findings
    if rai_stage_from_diagnosis is not None:
        stage_names = {0: "Rai 0", 1: "Rai I", 2: "Rai II", 3: "Rai III", 4: "Rai IV"}
        data["clinical_stage"] = stage_names.get(rai_stage_from_diagnosis, "Rai 0")
    else:
        # Infer from lab and exam findings
        if hgb is not None and hgb < 11:
            data["clinical_stage"] = "Rai III"
        elif platelets is not None and platelets < 100000:
            data["clinical_stage"] = "Rai IV"
        elif has_splenomegaly or has_hepatomegaly:
            data["clinical_stage"] = "Rai II"
        elif has_lymphadenopathy:
            data["clinical_stage"] = "Rai I"
        else:
            data["clinical_stage"] = "Rai 0"

    await manager.cleanup()
    return data


def calculate_cll_ipi(data: dict) -> dict:
    """Calculate the CLL-IPI score and risk category."""
    score = 0
    details = {}

    # 1. Age
    age = data.get("age")
    if age is not None:
        age_points = 1 if age >= 65 else 0
        score += age_points
        details["age"] = {"value": age, "points": age_points, "threshold": ">=65 = 1 point"}
    else:
        details["age"] = {"value": None, "points": 0, "note": "Age data not available"}

    # 2. TP53 disruption
    tp53 = data.get("tp53_disruption")
    if tp53 is not None:
        tp53_points = 4 if tp53 else 0
        score += tp53_points
        details["tp53"] = {"value": "Disrupted" if tp53 else "Not disrupted", "points": tp53_points, "threshold": "TP53 disruption = 4 points"}
    else:
        details["tp53"] = {"value": None, "points": 0, "note": "TP53 data not available"}

    # 3. IGHV mutation status
    ighv = data.get("ighv_unmutated")
    if ighv is not None:
        ighv_points = 2 if ighv else 0
        score += ighv_points
        details["ighv"] = {"value": "Unmutated" if ighv else "Mutated", "points": ighv_points, "threshold": "IGHV unmutated = 2 points"}
    else:
        details["ighv"] = {"value": None, "points": 0, "note": "IGHV data not available"}

    # 4. Beta-2 microglobulin
    b2m = data.get("beta2_microglobulin")
    if b2m is not None:
        b2m_points = 2 if b2m > 3.5 else 0
        score += b2m_points
        details["beta2_microglobulin"] = {"value": b2m, "points": b2m_points, "threshold": ">3.5 mg/L = 2 points"}
    else:
        details["beta2_microglobulin"] = {"value": None, "points": 0, "note": "Beta-2 microglobulin data not available"}

    # 5. Clinical stage (Rai I-IV = 1 point)
    stage = data.get("clinical_stage")
    if stage is not None:
        if stage == "Rai 0":
            stage_points = 0
        else:
            stage_points = 1
        score += stage_points
        details["clinical_stage"] = {"value": stage, "points": stage_points, "threshold": "Rai I-IV = 1 point"}
    else:
        details["clinical_stage"] = {"value": None, "points": 0, "note": "Clinical stage data not available"}

    # Determine risk category
    if score <= 1:
        risk_category = "Low"
    elif score <= 3:
        risk_category = "Intermediate"
    elif score <= 6:
        risk_category = "High"
    else:
        risk_category = "Very High"

    return {
        "score": score,
        "risk_category": risk_category,
        "details": details
    }


async def main_async(patient_id: str):
    """Main async function."""
    print(f"Calculating CLL-IPI for patient: {patient_id}")
    print("=" * 60)

    data = await get_patient_data(patient_id)
    print(f"\nPatient Data Retrieved:")
    print(f"  Age: {data.get('age')}")
    print(f"  TP53 disruption: {data.get('tp53_disruption')}")
    print(f"  IGHV unmutated: {data.get('ighv_unmutated')}")
    print(f"  Beta-2 microglobulin: {data.get('beta2_microglobulin')} mg/L")
    print(f"  Clinical stage: {data.get('clinical_stage')}")

    result = calculate_cll_ipi(data)

    print(f"\nCLL-IPI Calculation:")
    print("-" * 60)
    for key, detail in result["details"].items():
        value = detail.get('value', 'N/A')
        points = detail.get('points', 0)
        threshold = detail.get('threshold', '')
        note = detail.get('note', '')
        if note:
            print(f"  {key}: {value} ({note}) -> {points} points")
        else:
            print(f"  {key}: {value} [{threshold}] -> {points} points")

    print(f"\n{'=' * 60}")
    print(f"  Total CLL-IPI Score: {result['score']}")
    print(f"  Risk Category: {result['risk_category']}")
    print(f"{'=' * 60}")

    return result


def main():
    parser = argparse.ArgumentParser(description="Calculate CLL-IPI score")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))
    return result


if __name__ == "__main__":
    main()