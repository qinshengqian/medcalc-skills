#!/usr/bin/env python3
"""
Killip Classification for Heart Failure Calculator

Classifies heart failure severity in acute myocardial infarction patients
based on clinical signs of pulmonary congestion and cardiogenic shock.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import asyncio
import argparse
import json
import re
from mymcp.manager import MCPManager


def parse_mcp_result(raw_result):
    """Parse MCP tool result into a list of row dicts.
    MCP SQL results come as: [{"sql_id": 0, "result": [{"col": "val", ...}]}]
    """
    if isinstance(raw_result, str):
        try:
            data = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        data = raw_result

    if isinstance(data, list) and len(data) > 0:
        outer = data[0]
        if isinstance(outer, dict) and "result" in outer:
            inner = outer["result"]
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            return inner if isinstance(inner, list) else []
        # Might be a plain list of row dicts already
        return data
    if isinstance(data, dict) and "result" in data:
        inner = data["result"]
        if isinstance(inner, str):
            try:
                return json.loads(inner)
            except (json.JSONDecodeError, TypeError):
                return []
        return inner if isinstance(inner, list) else []
    return []


async def main():
    parser = argparse.ArgumentParser(description="Killip Classification for Heart Failure")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for physical examination findings
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT physical_examination, present_illness, admission_diagnosis
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY admission_time DESC
                LIMIT 1
            """
        }
    )

    # Query examination reports for heart failure signs (echo, CXR etc)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY exam_time DESC
            """
        }
    )

    # Query diagnostic records for heart failure diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT diagnosis_name, diagnosis_class_name, main_flag
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query vital signs for blood pressure (shock assessment)
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT heart_rate, systolic_pressure, diastolic_pressure
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY measure_time DESC
                LIMIT 1
            """
        }
    )

    await manager.cleanup()

    # Parse results
    adm_rows = parse_mcp_result(adm_result)
    exam_rows = parse_mcp_result(exam_result)
    diag_rows = parse_mcp_result(diag_result)
    vs_rows = parse_mcp_result(vs_result)

    # Combine all clinical text for keyword analysis
    clinical_text = ""

    # Physical examination from admission record
    for row in adm_rows:
        for key in ["physical_examination", "present_illness", "admission_diagnosis"]:
            val = row.get(key)
            if val:
                clinical_text += " " + str(val)

    # Examination report findings
    for row in exam_rows:
        for key in ["exam_findings", "exam_conclusion"]:
            val = row.get(key)
            if val:
                clinical_text += " " + str(val)

    # Diagnostic records
    for row in diag_rows:
        if row.get("diagnosis_name"):
            clinical_text += " " + str(row["diagnosis_name"])

    clinical_text_lower = clinical_text.lower()

    # Extract vital signs - parse systolic_pressure carefully
    systolic_bp = None
    if vs_rows:
        sp_val = vs_rows[0].get("systolic_pressure")
        if sp_val is not None:
            sp_str = str(sp_val).strip()
            # Try direct numeric conversion first
            try:
                systolic_bp = int(float(sp_str))
            except (ValueError, TypeError):
                # Extract leading number from strings like '132 mmHg'
                bp_match = re.search(r'(\d+)', sp_str)
                if bp_match:
                    systolic_bp = int(bp_match.group(1))

    # ---- Negation-aware keyword matching ----
    import re as _re

    negation_patterns = [
        r'no\s+', r'not\s+', r'without\s+', r'absent\s+', r'negative\s+',
        r'no\s+evidence\s+of\s+', r'denies\s+', r'denied\s+',
        r'no\s+signs?\s+of\s+', r'no\s+sonographic\s+evidence\s+of\s+'
    ]

    def is_negated(text, keyword, start_idx):
        """Check if a keyword occurrence at start_idx in text is preceded by a negation word.
        Looks up to 60 characters before the keyword for a negation pattern."""
        window_start = max(0, start_idx - 25)
        prefix = text[window_start:start_idx]
        for neg_pat in negation_patterns:
            if _re.search(neg_pat, prefix):
                return True
        return False

    def keyword_present(text, keywords):
        """Check if any non-negated keyword is present in text using word boundaries."""
        for kw in keywords:
            # Use word boundary regex to avoid substring matches (e.g., 'gallop' in 'gallops')
            pattern = r'\b' + _re.escape(kw) + r'\b'
            for m in _re.finditer(pattern, text):
                if not is_negated(text, kw, m.start()):
                    return True
        return False

    # ---- Killip Classification Logic ----
    # Apply in order from most severe to least severe

    # Check for Killip class IV: Cardiogenic shock
    # Signs: SBP < 90 mmHg with signs of hypoperfusion
    cardiogenic_shock = False
    shock_keywords = ["cardiogenic shock", "cold extremities", "cold and clammy",
                      "altered mental status", "oliguria", "hypotension and shock",
                      "killip class iv", "killip iv", "killip class 4", "killip 4"]
    cardiogenic_shock = keyword_present(clinical_text_lower, shock_keywords)
    # Also check SBP < 90 in vitals with other shock signs
    if not cardiogenic_shock and systolic_bp is not None and systolic_bp < 90:
        # Low SBP alone is concerning - check for any hypoperfusion signs
        hypoperfusion_keywords = ["cold", "clammy", "altered mental", "oliguria",
                                  "weak pulse", "thready", "mottled", "cyanosis"]
        cardiogenic_shock = keyword_present(clinical_text_lower, hypoperfusion_keywords)

    # Check for Killip class III: Acute pulmonary edema
    edema_keywords = ["pulmonary edema", "acute pulmonary edema", "frank pulmonary edema",
                      "pink frothy sputum", "rales throughout", "rales >50%",
                      "diffuse rales", "rales over more than 50%",
                      "killip class iii", "killip iii", "killip class 3", "killip 3"]
    pulmonary_edema = keyword_present(clinical_text_lower, edema_keywords)

    # Check for Killip class II: Mild-moderate heart failure
    # Bibasilar rales, S3 gallop, elevated JVP
    hf_keywords = ["bibasilar crackles", "bibasilar rales", "rales at bases",
                   "rales at the bases", "s3 gallop", "s3 present", "s3 heart sound",
                   "third heart sound", "elevated jvp", "jvd noted", "jvd present",
                   "jugular venous distension", "jugular venous distention",
                   "jugular venous pressure elevated",
                   "killip class ii", "killip ii", "congestive heart failure",
                   "crackles at bases", "crackles bilaterally",
                   "basilar crackles", "basilar rales", "killip class 2", "killip 2",
                   "gallop", "crackles"]
    mild_hf = keyword_present(clinical_text_lower, hf_keywords)

    # Determine Killip Class (from most to least severe)
    if cardiogenic_shock:
        killip_class = 4
        killip_roman = "IV"
        killip_description = "Cardiogenic shock - SBP <90 mmHg with signs of hypoperfusion (cold extremities, altered mental status, oliguria)"
        mortality_rate = "~67%"
    elif pulmonary_edema:
        killip_class = 3
        killip_roman = "III"
        killip_description = "Acute pulmonary edema - Rales >50% lung fields, pulmonary edema without cardiogenic shock"
        mortality_rate = "~38%"
    elif mild_hf:
        killip_class = 2
        killip_roman = "II"
        killip_description = "Heart failure - Rales/crackles, S3 gallop, or elevated JVP; rales <=50% lung fields"
        mortality_rate = "~17%"
    else:
        killip_class = 1
        killip_roman = "I"
        killip_description = "No heart failure - No rales, no S3 gallop, no evidence of cardiac decompensation"
        mortality_rate = "~6%"

    result = {
        "patient_id": patient_id,
        "killip_class": killip_class,
        "killip_class_roman": killip_roman,
        "killip_description": killip_description,
        "mortality_rate": mortality_rate,
        "clinical_indicators": {
            "cardiogenic_shock_signs": cardiogenic_shock,
            "pulmonary_edema_signs": pulmonary_edema,
            "mild_heart_failure_signs": mild_hf,
            "systolic_bp": systolic_bp
        }
    }

    # Print formatted output
    print("=" * 60)
    print("KILLIP CLASSIFICATION FOR HEART FAILURE")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Killip Class: {killip_roman} ({killip_class})")
    print(f"Description: {killip_description}")
    print(f"Approximate In-Hospital Mortality: {mortality_rate}")
    if systolic_bp:
        print(f"Systolic BP: {systolic_bp} mmHg")
    print()
    print("Clinical Findings:")
    if cardiogenic_shock:
        print("  - Signs of cardiogenic shock present")
    if pulmonary_edema:
        print("  - Signs of acute pulmonary edema present")
    if mild_hf:
        print("  - Signs of mild-moderate heart failure present")
    print()
    print("Interpretation:")
    interpretations = {
        1: "No clinical heart failure. Lowest risk among MI patients. Standard monitoring appropriate.",
        2: "Mild-moderate heart failure. Increased risk requiring close monitoring. Early invasive strategy and heart failure therapy recommended. Consider ICU or step-down unit.",
        3: "Severe heart failure with pulmonary edema. High mortality risk. Requires ICU-level care, aggressive diuresis, and hemodynamic monitoring.",
        4: "Cardiogenic shock. Extremely high mortality risk. Requires emergent intervention, possible mechanical circulatory support, and ICU care."
    }
    print(f"  {interpretations.get(killip_class, 'Unknown')}")
    print("=" * 60)
    print()
    print("JSON_OUTPUT:", json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
