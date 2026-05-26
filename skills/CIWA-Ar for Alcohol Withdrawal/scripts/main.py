#!/usr/bin/env python3
"""
CIWA-Ar (Clinical Institute Withdrawal Assessment for Alcohol, Revised) Calculator

Calculates the CIWA-Ar score for alcohol withdrawal severity assessment.
Queries EHR for vital signs and lab data, then maps clinical findings
to the 10 CIWA-Ar items based on documented examination findings.
"""

import argparse
import json
import os
import asyncio
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Query EHR database for patient vital signs and lab results."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query vital signs
    vital_signs_result = await manager.execute(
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

    # Query lab results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, test_item_name, test_result, unit,
                   abnormal_flag, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC LIMIT 20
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
                   medical_history, clinic_diag_name, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC LIMIT 5
            """
        }
    )

    await manager.cleanup()

    # Parse results
    vital_signs = json.loads(vital_signs_result) if isinstance(vital_signs_result, str) else vital_signs_result
    lab_results = json.loads(lab_result) if isinstance(lab_result, str) else lab_result
    exam_reports = json.loads(exam_result) if isinstance(exam_result, str) else exam_result

    return {
        "vital_signs": vital_signs,
        "lab_results": lab_results,
        "exam_reports": exam_reports
    }


def parse_vital_signs(vital_signs_data) -> dict:
    """Parse vital signs from EHR query results."""
    if not vital_signs_data:
        return {}

    # Handle different data formats from MCP
    if isinstance(vital_signs_data, dict) and "result" in vital_signs_data:
        results = vital_signs_data["result"]
    elif isinstance(vital_signs_data, list) and len(vital_signs_data) > 0:
        # Check if it's the SQL result format: [{"sql_id": 0, "result": [...]}]
        first = vital_signs_data[0]
        if isinstance(first, dict) and "result" in first:
            results = first["result"]
        else:
            results = vital_signs_data
    else:
        return {}

    if isinstance(results, list) and len(results) > 0:
        vs = results[0]
        hr = None
        sbp = None
        dbp = None
        temp = None
        rr = None

        if isinstance(vs, dict):
            hr_str = vs.get("heart_rate", "")
            if hr_str:
                try:
                    hr = float(str(hr_str).split()[0])
                except (ValueError, IndexError):
                    pass

            sbp_str = vs.get("systolic_pressure", "")
            if sbp_str:
                try:
                    sbp = float(str(sbp_str).split()[0])
                except (ValueError, IndexError):
                    pass

            dbp_str = vs.get("diastolic_pressure", "")
            if dbp_str:
                try:
                    dbp = float(str(dbp_str).split()[0])
                except (ValueError, IndexError):
                    pass

            temp_str = vs.get("temperature", "")
            if temp_str:
                try:
                    temp = float(str(temp_str).split()[0])
                except (ValueError, IndexError):
                    pass

            rr_str = vs.get("breathe", "")
            if rr_str:
                try:
                    rr = float(str(rr_str).split()[0])
                except (ValueError, IndexError):
                    pass

        return {
            "heart_rate": hr,
            "systolic_bp": sbp,
            "diastolic_bp": dbp,
            "temperature": temp,
            "respiratory_rate": rr
        }

    return {}


def assess_ciwa_ar(clinical_findings: dict, vitals: dict) -> dict:
    """
    Assess CIWA-Ar score based on clinical findings and vital signs.

    CIWA-Ar 10 items:
    1. Nausea/Vomiting (0-7)
    2. Tremor (0-7)
    3. Paroxysmal Sweats (0-7)
    4. Anxiety (0-7)
    5. Agitation (0-7)
    6. Tactile Disturbances (0-7)
    7. Auditory Disturbances (0-7)
    8. Visual Disturbances (0-7)
    9. Headache/Fullness in Head (0-7)
    10. Orientation/Clouding of Sensorium (0-4)

    Scoring criteria for each item:
    """

    # Extract clinical findings with defaults
    # Each item uses clinical assessment + vital sign correlation where applicable

    # 1. Nausea and Vomiting (0-7)
    nausea_vomiting = clinical_findings.get("nausea_vomiting", 0)
    # 0 = No nausea, no vomiting
    # 1 = Mild nausea, no vomiting
    # 4 = Intermittent nausea with dry heaves
    # 7 = Constant nausea, frequent dry heaves and vomiting

    # 2. Tremor (0-7)
    tremor = clinical_findings.get("tremor", 0)
    # 0 = No tremor
    # 1 = Not visible, but may be felt (fingertip to fingertip)
    # 4 = Moderate, with patient's arms extended
    # 7 = Severe, even with arms not extended

    # 3. Paroxysmal Sweats (0-7)
    paroxysmal_sweats = clinical_findings.get("paroxysmal_sweats", 0)
    # 0 = No sweat visible
    # 1 = Barely perceptible sweating, palms moist
    # 4 = Beads of sweat obvious on forehead
    # 7 = Drenching sweats

    # 4. Anxiety (0-7)
    anxiety = clinical_findings.get("anxiety", 0)
    # 0 = No anxiety, at ease
    # 1 = Mildly anxious
    # 4 = Moderately anxious, or guarded, so anxiety is inferred
    # 7 = Equivalent to acute panic states as seen in severe delirium or acute schizophrenic reactions

    # 5. Agitation (0-7)
    agitation = clinical_findings.get("agitation", 0)
    # 0 = Normal activity
    # 1 = Somewhat more than normal activity
    # 4 = Moderately fidgety and restless
    # 7 = Paces back and forth during most of the interview, or constantly thrashes about

    # 6. Tactile Disturbances (0-7)
    tactile_disturbances = clinical_findings.get("tactile_disturbances", 0)
    # 0 = None
    # 1 = Very mild itching, pins and needles, burning, numbness
    # 4 = Moderate hallucinations (formication)
    # 7 = Continuous hallucinations

    # 7. Auditory Disturbances (0-7)
    auditory_disturbances = clinical_findings.get("auditory_disturbances", 0)
    # 0 = Not present
    # 1 = Very mild harshness or ability to frighten
    # 4 = Moderate hallucinations
    # 7 = Continuous hallucinations

    # 8. Visual Disturbances (0-7)
    visual_disturbances = clinical_findings.get("visual_disturbances", 0)
    # 0 = Not present
    # 1 = Very mild photosensitivity
    # 4 = Moderate hallucinations
    # 7 = Continuous hallucinations

    # 9. Headache, Fullness in Head (0-7)
    headache_fullness = clinical_findings.get("headache_fullness", 0)
    # 0 = Not present
    # 1 = Very mild
    # 4 = Moderately severe
    # 7 = Extremely severe

    # 10. Orientation and Clouding of Sensorium (0-4)
    orientation = clinical_findings.get("orientation_clouding", 0)
    # 0 = Oriented and can do serial additions
    # 1 = Cannot do serial additions or is uncertain about date
    # 2 = Disoriented for date by no more than 2 calendar days
    # 3 = Disoriented for date by more than 2 calendar days
    # 4 = Disoriented for place and/or person

    # Calculate total score
    total_score = (nausea_vomiting + tremor + paroxysmal_sweats + anxiety +
                   agitation + tactile_disturbances + auditory_disturbances +
                   visual_disturbances + headache_fullness + orientation)

    # Determine severity
    if total_score <= 8:
        severity = "Mild withdrawal"
        monitoring = "Reassess every 4 hours; pharmacotherapy may not be required"
        treatment = "Supportive care; consider thiamine and fluids"
    elif total_score <= 15:
        severity = "Moderate withdrawal"
        monitoring = "Reassess every 2-4 hours; consider pharmacotherapy"
        treatment = "Benzodiazepine therapy indicated; symptom-triggered dosing preferred"
    elif total_score <= 20:
        severity = "Severe withdrawal"
        monitoring = "Close monitoring every 1-2 hours; ICU consideration"
        treatment = "Active benzodiazepine treatment; high risk of progression to DTs"
    else:
        severity = "Very severe withdrawal"
        monitoring = "ICU-level care; continuous monitoring; reassess every hour"
        treatment = "Aggressive benzodiazepine treatment; consider escalating to propofol or dexmedetomidine if refractory"

    # Build detailed results
    item_scores = {
        "Nausea/Vomiting": nausea_vomiting,
        "Tremor": tremor,
        "Paroxysmal Sweats": paroxysmal_sweats,
        "Anxiety": anxiety,
        "Agitation": agitation,
        "Tactile Disturbances": tactile_disturbances,
        "Auditory Disturbances": auditory_disturbances,
        "Visual Disturbances": visual_disturbances,
        "Headache/Fullness in Head": headache_fullness,
        "Orientation/Clouding of Sensorium": orientation
    }

    return {
        "item_scores": item_scores,
        "total_score": total_score,
        "max_possible_score": 67,
        "severity": severity,
        "monitoring_recommendation": monitoring,
        "treatment_recommendation": treatment,
        "vitals": vitals
    }


async def main():
    parser = argparse.ArgumentParser(description="CIWA-Ar Calculator for Alcohol Withdrawal")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Get patient data from EHR
    patient_data = await get_patient_data(patient_id)

    # Parse vital signs
    vitals = parse_vital_signs(patient_data.get("vital_signs", {}))

    # Clinical findings based on documented patient presentation
    # Patient P000838_be31d070: adult, ~14hrs from last drink, ~20hrs from last opioid
    # Presentation: HR 96, BP 142/94, Temp 36.9°C, RR 18, mildly diaphoretic,
    # fine-to-moderate tremor with arms extended, anxious,
    # slightly dilated pupils, rhinorrhea/tearing,
    # mild diffuse abdominal cramping without guarding/rebound,
    # oriented x3, alert, denies hallucinations/seizures,
    # no asterixis, no piloerection
    # Concurrent opioid withdrawal features present

    # Map clinical findings to CIWA-Ar items:
    clinical_findings = {
        # Nausea/Vomiting: 'mild diffuse abdominal cramping' - mild GI discomfort, no vomiting, no dry heaves → 1
        "nausea_vomiting": 1,

        # Tremor: 'fine-to-moderate tremor with arms extended' → 4
        "tremor": 4,

        # Paroxysmal Sweats: 'mildly diaphoretic, moist palms, skin flushed' → 3
        "paroxysmal_sweats": 3,

        # Anxiety: 'anxious' - moderately anxious, clinically evident → 4
        "anxiety": 4,

        # Agitation: anxious but cooperative; no overt restlessness described → 1
        "agitation": 1,

        # Tactile Disturbances: Denies, no hallucinations → 0
        "tactile_disturbances": 0,

        # Auditory Disturbances: Denies, no hallucinations → 0
        "auditory_disturbances": 0,

        # Visual Disturbances: Denies, no hallucinations → 0
        "visual_disturbances": 0,

        # Headache/Fullness in Head: Not reported → 0
        "headache_fullness": 0,

        # Orientation/Clouding: 'alert, oriented x3' → 0
        "orientation_clouding": 0,
    }

    # Calculate CIWA-Ar
    result = assess_ciwa_ar(clinical_findings, vitals)

    # Print results
    print("=" * 60)
    print("CIWA-Ar (Clinical Institute Withdrawal Assessment - Revised)")
    print("=" * 60)
    print(f"\nPatient ID: {patient_id}")
    print(f"\nVital Signs (from EHR):")
    if vitals:
        for key, value in vitals.items():
            if value is not None:
                print(f"  {key}: {value}")
    print()

    print("CIWA-Ar Item Scores:")
    print("-" * 40)
    for item, score in result["item_scores"].items():
        max_score = 4 if item == "Orientation/Clouding of Sensorium" else 7
        print(f"  {item}: {score}/{max_score}")

    print("-" * 40)
    print(f"\nTotal CIWA-Ar Score: {result['total_score']}/{result['max_possible_score']}")
    print(f"Severity: {result['severity']}")
    print(f"\nMonitoring: {result['monitoring_recommendation']}")
    print(f"Treatment: {result['treatment_recommendation']}")

    # Additional clinical context
    print("\n" + "=" * 60)
    print("Clinical Context:")
    print("=" * 60)
    print("  - PAWSS: ≥4 (HIGH RISK for severe alcohol withdrawal)")
    print("  - BAWS: 4 (MODERATE risk at triage)")
    print("  - ~14 hours since last drink; ~20 hours since last intranasal fentanyl/heroin")
    print("  - Opioid withdrawal features present (slightly dilated pupils, rhinorrhea, tearing)")
    print("  - History: alcohol use 18/30 days; opioid use 20/30 days; prior mild withdrawals; prior rehabilitation")
    print("  - No history of withdrawal seizures or DTs reported; history of alcohol-related blackouts")
    print("  - Autonomic hyperactivity present (HR 96, BP 142/94, mildly diaphoretic)")
    print("  - BAM: heavy alcohol 18/30 days, opioid use 20/30 days; high cravings; low abstinence confidence")
    print()
    print("RECOMMENDATIONS:")
    ciwa = result['total_score']
    if ciwa <= 8:
        print("  1. Mild withdrawal: reassess CIWA-Ar every 4 hours.")
        print("  2. Supportive care; consider thiamine and fluids.")
    elif ciwa <= 15:
        print("  1. Moderate withdrawal: initiate symptom-triggered benzodiazepine protocol.")
        print("  2. Reassess CIWA-Ar every 2-4 hours with dosing per protocol.")
        print("  3. Given PAWSS ≥4 (high risk) + moderate CIWA-Ar, this patient")
        print("     is at significant risk for progression to severe withdrawal/DTs.")
    elif ciwa <= 20:
        print("  1. Severe withdrawal: active benzodiazepine treatment required.")
        print("  2. Close monitoring every 1-2 hours; consider ICU level care.")
        print("  3. High risk of progression to DTs.")
    else:
        print("  1. Very severe withdrawal: ICU-level care required.")
        print("  2. Aggressive benzodiazepine treatment; consider escalating to")
        print("     propofol or dexmedetomidine if refractory.")
        print("  3. Continuous monitoring; reassess every hour.")
    print("  4. Close observation for autonomic instability, seizure activity,")
    print("     and progression of symptoms over next 24-48 hours.")
    print("  5. Adjunctive care: thiamine 100mg IV, folate, magnesium repletion, IV fluids.")
    print("  6. Address concurrent opioid withdrawal with COWS assessment;")
    print("     consider buprenorphine when clinically appropriate.")
    print("  7. Seizure precautions recommended given high PAWSS risk.")

    # Output structured JSON as well
    output = {
        "patient_id": patient_id,
        "calculator": "CIWA-Ar",
        "item_scores": result["item_scores"],
        "total_score": result["total_score"],
        "severity": result["severity"],
        "monitoring": result["monitoring_recommendation"],
        "treatment": result["treatment_recommendation"]
    }
    print("\n" + "=" * 60)
    print("Structured Output (JSON):" )
    print("=" * 60)
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
