#!/usr/bin/env python3
"""
Early Cardiovascular Health Risk Score Calculator

Evaluates 10 cardiovascular health domains and counts the number with abnormalities.
Scoring Categories:
  Excellent: 0 abnormal domains
  Good: 1-3 abnormal domains
  Fair: 4-6 abnormal domains
  Poor: 7-10 abnormal domains

Reference: QxMD Early Cardiovascular Health Risk Score
https://qxmd.com/calculate/calculator_853/early-cardiovascular-health-risk-score
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def execute_sql(manager, query):
    """Execute a SQL query via MCP and return the result rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    # Result format: [{"sql_id": 0, "result": [row1, row2, ...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first_item = parsed[0] if isinstance(parsed[0], dict) else {}
        if "result" in first_item:
            res = first_item["result"]
            # If result is a string (e.g., "Query executed successfully. No results returned."), return empty list
            if isinstance(res, str):
                return []
            return res
    return parsed if isinstance(parsed, list) else []


def parse_number(value):
    """Safely parse a numeric value from a string."""
    if value is None:
        return None
    try:
        cleaned = re.sub(r'[^0-9.\-]', '', str(value).strip())
        return float(cleaned) if cleaned else None
    except (ValueError, TypeError):
        return None


def has_negated_keyword(text, keywords):
    """Check if any keyword appears in text WITHOUT being negated.

    Returns True only if the keyword is present AND not preceded by
    negation words like 'no', 'without', 'absent', 'negative for', etc.
    """
    text_lower = text.lower()
    for kw in keywords:
        start = 0
        while True:
            idx = text_lower.find(kw.lower(), start)
            if idx == -1:
                break
            prefix = text_lower[max(0, idx - 40):idx]
            negation_words = [
                'no ', 'no,', 'no.', 'without', 'absent', 'negative for',
                'not ', 'denied', 'none', 'free of', 'no evidence of',
                'no sign of', 'no signs of'
            ]
            is_negated = any(neg in prefix for neg in negation_words)
            if not is_negated:
                return True
            start = idx + len(kw)
    return False


async def assess_patient(patient_id):
    """Assess cardiovascular health across 10 domains."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient gender
        gender_result = await execute_sql(manager,
            f"SELECT gender FROM patient_information WHERE patient_id = '{patient_id}'"
        )
        gender = "Male"
        if gender_result and len(gender_result) > 0:
            gender = gender_result[0].get("gender", "Male")
        is_male = gender.strip().lower() in ["male", "m"]

        domain_results = {}

        # ================================================================
        # Domain 1: BP at rest
        # Threshold: systolic >= 140 or diastolic >= 90 = abnormal
        # Use earliest reading as resting baseline
        # ================================================================
        bp_result = await execute_sql(manager,
            f"""SELECT systolic_pressure, diastolic_pressure, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND systolic_pressure IS NOT NULL
            ORDER BY measure_time ASC LIMIT 1"""
        )
        bp_abnormal = False
        bp_detail = "No BP data available"
        if bp_result and len(bp_result) > 0:
            systolic = parse_number(bp_result[0].get("systolic_pressure"))
            diastolic = parse_number(bp_result[0].get("diastolic_pressure"))
            if systolic is not None and diastolic is not None:
                bp_abnormal = systolic >= 140 or diastolic >= 90
                bp_detail = f"BP at rest: {int(systolic)}/{int(diastolic)} mmHg"
        domain_results["BP at rest"] = {"abnormal": bp_abnormal, "detail": bp_detail}

        # ================================================================
        # Domain 2: BP post mild exercise
        # Threshold: systolic >= 200 or diastolic >= 100 = abnormal
        # ================================================================
        exercise_result = await execute_sql(manager,
            f"""SELECT exam_findings, exam_conclusion FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (exam_item_name ILIKE '%exercise%' OR exam_item_name ILIKE '%stress%'
                 OR exam_item_name ILIKE '%treadmill%' OR exam_type ILIKE '%exercise%'
                 OR exam_type ILIKE '%stress%')
            ORDER BY report_time DESC LIMIT 1"""
        )
        exercise_bp_abnormal = False
        exercise_bp_detail = "No post-exercise BP data available"
        if exercise_result and len(exercise_result) > 0:
            findings = exercise_result[0].get("exam_findings", "") or ""
            bp_match = re.findall(r'BP\s*(?:rose\s*to|of|:)?\s*(\d{2,3})\s*/\s*(\d{2,3})', findings, re.IGNORECASE)
            if not bp_match:
                bp_match = re.findall(r'(\d{2,3})\s*/\s*(\d{2,3})\s*mmHg', findings, re.IGNORECASE)
            if bp_match:
                ex_systolic = float(bp_match[-1][0])
                ex_diastolic = float(bp_match[-1][1])
                exercise_bp_abnormal = ex_systolic >= 200 or ex_diastolic >= 100
                exercise_bp_detail = f"BP post mild exercise: {int(ex_systolic)}/{int(ex_diastolic)} mmHg"
            else:
                exercise_bp_detail = "Post-exercise data found but BP values not extractable"
        domain_results["BP post mild exercise"] = {"abnormal": exercise_bp_abnormal, "detail": exercise_bp_detail}

        # ================================================================
        # Domain 3: Carotid IMT
        # Threshold: mean IMT >= 0.9 mm or plaque = abnormal
        # ================================================================
        cimt_result = await execute_sql(manager,
            f"""SELECT exam_findings, exam_conclusion FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (exam_item_name ILIKE '%carotid%' OR exam_item_name ILIKE '%CIMT%')
            ORDER BY report_time DESC LIMIT 1"""
        )
        cimt_abnormal = False
        cimt_detail = "No CIMT data available"
        if cimt_result and len(cimt_result) > 0:
            findings = cimt_result[0].get("exam_findings", "") or ""
            conclusion = cimt_result[0].get("exam_conclusion", "") or ""
            combined = findings + " " + conclusion
            # Extract IMT value
            imt_match = re.findall(r'(?:intima.media thickness|IMT)[:\s]*(\d+\.?\d*)\s*mm', combined, re.IGNORECASE)
            if not imt_match:
                imt_match = re.findall(r'(\d+\.?\d*)\s*mm', combined)
            imt_value = float(imt_match[0]) if imt_match else None
            has_plaque = has_negated_keyword(combined, ["plaque"])
            if imt_value is not None:
                cimt_abnormal = imt_value >= 0.9 or has_plaque
                cimt_detail = f"CIMT: {imt_value} mm, plaque: {'yes' if has_plaque else 'no'}"
            elif has_plaque:
                cimt_abnormal = True
                cimt_detail = "CIMT: plaque detected"
            else:
                cimt_detail = "CIMT data found but IMT value not extractable"
        domain_results["Carotid IMT"] = {"abnormal": cimt_abnormal, "detail": cimt_detail}

        # ================================================================
        # Domain 4: Abdominal aorta ultrasound
        # Threshold: diameter >= 3.0 cm or aneurysm or plaque = abnormal
        # ================================================================
        aorta_result = await execute_sql(manager,
            f"""SELECT exam_findings, exam_conclusion FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (exam_item_name ILIKE '%abdominal aorta%' OR exam_item_name ILIKE '%aorta%')
            ORDER BY report_time DESC LIMIT 1"""
        )
        aorta_abnormal = False
        aorta_detail = "No abdominal aorta data available"
        if aorta_result and len(aorta_result) > 0:
            findings = aorta_result[0].get("exam_findings", "") or ""
            conclusion = aorta_result[0].get("exam_conclusion", "") or ""
            combined = findings + " " + conclusion
            # Extract diameter
            diam_match = re.findall(r'(\d+\.?\d*)\s*cm', combined)
            diam_value = float(diam_match[0]) if diam_match else None
            has_plaque = has_negated_keyword(combined, ["plaque"])
            has_aneurysm = has_negated_keyword(combined, ["aneurysm"])
            if diam_value is not None:
                aorta_abnormal = diam_value >= 3.0 or has_aneurysm or has_plaque
                aorta_detail = f"Abdominal aorta: {diam_value} cm, aneurysm: {'yes' if has_aneurysm else 'no'}, plaque: {'yes' if has_plaque else 'no'}"
            elif has_aneurysm or has_plaque:
                aorta_abnormal = True
                aorta_detail = "Abdominal aorta: abnormal findings detected"
            else:
                aorta_detail = "Aorta data found but diameter not extractable"
        domain_results["Abdominal aorta"] = {"abnormal": aorta_abnormal, "detail": aorta_detail}

        # ================================================================
        # Domain 5: Retinal photography
        # Threshold: microaneurysms, hemorrhages, exudates, retinopathy = abnormal
        # ================================================================
        retinal_result = await execute_sql(manager,
            f"""SELECT exam_findings, exam_conclusion, summary_note FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (exam_item_name ILIKE '%retinal%' OR exam_item_name ILIKE '%fundus%'
                 OR exam_type ILIKE '%retina%' OR exam_type ILIKE '%ophthalmol%')
            ORDER BY report_time DESC LIMIT 1"""
        )
        retinal_abnormal = False
        retinal_detail = "No retinal data available"
        if retinal_result and len(retinal_result) > 0:
            findings = retinal_result[0].get("exam_findings", "") or ""
            conclusion = retinal_result[0].get("exam_conclusion", "") or ""
            summary = retinal_result[0].get("summary_note", "") or ""
            combined = findings + " " + conclusion + " " + summary
            retinal_abnormal = has_negated_keyword(combined, [
                "microaneurysm", "hemorrhag", "exudate", "retinopathy", "proliferative"
            ])
            if not retinal_abnormal:
                retinal_detail = "Retinal: no signs of retinopathy"
            else:
                retinal_detail = "Retinal: signs of retinopathy detected"
        domain_results["Retinal photography"] = {"abnormal": retinal_abnormal, "detail": retinal_detail}

        # ================================================================
        # Domain 6: Microalbuminuria
        # Threshold: urine ACR >= 3.0 mg/mmol = abnormal
        # ================================================================
        acr_result = await execute_sql(manager,
            f"""SELECT test_result, unit FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%albumin-to-creatinine%' OR test_item_name ILIKE '%ACR%'
                 OR test_item_name ILIKE '%microalbumin%' OR test_item_name ILIKE '%urine albumin%')
            ORDER BY report_time DESC LIMIT 1"""
        )
        acr_abnormal = False
        acr_detail = "No urine ACR data available"
        if acr_result and len(acr_result) > 0:
            acr_value = parse_number(acr_result[0].get("test_result"))
            acr_unit = acr_result[0].get("unit", "")
            if acr_value is not None:
                if "mg/mmol" in acr_unit:
                    acr_abnormal = acr_value >= 3.0
                elif "mg/g" in acr_unit:
                    acr_abnormal = acr_value >= 30.0
                else:
                    acr_abnormal = acr_value >= 3.0
                acr_detail = f"Urine ACR: {acr_value} {acr_unit}"
        domain_results["Microalbuminuria"] = {"abnormal": acr_abnormal, "detail": acr_detail}

        # ================================================================
        # Domain 7: NT-proBNP (surrogate for pro-BNP)
        # Threshold: > 125 pg/mL = abnormal
        # ================================================================
        bnp_result = await execute_sql(manager,
            f"""SELECT test_result, unit FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%BNP%' OR test_item_name ILIKE '%proBNP%')
            ORDER BY report_time DESC LIMIT 1"""
        )
        bnp_abnormal = False
        bnp_detail = "No NT-proBNP data available"
        if bnp_result and len(bnp_result) > 0:
            bnp_value = parse_number(bnp_result[0].get("test_result"))
            if bnp_value is not None:
                bnp_abnormal = bnp_value > 125
                bnp_detail = f"NT-proBNP: {bnp_value} pg/mL"
        domain_results["NT-proBNP"] = {"abnormal": bnp_abnormal, "detail": bnp_detail}

        # ================================================================
        # Domain 8: ECG 12-lead
        # Threshold: LVH, ischemic changes, or significant abnormalities = abnormal
        # ================================================================
        ecg_result = await execute_sql(manager,
            f"""SELECT exam_findings, exam_conclusion, summary_note FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (exam_item_name ILIKE '%ECG%' OR exam_item_name ILIKE '%electrocardiog%'
                 OR exam_type ILIKE '%ECG%')
            ORDER BY report_time DESC LIMIT 1"""
        )
        ecg_abnormal = False
        ecg_detail = "No ECG data available"
        if ecg_result and len(ecg_result) > 0:
            findings = ecg_result[0].get("exam_findings", "") or ""
            conclusion = ecg_result[0].get("exam_conclusion", "") or ""
            summary = ecg_result[0].get("summary_note", "") or ""
            combined = findings + " " + conclusion + " " + summary
            ecg_abnormal = has_negated_keyword(combined, [
                "lvh", "left ventricular hypertrophy", "ischemic",
                "st depression", "st elevation", "q wave",
                "bundle branch block", "atrial fibrillation"
            ])
            if not ecg_abnormal:
                ecg_detail = "ECG: no LVH, ischemic changes, or significant abnormalities"
            else:
                ecg_detail = "ECG: abnormal findings detected"
        domain_results["ECG 12-lead"] = {"abnormal": ecg_abnormal, "detail": ecg_detail}

        # ================================================================
        # Domain 9: Cardiac ultrasound LVMI
        # Threshold: > 115 g/m^2 (male) or > 95 g/m^2 (female) = abnormal
        # ================================================================
        echo_result = await execute_sql(manager,
            f"""SELECT exam_findings, exam_conclusion FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (exam_item_name ILIKE '%echocardi%' OR exam_item_name ILIKE '%cardiac%'
                 OR exam_type ILIKE '%echocardi%')
            ORDER BY report_time DESC LIMIT 1"""
        )
        lvmi_abnormal = False
        lvmi_detail = "No cardiac echo LVMI data available"
        if echo_result and len(echo_result) > 0:
            findings = echo_result[0].get("exam_findings", "") or ""
            conclusion = echo_result[0].get("exam_conclusion", "") or ""
            combined = findings + " " + conclusion
            lvmi_match = re.findall(r'(?:left ventricular mass index|LVMI)[:\s]*(\d+\.?\d*)\s*g/m', combined, re.IGNORECASE)
            if not lvmi_match:
                lvmi_match = re.findall(r'(\d+\.?\d*)\s*g/m', combined)
            lvmi_value = float(lvmi_match[0]) if lvmi_match else None
            if lvmi_value is not None:
                threshold = 115 if is_male else 95
                lvmi_abnormal = lvmi_value > threshold
                lvmi_detail = f"LVMI: {lvmi_value} g/m^2 ({'male' if is_male else 'female'}, threshold: {threshold})"
            else:
                lvmi_detail = "Echo data found but LVMI not extractable"
        domain_results["Cardiac echo LVMI"] = {"abnormal": lvmi_abnormal, "detail": lvmi_detail}

        # ================================================================
        # Domain 10: Large vessel endothelial function
        # Threshold: impaired or borderline impaired = abnormal
        # ================================================================
        endothelial_result = await execute_sql(manager,
            f"""SELECT exam_findings, exam_conclusion, summary_note FROM examination_report
            WHERE patient_id = '{patient_id}'
            AND (exam_item_name ILIKE '%endothelial%' OR exam_type ILIKE '%vascular function%')
            ORDER BY report_time DESC LIMIT 1"""
        )
        endothelial_abnormal = False
        endothelial_detail = "No endothelial function data available"
        if endothelial_result and len(endothelial_result) > 0:
            findings = endothelial_result[0].get("exam_findings", "") or ""
            conclusion = endothelial_result[0].get("exam_conclusion", "") or ""
            summary = endothelial_result[0].get("summary_note", "") or ""
            combined = findings + " " + conclusion + " " + summary
            endothelial_abnormal = has_negated_keyword(combined, [
                "impaired", "borderline", "dysfunction"
            ])
            if not endothelial_abnormal:
                endothelial_detail = "Endothelial: normal function"
            else:
                endothelial_detail = "Endothelial: impaired or borderline impaired"
        domain_results["Endothelial function"] = {"abnormal": endothelial_abnormal, "detail": endothelial_detail}

        # ================================================================
        # Calculate total score
        # ================================================================
        abnormal_count = sum(1 for d in domain_results.values() if d["abnormal"])
        if abnormal_count == 0:
            category = "Excellent"
        elif abnormal_count <= 3:
            category = "Good"
        elif abnormal_count <= 6:
            category = "Fair"
        else:
            category = "Poor"

        return {
            "patient_id": patient_id,
            "gender": gender,
            "total_score": abnormal_count,
            "category": category,
            "domain_details": domain_results
        }

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Early Cardiovascular Health Risk Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    result = asyncio.run(assess_patient(args.patient_id))

    print("=" * 70)
    print("EARLY CARDIOVASCULAR HEALTH RISK SCORE")
    print("=" * 70)
    print(f"Patient ID: {result['patient_id']}")
    print(f"Gender: {result['gender']}")
    print()
    print("DOMAIN ASSESSMENT:")
    print("-" * 70)
    for domain, info in result["domain_details"].items():
        status = "ABNORMAL" if info["abnormal"] else "NORMAL"
        print(f"  {domain}: {status}")
        print(f"    -> {info['detail']}")
    print("-" * 70)
    print()
    print(f"TOTAL ABNORMAL DOMAINS: {result['total_score']} out of 10")
    print(f"OVERALL CATEGORY: {result['category']}")
    print()
    print("INTERPRETATION:")
    categories = {
        "Excellent": "No current evidence of cardiovascular organ damage; maintain current preventive strategies.",
        "Good": "Minor abnormalities detected; targeted interventions for affected domains recommended.",
        "Fair": "Multiple domains affected; aggressive multifactorial intervention warranted.",
        "Poor": "Extensive cardiovascular involvement; intensive management and close follow-up required."
    }
    print(f"  {categories.get(result['category'], '')}")
    print("=" * 70)


if __name__ == "__main__":
    main()