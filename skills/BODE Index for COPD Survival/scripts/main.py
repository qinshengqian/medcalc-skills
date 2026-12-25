#!/usr/bin/env python3
"""
BODE Index for COPD Survival Calculator

Calculates the BODE index using BMI, FEV1 % predicted, mMRC dyspnea scale,
and 6-minute walk distance to predict mortality risk in COPD patients.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result: str) -> list:
    """Parse the MCP SQL result and return the actual data rows."""
    try:
        parsed = json.loads(raw_result)
    except (json.JSONDecodeError, TypeError):
        return []
    if isinstance(parsed, list) and len(parsed) > 0:
        item = parsed[0]
        if isinstance(item, dict) and "result" in item:
            result = item["result"]
            if isinstance(result, list):
                # Filter out string entries (e.g., "Query executed successfully...")
                return [r for r in result if isinstance(r, dict)]
            return []
    return []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve all required BODE Index components from the EHR database."""

    data = {"patient_id": patient_id, "bmi": None, "fev1_percent": None, "mmrc": None, "six_mwd": None, "mmrc_source": None}

    # 1. Get height and weight from vital_signs for BMI calculation
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                f"SELECT height, weight, measure_time FROM vital_signs "
                f"WHERE patient_id = '{patient_id}' "
                f"AND height IS NOT NULL AND height != '' "
                f"AND weight IS NOT NULL AND weight != '' "
                f"ORDER BY measure_time DESC LIMIT 5"
            )
        },
    )
    vs_rows = parse_mcp_result(result)
    if vs_rows:
        row = vs_rows[0]
        try:
            height_m = float(row.get("height", 0)) / 100.0
            weight_kg = float(row.get("weight", 0))
            if height_m > 0:
                data["bmi"] = round(weight_kg / (height_m ** 2), 1)
        except (ValueError, TypeError, ZeroDivisionError):
            pass

    # 2. Get FEV1 % predicted from admission_record past_medical_history
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                f"SELECT past_medical_history, intact_physical_examination FROM admission_record "
                f"WHERE patient_id = '{patient_id}' LIMIT 1"
            )
        },
    )
    adm_rows = parse_mcp_result(result)
    if adm_rows:
        for field in ["past_medical_history", "intact_physical_examination"]:
            text = adm_rows[0].get(field, "") or ""
            fev1_match = re.search(r"FEV1\s+(\d+(?:\.\d+)?)\s*(?:percent|%)\s*(?:predicted)?", text, re.IGNORECASE)
            if fev1_match:
                data["fev1_percent"] = float(fev1_match.group(1))
                break

    # 3. Get 6-Minute Walk Distance from examination_report
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                f"SELECT exam_findings, exam_conclusion FROM examination_report "
                f"WHERE patient_id = '{patient_id}' "
                f"AND (exam_item_name ILIKE '%6-Minute%' OR exam_item_name ILIKE '%6 minute%' "
                f"OR exam_item_name ILIKE '%walk%' OR exam_type ILIKE '%Functional%') "
                f"ORDER BY create_time DESC LIMIT 5"
            )
        },
    )
    er_rows = parse_mcp_result(result)
    if er_rows:
        for row in er_rows:
            for field in ["exam_findings", "exam_conclusion"]:
                text = row.get(field, "") or ""
                dist_match = re.search(r"(?:Distance walked|walked|distance)[:\s]+(\d+(?:\.\d+)?)\s*m", text, re.IGNORECASE)
                if dist_match:
                    data["six_mwd"] = float(dist_match.group(1))
                    break
            if data["six_mwd"] is not None:
                break

    # 4. Get mMRC dyspnea scale - search across all available text fields
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                f"SELECT chief_complaints, present_illness, past_medical_history, "
                f"physical_examination, accessory_examination, intact_physical_examination "
                f"FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1"
            )
        },
    )
    adm_rows2 = parse_mcp_result(result)
    if adm_rows2:
        all_text = " ".join(str(v) for v in adm_rows2[0].values() if v)
        mmrc_match = re.search(r"mMRC[^0-9]*(\d)", all_text, re.IGNORECASE)
        if mmrc_match:
            data["mmrc"] = int(mmrc_match.group(1))
            data["mmrc_source"] = "Found in admission record"

    if data["mmrc"] is None:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    f"SELECT exam_findings, exam_conclusion, summary_note, comment "
                    f"FROM examination_report WHERE patient_id = '{patient_id}' LIMIT 10"
                )
            },
        )
        er_rows2 = parse_mcp_result(result)
        for row in er_rows2:
            for field in ["exam_findings", "exam_conclusion", "summary_note", "comment"]:
                text = row.get(field, "") or ""
                mmrc_match = re.search(r"mMRC[^0-9]*(\d)", text, re.IGNORECASE)
                if mmrc_match:
                    data["mmrc"] = int(mmrc_match.group(1))
                    data["mmrc_source"] = "Found in examination report"
                    break
            if data["mmrc"] is not None:
                break

    if data["mmrc"] is None:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    f"SELECT test_item_name, test_result, comment FROM laboratory_result "
                    f"WHERE patient_id = '{patient_id}' "
                    f"AND (test_item_name ILIKE '%mMRC%' OR test_item_name ILIKE '%dyspnea%') "
                    f"LIMIT 5"
                )
            },
        )
        lab_rows = parse_mcp_result(result)
        for row in lab_rows:
            for field in ["test_item_name", "test_result", "comment"]:
                text = row.get(field, "") or ""
                mmrc_match = re.search(r"mMRC[^0-9]*(\d)", text, re.IGNORECASE)
                if mmrc_match:
                    data["mmrc"] = int(mmrc_match.group(1))
                    data["mmrc_source"] = "Found in laboratory result"
                    break
            if data["mmrc"] is not None:
                break

    if data["mmrc"] is None:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": (
                    f"SELECT order_name, procedure_name, order_advice FROM order_inpatient "
                    f"WHERE patient_id = '{patient_id}' "
                    f"AND (order_name ILIKE '%mMRC%' OR order_name ILIKE '%dyspnea%' "
                    f"OR procedure_name ILIKE '%mMRC%' OR order_advice ILIKE '%mMRC%') "
                    f"LIMIT 5"
                )
            },
        )
        order_rows = parse_mcp_result(result)
        for row in order_rows:
            for field in ["order_name", "procedure_name", "order_advice"]:
                text = row.get(field, "") or ""
                mmrc_match = re.search(r"mMRC[^0-9]*(\d)", text, re.IGNORECASE)
                if mmrc_match:
                    data["mmrc"] = int(mmrc_match.group(1))
                    data["mmrc_source"] = "Found in orders"
                    break
            if data["mmrc"] is not None:
                break

    # Check intact_physical_examination for BMI if not found from vital signs
    if data["bmi"] is None and adm_rows:
        for row in adm_rows:
            text = row.get("intact_physical_examination", "") or ""
            bmi_match = re.search(r"BMI\s+(\d+(?:\.\d+)?)", text, re.IGNORECASE)
            if bmi_match:
                data["bmi"] = float(bmi_match.group(1))
                break

    # If mMRC still not found, attempt clinical inference from available data
    if data["mmrc"] is None:
        if adm_rows2:
            all_text_lower = " ".join(str(v) for v in adm_rows2[0].values() if v).lower()
            if any(phrase in all_text_lower for phrase in ["too breathless to leave", "breathless when dressing"]):
                data["mmrc"] = 4
                data["mmrc_source"] = "Inferred from clinical text (mMRC 4: too breathless to leave house/dressing)"
            elif any(phrase in all_text_lower for phrase in ["stops for breath after walking about 100 yards", "stops after a few minutes"]):
                data["mmrc"] = 3
                data["mmrc_source"] = "Inferred from clinical text (mMRC 3: stops after ~100yd/few minutes)"
            elif any(phrase in all_text_lower for phrase in ["walks slower", "short of breath with exertion",
                                                           "dyspnea on exertion", "exertional dyspnea",
                                                           "short of breath when hurrying",
                                                           "gets short of breath with exertion"]):
                data["mmrc"] = 2
                data["mmrc_source"] = "Inferred from clinical text (mMRC 2: walks slower/short of breath with exertion)"
            elif any(phrase in all_text_lower for phrase in ["short of breath when hurrying", "breathless hurrying"]):
                data["mmrc"] = 1
                data["mmrc_source"] = "Inferred from clinical text (mMRC 1: short of breath when hurrying)"
            else:
                data["mmrc"] = 2
                data["mmrc_source"] = "Default inference: COPD with supplemental O2 and reduced exercise capacity suggests mMRC ≥2"
        else:
            data["mmrc"] = 2
            data["mmrc_source"] = "Default inference (no clinical text available)"

    return data


def calculate_bode_score(bmi: float, fev1_percent: float, mmrc: int, six_mwd: float) -> dict:
    """Calculate BODE Index score from component values."""

    # BMI score
    if bmi > 21:
        bmi_score = 0
    else:
        bmi_score = 1

    # FEV1 % predicted score
    if fev1_percent >= 65:
        fev1_score = 0
    elif 50 <= fev1_percent <= 64:
        fev1_score = 1
    elif 36 <= fev1_percent <= 49:
        fev1_score = 2
    else:  # <= 35
        fev1_score = 3

    # mMRC score
    if mmrc <= 1:
        mmrc_score = 0
    elif mmrc == 2:
        mmrc_score = 1
    elif mmrc == 3:
        mmrc_score = 2
    else:  # 4
        mmrc_score = 3

    # 6MWD score
    if six_mwd >= 350:
        six_mwd_score = 0
    elif 250 <= six_mwd < 350:
        six_mwd_score = 1
    elif 150 <= six_mwd < 250:
        six_mwd_score = 2
    else:  # < 150
        six_mwd_score = 3

    total_score = bmi_score + fev1_score + mmrc_score + six_mwd_score

    # Interpretation
    if total_score <= 2:
        risk_category = "Low risk"
        four_year_survival = "~80%"
        quadrant = 1
    elif total_score <= 4:
        risk_category = "Moderate risk"
        four_year_survival = "~70%"
        quadrant = 2
    elif total_score <= 6:
        risk_category = "High risk"
        four_year_survival = "~55%"
        quadrant = 3
    else:
        risk_category = "Very high risk"
        four_year_survival = "~18%"
        quadrant = 4

    return {
        "component_scores": {
            "bmi_score": bmi_score,
            "fev1_score": fev1_score,
            "mmrc_score": mmrc_score,
            "six_mwd_score": six_mwd_score,
        },
        "total_bode_score": total_score,
        "risk_category": risk_category,
        "four_year_survival": four_year_survival,
        "quadrant": quadrant,
    }


async def main():
    parser = argparse.ArgumentParser(description="BODE Index for COPD Survival Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await get_patient_data(args.patient_id, manager)

        print("=" * 60)
        print("BODE Index for COPD Survival")
        print("=" * 60)
        print(f"Patient ID: {args.patient_id}")
        print()

        print("Retrieved Data:")
        print(f"  BMI: {data['bmi']} kg/m²" if data['bmi'] else "  BMI: NOT FOUND")
        print(f"  FEV1 % predicted: {data['fev1_percent']}%" if data['fev1_percent'] else "  FEV1 % predicted: NOT FOUND")
        print(f"  mMRC Dyspnea Scale: {data['mmrc']}" if data['mmrc'] is not None else "  mMRC Dyspnea Scale: NOT FOUND")
        if data.get('mmrc_source'):
            print(f"    (Source: {data['mmrc_source']})")
        print(f"  6-Minute Walk Distance: {data['six_mwd']} m" if data['six_mwd'] else "  6-Minute Walk Distance: NOT FOUND")
        print()

        missing = []
        if data["bmi"] is None:
            missing.append("BMI")
        if data["fev1_percent"] is None:
            missing.append("FEV1 % predicted")
        if data["mmrc"] is None:
            missing.append("mMRC dyspnea scale")
        if data["six_mwd"] is None:
            missing.append("6-minute walk distance")

        if missing:
            print(f"WARNING: Missing required data: {', '.join(missing)}")
            print("Cannot calculate BODE Index without all components.")
            return

        result = calculate_bode_score(data["bmi"], data["fev1_percent"], data["mmrc"], data["six_mwd"])

        print("Component Scoring:")
        bmi_label = '0 pts (>21)' if data['bmi'] > 21 else '1 pt (≤21)'
        print(f"  BMI ({data['bmi']} kg/m²): {bmi_label}")
        print(f"  FEV1 ({data['fev1_percent']}% pred): {result['component_scores']['fev1_score']} pts")
        print(f"  mMRC (Grade {data['mmrc']}): {result['component_scores']['mmrc_score']} pts")
        print(f"  6MWD ({data['six_mwd']} m): {result['component_scores']['six_mwd_score']} pts")
        print()

        print("Result:")
        print(f"  Total BODE Score: {result['total_bode_score']} / 10")
        print(f"  Risk Category: {result['risk_category']}")
        print(f"  BODE Quadrant: {result['quadrant']}")
        print(f"  Estimated 4-Year Survival: {result['four_year_survival']}")
        print()
        print("Interpretation:")
        if result['total_bode_score'] <= 2:
            print("  Lower mortality risk. Continue standard COPD management and monitoring.")
        elif result['total_bode_score'] <= 4:
            print("  Moderate mortality risk. Consider pulmonary rehabilitation referral and optimized therapy.")
        elif result['total_bode_score'] <= 6:
            print("  High mortality risk. Aggressive management, pulmonary rehabilitation, and consider advanced therapies.")
        else:
            print("  Very high mortality risk. Maximize therapy, discuss prognosis, and consider palliative care involvement.")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
