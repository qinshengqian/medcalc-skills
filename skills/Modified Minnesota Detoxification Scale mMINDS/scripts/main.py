#!/usr/bin/env python3
"""
Modified Minnesota Detoxification Scale (mMINDS) Calculator

Calculates the mMINDS score for alcohol withdrawal severity assessment.
This objective, observer-rated scale does not rely on patient self-report,
making it suitable for sedated or non-cooperative patients.

mMINDS Scoring Criteria (total 0-46):
  Pulse:              <90=0, 90-110=1, >110=2
  Diastolic BP:       <90=0, 90-110=1, >110=2
  Tremor:             absent=0, slight=2, moderate=4, severe=6
  Sweat:              absent=0, barely/moist=2, beads=4, drenching=6
  Hallucinations:     absent=0, mild=1, moderate=2, severe=3
  Agitation (RASS):   RASS<=0=0, RASS+1=3, RASS+2=6, RASS>=+3=9
  Orientation:        x3=0, x2=2, x1=4, disoriented=6
  Delusions:          absent=0, present=6
  Seizures:           not seizing=0, actively seizing=6

*If unable to assess due to oversedation or MV, score = 0.
"""

import os
import re
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Query EHR database for patient vital signs and clinical findings."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, measure_time, heart_rate, pulse,
                   systolic_pressure, diastolic_pressure, temperature, breathe
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC LIMIT 5
            """
        }
    )

    # Query examination reports for clinical findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, exam_findings, exam_conclusion,
                   medical_history, clinic_diag_name, summary_note,
                   intact_exam_report, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC LIMIT 5
            """
        }
    )

    await manager.cleanup()

    # Parse results
    vitals_data = json.loads(vitals_result) if isinstance(vitals_result, str) else vitals_result
    exam_data = json.loads(exam_result) if isinstance(exam_result, str) else exam_result

    return {
        "vitals": vitals_data,
        "exam": exam_data
    }


def parse_sql_results(data) -> list:
    """Parse SQL results from MCP executor format.
    Handles format: [{"sql_id": 0, "result": [...]}]
    """
    if isinstance(data, dict) and "result" in data:
        results = data["result"]
        if isinstance(results, str):
            results = json.loads(results)
        return results if isinstance(results, list) else []
    elif isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            results = first["result"]
            if isinstance(results, str):
                results = json.loads(results)
            return results if isinstance(results, list) else []
        return data
    return []


def extract_vitals(vitals_data) -> dict:
    """Extract and parse vital signs from EHR query results."""
    results = parse_sql_results(vitals_data)
    if not results:
        return {}

    vs = results[0]
    if not isinstance(vs, dict):
        return {}

    parsed = {}

    # Parse heart rate / pulse
    hr_str = vs.get("heart_rate") or vs.get("pulse", "")
    if hr_str:
        try:
            parsed["pulse"] = float(str(hr_str).split()[0])
        except (ValueError, IndexError):
            pass

    # Parse diastolic BP
    dbp_str = vs.get("diastolic_pressure", "")
    if dbp_str:
        try:
            parsed["diastolic_bp"] = float(str(dbp_str).split()[0])
        except (ValueError, IndexError):
            pass

    # Parse systolic BP
    sbp_str = vs.get("systolic_pressure", "")
    if sbp_str:
        try:
            parsed["systolic_bp"] = float(str(sbp_str).split()[0])
        except (ValueError, IndexError):
            pass

    # Parse temperature
    temp_str = vs.get("temperature", "")
    if temp_str:
        try:
            parsed["temperature"] = float(str(temp_str).split()[0])
        except (ValueError, IndexError):
            pass

    return parsed


def extract_clinical_findings(exam_data) -> str:
    """Extract and combine clinical findings text from exam reports."""
    results = parse_sql_results(exam_data)
    if not results:
        return ""

    e = results[0]
    if not isinstance(e, dict):
        return ""

    combined = " ".join([
        e.get("exam_findings", "") or "",
        e.get("exam_conclusion", "") or "",
        e.get("summary_note", "") or "",
        e.get("intact_exam_report", "") or "",
        e.get("medical_history", "") or ""
    ]).lower()

    return combined


def assess_mminds(clinical_findings: str, vitals: dict) -> dict:
    """
    Assess mMINDS score based on clinical findings and vital signs.

    Maps EHR-documented observations to mMINDS items.
    Key rule: if unable to assess due to oversedation or MV, score = 0.
    """
    item_scores = {}

    # 1. Pulse (beats/min)
    pulse = vitals.get("pulse")
    if pulse is not None:
        if pulse < 90:
            item_scores["Pulse"] = 0
        elif 90 <= pulse <= 110:
            item_scores["Pulse"] = 1
        else:
            item_scores["Pulse"] = 2
    else:
        item_scores["Pulse"] = 0

    # 2. Diastolic BP (mmHg)
    dbp = vitals.get("diastolic_bp")
    if dbp is not None:
        if dbp < 90:
            item_scores["Diastolic BP"] = 0
        elif 90 <= dbp <= 110:
            item_scores["Diastolic BP"] = 1
        else:
            item_scores["Diastolic BP"] = 2
    else:
        item_scores["Diastolic BP"] = 0

    # 3. Tremor
    if "severe tremor" in clinical_findings or "severe - noticeable" in clinical_findings:
        item_scores["Tremor"] = 6
    elif "moderate tremor" in clinical_findings:
        item_scores["Tremor"] = 4
    elif "mild tremor" in clinical_findings or "fine tremor" in clinical_findings:
        item_scores["Tremor"] = 2
    elif "slight" in clinical_findings and "tremor" in clinical_findings:
        item_scores["Tremor"] = 2
    elif "tremulous" in clinical_findings or "tremor" in clinical_findings:
        item_scores["Tremor"] = 4
    elif "no tremor" in clinical_findings or "tremor absent" in clinical_findings:
        item_scores["Tremor"] = 0
    else:
        item_scores["Tremor"] = 0

    # 4. Sweat
    if "drenching" in clinical_findings:
        item_scores["Sweat"] = 6
    elif "beads" in clinical_findings and "sweat" in clinical_findings:
        item_scores["Sweat"] = 4
    elif "beads of sweat" in clinical_findings:
        item_scores["Sweat"] = 4
    elif "no diaphoresis" in clinical_findings or "no sweat" in clinical_findings:
        item_scores["Sweat"] = 0
    elif "diaphoretic" in clinical_findings or "diaphoresis" in clinical_findings:
        if "marked" in clinical_findings or "heavy" in clinical_findings or "beads" in clinical_findings:
            item_scores["Sweat"] = 4
        elif "mildly" in clinical_findings or "mild" in clinical_findings:
            item_scores["Sweat"] = 2
        else:
            item_scores["Sweat"] = 4
    elif "moist palms" in clinical_findings or ("barely" in clinical_findings and "sweat" in clinical_findings):
        item_scores["Sweat"] = 2
    else:
        item_scores["Sweat"] = 0

    # 5. Hallucinations
    if "no hallucination" in clinical_findings or "denies hallucination" in clinical_findings:
        item_scores["Hallucinations"] = 0
    elif "hallucination" in clinical_findings or "formication" in clinical_findings:
        if "continuous" in clinical_findings or "severe" in clinical_findings:
            item_scores["Hallucinations"] = 3
        elif "intermittent" in clinical_findings or "moderate" in clinical_findings:
            item_scores["Hallucinations"] = 2
        else:
            item_scores["Hallucinations"] = 1
    else:
        item_scores["Hallucinations"] = 0

    # 6. Agitation (RASS)
    # Check for explicit RASS documentation first
    rass_match = re.search(r"rass[^0-9]*([+-]?\d+)", clinical_findings)
    if rass_match:
        rass = int(rass_match.group(1))
    elif "pacing" in clinical_findings or "thrashing" in clinical_findings:
        rass = 3
    elif "moderately fidgety" in clinical_findings or "moderate agitation" in clinical_findings:
        rass = 2
    elif "fidgety" in clinical_findings:
        rass = 2
    elif "agitat" in clinical_findings:
        rass = 2  # agitation without qualifier = RASS +2
    elif "restless" in clinical_findings or "restlessness" in clinical_findings:
        rass = 1  # RASS +1 = restless per definition
    elif "mild agitation" in clinical_findings or "somewhat" in clinical_findings:
        rass = 1
    elif "anxious" in clinical_findings:
        # Anxious but cooperative/oriented = RASS +1 at most
        if "cooperative" in clinical_findings or "calm" in clinical_findings:
            rass = 1
        else:
            rass = 1  # anxious alone still RASS +1
    else:
        rass = 0

    if rass <= 0:
        item_scores["Agitation (RASS)"] = 0
    elif rass == 1:
        item_scores["Agitation (RASS)"] = 3
    elif rass == 2:
        item_scores["Agitation (RASS)"] = 6
    else:
        item_scores["Agitation (RASS)"] = 9

    # 7. Orientation
    if "oriented x3" in clinical_findings or "oriented x 3" in clinical_findings:
        item_scores["Orientation"] = 0
    elif "oriented x2" in clinical_findings or "oriented x 2" in clinical_findings:
        item_scores["Orientation"] = 2
    elif "oriented x1" in clinical_findings or "oriented x 1" in clinical_findings:
        item_scores["Orientation"] = 4
    elif "disoriented" in clinical_findings:
        item_scores["Orientation"] = 6
    else:
        item_scores["Orientation"] = 0

    # 8. Delusions
    if "delusion" in clinical_findings or "paranoid" in clinical_findings or "persecut" in clinical_findings:
        item_scores["Delusions"] = 6
    else:
        item_scores["Delusions"] = 0

    # 9. Seizures
    if "actively seizing" in clinical_findings:
        item_scores["Seizures"] = 6
    elif "no seizure" in clinical_findings or "no active seizure" in clinical_findings or "denies seizure" in clinical_findings or "without seizure" in clinical_findings:
        item_scores["Seizures"] = 0
    elif "seizure activity" in clinical_findings:
        # Check for negation in nearby context
        # Look for 'no' within 30 chars before 'seizure activity'
        idx = clinical_findings.find("seizure activity")
        preceding = clinical_findings[max(0, idx - 30):idx]
        if "no " in preceding or "without " in preceding or "denies" in preceding:
            item_scores["Seizures"] = 0
        else:
            item_scores["Seizures"] = 6
    else:
        item_scores["Seizures"] = 0

    # Calculate total
    total_score = sum(item_scores.values())

    # Determine severity category
    if total_score <= 7:
        severity = "Mild withdrawal"
    elif total_score <= 14:
        severity = "Moderate withdrawal"
    elif total_score <= 19:
        severity = "Severe withdrawal"
    else:
        severity = "Very severe withdrawal"

    # Monitoring and treatment guidance
    if total_score <= 7:
        monitoring = "Reassess mMINDS every 4-6 hours; supportive care"
        treatment = "Consider PRN benzodiazepine; thiamine, fluids, electrolyte repletion"
    elif total_score <= 14:
        monitoring = "Reassess mMINDS every 2-4 hours; symptom-triggered therapy"
        treatment = "Symptom-triggered benzodiazepine per protocol; close observation"
    elif total_score <= 19:
        monitoring = "Reassess mMINDS every 1-2 hours; consider ICU-level monitoring"
        treatment = "Active benzodiazepine treatment; high risk of progression to DTs; consider adjunctive agents"
    else:
        monitoring = "ICU-level care; continuous monitoring; reassess every 30-60 minutes"
        treatment = "Aggressive benzodiazepine treatment; consider escalating to propofol, dexmedetomidine, or phenobarbital if refractory"

    return {
        "item_scores": item_scores,
        "total_score": total_score,
        "max_possible_score": 46,
        "severity": severity,
        "monitoring_recommendation": monitoring,
        "treatment_recommendation": treatment,
        "vitals": vitals,
        "rass_assessed": rass
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Modified Minnesota Detoxification Scale (mMINDS) Calculator"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Get patient data from EHR
    patient_data = await get_patient_data(patient_id)

    # Parse vital signs
    vitals = extract_vitals(patient_data.get("vitals", {}))

    # Extract clinical findings text
    clinical_findings = extract_clinical_findings(patient_data.get("exam", {}))

    # Calculate mMINDS
    result = assess_mminds(clinical_findings, vitals)

    # Print formatted results
    print("=" * 60)
    print("Modified Minnesota Detoxification Scale (mMINDS)")
    print("=" * 60)
    print(f"\nPatient ID: {patient_id}")
    print(f"\nVital Signs (from EHR):")
    if vitals:
        for key, value in vitals.items():
            if value is not None:
                print(f"  {key}: {value}")
    print()

    print("mMINDS Item Scores:")
    print("-" * 40)
    max_scores = {
        "Pulse": 2, "Diastolic BP": 2, "Tremor": 6, "Sweat": 6,
        "Hallucinations": 3, "Agitation (RASS)": 9, "Orientation": 6,
        "Delusions": 6, "Seizures": 6
    }
    for item, score in result["item_scores"].items():
        mx = max_scores.get(item, "?")
        print(f"  {item}: {score}/{mx}")

    print("-" * 40)
    print(f"\nTotal mMINDS Score: {result['total_score']}/{result['max_possible_score']}")
    print(f"Severity: {result['severity']}")
    print(f"\nMonitoring: {result['monitoring_recommendation']}")
    print(f"Treatment: {result['treatment_recommendation']}")

    # Key advantage note
    print("\n" + "=" * 60)
    print("Clinical Note:")
    print("=" * 60)
    print("  The mMINDS is an objective, observer-rated scale that does NOT")
    print("  rely on patient self-report. It is preferred over CIWA-Ar when:")
    print("  - Patient is sedated or unable to participate in assessment")
    print("  - Patient is mechanically ventilated")
    print("  - Mental status changes make self-report unreliable")
    print("  - ICU or high-acuity monitoring is required")
    print()
    print("  If unable to assess any parameter due to oversedation or MV, score = 0.")
    print("  This allows continued scoring even as benzodiazepines take effect.")

    # Structured JSON output
    output = {
        "patient_id": patient_id,
        "calculator": "mMINDS",
        "item_scores": result["item_scores"],
        "total_score": result["total_score"],
        "severity": result["severity"],
        "monitoring": result["monitoring_recommendation"],
        "treatment": result["treatment_recommendation"]
    }
    print("\n" + "=" * 60)
    print("Structured Output (JSON):")
    print("=" * 60)
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
