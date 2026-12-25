#!/usr/bin/env python3
"""
Revised Trauma Score (RTS) Calculator

Calculates RTS based on GCS, Systolic Blood Pressure, and Respiratory Rate.
RTS = 0.9368 * GCS_coded + 0.7326 * SBP_coded + 0.2908 * RR_coded
"""

import argparse
import asyncio
import json
import re
import os
from mymcp.manager import MCPManager


def code_gcs(gcs_score):
    """Assign coded value based on GCS score."""
    if gcs_score >= 13:
        return 4
    elif gcs_score >= 9:
        return 3
    elif gcs_score >= 6:
        return 2
    elif gcs_score >= 4:
        return 1
    else:
        return 0


def code_sbp(sbp):
    """Assign coded value based on systolic blood pressure."""
    if sbp > 89:
        return 4
    elif sbp >= 76:
        return 3
    elif sbp >= 50:
        return 2
    elif sbp >= 1:
        return 1
    else:
        return 0


def code_rr(rr):
    """Assign coded value based on respiratory rate."""
    if 10 <= rr <= 29:
        return 4
    elif rr > 29:
        return 3
    elif 6 <= rr <= 9:
        return 2
    elif 1 <= rr <= 5:
        return 1
    else:
        return 0


def calculate_rts(gcs, sbp, rr):
    """Calculate the Revised Trauma Score."""
    gcs_coded = code_gcs(gcs)
    sbp_coded = code_sbp(sbp)
    rr_coded = code_rr(rr)

    rts = 0.9368 * gcs_coded + 0.7326 * sbp_coded + 0.2908 * rr_coded

    return {
        "gcs": gcs,
        "gcs_coded": gcs_coded,
        "systolic_bp": sbp,
        "sbp_coded": sbp_coded,
        "respiratory_rate": rr,
        "rr_coded": rr_coded,
        "rts": round(rts, 4)
    }


def interpret_rts(rts):
    """Provide interpretation of the RTS value."""
    if rts >= 7.84:
        return "Normal physiologic parameters (RTS = 7.84)"
    elif rts >= 6:
        return "Moderate physiologic derangement"
    elif rts >= 4:
        return "Severe physiologic compromise; aggressive intervention likely needed"
    else:
        return "Critical; life-threatening physiologic derangement; highest mortality risk"


def extract_number(value_str):
    """Extract the first integer from a string like '118 mmHg' or '18 /min'."""
    if value_str is None:
        return None
    match = re.search(r'(\d+)', str(value_str))
    if match:
        return int(match.group(1))
    return None


def extract_gcs_from_text(text):
    """Extract GCS components from clinical text."""
    text_lower = text.lower()

    # Eye opening score - order matters: check specific qualifiers before general
    e_score = None  # default: unknown
    if 'e3' in text_lower or re.search(r'eyes?\s+(opening|open)\s+to\s+voice', text_lower):
        e_score = 3
    elif 'e4' in text_lower or re.search(r'eyes?\s+(opening|open)\s+spontaneous', text_lower):
        e_score = 4
    elif 'e2' in text_lower or re.search(r'eyes?\s+(opening|open)\s+to\s+pain', text_lower):
        e_score = 2
    elif 'e1' in text_lower or re.search(r'no\s+eye\s+(opening|open)|eyes?\s+not\s+open', text_lower):
        e_score = 1
    elif re.search(r'eyes?\s+(opening|open)(?!\s+to)', text_lower) or re.search(r'alert', text_lower):
        # "eyes open" without qualifier (not "to voice"/"to pain") or "alert" implies spontaneous (E4)
        e_score = 4

    # Verbal score
    v_score = None  # default
    if re.search(r'confused(\s+(speech|verbal|talk))?', text_lower) or 'v4' in text_lower:
        v_score = 4
    elif re.search(r'orient', text_lower) or 'v5' in text_lower:
        v_score = 5
    elif re.search(r'inappropriate\s+words?', text_lower) or 'v3' in text_lower:
        v_score = 3
    elif re.search(r'incomprehensible|moaning|groaning|groan', text_lower) or 'v2' in text_lower:
        v_score = 2
    elif re.search(r'no\s+verbal|intubated|no\s+speech', text_lower) or 'v1' in text_lower:
        v_score = 1

    # Motor score
    m_score = None  # default
    # Check for negation before 'follow commands' to avoid false M6 match
    follows_commands = False
    for match in re.finditer(r'(follows?|obeys?|following)\s+commands?', text_lower):
        # Check a window of text before and including the match for negation
        start = max(0, match.start() - 20)
        context = text_lower[start:match.end()]
        negated = bool(re.search(r'\b(not|cannot|can\'t|unable|doesn\'t|didn\'t)\s+(\w+\s+)?(\w+\s+)?(follows?|obeys?|following)|\bdoes\s+not\s+(\w+\s+)?(follows?|obeys?|following)', context))
        if not negated:
            follows_commands = True
            break
    if follows_commands or 'm6' in text_lower:
        m_score = 6
    elif re.search(r'locali[zs]', text_lower) or 'm5' in text_lower:
        m_score = 5
    elif re.search(r'withdrawal|withdraws?', text_lower) or 'm4' in text_lower:
        m_score = 4
    elif re.search(r'abnormal\s+flex|decorticate', text_lower) or 'm3' in text_lower:
        m_score = 3
    elif re.search(r'abnormal\s+extension|decerebrate|extensor\s+postur', text_lower) or 'm2' in text_lower:
        m_score = 2
    elif re.search(r'no\s+motor|flaccid|no\s+mov', text_lower) or 'm1' in text_lower:
        m_score = 1

    # Infer eye opening if not explicitly mentioned but patient is clearly conscious
    # A patient who follows commands (M6) and speaks (V2+) must have eyes open
    if e_score == 1 and m_score is not None and m_score >= 6 and v_score is not None and v_score >= 2:
        e_score = 4  # Spontaneous eye opening inferred

    # Infer verbal and motor for 'oriented' patients
    # 'oriented' implies V5 and M6 (if motor not already set)
    if v_score is None and e_score == 4 and m_score is None:
        if re.search(r'orient', text_lower):
            v_score = 5
            m_score = 6

    # Infer motor score for alert patients who speak but motor not explicitly given
    # An alert patient with V4+ who isn't described with any motor deficit likely follows commands
    if m_score is None and e_score == 4 and v_score is not None and v_score >= 4:
        m_score = 6  # follows commands inferred

    # Infer eye opening if not explicitly stated
    if e_score is None:
        if (m_score is not None and m_score >= 6) or (v_score is not None and v_score >= 4):
            e_score = 4  # spontaneous eye opening inferred
        elif (m_score is not None and m_score >= 4) or (v_score is not None and v_score >= 2):
            e_score = 3  # likely voice-responsive
        elif m_score is not None and m_score >= 2:
            e_score = 2  # likely pain-responsive
        else:
            e_score = None  # unknown

    # Check for explicit GCS total
    gcs_match = re.search(r'gcs\s*(?:=|:|is|was|of)?\s*(\d+)', text_lower)
    if gcs_match:
        gcs_total = int(gcs_match.group(1))
        if 3 <= gcs_total <= 15:
            return gcs_total, e_score, v_score, m_score

    # Only sum if all components are known
    if e_score is not None and v_score is not None and m_score is not None:
        return e_score + v_score + m_score, e_score, v_score, m_score
    else:
        return None, e_score, v_score, m_score


async def main(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query vital signs for SBP and RR
        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT systolic_pressure, breathe FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time ASC LIMIT 1"
            }
        )

        vs_data = json.loads(vs_result)
        vs_rows = vs_data[0]["result"] if vs_data else []

        if not vs_rows:
            print(f"ERROR: No vital signs found for patient {patient_id}")
            return

        sbp = extract_number(vs_rows[0]["systolic_pressure"])
        rr = extract_number(vs_rows[0]["breathe"])

        if sbp is None or rr is None:
            print(f"ERROR: Could not parse vital signs values for patient {patient_id}")
            return

        # Query admission record for GCS from physical examination
        ar_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT physical_examination FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1"
            }
        )

        ar_data = json.loads(ar_result)
        ar_rows = ar_data[0]["result"] if ar_data else []

        # Also query examination_report for GCS info in medical_history and exam_findings
        er_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT medical_history, exam_findings FROM examination_report WHERE patient_id = '{patient_id}' ORDER BY exam_time ASC LIMIT 5"
            }
        )

        er_data = json.loads(er_result)
        er_rows = er_data[0]["result"] if er_data else []

        gcs_total = None
        e_score = None
        v_score = None
        m_score = None
        gcs_source = None

        # First, try to extract explicit GCS from examination_report medical_history
        # Also try to extract GCS components from the same text
        # Check both medical_history and exam_findings fields
        for row in er_rows:
            for field_name, field_key in [("medical_history", "medical_history"), ("exam_findings", "exam_findings")]:
                text_content = row.get(field_key, "") or ""
                if text_content:
                    gcs_match = re.search(r'gcs\s*(?:=|:|is|was|of)?\s*(\d+)', text_content.lower())
                    if gcs_match:
                        gcs_val = int(gcs_match.group(1))
                        if 3 <= gcs_val <= 15:
                            gcs_total = gcs_val
                            gcs_source = f"examination_report ({field_key})"
                            _, e_score, v_score, m_score = extract_gcs_from_text(text_content)
                            break
                    # Also try to extract GCS components even without explicit total
                    if gcs_total is None:
                        extracted_total, ext_e, ext_v, ext_m = extract_gcs_from_text(text_content)
                        if extracted_total is not None:
                            gcs_total = extracted_total
                            e_score = ext_e
                            v_score = ext_v
                            m_score = ext_m
                            gcs_source = f"examination_report ({field_key})"
                            break
            if gcs_total is not None:
                break

        # If no explicit GCS found, try to extract from physical examination text
        if gcs_total is None and ar_rows and ar_rows[0]["physical_examination"]:
            phys_exam = ar_rows[0]["physical_examination"]
            gcs_total, e_score, v_score, m_score = extract_gcs_from_text(phys_exam)
            gcs_source = "admission_record (physical_examination)"
        elif gcs_total is not None and e_score is None and ar_rows and ar_rows[0]["physical_examination"]:
            # GCS total found but no components - try physical exam for components
            phys_exam = ar_rows[0]["physical_examination"]
            _, e_score, v_score, m_score = extract_gcs_from_text(phys_exam)

        if gcs_total is None:
            print(f"WARNING: No GCS data found for patient {patient_id}. Cannot determine GCS.")
            return

        # Calculate RTS
        result = calculate_rts(gcs_total, sbp, rr)
        interpretation = interpret_rts(result["rts"])

        # Print results
        print("=" * 60)
        print("REVISED TRAUMA SCORE (RTS) CALCULATION")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"GCS Source:  {gcs_source}")
        print()
        print("INPUT PARAMETERS:")
        print(f"  GCS Total:       {result['gcs']}  (E{e_score}V{v_score}M{m_score})")
        print(f"  Systolic BP:     {result['systolic_bp']} mmHg")
        print(f"  Respiratory Rate: {result['respiratory_rate']} breaths/min")
        print()
        print("CODED VALUES:")
        print(f"  GCS Coded:  {result['gcs_coded']}  (GCS {result['gcs']} → coded {result['gcs_coded']})")
        print(f"  SBP Coded:  {result['sbp_coded']}  (SBP {result['systolic_bp']} → coded {result['sbp_coded']})")
        print(f"  RR Coded:   {result['rr_coded']}  (RR {result['respiratory_rate']} → coded {result['rr_coded']})")
        print()
        print("CALCULATION:")
        print(f"  RTS = 0.9368 × {result['gcs_coded']} + 0.7326 × {result['sbp_coded']} + 0.2908 × {result['rr_coded']}")
        print(f"  RTS = {0.9368 * result['gcs_coded']:.4f} + {0.7326 * result['sbp_coded']:.4f} + {0.2908 * result['rr_coded']:.4f}")
        print(f"  RTS = {result['rts']}")
        print()
        print("INTERPRETATION:")
        print(f"  {interpretation}")
        print("=" * 60)

        # Return structured result
        output = {
            "patient_id": patient_id,
            "gcs": result["gcs"],
            "gcs_components": {"eye": e_score, "verbal": v_score, "motor": m_score},
            "systolic_bp": result["systolic_bp"],
            "respiratory_rate": result["respiratory_rate"],
            "gcs_coded": result["gcs_coded"],
            "sbp_coded": result["sbp_coded"],
            "rr_coded": result["rr_coded"],
            "rts": result["rts"],
            "interpretation": interpretation
        }
        print(f"\nJSON_OUTPUT: {json.dumps(output)}")

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Revised Trauma Score")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
