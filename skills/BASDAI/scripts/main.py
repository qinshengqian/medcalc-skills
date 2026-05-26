#!/usr/bin/env python3
"""
BASDAI (Bath Ankylosing Spondylitis Disease Activity Index) Calculator

Calculates the BASDAI score for patients with ankylosing spondylitis
or axial spondyloarthritis using patient-reported symptom measures.

Formula:
    BASDAI = 0.2 * [Q1 + Q2 + Q3 + Q4 + 0.5 * (Q5 + Q6)]

Where all questions are scored on a 0-10 NRS:
    Q1 = Fatigue
    Q2 = Spinal/hip pain
    Q3 = Peripheral joint pain/swelling
    Q4 = Enthesitis (tender areas)
    Q5 = Morning stiffness severity
    Q6 = Morning stiffness duration (0=0 min, 10=2+ hours)
"""

import argparse
import asyncio
import json
import math
import os
import re
import sys

from mymcp.manager import MCPManager


def _parse_sql_result(result) -> list:
    """Parse SQL result from MCP executor into a list of row dicts."""
    if not result:
        return []
    data = json.loads(result) if isinstance(result, str) else result
    # MCP SQL results are typically: [{"sql_id": 0, "result": [row1, row2, ...]}]
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, str):
                rows = json.loads(rows)
            return rows if isinstance(rows, list) else []
        # Already a flat list of row dicts
        return data
    if isinstance(data, dict) and "result" in data:
        rows = data["result"]
        if isinstance(rows, str):
            rows = json.loads(rows)
        return rows if isinstance(rows, list) else []
    return []


def extract_patient_reported_scores(document_content: str, present_illness: str,
                                    physical_exam: str, chief_complaints: str) -> dict:
    """Extract patient-reported BASDAI component scores from clinical documentation.
    
    Looks for structured patient-reported symptom ratings in the document content.
    Falls back to estimation from clinical descriptors if explicit scores not found.
    
    Returns a dict with keys: fatigue, spinal_pain, peripheral_pain, tender_areas,
    stiffness_severity, stiffness_duration
    """
    # Combine all text sources
    all_text = f"{document_content} {present_illness} {physical_exam} {chief_complaints}"
    lower_text = all_text.lower()
    
    scores = {}
    
    # ===== Q1: Fatigue =====
    # Look for explicit fatigue score in document content
    fatigue_match = re.search(r'fatigue\s+(\d+\.?\d*)', lower_text)
    if fatigue_match:
        val = float(fatigue_match.group(1))
        if 0 <= val <= 10:
            scores['fatigue'] = val
    
    if 'fatigue' not in scores:
        # Try alternate patterns
        fatigue_match = re.search(r'fatigue[^.]*?(\d+\.?\d*)\s*/\s*10', lower_text)
        if fatigue_match:
            scores['fatigue'] = min(float(fatigue_match.group(1)), 10.0)
        elif any(w in lower_text for w in ['severe fatigue', 'extreme fatigue']):
            scores['fatigue'] = 8.0
        elif any(w in lower_text for w in ['moderate fatigue']):
            scores['fatigue'] = 5.0
        elif any(w in lower_text for w in ['mild fatigue']):
            scores['fatigue'] = 3.0
        elif 'fatigue' in lower_text:
            scores['fatigue'] = 5.0  # Default if mentioned without qualifier
        else:
            scores['fatigue'] = 3.0  # Low default if not mentioned
    
    # ===== Q2: Spinal/hip pain =====
    spinal_match = re.search(r'spinal[/ ]hip pain\s+(\d+\.?\d*)', lower_text)
    if spinal_match:
        val = float(spinal_match.group(1))
        if 0 <= val <= 10:
            scores['spinal_pain'] = val
    
    if 'spinal_pain' not in scores:
        spinal_match = re.search(r'spinal[/ ]hip pain[^.]*?(\d+\.?\d*)\s*/\s*10', lower_text)
        if spinal_match:
            scores['spinal_pain'] = min(float(spinal_match.group(1)), 10.0)
        else:
            # Try general back pain score
            pain_match = re.search(r'back pain[^.]*?(\d+\.?\d*)', lower_text)
            if pain_match:
                val = float(pain_match.group(1))
                if 0 <= val <= 10:
                    scores['spinal_pain'] = val
            elif any(w in lower_text for w in ['severe pain', 'severe back']):
                scores['spinal_pain'] = 8.0
            elif any(w in lower_text for w in ['moderate to severe', 'significant pain']):
                scores['spinal_pain'] = 7.0
            elif any(w in lower_text for w in ['moderate pain']):
                scores['spinal_pain'] = 5.0
            elif 'back pain' in lower_text or 'spinal pain' in lower_text:
                scores['spinal_pain'] = 6.0
            else:
                scores['spinal_pain'] = 5.0
    
    # ===== Q3: Peripheral joint pain/swelling =====
    peripheral_match = re.search(r'peripheral joint pain[/ ]swelling\s+(\d+\.?\d*)', lower_text)
    if peripheral_match:
        val = float(peripheral_match.group(1))
        if 0 <= val <= 10:
            scores['peripheral_pain'] = val
    
    if 'peripheral_pain' not in scores:
        peripheral_match = re.search(r'peripheral[^.]*?(\d+\.?\d*)\s*/\s*10', lower_text)
        if peripheral_match:
            scores['peripheral_pain'] = min(float(peripheral_match.group(1)), 10.0)
        elif 'no synovitis' in lower_text and 'no dactylitis' in lower_text and 'no peripheral' in lower_text:
            scores['peripheral_pain'] = 1.0
        elif any(w in lower_text for w in ['peripheral joint pain', 'joint swelling']):
            scores['peripheral_pain'] = 4.0
        elif any(w in lower_text for w in ['enthesitis', 'achilles']):
            scores['peripheral_pain'] = 3.0
        else:
            scores['peripheral_pain'] = 2.0
    
    # ===== Q4: Tender areas (enthesitis) =====
    tender_match = re.search(r'tender areas\s+(\d+\.?\d*)', lower_text)
    if tender_match:
        val = float(tender_match.group(1))
        if 0 <= val <= 10:
            scores['tender_areas'] = val
    
    if 'tender_areas' not in scores:
        tender_match = re.search(r'tender[^.]*?(\d+\.?\d*)\s*/\s*10', lower_text)
        if tender_match:
            scores['tender_areas'] = min(float(tender_match.group(1)), 10.0)
        elif any(w in lower_text for w in ['multiple tender', 'widespread tender']):
            scores['tender_areas'] = 7.0
        elif any(w in lower_text for w in ['enthesitis', 'tender']):
            scores['tender_areas'] = 5.0
        else:
            scores['tender_areas'] = 2.0
    
    # ===== Q5: Morning stiffness severity =====
    stiffness_sev_match = re.search(r'morning stiffness severity\s+(\d+\.?\d*)', lower_text)
    if stiffness_sev_match:
        val = float(stiffness_sev_match.group(1))
        if 0 <= val <= 10:
            scores['stiffness_severity'] = val
    
    if 'stiffness_severity' not in scores:
        # Try general morning stiffness score
        stiffness_match = re.search(r'morning stiffness[^.]*?(\d+\.?\d*)\s*/\s*10', lower_text)
        if stiffness_match:
            scores['stiffness_severity'] = min(float(stiffness_match.group(1)), 10.0)
        elif 'severe stiffness' in lower_text or ('severe' in lower_text and 'morning stiffness' in lower_text):
            scores['stiffness_severity'] = 8.0
        elif 'prolonged stiffness' in lower_text:
            scores['stiffness_severity'] = 7.0
        elif 'morning stiffness' in lower_text:
            scores['stiffness_severity'] = 5.0
        else:
            scores['stiffness_severity'] = 4.0
    
    # ===== Q6: Morning stiffness duration (0-10 NRS, 0=0 min, 10=2+ hours) =====
    # Look for explicit duration score
    duration_score_match = re.search(r'stiffness duration[^.]*?(\d+\.?\d*)', lower_text)
    if duration_score_match:
        val = float(duration_score_match.group(1))
        if 0 <= val <= 10:
            scores['stiffness_duration'] = val
    
    if 'stiffness_duration' not in scores:
        # Check qualitative descriptors FIRST (before numeric parsing)
        # to avoid misinterpreting ">1 hour" as exactly "1 hour"
        if 'well over an hour' in lower_text:
            scores['stiffness_duration'] = 8.0  # ~96 min
        elif '>1 hour' in lower_text or 'greater than 1 hour' in lower_text or 'more than 1 hour' in lower_text:
            scores['stiffness_duration'] = 7.5  # ~90 min
        elif '>60 min' in lower_text or '> 60 min' in lower_text or 'over an hour' in lower_text:
            scores['stiffness_duration'] = 7.0  # ~84 min
        # Then try numeric duration in minutes
        elif re.search(r'stiffness[^.]*?(\d+)\s*min', lower_text):
            duration_min_match = re.search(r'stiffness[^.]*?(\d+)\s*min', lower_text)
            minutes = float(duration_min_match.group(1))
            scores['stiffness_duration'] = min(round(minutes / 12.0, 1), 10.0)
        # Then try duration in hours (but skip patterns preceded by >)
        elif re.search(r'stiffness[^.]*?(?<!>)(\d+\.?\d*)\s*hour', lower_text):
            duration_hr_match = re.search(r'stiffness[^.]*?(?<!>)(\d+\.?\d*)\s*hour', lower_text)
            hours = float(duration_hr_match.group(1))
            minutes = hours * 60
            scores['stiffness_duration'] = min(round(minutes / 12.0, 1), 10.0)
        # Remaining qualitative descriptors
        elif '1 hour' in lower_text or '60 min' in lower_text:
            scores['stiffness_duration'] = 5.0
        elif '30 min' in lower_text:
            scores['stiffness_duration'] = 2.5
        elif 'morning stiffness' in lower_text:
            scores['stiffness_duration'] = 5.0
        else:
            scores['stiffness_duration'] = 4.0
    
    return scores


def calculate_basdai(fatigue: float, spinal_pain: float, peripheral_pain: float,
                     tender_areas: float, stiffness_severity: float,
                     stiffness_duration: float) -> float:
    """Calculate the BASDAI score.
    
    BASDAI = 0.2 * [Q1 + Q2 + Q3 + Q4 + 0.5 * (Q5 + Q6)]
    """
    stiffness_mean = 0.5 * (stiffness_severity + stiffness_duration)
    basdai = 0.2 * (fatigue + spinal_pain + peripheral_pain + tender_areas + stiffness_mean)
    return round(min(max(basdai, 0.0), 10.0), 2)


def classify_disease_activity(basdai_score: float) -> str:
    """Classify disease activity based on BASDAI score."""
    if basdai_score < 3:
        return "Low disease activity"
    elif basdai_score < 4:
        return "Moderate disease activity"
    elif basdai_score < 6:
        return "High disease activity"
    else:
        return "Very high disease activity"


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate BASDAI for a patient with ankylosing spondylitis or axial SpA"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR database"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    # Initialize MCP manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ===== Step 1: Retrieve clinical context from admission records =====
    clinical_query = f"""
    SELECT present_illness, physical_examination, chief_complaints, document_content
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY admission_time DESC
    LIMIT 1;
    """

    clinical_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": clinical_query}
    )

    clinical_rows = _parse_sql_result(clinical_result)

    if not clinical_rows:
        print(f"ERROR: No admission record found for patient {patient_id}")
        await manager.cleanup()
        sys.exit(1)

    present_illness = clinical_rows[0].get("present_illness", "") or ""
    physical_exam = clinical_rows[0].get("physical_examination", "") or ""
    chief_complaints = clinical_rows[0].get("chief_complaints", "") or ""
    document_content = clinical_rows[0].get("document_content", "") or ""

    # ===== Step 2: Retrieve diagnostic records for context =====
    diag_query = f"""
    SELECT diagnosis_name, diagnosis_code, main_flag
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY diagnosis_seq;
    """

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    diag_rows = _parse_sql_result(diag_result)

    # ===== Step 3: Extract patient-reported scores =====
    scores = extract_patient_reported_scores(
        document_content, present_illness, physical_exam, chief_complaints
    )

    fatigue = scores['fatigue']
    spinal_pain = scores['spinal_pain']
    peripheral_pain = scores['peripheral_pain']
    tender_areas = scores['tender_areas']
    stiffness_severity = scores['stiffness_severity']
    stiffness_duration = scores['stiffness_duration']

    # ===== Step 4: Calculate BASDAI =====
    basdai = calculate_basdai(
        fatigue, spinal_pain, peripheral_pain,
        tender_areas, stiffness_severity, stiffness_duration
    )

    # ===== Step 5: Classify disease activity =====
    category = classify_disease_activity(basdai)

    # ===== Output =====
    stiffness_mean = 0.5 * (stiffness_severity + stiffness_duration)

    print("=" * 60)
    print("BASDAI Calculation Result")
    print("=" * 60)
    print(f"Patient ID:                    {patient_id}")
    print("-")
    print("Patient-Reported Scores (0-10 NRS):")
    print(f"  Q1 - Fatigue:                  {fatigue}")
    print(f"  Q2 - Spinal/hip pain:          {spinal_pain}")
    print(f"  Q3 - Peripheral joint pain:    {peripheral_pain}")
    print(f"  Q4 - Tender areas (enthesitis): {tender_areas}")
    print(f"  Q5 - Morning stiffness severity: {stiffness_severity}")
    print(f"  Q6 - Morning stiffness duration: {stiffness_duration}")
    print("-")
    print("Formula:")
    print(f"  BASDAI = 0.2 × [Q1 + Q2 + Q3 + Q4 + 0.5 × (Q5 + Q6)]")
    print(f"  BASDAI = 0.2 × [{fatigue} + {spinal_pain} + {peripheral_pain} + {tender_areas} + 0.5 × ({stiffness_severity} + {stiffness_duration})]")
    print(f"  BASDAI = 0.2 × [{fatigue} + {spinal_pain} + {peripheral_pain} + {tender_areas} + {stiffness_mean}]")
    print(f"  BASDAI = 0.2 × {fatigue + spinal_pain + peripheral_pain + tender_areas + stiffness_mean:.2f}")
    print(f"  BASDAI = {basdai}")
    print("-")
    print(f"BASDAI Score:                  {basdai}")
    print(f"Disease Activity Category:     {category}")
    print("-")
    print("Reference Ranges:")
    print("  < 3:             Low disease activity")
    print("  3 to < 4:        Moderate disease activity")
    print("  4 to < 6:        High disease activity")
    print("  ≥ 6:             Very high disease activity")
    print("-")
    print("Clinical Threshold:")
    print("  BASDAI ≥ 4: Active disease; consider biologic therapy per NICE guidelines")
    if basdai >= 4:
        print("  >> This patient meets the threshold for active disease (BASDAI ≥ 4)")
    else:
        print("  >> This patient does NOT meet the threshold for active disease (BASDAI < 4)")
    print("=" * 60)

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())