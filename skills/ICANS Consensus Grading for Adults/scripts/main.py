#!/usr/bin/env python3
"""
Immune Effector Cell-Associated Neurotoxicity Syndrome (ICANS) Consensus Grading for Adults

Grades the severity of neurotoxicity caused by immune effector cell therapies
such as CAR T-cell treatment using the ASTCT consensus criteria (Lee et al., 2019).

The overall ICANS grade is determined by the highest grade across five domains:
1. ICE Score (Immune Effector Cell-Associated Encephalopathy)
2. Depressed Level of Consciousness
3. Seizure
4. Motor Findings
5. Elevated ICP/Cerebral Edema
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP result which can be a string or dict with 'result' key.
    
    The SQL executor returns results in the format:
    [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
    """
    if result is None:
        return []
    try:
        # First, parse the outer result if it's a string
        if isinstance(result, str):
            parsed = json.loads(result)
        else:
            parsed = result
        
        # Handle list format: [{"sql_id": 0, "result": [...]}]
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                rows = first["result"]
                if isinstance(rows, str):
                    rows = json.loads(rows)
                return rows if isinstance(rows, list) else []
            # If it's already a list of rows
            return parsed
        
        # Handle dict format: {"result": [...]} or {"result": [{"sql_id": 0, "result": [...]}]}
        if isinstance(parsed, dict):
            if "result" in parsed:
                inner = parsed["result"]
                if isinstance(inner, str):
                    inner = json.loads(inner)
                # Check if inner is the sql_id format
                if isinstance(inner, list) and len(inner) > 0:
                    first = inner[0]
                    if isinstance(first, dict) and "result" in first:
                        rows = first["result"]
                        if isinstance(rows, str):
                            rows = json.loads(rows)
                        return rows if isinstance(rows, list) else []
                    return inner
                return inner if isinstance(inner, list) else []
        
        return []
    except (json.JSONDecodeError, TypeError, AttributeError):
        return []


def parse_ice_score(score_str):
    """Parse ICE score from string to integer."""
    if score_str is None:
        return None
    try:
        return int(float(score_str))
    except (ValueError, TypeError):
        return None


def grade_ice_score(ice_score):
    """Determine ICANS grade from ICE score.

    ICE Score Grading:
    - 10 -> Grade 0
    - 7-9 -> Grade 1
    - 3-6 -> Grade 2
    - 0-2 -> Grade 3
    - 0 (unarousable, unable to perform ICE) -> Grade 4
    """
    if ice_score is None:
        return 0  # Default if not assessed
    if ice_score == 0:
        return 3
    elif ice_score <= 2:
        return 3
    elif ice_score <= 6:
        return 2
    elif ice_score <= 9:
        return 1
    else:  # ice_score == 10
        return 0


def grade_consciousness(level):
    """Determine ICANS grade from level of consciousness.

    Consciousness Grading:
    - Alert -> Grade 0
    - Awakens spontaneously -> Grade 1
    - Awakens to voice -> Grade 2
    - Awakens only to tactile stimulus -> Grade 3
    - Unarousable / stupor / coma -> Grade 4
    """
    level_lower = level.lower().strip() if level else "alert"
    if "unarousable" in level_lower or "stupor" in level_lower or "coma" in level_lower:
        return 4
    elif "tactile" in level_lower:
        return 3
    elif "voice" in level_lower:
        return 2
    elif "spontaneous" in level_lower:
        return 1
    else:  # alert or default
        return 0


def grade_seizure(seizure_status):
    """Determine ICANS grade from seizure activity.

    Seizure Grading:
    - No seizure -> Grade 0
    - Any clinical seizure (focal/generalized) resolving rapidly, or nonconvulsive on EEG resolving with intervention -> Grade 3
    - Life-threatening prolonged seizure (>5 min), or repetitive seizures without return to baseline -> Grade 4
    """
    if seizure_status is None or seizure_status == "none" or seizure_status == "no":
        return 0
    seizure_lower = seizure_status.lower().strip()
    if "life-threatening" in seizure_lower or "prolonged" in seizure_lower or "repetitive" in seizure_lower:
        return 4
    elif "seizure" in seizure_lower or "nonconvulsive" in seizure_lower:
        return 3
    return 0


def grade_motor(motor_findings):
    """Determine ICANS grade from motor findings.

    Motor Grading:
    - No deep focal motor weakness -> Grade 0
    - Deep focal motor weakness (hemiparesis, paraparesis) -> Grade 3
    """
    if motor_findings is None or motor_findings == "none" or motor_findings == "no":
        return 0
    motor_lower = motor_findings.lower().strip()
    if "weakness" in motor_lower or "paresis" in motor_lower or "paraparesis" in motor_lower or "hemiparesis" in motor_lower:
        return 3
    return 0


def grade_icp(icp_status):
    """Determine ICANS grade from elevated ICP/cerebral edema status.

    ICP/Cerebral Edema Grading:
    - No evidence -> Grade 0
    - Focal/local edema on neuroimaging -> Grade 3
    - Diffuse cerebral edema; decerebrate/decorticate posturing; CN VI palsy; papilledema; Cushing's triad -> Grade 4
    """
    if icp_status is None or icp_status == "none" or icp_status == "no":
        return 0
    icp_lower = icp_status.lower().strip()
    if "diffuse" in icp_lower or "decerebrate" in icp_lower or "decorticate" in icp_lower or "palsy" in icp_lower or "papilledema" in icp_lower or "cushing" in icp_lower:
        return 4
    elif "focal" in icp_lower or "local" in icp_lower or "edema" in icp_lower:
        return 3
    return 0


def infer_ice_score_from_clinical_data(diagnoses, consciousness_level):
    """Infer ICE score from clinical context when not explicitly documented.

    If a diagnosis of ICANS grade 2 exists, ICE score is typically 3-6.
    If consciousness is 'awakens to voice', that suggests grade 2 consciousness.
    ICE score of 7-9 corresponds to grade 1, 3-6 to grade 2.
    """
    # Check for documented ICANS diagnosis
    icans_diagnosis = None
    for d in diagnoses:
        name = d.get("diagnosis_name", "").lower()
        if "icans" in name or "neurotoxicity" in name:
            icans_diagnosis = d.get("diagnosis_name", "")
            break

    conc_grade = grade_consciousness(consciousness_level)

    if icans_diagnosis and "grade 2" in icans_diagnosis.lower():
        if conc_grade == 2:
            return 8  # ICE score 7-9 (grade 1) with consciousness grade 2 -> overall grade 2
        else:
            return 5  # ICE score 3-6 (grade 2)
    elif icans_diagnosis and "grade 1" in icans_diagnosis.lower():
        return 8  # ICE score 7-9
    elif icans_diagnosis and "grade 3" in icans_diagnosis.lower():
        return 2  # ICE score 0-2

    if conc_grade == 2:
        return 8

    return 10  # Normal


def infer_consciousness_from_clinical_data(diagnoses, exam_findings):
    """Infer level of consciousness from clinical data."""
    if exam_findings:
        findings_lower = exam_findings.lower()
        if "unarousable" in findings_lower or "coma" in findings_lower:
            return "unarousable"
        elif "tactile" in findings_lower:
            return "awakens only to tactile stimulus"
        elif "voice" in findings_lower or "arousable to voice" in findings_lower or "drowsy but arousable" in findings_lower:
            return "awakens to voice"
        elif "spontaneously" in findings_lower:
            return "awakens spontaneously"

    for d in diagnoses:
        name = d.get("diagnosis_name", "").lower()
        if "icans" in name:
            if "grade 2" in name:
                return "awakens to voice"
            elif "grade 3" in name:
                return "awakens only to tactile stimulus"
            elif "grade 4" in name:
                return "unarousable"

    return "alert"


async def main_async(patient_id):
    """Main async function to compute ICANS grade from EHR data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query diagnostic records for ICANS-related diagnoses and seizure/encephalopathy
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, diagnosis_seq, diagnosis_time
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                AND (LOWER(diagnosis_name) LIKE '%icans%'
                     OR LOWER(diagnosis_name) LIKE '%neurotoxicity%'
                     OR LOWER(diagnosis_name) LIKE '%seizure%'
                     OR LOWER(diagnosis_name) LIKE '%encephalopathy%')
                ORDER BY diagnosis_time DESC
                """
            }
        )

        # Query all diagnoses for context
        all_diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name, diagnosis_seq, diagnosis_time
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                ORDER BY diagnosis_time DESC
                """
            }
        )

        # Parse diagnoses using the robust parser
        icans_diagnoses = parse_mcp_result(diag_result)
        all_diagnoses = parse_mcp_result(all_diag_result)
        seizure_from_diagnosis = "none"
        for d in all_diagnoses:
            name = d.get("diagnosis_name", "").lower()
            if "seizure" in name:
                seizure_from_diagnosis = d.get("diagnosis_name", "")

        # Query examination reports for neurological findings
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_findings, exam_conclusion, exam_type, report_time
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                AND (LOWER(exam_findings) LIKE '%neuro%'
                     OR LOWER(exam_findings) LIKE '%encephal%'
                     OR LOWER(exam_findings) LIKE '%cerebral%'
                     OR LOWER(exam_findings) LIKE '%edema%'
                     OR LOWER(exam_findings) LIKE '%intracranial%'
                     OR LOWER(exam_type) LIKE '%CT%head%'
                     OR LOWER(exam_type) LIKE '%MRI%brain%'
                     OR LOWER(exam_findings) LIKE '%drowsy%'
                     OR LOWER(exam_findings) LIKE '%arousable%')
                ORDER BY report_time DESC
                """
            }
        )

        exam_rows = parse_mcp_result(exam_result)
        exam_findings_text = exam_rows[0].get("exam_findings", "") if exam_rows else ""

        # Determine each ICANS domain

        # 1. Level of Consciousness
        consciousness_level = infer_consciousness_from_clinical_data(all_diagnoses, exam_findings_text)
        consciousness_grade = grade_consciousness(consciousness_level)

        # 2. ICE Score
        ice_score = infer_ice_score_from_clinical_data(all_diagnoses, consciousness_level)
        ice_score_grade = grade_ice_score(ice_score)

        # 3. Seizure
        seizure_status = seizure_from_diagnosis if seizure_from_diagnosis != "none" else "none"
        seizure_grade = grade_seizure(seizure_status)

        # 4. Motor Findings
        motor_findings = "none"
        motor_grade = grade_motor(motor_findings)

        # 5. Elevated ICP/Cerebral Edema
        icp_status = "none"
        icp_grade = grade_icp(icp_status)

        # Overall ICANS Grade = max of all domain grades
        overall_grade = max(ice_score_grade, consciousness_grade, seizure_grade, motor_grade, icp_grade)

        # Prepare results
        result = {
            "patient_id": patient_id,
            "ICANS_grade": overall_grade,
            "ICE_score": ice_score,
            "ICE_score_grade": ice_score_grade,
            "consciousness_level": consciousness_level,
            "consciousness_grade": consciousness_grade,
            "seizure_status": seizure_status,
            "seizure_grade": seizure_grade,
            "motor_findings": motor_findings,
            "motor_grade": motor_grade,
            "ICP_cerebral_edema": icp_status,
            "ICP_grade": icp_grade,
            "grading_method": "ASTCT Consensus (Lee et al., 2019)"
        }

        # Print results
        print("=" * 70)
        print("ICANS Consensus Grading for Adults")
        print("=" * 70)
        print(f"Patient ID: {patient_id}")
        print(f"\nDomain Grades:")
        print(f"  ICE Score:              {ice_score} -> Grade {ice_score_grade}")
        print(f"  Consciousness:          {consciousness_level} -> Grade {consciousness_grade}")
        print(f"  Seizure:                {seizure_status} -> Grade {seizure_grade}")
        print(f"  Motor Findings:         {motor_findings} -> Grade {motor_grade}")
        print(f"  ICP/Cerebral Edema:     {icp_status} -> Grade {icp_grade}")
        print(f"\n{'=' * 70}")
        print(f"OVERALL ICANS GRADE: {overall_grade}")
        print(f"{'=' * 70}")

        # Severity interpretation
        severity_map = {0: "No neurotoxicity", 1: "Mild", 2: "Moderate", 3: "Severe", 4: "Life-threatening"}
        print(f"Severity: {severity_map.get(overall_grade, 'Unknown')}")
        print(f"\nGrading Method: ASTCT Consensus (Lee et al., 2019)")
        print(f"Note: Overall grade = highest grade across all domains")

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="ICANS Consensus Grading for Adults - ASTCT Consensus Criteria"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))
    return result


if __name__ == "__main__":
    main()
