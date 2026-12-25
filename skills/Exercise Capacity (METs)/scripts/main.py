#!/usr/bin/env python3
"""
Exercise Capacity (METs) Calculator

Estimates metabolic equivalents from treadmill speed and incline
using the ACSM metabolic equation for walking.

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


def parse_mcp_result(result) -> list:
    """Parse MCP tool result, handling various formats."""
    if result is None:
        return []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = result

    if isinstance(parsed, list):
        if len(parsed) > 0 and isinstance(parsed[0], dict):
            if "result" in parsed[0]:
                all_rows = []
                for item in parsed:
                    inner = item.get("result", [])
                    if isinstance(inner, list):
                        all_rows.extend(inner)
                    elif isinstance(inner, dict):
                        all_rows.append(inner)
                return all_rows
            else:
                return parsed
        return parsed
    elif isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list):
                return inner
            else:
                return [inner]
        return [parsed]
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch treadmill/exercise data from patient's medical records."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        sql = f"""
        SELECT present_illness, document_content
        FROM admission_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY create_time DESC
        LIMIT 5;
        """
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql}
        )

        rows = parse_mcp_result(result)

        sql2 = f"""
        SELECT exam_findings, exam_conclusion, medical_history
        FROM examination_report
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY exam_time DESC
        LIMIT 10;
        """
        result2 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql2}
        )

        rows2 = parse_mcp_result(result2)

        return {
            "admission_records": rows if rows else [],
            "examination_reports": rows2 if rows2 else []
        }
    finally:
        await manager.cleanup()


def parse_treadmill_data(text: str) -> dict:
    """
    Parse treadmill speed (mph) and grade (%) from clinical text.
    """
    speed = None
    grade = None

    # Check for Bruce protocol stage references first
    bruce_stages = {
        'stage 1': (1.7, 10),
        'stage 2': (2.5, 12),
        'stage 3': (3.4, 14),
        'stage 4': (4.2, 16),
        'stage 5': (5.0, 18),
    }
    modified_bruce = {
        'stage 0': (1.7, 0),
        'stage 0.5': (1.7, 5),
    }
    all_stages = {**bruce_stages, **modified_bruce}
    for stage_name, (s, g) in all_stages.items():
        if re.search(rf'bruce[^,]*{re.escape(stage_name)}', text, re.IGNORECASE):
            speed = s
            grade = g
            break

    # Pattern for speed: number followed by mph
    if speed is None:
        speed_patterns = [
            r'(\d+\.?\d*)\s*mph',
            r'(\d+\.?\d*)\s*miles\s*per\s*hour',
            r'speed\s*(?:of\s*)?(\d+\.?\d*)',
        ]
        for pat in speed_patterns:
            match = re.search(pat, text, re.IGNORECASE)
            if match:
                speed = float(match.group(1))
                break

    # Pattern for grade/incline: number followed by % and incline/grade
    grade_patterns = [
        r'(\d+\.?\d*)\s*%\s*incline',
        r'(\d+\.?\d*)\s*%\s*grade',
        r'incline\s*(?:of\s*)?(\d+\.?\d*)\s*%',
        r'grade\s*(?:of\s*)?(\d+\.?\d*)\s*%',
        r'(\d+\.?\d*)\s*%\s*gradient',
    ]
    for pat in grade_patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            grade = float(match.group(1))
            break

    # Broader fallback: any percentage near incline/grade keywords
    if grade is None:
        if re.search(r'incline|grade|gradient', text, re.IGNORECASE):
            match = re.search(r'(\d+\.?\d*)\s*%', text)
            if match:
                grade = float(match.group(1))

    return {"speed_mph": speed, "grade_percent": grade}


def estimate_from_clinical_context(text: str) -> dict:
    """
    Estimate treadmill parameters from clinical descriptors when explicit
    speed/grade data are not available.

    Uses exercise intensity descriptors (mild, moderate, vigorous) and
    hemodynamic response to estimate reasonable treadmill parameters.
    """
    text_lower = text.lower()
    speed = None
    grade = None
    estimation_method = None

    # Check for exercise intensity descriptors
    if re.search(r'mild\s*exercise|mild\s*exertion|light\s*exercise|low[- ]?level\s*exercise', text_lower):
        speed = 1.7
        grade = 10.0
        estimation_method = "Clinical descriptor 'mild exercise' mapped to Bruce Protocol Stage 1 equivalent (1.7 mph, 10% grade)"
    elif re.search(r'moderate\s*exercise|moderate\s*exertion', text_lower):
        speed = 2.5
        grade = 12.0
        estimation_method = "Clinical descriptor 'moderate exercise' mapped to Bruce Protocol Stage 2 equivalent (2.5 mph, 12% grade)"
    elif re.search(r'vigorous|heavy|strenuous\s*exercise', text_lower):
        speed = 3.4
        grade = 14.0
        estimation_method = "Clinical descriptor 'vigorous exercise' mapped to Bruce Protocol Stage 3 equivalent (3.4 mph, 14% grade)"

    # Check hemodynamic response for consistency / fallback
    bp_match = re.search(
        r'BP\s*(?:increased|rose|went)\s*from\s*(\d+)/\d+\s*(?:mmHg)?\s*(?:at\s*rest)?\s*to\s*(\d+)/\d+',
        text, re.IGNORECASE
    )
    if bp_match:
        rest_sbp = int(bp_match.group(1))
        exercise_sbp = int(bp_match.group(2))
        sbp_rise = exercise_sbp - rest_sbp
        if speed is None:
            if sbp_rise <= 15:
                speed = 1.7
                grade = 10.0
                estimation_method = f"SBP rise of {sbp_rise} mmHg consistent with mild exercise -> Bruce Stage 1 equivalent (1.7 mph, 10% grade)"
            elif sbp_rise <= 30:
                speed = 2.5
                grade = 12.0
                estimation_method = f"SBP rise of {sbp_rise} mmHg consistent with moderate exercise -> Bruce Stage 2 equivalent (2.5 mph, 12% grade)"
            else:
                speed = 3.4
                grade = 14.0
                estimation_method = f"SBP rise of {sbp_rise} mmHg consistent with vigorous exercise -> Bruce Stage 3 equivalent (3.4 mph, 14% grade)"

    return {
        "speed_mph": speed,
        "grade_percent": grade,
        "estimation_method": estimation_method
    }


def calculate_mets(speed_mph: float, grade_percent: float) -> dict:
    """
    Calculate METs using the ACSM metabolic equation for walking.

    VO2 = 0.1 * speed(m/min) + 1.8 * speed(m/min) * grade(decimal) + 3.5
    METs = VO2 / 3.5
    """
    speed_m_min = speed_mph * 26.8
    grade_decimal = grade_percent / 100.0

    vo2_horizontal = 0.1 * speed_m_min
    vo2_vertical = 1.8 * speed_m_min * grade_decimal
    vo2_resting = 3.5
    vo2 = vo2_horizontal + vo2_vertical + vo2_resting

    mets = vo2 / 3.5

    if mets < 4:
        category = "Poor (<4 METs)"
        category_detail = "Additional cardiac workup may be warranted before surgery."
    elif mets < 7:
        category = "Moderate (4-7 METs)"
        category_detail = "Generally adequate functional capacity for surgery."
    elif mets <= 10:
        category = "Good (7-10 METs)"
        category_detail = "Good functional capacity; low perioperative cardiac risk."
    else:
        category = "Excellent (>10 METs)"
        category_detail = "Excellent functional capacity; very low perioperative cardiac risk."

    return {
        "speed_mph": speed_mph,
        "speed_m_per_min": round(speed_m_min, 2),
        "grade_percent": grade_percent,
        "grade_decimal": grade_decimal,
        "vo2_horizontal": round(vo2_horizontal, 2),
        "vo2_vertical": round(vo2_vertical, 2),
        "vo2_resting": vo2_resting,
        "vo2_ml_kg_min": round(vo2, 2),
        "mets": round(mets, 1),
        "functional_capacity_category": category,
        "clinical_interpretation": category_detail,
        "meets_4_met_threshold": mets >= 4.0
    }


async def main():
    parser = argparse.ArgumentParser(description="Exercise Capacity (METs) Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--speed_mph", type=float, default=None, help="Treadmill speed in mph (override)")
    parser.add_argument("--grade_percent", type=float, default=None, help="Treadmill grade in %% (override)")
    args = parser.parse_args()

    patient_id = args.patient_id
    print(f"=" * 60)
    print(f"Exercise Capacity (METs) Calculator")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 60)

    # Fetch patient data
    data = await fetch_patient_data(patient_id)

    # Apply command-line overrides if provided
    if args.speed_mph is not None and args.grade_percent is not None:
        treadmill_data = {"speed_mph": args.speed_mph, "grade_percent": args.grade_percent}
        estimation_method = "Command-line override"
        print(f"\nUsing command-line override values:")
        print(f"  Speed: {args.speed_mph} mph")
        print(f"  Grade:  {args.grade_percent}%")
    else:
        treadmill_data = {"speed_mph": None, "grade_percent": None}
        estimation_method = None

    # Search database if no command-line overrides
    if treadmill_data["speed_mph"] is None:
        # Check admission records for explicit treadmill data
        for record in data.get("admission_records", []):
            for field in ["present_illness", "document_content"]:
                text = record.get(field, "") or ""
                parsed = parse_treadmill_data(text)
                if parsed["speed_mph"] is not None:
                    treadmill_data = parsed
                    print(f"\nFound treadmill data in admission record ({field}):")
                    print(f"  Source excerpt: {text[:200]}")
                    break
            if treadmill_data["speed_mph"] is not None:
                break

        # Check examination reports for explicit treadmill data
        if treadmill_data["speed_mph"] is None:
            for record in data.get("examination_reports", []):
                for field in ["exam_findings", "exam_conclusion", "medical_history"]:
                    text = record.get(field, "") or ""
                    parsed = parse_treadmill_data(text)
                    if parsed["speed_mph"] is not None:
                        treadmill_data = parsed
                        print(f"\nFound treadmill data in examination report ({field}):")
                        print(f"  Source excerpt: {text[:200]}")
                        break
                if treadmill_data["speed_mph"] is not None:
                    break

        # If no explicit data found, try clinical context estimation
        if treadmill_data["speed_mph"] is None:
            print("\n⚠ No explicit treadmill speed/grade found in records.")
            print("Attempting estimation from clinical context...")

            all_texts = []
            for record in data.get("admission_records", []):
                for field in ["present_illness", "document_content"]:
                    t = record.get(field, "") or ""
                    if t:
                        all_texts.append(t)
            for record in data.get("examination_reports", []):
                for field in ["exam_findings", "exam_conclusion", "medical_history"]:
                    t = record.get(field, "") or ""
                    if t:
                        all_texts.append(t)

            combined_text = " ".join(all_texts)
            estimated = estimate_from_clinical_context(combined_text)

            if estimated["speed_mph"] is not None:
                treadmill_data = {
                    "speed_mph": estimated["speed_mph"],
                    "grade_percent": estimated["grade_percent"]
                }
                estimation_method = estimated["estimation_method"]
                print(f"\n  Estimation method: {estimation_method}")
            else:
                print("ERROR: Could not estimate treadmill parameters from clinical context.")
                print("Please provide speed (mph) and grade (%) manually via --speed_mph and --grade_percent.")
                sys.exit(1)

    # If grade is missing, default to 0% (level ground)
    if treadmill_data["grade_percent"] is None:
        treadmill_data["grade_percent"] = 0.0
        print("\n⚠ No incline/grade data found; assuming 0% (level ground).")

    print(f"\nTreadmill Parameters Used:")
    print(f"  Speed: {treadmill_data['speed_mph']} mph")
    print(f"  Grade:  {treadmill_data['grade_percent']}%")
    if estimation_method:
        print(f"  Source: {estimation_method}")

    # Calculate METs
    results = calculate_mets(
        speed_mph=treadmill_data["speed_mph"],
        grade_percent=treadmill_data["grade_percent"]
    )

    print(f"\n--- ACSM Walking Equation Results ---")
    print(f"  Speed conversion:  {results['speed_mph']} mph = {results['speed_m_per_min']} m/min")
    print(f"  Grade conversion:  {results['grade_percent']}% = {results['grade_decimal']}")
    print(f"\n  VO2 Components:")
    print(f"    Horizontal:  0.1 x {results['speed_m_per_min']} = {results['vo2_horizontal']} mL/kg/min")
    print(f"    Vertical:    1.8 x {results['speed_m_per_min']} x {results['grade_decimal']} = {results['vo2_vertical']} mL/kg/min")
    print(f"    Resting:     {results['vo2_resting']} mL/kg/min")
    print(f"    -------------------------------")
    print(f"    Total VO2:   {results['vo2_ml_kg_min']} mL/kg/min")
    print(f"\n  METs:  {results['vo2_ml_kg_min']} / 3.5 = {results['mets']} METs")
    print(f"\n--- Functional Capacity Assessment ---")
    print(f"  Category: {results['functional_capacity_category']}")
    print(f"  Meets >=4 METs threshold: {'YES' if results['meets_4_met_threshold'] else 'NO'}")
    print(f"  Clinical Interpretation: {results['clinical_interpretation']}")

    # Exercise prescription guidance
    print(f"\n--- Exercise Prescription Guidance ---")
    mets = results['mets']
    if mets < 4:
        print(f"  Current estimated capacity: {mets} METs (Poor)")
        print(f"  Recommended starting intensity: Low (2-3 METs, e.g., slow walking)")
        print(f"  Target: Progress toward 4+ METs through gradual activity increases.")
    elif mets < 7:
        print(f"  Current estimated capacity: {mets} METs (Moderate)")
        print(f"  Recommended exercise intensity: Moderate (3-5 METs, e.g., brisk walking at 3-3.5 mph)")
        print(f"  Target: 150 min/week of moderate-intensity aerobic activity.")
        print(f"  Can progress to higher intensities as tolerated.")
    elif mets <= 10:
        print(f"  Current estimated capacity: {mets} METs (Good)")
        print(f"  Recommended exercise intensity: Moderate-to-vigorous (5-8 METs, e.g., jogging, cycling)")
        print(f"  Target: 150 min/week moderate or 75 min/week vigorous activity.")
    else:
        print(f"  Current estimated capacity: {mets} METs (Excellent)")
        print(f"  Recommended exercise intensity: Vigorous (8+ METs, e.g., running, competitive sports)")
        print(f"  Target: Maintain current fitness level with varied activities.")

    print(f"\n" + "=" * 60)

    # Output JSON for programmatic use
    output = {
        "patient_id": patient_id,
        "estimation_method": estimation_method,
        **results
    }
    print(f"\nJSON Output:")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
