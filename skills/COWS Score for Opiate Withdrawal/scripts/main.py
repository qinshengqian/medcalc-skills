#!/usr/bin/env python3
"""
COWS (Clinical Opiate Withdrawal Scale) Score Calculator

Calculates the COWS score for opioid withdrawal severity based on
vital signs and clinical examination findings from the EHR database.
"""

import os
import sys
import json
import asyncio
import argparse
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve vital signs and examination data from EHR."""

    # Query vital signs
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT * FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time DESC LIMIT 1"
        }
    )
    vs_data = json.loads(vs_result) if isinstance(vs_result, str) else vs_result
    vital_signs = vs_data[0]["result"][0] if vs_data and vs_data[0].get("result") else {}

    # Query examination report
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT * FROM examination_report WHERE patient_id = '{patient_id}' ORDER BY exam_time DESC LIMIT 1"
        }
    )
    exam_data = json.loads(exam_result) if isinstance(exam_result, str) else exam_result
    exam_report = exam_data[0]["result"][0] if exam_data and exam_data[0].get("result") else {}

    # Query admission record for additional context
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT * FROM admission_record WHERE patient_id = '{patient_id}' ORDER BY create_time DESC LIMIT 1"
        }
    )
    admit_data = json.loads(admit_result) if isinstance(admit_result, str) else admit_result
    admission = admit_data[0]["result"][0] if admit_data and admit_data[0].get("result") else {}

    return {
        "vital_signs": vital_signs,
        "exam_report": exam_report,
        "admission": admission
    }


def extract_clinical_findings(data: dict) -> dict:
    """Extract COWS-relevant clinical findings from EHR data."""
    vs = data.get("vital_signs", {})
    exam = data.get("exam_report", {})
    admit = data.get("admission", {})

    # Combine all text fields for keyword analysis
    exam_findings = (exam.get("exam_findings", "") or "").lower()
    intact_report = (exam.get("intact_exam_report", "") or "").lower()
    summary_note = (exam.get("summary_note", "") or "").lower()
    physical_exam = (admit.get("physical_examination", "") or "").lower()
    present_illness = (admit.get("present_illness", "") or "").lower()
    special_exam = (admit.get("special_examination", "") or "").lower()
    chief_complaints = (admit.get("chief_complaints", "") or "").lower()
    document_content = (admit.get("document_content", "") or "").lower()

    all_text = " ".join([exam_findings, intact_report, summary_note, physical_exam,
                         present_illness, special_exam, chief_complaints, document_content])

    # Extract pulse rate (handle formats like '96/min', '96', etc.)
    pulse = None
    try:
        pulse_raw = vs.get("heart_rate") or vs.get("pulse") or ""
        pulse_str = str(pulse_raw).strip()
        # Extract leading digits from strings like '96/min'
        import re
        match = re.match(r'(\d+)', pulse_str)
        if match:
            pulse = int(match.group(1))
    except (ValueError, TypeError):
        pass

    # Extract temperature
    temperature = None
    try:
        temperature = float(vs.get("temperature", 0))
    except (ValueError, TypeError):
        pass

    # Determine clinical findings from text
    findings = {
        "pulse_rate": pulse,
        "sweating": None,
        "restlessness": None,
        "pupil_size": None,
        "achiness": None,
        "rhinorrhea_tearing": None,
        "gi_upset": None,
        "tremor": None,
        "yawning": None,
        "anxiety_irritability": None,
        "gooseflesh": None,
        "raw_text": all_text
    }

    # Sweating assessment
    if "streaming" in all_text and "sweat" in all_text:
        findings["sweating"] = "severe_streaming"
    elif "diaphoretic" in all_text or "beads of sweat" in all_text or "sweating" in all_text:
        findings["sweating"] = "moderate_diaphoretic"
    elif "moist palms" in all_text or "barely perceptible" in all_text:
        findings["sweating"] = "mild_moist"
    elif "no sweat" in all_text or "dry skin" in all_text:
        findings["sweating"] = "absent"

    # Restlessness
    if "unable to sit still" in all_text and "frequent" not in all_text:
        findings["restlessness"] = "severe_unable_to_sit"
    elif "frequent shifting" in all_text or "frequent limb movement" in all_text or "shifting" in all_text:
        findings["restlessness"] = "moderate_frequent_shifting"
    elif "intermittently restless" in all_text or "restless" in all_text or "difficulty sitting" in all_text or "reports difficulty" in all_text:
        findings["restlessness"] = "mild_difficulty"
    elif "able to sit still" in all_text or "no restlessness" in all_text:
        findings["restlessness"] = "absent"

    # Pupil size
    if "rim of the iris" in all_text or "maximally dilated" in all_text:
        findings["pupil_size"] = "maximally_dilated"
    elif "moderately dilated" in all_text:
        findings["pupil_size"] = "moderately_dilated"
    elif "possibly larger" in all_text or "mildly dilated" in all_text or "slightly larger" in all_text or "slightly dilated" in all_text:
        findings["pupil_size"] = "possibly_larger"
    elif "pinned" in all_text or "normal" in all_text or "constricted" in all_text:
        findings["pupil_size"] = "normal"

    # Bone/Joint aches
    if "rubbing" in all_text and ("muscles" in all_text or "joints" in all_text):
        findings["achiness"] = "severe_rubbing"
    elif "severe diffuse" in all_text or "severe aching" in all_text:
        findings["achiness"] = "moderate_severe"
    elif "mild diffuse" in all_text or "mild discomfort" in all_text or "mild aches" in all_text:
        findings["achiness"] = "mild_discomfort"
    elif "no aches" in all_text or "no musculoskeletal" in all_text:
        findings["achiness"] = "absent"

    # Runny nose / tearing
    if ("nose running" in all_text or "running nose" in all_text
            or "tearing from eyes" in all_text
            or ("rhinorrhea" in all_text and "tearing" in all_text)
            or ("rhinorrhea" in all_text and "lacrimation" in all_text)):
        findings["rhinorrhea_tearing"] = "running_tearing"
    elif "rhinorrhea" in all_text and "no rhinorrhea" not in all_text:
        findings["rhinorrhea_tearing"] = "running_tearing"
    elif "nasal stuffiness" in all_text or "moist eyes" in all_text or "nasal congestion" in all_text:
        findings["rhinorrhea_tearing"] = "stuffiness_moist"
    elif "no rhinorrhea" in all_text or "no tearing" in all_text:
        findings["rhinorrhea_tearing"] = "absent"

    # GI upset
    if "multiple episodes" in all_text and ("diarrhea" in all_text or "vomiting" in all_text):
        findings["gi_upset"] = "severe_multiple"
    elif "vomiting" in all_text or "diarrhea" in all_text:
        findings["gi_upset"] = "moderate_vomiting_diarrhea"
    elif "nausea" in all_text or "loose stool" in all_text:
        findings["gi_upset"] = "mild_nausea_loose"
    elif "cramps" in all_text or "stomach cramps" in all_text:
        findings["gi_upset"] = "mild_cramps"
    elif "no gi" in all_text:
        findings["gi_upset"] = "absent"

    # Tremor
    if "gross tremor" in all_text or "muscle twitching" in all_text:
        findings["tremor"] = "severe_gross"
    elif "tremor" in all_text or ("observable" in all_text and "tremor" in all_text):
        findings["tremor"] = "moderate_observable"
    elif "felt but not" in all_text:
        findings["tremor"] = "mild_felt_not_seen"
    elif "no tremor" in all_text:
        findings["tremor"] = "absent"

    # Yawning
    if "several times per minute" in all_text:
        findings["yawning"] = "severe_frequent"
    elif "yawning" in all_text and ("three" in all_text or "repeated" in all_text or "multiple" in all_text):
        findings["yawning"] = "moderate_three_plus"
    elif "yawning" in all_text:
        findings["yawning"] = "mild_once_twice"
    else:
        findings["yawning"] = "absent"

    # Anxiety/Irritability (check more specific patterns first)
    if "too irritable" in all_text or "unable to participate" in all_text:
        findings["anxiety_irritability"] = "severe_unable_participate"
    elif "obviously irritable" in all_text or "obviously anxious" in all_text or "anxious and diaphoretic" in all_text:
        findings["anxiety_irritability"] = "moderate_obvious"
    elif "anxious" in all_text or "irritable" in all_text or "anxiety" in all_text or "irritability" in all_text:
        findings["anxiety_irritability"] = "mild_reports"
    else:
        findings["anxiety_irritability"] = "absent"

    # Gooseflesh (check negation FIRST to avoid false positives)
    if "no piloerection" in all_text or "no gooseflesh" in all_text or "skin is smooth" in all_text:
        findings["gooseflesh"] = "absent"
    elif "prominent piloerection" in all_text:
        findings["gooseflesh"] = "severe_prominent"
    elif "piloerection" in all_text or "gooseflesh" in all_text or "goose flesh" in all_text:
        findings["gooseflesh"] = "moderate_piloerection"

    return findings


def calculate_cows(findings: dict) -> dict:
    """Calculate COWS score from extracted clinical findings."""

    scores = {}

    # 1. Resting Pulse Rate
    pulse = findings.get("pulse_rate")
    if pulse is not None:
        if pulse <= 80:
            scores["resting_pulse_rate"] = {"score": 0, "detail": f"Pulse {pulse} bpm (≤80)"}
        elif pulse <= 100:
            scores["resting_pulse_rate"] = {"score": 1, "detail": f"Pulse {pulse} bpm (81-100)"}
        elif pulse <= 120:
            scores["resting_pulse_rate"] = {"score": 2, "detail": f"Pulse {pulse} bpm (101-120)"}
        else:
            scores["resting_pulse_rate"] = {"score": 4, "detail": f"Pulse {pulse} bpm (>120)"}
    else:
        scores["resting_pulse_rate"] = {"score": 0, "detail": "Pulse data unavailable, default 0"}

    # 2. Sweating
    sweating = findings.get("sweating", "absent")
    sweat_map = {
        "absent": 0,
        "mild_moist": 1,
        "moderate_diaphoretic": 2,
        "severe_streaming": 3
    }
    scores["sweating"] = {"score": sweat_map.get(sweating, 0), "detail": f"Sweating: {sweating}"}

    # 3. Restlessness
    restlessness = findings.get("restlessness", "absent")
    restless_map = {
        "absent": 0,
        "mild_difficulty": 1,
        "moderate_frequent_shifting": 3,
        "severe_unable_to_sit": 5
    }
    scores["restlessness"] = {"score": restless_map.get(restlessness, 0), "detail": f"Restlessness: {restlessness}"}

    # 4. Pupil Size
    pupil = findings.get("pupil_size", "normal")
    pupil_map = {
        "normal": 0,
        "possibly_larger": 1,
        "moderately_dilated": 2,
        "maximally_dilated": 5
    }
    scores["pupil_size"] = {"score": pupil_map.get(pupil, 0), "detail": f"Pupil size: {pupil}"}

    # 5. Bone/Joint Aches
    achiness = findings.get("achiness", "absent")
    ache_map = {
        "absent": 0,
        "mild_discomfort": 1,
        "moderate_severe": 2,
        "severe_rubbing": 4
    }
    scores["bone_joint_aches"] = {"score": ache_map.get(achiness, 0), "detail": f"Aches: {achiness}"}

    # 6. Runny Nose/Tearing
    rhinorrhea = findings.get("rhinorrhea_tearing", "absent")
    rhinorrhea_map = {
        "absent": 0,
        "stuffiness_moist": 1,
        "running_tearing": 2
    }
    scores["runny_nose_tearing"] = {"score": rhinorrhea_map.get(rhinorrhea, 0), "detail": f"Rhinorrhea/Tearing: {rhinorrhea}"}

    # 7. GI Upset
    gi = findings.get("gi_upset", "absent")
    gi_map = {
        "absent": 0,
        "mild_cramps": 1,
        "mild_nausea_loose": 2,
        "moderate_vomiting_diarrhea": 3,
        "severe_multiple": 5
    }
    scores["gi_upset"] = {"score": gi_map.get(gi, 0), "detail": f"GI upset: {gi}"}

    # 8. Tremor
    tremor = findings.get("tremor", "absent")
    tremor_map = {
        "absent": 0,
        "mild_felt_not_seen": 1,
        "moderate_observable": 2,
        "severe_gross": 4
    }
    scores["tremor"] = {"score": tremor_map.get(tremor, 0), "detail": f"Tremor: {tremor}"}

    # 9. Yawning
    yawning = findings.get("yawning", "absent")
    yawning_map = {
        "absent": 0,
        "mild_once_twice": 1,
        "moderate_three_plus": 2,
        "severe_frequent": 4
    }
    scores["yawning"] = {"score": yawning_map.get(yawning, 0), "detail": f"Yawning: {yawning}"}

    # 10. Anxiety/Irritability
    anxiety = findings.get("anxiety_irritability", "absent")
    anxiety_map = {
        "absent": 0,
        "mild_reports": 1,
        "moderate_obvious": 2,
        "severe_unable_participate": 4
    }
    scores["anxiety_irritability"] = {"score": anxiety_map.get(anxiety, 0), "detail": f"Anxiety/Irritability: {anxiety}"}

    # 11. Gooseflesh
    gooseflesh = findings.get("gooseflesh", "absent")
    goose_map = {
        "absent": 0,
        "moderate_piloerection": 3,
        "severe_prominent": 5
    }
    scores["gooseflesh"] = {"score": goose_map.get(gooseflesh, 0), "detail": f"Gooseflesh: {gooseflesh}"}

    # Calculate total
    total = sum(v["score"] for v in scores.values())

    # Determine severity
    if total <= 4:
        severity = "No significant withdrawal"
    elif total <= 12:
        severity = "Mild withdrawal"
    elif total <= 24:
        severity = "Moderate withdrawal"
    elif total <= 36:
        severity = "Moderately severe withdrawal"
    else:
        severity = "Severe withdrawal"

    return {
        "individual_scores": scores,
        "total_score": total,
        "severity": severity
    }


async def main(patient_id: str):
    """Main function to calculate COWS score for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        data = await get_patient_data(patient_id, manager)

        # Extract clinical findings
        findings = extract_clinical_findings(data)

        # Calculate COWS score
        result = calculate_cows(findings)

        # Output results
        print("=" * 60)
        print("COWS (Clinical Opiate Withdrawal Scale) Score Assessment")
        print("=" * 60)
        print(f"\nPatient ID: {patient_id}")
        print("\nIndividual Parameter Scores:")
        print("-" * 60)
        for param, info in result["individual_scores"].items():
            print(f"  {param:30s}: {info['score']}  ({info['detail']})")

        print("-" * 60)
        print(f"\nTOTAL COWS SCORE: {result['total_score']}")
        print(f"WITHDRAWAL SEVERITY: {result['severity']}")
        print("=" * 60)

        # Clinical interpretation
        print("\nClinical Interpretation:")
        if result["total_score"] >= 8:
            print("  - Score ≥ 8: Patient meets threshold for buprenorphine induction")
        if result["total_score"] >= 13:
            print("  - Moderate withdrawal: Consider buprenorphine initiation when alert and able to manage secretions")
        if result["total_score"] >= 25:
            print("  - Moderately severe to severe: May need higher buprenorphine doses or adjunctive medications")

        # Output JSON for programmatic use
        output = {
            "patient_id": patient_id,
            "cows_total_score": result["total_score"],
            "withdrawal_severity": result["severity"],
            "individual_scores": {k: v["score"] for k, v in result["individual_scores"].items()},
            "details": result["individual_scores"]
        }
        print(f"\nJSON Output:\n{json.dumps(output, indent=2)}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="COWS Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
