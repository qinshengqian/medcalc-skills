#!/usr/bin/env python3
"""
Emergency Heart Failure Mortality Risk Grade (EHMRG) Calculator

Estimates 7-day mortality risk for patients presenting to the emergency
department with acute heart failure.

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


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a SQL query and return the result rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query},
    )
    print(f"[DEBUG-RAW] result type: {type(result)}", file=sys.stderr)
    print(f"[DEBUG-RAW] result repr: {repr(result)[:800]}", file=sys.stderr)

    def _extract_rows(obj):
        """Recursively extract row dicts from nested result structures."""
        if isinstance(obj, list):
            if len(obj) == 0:
                return []
            first = obj[0]
            if isinstance(first, dict):
                # Wrapper with "result" key, e.g. [{"sql_id": 0, "result": [...]}]
                if "result" in first and isinstance(first["result"], list):
                    inner = first["result"]
                    if len(inner) == 0:
                        return []
                    inner_first = inner[0]
                    # If inner items also have "result" key, recurse
                    if isinstance(inner_first, dict) and "result" in inner_first:
                        return _extract_rows(inner)
                    return inner
                # Might also be wrapper with "result" as string like "No results"
                if "result" in first and isinstance(first["result"], str):
                    return []
                # Otherwise it's the row list directly
                return obj
            return obj
        if isinstance(obj, dict):
            if "result" in obj:
                return _extract_rows(obj["result"])
            return [obj]
        if isinstance(obj, str):
            try:
                parsed = json.loads(obj)
                return _extract_rows(parsed)
            except (json.JSONDecodeError, TypeError):
                return []
        return []

    rows = _extract_rows(result)
    print(f"[DEBUG] Extracted {len(rows)} rows", file=sys.stderr)
    if rows:
        print(f"[DEBUG] First row keys: {list(rows[0].keys()) if isinstance(rows[0], dict) else 'N/A'}", file=sys.stderr)
    return rows


async def get_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Gather all EHMRG variables from the EHR database."""
    data = {}

    # 1. Vital signs: systolic BP, heart rate
    vs_rows = await execute_sql(manager, f"""
        SELECT systolic_pressure, heart_rate
        FROM vital_signs
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY measure_time DESC NULLS LAST
        LIMIT 1
    """)
    print(f"[DEBUG] VS rows: {vs_rows}", file=sys.stderr)
    if vs_rows and len(vs_rows) > 0:
        vs = vs_rows[0]
        try:
            data["systolic_bp"] = float(vs.get("systolic_pressure")) if vs.get("systolic_pressure") else None
        except (ValueError, TypeError):
            data["systolic_bp"] = None
        try:
            data["heart_rate"] = float(vs.get("heart_rate")) if vs.get("heart_rate") else None
        except (ValueError, TypeError):
            data["heart_rate"] = None

    # 2. Lab results: creatinine, potassium, troponin
    lab_rows = await execute_sql(manager, f"""
        SELECT test_item_name, test_result, unit, normal_low, normal_high,
               abnormal_flag, reference_range
        FROM laboratory_result
        WHERE patient_id = '{patient_id}' AND is_valid = true
          AND (LOWER(test_item_name) LIKE '%creatinine%'
            OR LOWER(test_item_name) LIKE '%potassium%'
            OR LOWER(test_item_name) LIKE '%troponin%')
        ORDER BY report_time DESC
    """)
    print(f"[DEBUG] Lab rows: {lab_rows}", file=sys.stderr)
    for row in lab_rows:
        name = row.get("test_item_name", "").lower()
        if "creatinine" in name:
            try:
                data["creatinine"] = float(row["test_result"])
            except (ValueError, TypeError):
                data["creatinine"] = None
            data["creatinine_unit"] = row.get("unit", "")
        elif "potassium" in name:
            try:
                data["potassium"] = float(row["test_result"])
            except (ValueError, TypeError):
                data["potassium"] = None
            data["potassium_unit"] = row.get("unit", "")
        elif "troponin" in name:
            data["troponin_result"] = row.get("test_result", "")
            data["troponin_abnormal"] = row.get("abnormal_flag", "")
            data["troponin_reference"] = row.get("reference_range", "")

    # 3. Admission record: EMS transport, SpO2, cancer, metolazone from text
    adm_rows = await execute_sql(manager, f"""
        SELECT present_illness, physical_examination, document_content,
               past_medical_history
        FROM admission_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY create_time DESC
        LIMIT 1
    """)
    print(f"[DEBUG] ADM rows: {adm_rows}", file=sys.stderr)
    data["ems_transport"] = False
    data["spo2"] = None
    data["metolazone"] = False
    data["active_cancer"] = False

    if adm_rows and len(adm_rows) > 0:
        adm = adm_rows[0]

        # Check EMS transport
        pi = (adm.get("present_illness") or "").lower()
        dc = (adm.get("document_content") or "").lower()
        if "ems" in pi or "ambulance" in pi or "transported by" in pi or "ems" in dc:
            # Exclude negative mentions like "not transported by EMS"
            if "not" not in pi.split("ems")[0][-20:].lower() if "ems" in pi else True:
                if "not transported by ems" not in pi and "not by ems" not in pi and "not by ambulance" not in pi:
                    data["ems_transport"] = True
            if "not transported by ems" not in dc and "not by ems" not in dc:
                data["ems_transport"] = True
        # More precise check for negative
        if "not transported by ems" in pi or "arrived by private vehicle" in pi or "not by ems" in pi:
            data["ems_transport"] = False
        if "not transported by ems" in dc or "not by ems" in dc:
            data["ems_transport"] = False

        # Extract SpO2 from physical examination or document content
        for text_field in ["physical_examination", "document_content"]:
            pe_text = adm.get(text_field) or ""
            spo2_match = re.search(r'(?:SpO2|spo2|O2 sat|SaO2)\s*(?:is|=|:|≈|~)?\s*(\d+)', pe_text, re.IGNORECASE)
            if spo2_match:
                data["spo2"] = int(spo2_match.group(1))
                break

        # Check for metolazone in past medical history or document content
        for text_field in ["past_medical_history", "document_content"]:
            text = (adm.get(text_field) or "").lower()
            if "metolazone" in text or "zaroxolyn" in text:
                data["metolazone"] = True
                break

        # Check for active cancer - check NEGATIVE mentions FIRST
        for text_field in ["past_medical_history", "document_content"]:
            text = (adm.get(text_field) or "").lower()
            # Negative mentions (denials) - check these first
            if re.search(r'(denies?\.?\s*(?:diabetes|\w+\s*,?\s*)*\s*active cancer|no active cancer|no cancer|no known cancer|no malignancy|denies?\s+active cancer|denies?\s+.*cancer)', text):
                data["active_cancer"] = False
                break
            # Also check for simple denial patterns near "cancer"
            if re.search(r'\b(denies?|no|without|negative\s+for)\s+.*\bcancer\b', text):
                data["active_cancer"] = False
                break
            # Positive mentions (only if not denied)
            if re.search(r'\b(active cancer|active malignancy|metastatic|metastasis|current cancer)\b', text):
                data["active_cancer"] = True
                break

    # 4. Active cancer from diagnostic record (override if found)
    diag_rows = await execute_sql(manager, f"""
        SELECT diagnosis_name
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
    """)
    cancer_keywords = ["cancer", "carcinoma", "malignancy", "malignant",
                       "neoplasm", "metastasis", "lymphoma", "leukemia", "myeloma"]
    for row in diag_rows:
        dname = (row.get("diagnosis_name") or "").lower()
        if any(kw in dname for kw in cancer_keywords):
            data["active_cancer"] = True
            break

    # 5. Metolazone use from order_inpatient
    try:
        med_rows = await execute_sql(manager, f"""
            SELECT order_name
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND (LOWER(order_name) LIKE '%metolazone%' OR LOWER(order_name) LIKE '%zaroxolyn%')
        """)
        if med_rows and len(med_rows) > 0:
            data["metolazone"] = True
    except Exception:
        pass

    print(f"[DEBUG] Final data: {data}", file=sys.stderr)
    return data


def calculate_ehmrg(data: dict) -> dict:
    """Calculate EHMRG score and risk grade."""
    score = 0
    details = {}

    # 1. EMS Transport
    ems = data.get("ems_transport", False)
    if ems:
        score += 60
    details["ems_transport"] = {"value": ems, "points": 60 if ems else 0}

    # 2. Systolic BP (max 160 for scoring)
    sbp = data.get("systolic_bp")
    if sbp is not None:
        eff_sbp = min(sbp, 160)
        if eff_sbp < 90:
            pts = 95
        elif eff_sbp <= 109:
            pts = 35
        else:  # 110-160
            pts = 0
        score += pts
        details["systolic_bp"] = {"value": sbp, "effective": eff_sbp, "points": pts}
    else:
        details["systolic_bp"] = {"value": None, "points": 0, "note": "SBP not available"}

    # 3. Heart Rate (min 80, max 120 for scoring)
    hr = data.get("heart_rate")
    if hr is not None:
        eff_hr = max(80, min(hr, 120))
        if eff_hr > 110:
            pts = 25
        else:
            pts = 0
        score += pts
        details["heart_rate"] = {"value": hr, "effective": eff_hr, "points": pts}
    else:
        details["heart_rate"] = {"value": None, "points": 0, "note": "HR not available"}

    # 4. Oxygen Saturation (max 92% for scoring)
    spo2 = data.get("spo2")
    if spo2 is not None:
        eff_o2 = min(spo2, 92)
        if eff_o2 <= 85:
            pts = 55
        elif eff_o2 <= 89:
            pts = 30
        elif eff_o2 <= 92:
            pts = 10
        else:
            pts = 0
        score += pts
        details["spo2"] = {"value": spo2, "effective": eff_o2, "points": pts}
    else:
        details["spo2"] = {"value": None, "points": 0, "note": "SpO2 not available"}

    # 5. Creatinine (mg/dL)
    cr = data.get("creatinine")
    if cr is not None:
        if cr > 2.0:
            pts = 55
        elif cr >= 1.7:
            pts = 30
        elif cr >= 1.5:
            pts = 20
        else:  # < 1.5
            pts = 0
        score += pts
        details["creatinine"] = {"value": cr, "unit": data.get("creatinine_unit", "mg/dL"), "points": pts}
    else:
        details["creatinine"] = {"value": None, "points": 0, "note": "Creatinine not available"}

    # 6. Potassium (mmol/L)
    k = data.get("potassium")
    if k is not None:
        if k <= 3.9:
            pts = 5
        elif k <= 4.5:
            pts = 0
        else:  # >= 4.6
            pts = 30
        score += pts
        details["potassium"] = {"value": k, "unit": data.get("potassium_unit", "mmol/L"), "points": pts}
    else:
        details["potassium"] = {"value": None, "points": 0, "note": "Potassium not available"}

    # 7. Troponin > ULN
    troponin_elevated = False
    troponin_result = str(data.get("troponin_result", ""))
    troponin_abnormal = str(data.get("troponin_abnormal", ""))
    if any(kw in troponin_result.lower() for kw in ["above", "high", "elevated", "positive"]):
        troponin_elevated = True
    if troponin_abnormal.upper() in ["H", "HH", "HIGH", "ABNORMAL", "A"]:
        troponin_elevated = True
    if troponin_elevated:
        score += 60
    details["troponin_elevated"] = {"value": troponin_elevated, "result": troponin_result, "abnormal_flag": troponin_abnormal, "points": 60 if troponin_elevated else 0}

    # 8. Active Cancer
    cancer = data.get("active_cancer", False)
    if cancer:
        score += 45
    details["active_cancer"] = {"value": cancer, "points": 45 if cancer else 0}

    # 9. Metolazone use at home
    metolazone = data.get("metolazone", False)
    if metolazone:
        score += 60
    details["metolazone"] = {"value": metolazone, "points": 60 if metolazone else 0}

    # Risk grade classification
    if score < 80:
        grade = "A"
        mortality = "0.4%"
    elif score <= 99:
        grade = "B"
        mortality = "1.8%"
    elif score <= 119:
        grade = "C"
        mortality = "6.5%"
    elif score <= 139:
        grade = "D"
        mortality = "15.2%"
    else:
        grade = "E"
        mortality = "33.2%"

    return {
        "ehmrg_score": score,
        "risk_grade": grade,
        "mortality_7d": mortality,
        "component_details": details
    }


async def main():
    parser = argparse.ArgumentParser(description="EHMRG Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await get_patient_data(manager, args.patient_id)
        result = calculate_ehmrg(data)

        # Pretty print results
        print("=" * 60)
        print("Emergency Heart Failure Mortality Risk Grade (EHMRG)")
        print("=" * 60)
        print(f"Patient ID: {args.patient_id}")
        print()
        print("Component Breakdown:")
        for key, info in result["component_details"].items():
            print(f"  {key}: {info}")
        print()
        print(f"EHMRG Score: {result['ehmrg_score']}")
        print(f"Risk Grade: {result['risk_grade']}")
        print(f"7-Day Mortality Risk: {result['mortality_7d']}")
        print("=" * 60)

        # Also output as JSON
        print()
        print("JSON Output:")
        print(json.dumps(result, indent=2))
    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
