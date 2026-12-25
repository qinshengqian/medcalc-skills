#!/usr/bin/env python3
"""
WFNS SAH Scale Calculator

Calculates the World Federation of Neurosurgical Societies (WFNS)
Subarachnoid Hemorrhage Scale grade based on GCS and focal deficits.

WFNS Grading:
  Grade I:   GCS 15, no focal deficit
  Grade II:  GCS 13-14, no focal deficit
  Grade III: GCS 13-14, with focal deficit
  Grade IV:  GCS 7-12, with or without focal deficit
  Grade V:   GCS 3-6, with or without focal deficit
"""

import os
import re
import json
import argparse
import asyncio
from mymcp.manager import MCPManager


# Focal deficit keywords to search for in diagnostic records and text
FOCAL_DEFICIT_KEYWORDS = [
    "hemiparesis", "hemiplegia", "aphasia", "dysphasia",
    "hemianopsia", "hemianopia", "cranial nerve palsy",
    "facial palsy", "gaze palsy", "monoparesis", "monoplegia",
    "paraparesis", "quadriparesis", "focal deficit",
    "focal neurological deficit", "motor deficit", "speech deficit",
    "language deficit", "facial weakness", "hemianopic",
    "right arm", "left arm", "right leg", "left leg",
    "no effort against gravity", "no drift"
]

# Keywords that are NOT focal deficits (to exclude false positives)
NON_FOCAL_KEYWORDS = [
    "headache", "nausea", "vomiting", "neck stiffness",
    "meningismus", "photophobia"
]


def has_focal_deficit(text_list):
    """Check if any text indicates a focal neurological deficit."""
    for text in text_list:
        text_lower = text.lower()
        for keyword in FOCAL_DEFICIT_KEYWORDS:
            if keyword in text_lower:
                is_non_focal = any(nf in text_lower for nf in NON_FOCAL_KEYWORDS)
                if not is_non_focal:
                    return True
    return False


def parse_gcs_from_text(text):
    """Try to extract GCS total score from text."""
    # Direct GCS number
    match = re.search(r'GCS[^\d]*(\d+)', text, re.IGNORECASE)
    if match:
        val = int(match.group(1))
        if 3 <= val <= 15:
            return val
    # Glasgow Coma Scale
    match = re.search(r'glasgow coma scale[^\d]*(\d+)', text, re.IGNORECASE)
    if match:
        val = int(match.group(1))
        if 3 <= val <= 15:
            return val
    # E# V# M# shorthand format (e.g., "E3 V4 M6")
    match = re.search(r'E\s*(\d+)\s+V\s*(\d+)\s+M\s*(\d+)', text, re.IGNORECASE)
    if match:
        e, v, m = int(match.group(1)), int(match.group(2)), int(match.group(3))
        total = e + v + m
        if 3 <= total <= 15 and 1 <= e <= 4 and 1 <= v <= 5 and 1 <= m <= 6:
            return total
    return None


def parse_gcs_components_from_neuro_exam(text):
    """Parse GCS component scores from descriptive neurological exam text."""
    text_lower = text.lower()

    # Eye opening
    e_score = None
    if "eyes open to pain" in text_lower or "eye opening to pain" in text_lower:
        e_score = 2
    elif ("spontaneous" in text_lower and ("eye" in text_lower or "eyes" in text_lower or "opening" in text_lower)) or "opens eyes spontaneously" in text_lower:
        e_score = 4
    elif "eyes open to sound" in text_lower or "eyes open to voice" in text_lower:
        e_score = 3
    elif "no eye opening" in text_lower:
        e_score = 1
    elif "awake" in text_lower and ("opens eyes" in text_lower or "eye" in text_lower):
        e_score = 4
    elif "arousable" in text_lower or "arouse" in text_lower:
        # "Drowsy but arousable" = eye opening to voice/sound = E3
        e_score = 3
    elif "drowsy" in text_lower or "somnolent" in text_lower:
        # Drowsy without explicit arousal info suggests E2-E3; default to E3 if arousable context
        e_score = 3

    # Verbal
    v_score = None
    if "incomprehensible sounds" in text_lower or "incomprehensible sound" in text_lower:
        v_score = 2
    elif "oriented" in text_lower and ("verbal" in text_lower or "speech" in text_lower or "conversation" in text_lower):
        v_score = 5
    elif "confused" in text_lower and ("verbal" in text_lower or "speech" in text_lower or "conversant" in text_lower or "conversation" in text_lower):
        v_score = 4
    elif "inappropriate words" in text_lower:
        v_score = 3
    elif "no verbal response" in text_lower or "nonverbal" in text_lower:
        v_score = 1
    elif "conversant" in text_lower or "conversational" in text_lower:
        # If conversant but confused, already caught above; if just conversant without oriented, likely V4
        v_score = 4
    elif "confused" in text_lower:
        # Confused without additional qualifiers still indicates V4 (confused conversation)
        v_score = 4

    # Motor
    m_score = None
    if "no effort against gravity" in text_lower:
        # "no effort against gravity" describes limb strength, not overall GCS motor response
        # The motor response in GCS refers to the best response, not affected limb
        # If patient follows commands overall, M6 takes precedence
        m_score = None  # Will be overridden if follows commands is found
    if "obeying commands" in text_lower or "follows commands" in text_lower or "follows simple commands" in text_lower or "following commands" in text_lower:
        m_score = 6
    elif "localizing pain" in text_lower or "localizing" in text_lower:
        m_score = 5
    elif "withdrawal" in text_lower and "flexion" not in text_lower:
        m_score = 4
    elif "abnormal flexion" in text_lower or "decorticate" in text_lower:
        m_score = 3
    elif "extension" in text_lower or "decerebrate" in text_lower:
        m_score = 2
    elif "no motor response" in text_lower or "no movement" in text_lower:
        m_score = 1
    # If m_score is still None from the no effort against gravity check, re-evaluate
    if m_score is None and "no effort against gravity" in text_lower:
        # This describes a limb deficit, not the overall motor GCS response
        # If we can't determine best motor response, leave as None
        pass

    scores = {'E': e_score, 'V': v_score, 'M': m_score}
    return scores


def calculate_wfns_grade(gcs, focal_deficit_present):
    """
    Calculate WFNS SAH grade based on GCS and focal deficit presence.

    Returns:
        Tuple of (grade, severity_description)
    """
    if gcs == 15:
        if not focal_deficit_present:
            return 1, "Mild"
        else:
            return 3, "Moderate"
    elif 13 <= gcs <= 14:
        if not focal_deficit_present:
            return 2, "Mild-Moderate"
        else:
            return 3, "Moderate"
    elif 7 <= gcs <= 12:
        return 4, "Severe"
    elif 3 <= gcs <= 6:
        return 5, "Very Severe"
    else:
        return None, "Invalid GCS"


def get_interpretation(grade):
    """Return clinical interpretation for WFNS grade."""
    interpretations = {
        1: "Good condition. Early aneurysm treatment recommended. Standard ICU monitoring.",
        2: "Mild impairment. Early aneurysm treatment recommended. Standard ICU monitoring.",
        3: "Moderate impairment with focal deficit. Early aneurysm treatment, close neurological monitoring.",
        4: "Significant impairment. Aggressive ICU care required. Aneurysm treatment decisions should consider overall clinical picture. Intensive neurocritical care monitoring indicated.",
        5: "Deep coma. Maximum supportive care. Family counseling regarding prognosis. Consider goals of care."
    }
    return interpretations.get(grade, "Unknown grade")


async def main():
    parser = argparse.ArgumentParser(description="WFNS SAH Scale Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--gcs", type=int, default=None, help="GCS total score override (3-15)")
    args = parser.parse_args()
    patient_id = args.patient_id
    gcs_override = args.gcs

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        gcs = None
        gcs_components = None
        focal_deficit = False
        focal_deficit_details = []
        diagnosis_names = []
        neuro_exam_text = ""

        # Step 1: Get physical examination from admission_record
        adm_query = f"""
        SELECT physical_examination, admission_diagnosis
        FROM admission_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        """
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": adm_query}
        )
        adm_data = json.loads(result) if isinstance(result, str) else result

        # Handle nested result format from postgres_executor
        if isinstance(adm_data, list) and len(adm_data) > 0:
            first_item = adm_data[0]
            if isinstance(first_item, dict) and "result" in first_item:
                adm_data = first_item["result"]

        if adm_data and len(adm_data) > 0:
            phys_exam = adm_data[0].get("physical_examination", "") or ""
            adm_diag = adm_data[0].get("admission_diagnosis", "") or ""
            neuro_exam_text = phys_exam

            # Try to find explicit GCS
            gcs = parse_gcs_from_text(phys_exam + " " + adm_diag)

            # Parse GCS components from neuro exam description
            if gcs is None:
                gcs_components = parse_gcs_components_from_neuro_exam(phys_exam)
                valid_components = {k: v for k, v in gcs_components.items() if v is not None}
                if len(valid_components) == 3:
                    gcs = sum(valid_components.values())

            # Check focal deficit in admission diagnosis and physical exam
            all_text = [phys_exam, adm_diag]
            if has_focal_deficit(all_text):
                focal_deficit = True
                for text in all_text:
                    for kw in FOCAL_DEFICIT_KEYWORDS:
                        if kw in text.lower():
                            focal_deficit_details.append(kw)

        # Step 2: Get examination report data
        exam_query = f"""
        SELECT exam_findings, exam_conclusion
        FROM examination_report
        WHERE patient_id = '{patient_id}' AND is_valid = true
        """
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": exam_query}
        )
        exam_data = json.loads(result) if isinstance(result, str) else result

        # Handle nested result format
        if isinstance(exam_data, list) and len(exam_data) > 0:
            first_item = exam_data[0]
            if isinstance(first_item, dict) and "result" in first_item:
                exam_data = first_item["result"]

        if exam_data:
            for row in exam_data:
                findings = row.get("exam_findings", "") or ""
                conclusion = row.get("exam_conclusion", "") or ""
                combined = findings + " " + conclusion

                if gcs is None:
                    gcs = parse_gcs_from_text(combined)

                if not focal_deficit and has_focal_deficit([combined]):
                    focal_deficit = True

        # Step 3: Get diagnostic records for focal deficits
        diag_query = f"""
        SELECT diagnosis_name
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        """
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": diag_query}
        )
        diag_data = json.loads(result) if isinstance(result, str) else result

        # Handle nested result format
        if isinstance(diag_data, list) and len(diag_data) > 0:
            first_item = diag_data[0]
            if isinstance(first_item, dict) and "result" in first_item:
                diag_data = first_item["result"]

        if diag_data:
            diagnosis_names = [row.get("diagnosis_name", "") or "" for row in diag_data]
            if not focal_deficit and has_focal_deficit(diagnosis_names):
                focal_deficit = True
            for diag in diagnosis_names:
                for kw in FOCAL_DEFICIT_KEYWORDS:
                    if kw in diag.lower() and kw not in focal_deficit_details:
                        focal_deficit_details.append(diag.strip())
                        break

        # Step 3.5: Use GCS override if provided and database didn't yield a result
        if gcs is None and gcs_override is not None and 3 <= gcs_override <= 15:
            gcs = gcs_override

        # Step 4: Calculate WFNS grade
        if gcs is not None:
            grade, severity = calculate_wfns_grade(gcs, focal_deficit)

            result_output = {
                "patient_id": patient_id,
                "gcs_total": gcs,
                "gcs_components": gcs_components if gcs_components else "Not parsed",
                "focal_deficit_present": focal_deficit,
                "focal_deficit_details": focal_deficit_details,
                "diagnoses": diagnosis_names,
                "wfns_grade": grade,
                "severity": severity,
                "interpretation": get_interpretation(grade)
            }
        else:
            result_output = {
                "patient_id": patient_id,
                "error": "Could not determine GCS score from available data",
                "focal_deficit_present": focal_deficit,
                "focal_deficit_details": focal_deficit_details,
                "diagnoses": diagnosis_names
            }

        print(json.dumps(result_output, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
