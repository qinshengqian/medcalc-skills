#!/usr/bin/env python3
"""
Stevenson HF Class (Nohria-Stevenson Classification) Calculator

Classifies acute heart failure patients into hemodynamic profiles based on
clinical and echocardiographic evidence of congestion and perfusion status.

Profiles:
  - Profile A: Warm-Dry (adequate perfusion, no congestion)
  - Profile B: Warm-Wet (adequate perfusion, with congestion)
  - Profile C: Cold-Wet (low perfusion, with congestion)
  - Profile L: Cold-Dry (low perfusion, no congestion)
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def query_sql(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    raw = result.get("result", result) if isinstance(result, dict) else result
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list) and len(parsed) > 0 and "result" in parsed[0]:
                return parsed[0]["result"]
            return parsed
        except json.JSONDecodeError:
            return raw
    return raw


def extract_number(text, pattern, default=None):
    """Extract a numeric value from text using regex pattern."""
    if text is None:
        return default
    match = re.search(pattern, text)
    if match:
        try:
            return float(match.group(1))
        except (ValueError, IndexError):
            return default
    return default


def assess_congestion(exam_findings_list, echo_findings):
    """
    Assess congestion status based on clinical and echo findings.
    Returns (is_wet: bool, evidence: list)
    """
    evidence = []

    # Combine all findings into one string for clinical assessment
    all_clinical = " ".join([str(f) for f in exam_findings_list if f]).lower()
    all_echo = str(echo_findings).lower() if echo_findings else ""
    all_text = all_clinical + " " + all_echo

    # Clinical signs of congestion
    orthopnea_keywords = ["orthopnea", "orthopnoea", "pillow", "pnd", "paroxysmal nocturnal"]
    if any(kw in all_text for kw in orthopnea_keywords):
        evidence.append("Orthopnea/PND")

    jvp_keywords = ["jvp", "jugular venous", "jvd", "elevated jvp"]
    if any(kw in all_text for kw in jvp_keywords):
        evidence.append("Elevated JVP")

    rales_keywords = ["rales", "crackles", "bibasilar", "pulmonary crackles"]
    if any(kw in all_text for kw in rales_keywords):
        evidence.append("Pulmonary rales/crackles")

    edema_keywords = ["edema", "oedema", "ankle swelling", "bilateral edema", "peripheral edema"]
    if any(kw in all_text for kw in edema_keywords):
        evidence.append("Peripheral edema")

    # Imaging signs of congestion
    effusion_keywords = ["pleural effusion", "effusion"]
    if any(kw in all_text for kw in effusion_keywords):
        evidence.append("Pleural effusion")

    # Echo signs of congestion
    e_e_prime = extract_number(all_echo, r"e/e'?\s*(\d+\.?\d*)")
    if e_e_prime is not None and e_e_prime > 14:
        evidence.append(f"E/e' = {e_e_prime} (>14, elevated filling pressures)")

    ivc_diameter = extract_number(all_echo, r"ivc\s*(\d+\.?\d*)\s*cm")
    if ivc_diameter is not None and ivc_diameter > 2.1:
        evidence.append(f"IVC dilation ({ivc_diameter} cm)")

    pasp = extract_number(all_echo, r"pulmonary artery systolic pressure[^0-9]*(\d+\.?\d*)")
    if pasp is None:
        pasp = extract_number(all_echo, r"pasp[^0-9]*(\d+\.?\d*)")
    if pasp is not None and pasp > 35:
        evidence.append(f"Elevated PASP ({pasp} mmHg)")

    # Check for IVC collapse
    ivc_collapse = extract_number(all_echo, r"<\s*(\d+\.?\d*)\s*%.?collapse")
    if ivc_collapse is not None and ivc_collapse < 50:
        evidence.append(f"IVC <{ivc_collapse}% collapse (suggests elevated RA pressure)")

    is_wet = len(evidence) > 0
    return is_wet, evidence


def assess_perfusion(exam_findings_list, echo_findings, vital_signs):
    """
    Assess perfusion status based on clinical and echo findings.
    Returns (is_cold: bool, evidence: list)
    """
    evidence = []

    all_clinical = " ".join([str(f) for f in exam_findings_list if f]).lower()
    all_echo = str(echo_findings).lower() if echo_findings else ""
    all_text = all_clinical + " " + all_echo

    # Clinical signs of hypoperfusion
    cold_keywords = ["cold", "cool extremities", "cool skin", "mottled", "poor perfusion"]
    if any(kw in all_text for kw in cold_keywords):
        evidence.append("Cold/cool extremities")

    # Check if warm is explicitly mentioned (argues against cold)
    warm_keywords = ["warm extremities", "warm and dry", "warm periphery"]
    has_warm = any(kw in all_text for kw in warm_keywords)

    # Systolic blood pressure
    sbp = None
    if vital_signs and vital_signs.get("systolic_pressure"):
        try:
            sbp_str = str(vital_signs["systolic_pressure"])
            sbp = float(re.match(r'(\d+\.?\d*)', sbp_str).group(1))
        except (ValueError, TypeError, AttributeError):
            pass

    if sbp is not None and sbp < 90:
        evidence.append(f"Hypotension (SBP {sbp} mmHg < 90)")

    # Heart rate as supporting indicator (not definitive)
    hr = None
    if vital_signs and vital_signs.get("heart_rate"):
        try:
            hr = float(vital_signs["heart_rate"])
        except (ValueError, TypeError):
            pass

    # Cardiac index from echo
    ci = extract_number(all_echo, r"cardiac index[^0-9]*(\d+\.?\d*)")
    if ci is None:
        ci = extract_number(all_echo, r"\bci\b[^0-9]*(\d+\.?\d*)")
    if ci is not None and ci < 2.2:
        evidence.append(f"Low cardiac index ({ci:.1f} L/min/m² < 2.2)")

    # Cardiac output from echo
    co = extract_number(all_echo, r"cardiac output[^0-9]*(\d+\.?\d*)")
    if co is None:
        co = extract_number(all_echo, r"estimated cardiac output[^0-9]*(\d+\.?\d*)")

    # Stroke volume from echo
    sv = extract_number(all_echo, r"stroke volume[^0-9]*(\d+\.?\d*)")
    if sv is not None and sv < 35:
        evidence.append(f"Low stroke volume ({sv:.0f} mL < 35)")

    # Mental status changes
    mental_keywords = ["altered mental", "confusion", "lethargy", "somnolent", "obtunded"]
    if any(kw in all_text for kw in mental_keywords):
        evidence.append("Altered mental status")

    # Oliguria
    oliguria_keywords = ["oliguria", "oliguric", "decreased urine"]
    if any(kw in all_text for kw in oliguria_keywords):
        evidence.append("Oliguria")

    is_cold = len(evidence) > 0
    return is_cold, evidence


def classify_stevenson(is_wet, is_cold):
    """Map congestion and perfusion status to Stevenson profile."""
    if not is_wet and not is_cold:
        return "Profile A (Warm-Dry)"
    elif is_wet and not is_cold:
        return "Profile B (Warm-Wet)"
    elif is_wet and is_cold:
        return "Profile C (Cold-Wet)"
    else:  # not wet, but cold
        return "Profile L (Cold-Dry)"


async def main():
    parser = argparse.ArgumentParser(description="Stevenson HF Class Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query examination reports (echo and other clinical findings)
        exam_sql = f"""
        SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        ORDER BY exam_time DESC
        """
        exam_data = await query_sql(manager, exam_sql)

        # Query vital signs
        vs_sql = f"""
        SELECT systolic_pressure, diastolic_pressure, heart_rate, weight, height
        FROM vital_signs
        WHERE patient_id = '{patient_id}'
        ORDER BY measure_time DESC
        LIMIT 1
        """
        vs_data = await query_sql(manager, vs_sql)

        vital_signs = vs_data[0] if vs_data and len(vs_data) > 0 else {}

        # Query admission record for physical exam, chief complaints, present illness
        adm_sql = f"""
        SELECT chief_complaints, present_illness, physical_examination, accessory_examination
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        ORDER BY admission_time DESC
        LIMIT 1
        """
        adm_data = await query_sql(manager, adm_sql)

        admission_findings = []
        if adm_data and len(adm_data) > 0:
            adm = adm_data[0]
            if isinstance(adm, dict):
                for key in ["chief_complaints", "present_illness", "physical_examination", "accessory_examination"]:
                    val = adm.get(key, "")
                    if val:
                        admission_findings.append(str(val))
            else:
                for i in range(min(4, len(adm))):
                    if adm[i]:
                        admission_findings.append(str(adm[i]))

        # Separate echo findings from other exam findings
        echo_findings = None
        clinical_findings = []

        if exam_data:
            for row in exam_data:
                if isinstance(row, dict):
                    exam_type = str(row.get("exam_type", "")).lower()
                    findings = row.get("exam_findings", "")
                    conclusion = row.get("exam_conclusion", "")
                else:
                    exam_type = str(row[0] if len(row) > 0 else "").lower()
                    findings = row[2] if len(row) > 2 else ""
                    conclusion = row[3] if len(row) > 3 else ""

                combined = f"{findings} {conclusion}"
                if "ultrasound" in exam_type or "echo" in exam_type or "cardiac" in exam_type:
                    echo_findings = combined
                else:
                    clinical_findings.append(combined)

        # Also include echo findings in clinical assessment for keyword matching
        all_findings = clinical_findings.copy() + admission_findings
        if echo_findings:
            all_findings.append(echo_findings)

        # Assess congestion
        is_wet, congestion_evidence = assess_congestion(all_findings, echo_findings)
        congestion_status = "Wet" if is_wet else "Dry"

        # Assess perfusion
        is_cold, perfusion_evidence = assess_perfusion(all_findings, echo_findings, vital_signs)
        perfusion_status = "Cold" if is_cold else "Warm"

        # Classify
        stevenson_profile = classify_stevenson(is_wet, is_cold)

        # Print results
        print("=" * 60)
        print("STEVENSON HF CLASS (NOHRIA-STEVENSON PROFILE)")
        print("=" * 60)
        print()
        print(f"Patient ID: {patient_id}")
        print()

        print("--- CONGESTION ASSESSMENT ---")
        print(f"Status: {congestion_status}")
        if congestion_evidence:
            print("Evidence of congestion:")
            for ev in congestion_evidence:
                print(f"  - {ev}")
        else:
            print("No evidence of congestion identified.")
        print()

        print("--- PERFUSION ASSESSMENT ---")
        print(f"Status: {perfusion_status}")
        if perfusion_evidence:
            print("Evidence of hypoperfusion:")
            for ev in perfusion_evidence:
                print(f"  - {ev}")
        else:
            print("No evidence of hypoperfusion (adequate perfusion).")
            if vital_signs and vital_signs.get("systolic_pressure"):
                sbp = vital_signs["systolic_pressure"]
                sbp_clean = str(sbp).replace(' mmHg', '').replace('mmHg', '')
                print(f"  - SBP {sbp_clean} mmHg (≥90)")
            if echo_findings:
                ci = extract_number(str(echo_findings).lower(), r"\bci\b[^0-9]*(\d+\.?\d*)")
                if ci is not None:
                    print(f"  - CI {ci:.1f} L/min/m² (≥2.2)")
                co = extract_number(str(echo_findings).lower(), r"cardiac output[^0-9]*(\d+\.?\d*)")
                if co is not None:
                    print(f"  - CO {co:.1f} L/min (adequate)")
        print()

        print("--- STEVENSON PROFILE ---")
        print(f"Classification: {stevenson_profile}")
        print()

        # Management guidance
        print("--- CLINICAL IMPLICATIONS ---")
        if stevenson_profile == "Profile A (Warm-Dry)":
            print("Profile A: Adequate perfusion, no congestion.")
            print("Management: Optimize oral heart failure therapy; monitor for decompensation.")
        elif stevenson_profile == "Profile B (Warm-Wet)":
            print("Profile B: Adequate perfusion WITH congestion.")
            print("Management: Diuretics primary; consider vasodilators if SBP adequate;")
            print("           focus on decongestion while maintaining perfusion.")
        elif stevenson_profile == "Profile C (Cold-Wet)":
            print("Profile C: Low perfusion WITH congestion.")
            print("Management: Inotropes/vasopressors to improve perfusion + diuretics;")
            print("           may require invasive hemodynamic monitoring.")
        elif stevenson_profile == "Profile L (Cold-Dry)":
            print("Profile L: Low perfusion WITHOUT congestion.")
            print("Management: Cautious fluid challenge if hypovolemic;")
            print("           inotropes if pump failure; consider advanced therapies.")

        print()
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
