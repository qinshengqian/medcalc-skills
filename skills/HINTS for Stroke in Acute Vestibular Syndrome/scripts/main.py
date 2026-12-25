import argparse
import os
import asyncio
import json
import re

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Query the EHR database for patient physical examination data relevant to HINTS assessment."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for physical examination findings
    sql = f"""
    SELECT 
        patient_id,
        visit_id,
        chief_complaints,
        present_illness,
        physical_examination,
        admission_diagnosis,
        initial_diagnosis
    FROM admission_record 
    WHERE patient_id = '{patient_id}' 
    AND is_valid = true
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    # Also query diagnostic records
    sql2 = f"""
    SELECT diagnosis_name, diagnosis_class_name, main_flag
    FROM diagnostic_record 
    WHERE patient_id = '{patient_id}' 
    AND is_valid = true
    """

    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql2}
    )

    await manager.cleanup()

    # Parse results
    data = {"admission": None, "diagnoses": []}
    
    def deep_parse(raw):
        """Recursively parse MCP results to extract list of row dicts."""
        if raw is None:
            return []
        if isinstance(raw, list):
            # Check if it's a list of dicts with sql_id/result keys (postgres format)
            if len(raw) > 0 and isinstance(raw[0], dict):
                first = raw[0]
                if "result" in first:
                    inner = first["result"]
                    if isinstance(inner, str):
                        try:
                            return json.loads(inner)
                        except:
                            return []
                    elif isinstance(inner, list):
                        return inner
                    elif isinstance(inner, dict):
                        return [inner]
                elif "sql_id" in first:
                    # The rows themselves might be the data
                    return raw
            return raw
        if isinstance(raw, str):
            try:
                return deep_parse(json.loads(raw))
            except:
                return []
        if isinstance(raw, dict):
            if "result" in raw:
                return deep_parse(raw["result"])
            else:
                return [raw]
        return []

    if result:
        rows = deep_parse(result)
        if rows and len(rows) > 0:
            data["admission"] = rows[0]

    if result2:
        rows2 = deep_parse(result2)
        data["diagnoses"] = rows2

    return data


def extract_hints_findings(physical_exam: str, present_illness: str, chief_complaints: str) -> dict:
    """Extract HINTS-relevant findings from clinical text."""
    findings = {
        "head_impulse": "not_documented",
        "nystagmus": "not_documented",
        "skew_deviation": "not_documented",
        "additional_cns_signs": []
    }

    # Combine all clinical text for searching
    full_text = f"{chief_complaints or ''} {present_illness or ''} {physical_exam or ''}".lower()

    # --- Head Impulse Test ---
    if re.search(r'head impulse', full_text):
        if re.search(r'head impulse.*(abnormal|positive|corrective saccade)', full_text):
            findings["head_impulse"] = "abnormal"
        elif re.search(r'head impulse.*(normal|negative|no corrective)', full_text):
            findings["head_impulse"] = "normal"
        else:
            findings["head_impulse"] = "documented_unclear"
    elif re.search(r'h-hit|hhit', full_text):
        if re.search(r'(abnormal|positive|corrective saccade)', full_text):
            findings["head_impulse"] = "abnormal"
        elif re.search(r'(normal|negative)', full_text):
            findings["head_impulse"] = "normal"
        else:
            findings["head_impulse"] = "documented_unclear"

    # --- Nystagmus ---
    if re.search(r'nystagmus', full_text):
        if re.search(r'direction.changing|direction changing|gaze.evoked|bidirectional|alternating', full_text):
            findings["nystagmus"] = "direction_changing"
        elif re.search(r'direction.fixed|direction fixed|unidirectional', full_text):
            findings["nystagmus"] = "direction_fixed"
        elif re.search(r'vertical|rotatory|torsional', full_text):
            findings["nystagmus"] = "vertical_torsional"
        else:
            findings["nystagmus"] = "documented_type_unclear"

    # --- Skew Deviation ---
    if re.search(r'skew', full_text):
        if re.search(r'skew.*(present|positive|deviation)', full_text):
            findings["skew_deviation"] = "present"
        elif re.search(r'skew.*(absent|negative|no)', full_text):
            findings["skew_deviation"] = "absent"
        else:
            findings["skew_deviation"] = "documented_unclear"
    elif re.search(r'vertical misalignment|vertical deviation|alternate cover.*(deviation|shift)', full_text):
        findings["skew_deviation"] = "present"

    # --- Additional CNS signs (independent stroke indicators) ---
    cns_keywords = {
        "hemiparesis": r"hemiparesis|hemiplegia",
        "weakness": r"weakness|paretic|paresis",
        "aphasia": r"aphasia",
        "dysarthria": r"dysarthria",
        "facial_droop": r"facial droop|facial weakness",
        "gaze_preference": r"gaze preference|forced conjugate gaze|conjugate gaze",
        "visual_field_deficit": r"visual field deficit|hemianopsia|quadrantanopsia|homonymous",
        "ataxia": r"ataxia",
        "numbness": r"numbness|hypoesthesia|sensory loss",
        "dysphagia": r"dysphagia",
    }

    for sign_name, pattern in cns_keywords.items():
        if re.search(pattern, full_text):
            findings["additional_cns_signs"].append(sign_name)

    return findings


def calculate_hints(head_impulse: str, nystagmus: str, skew_deviation: str) -> dict:
    """
    Apply the HINTS algorithm.
    
    Peripheral (Benign) vs Central (Dangerous):
    - Head Impulse: Abnormal = Peripheral; Normal/Untestable = Central
    - Nystagmus: Direction-fixed = Peripheral; Direction-changing = Central
    - Skew: Absent = Peripheral; Present = Central
    
    If ANY component is central → Dangerous (stroke risk)
    Only if ALL three are peripheral → Benign
    """
    reasons = []
    central_count = 0
    peripheral_count = 0
    
    # Evaluate Head Impulse
    if head_impulse == "abnormal":
        hi_result = "peripheral"
        peripheral_count += 1
        reasons.append("Head Impulse Test: ABNORMAL (corrective saccade present) → suggests peripheral cause")
    elif head_impulse == "normal":
        hi_result = "central"
        central_count += 1
        reasons.append("Head Impulse Test: NORMAL (no corrective saccade) → suggests CENTRAL cause")
    else:
        hi_result = "indeterminate"
        central_count += 1
        if head_impulse == "not_documented":
            reasons.append("Head Impulse Test: NOT DOCUMENTED → cannot exclude central cause")
        else:
            reasons.append("Head Impulse Test: UNCLEAR/UNTESTABLE → cannot exclude central cause")

    # Evaluate Nystagmus
    if nystagmus == "direction_fixed":
        ny_result = "peripheral"
        peripheral_count += 1
        reasons.append("Nystagmus: DIRECTION-FIXED horizontal → suggests peripheral cause")
    elif nystagmus in ("direction_changing", "vertical_torsional"):
        ny_result = "central"
        central_count += 1
        if nystagmus == "direction_changing":
            reasons.append("Nystagmus: DIRECTION-CHANGING horizontal → suggests CENTRAL cause")
        else:
            reasons.append("Nystagmus: VERTICAL/TORSIONAL → suggests CENTRAL cause")
    else:
        ny_result = "indeterminate"
        central_count += 1
        if nystagmus == "not_documented":
            reasons.append("Nystagmus: NOT DOCUMENTED → cannot exclude central cause")
        else:
            reasons.append("Nystagmus: UNCLEAR TYPE → cannot exclude central cause")

    # Evaluate Skew Deviation
    if skew_deviation == "absent":
        sk_result = "peripheral"
        peripheral_count += 1
        reasons.append("Test of Skew: ABSENT → suggests peripheral cause")
    elif skew_deviation == "present":
        sk_result = "central"
        central_count += 1
        reasons.append("Test of Skew: PRESENT (vertical skew deviation) → suggests CENTRAL cause")
    else:
        sk_result = "indeterminate"
        central_count += 1
        if skew_deviation == "not_documented":
            reasons.append("Test of Skew: NOT DOCUMENTED → cannot exclude central cause")
        else:
            reasons.append("Test of Skew: UNCLEAR/UNTESTABLE → cannot exclude central cause")

    # Determine overall result
    if central_count > 0:
        hints_result = "Dangerous"
    else:
        hints_result = "Benign"

    return {
        "hints_result": hints_result,
        "reasons": reasons,
        "head_impulse_classification": hi_result,
        "nystagmus_classification": ny_result,
        "skew_classification": sk_result,
        "central_findings_count": central_count,
        "peripheral_findings_count": peripheral_count
    }


async def main(patient_id: str):
    # Step 1: Get patient data from EHR
    data = await get_patient_data(patient_id)
    
    if not data["admission"]:
        print(f"No admission record found for patient {patient_id}")
        return

    admission = data["admission"]
    physical_exam = admission.get("physical_examination", "") or ""
    present_illness = admission.get("present_illness", "") or ""
    chief_complaints = admission.get("chief_complaints", "") or ""

    print("=" * 70)
    print("HINTS Examination for Acute Vestibular Syndrome")
    print("=" * 70)
    print(f"\nPatient ID: {patient_id}")
    print(f"\nChief Complaints: {chief_complaints}")
    print(f"\nPhysical Examination: {physical_exam[:200]}...")
    
    # Step 2: Extract HINTS findings from clinical text
    findings = extract_hints_findings(physical_exam, present_illness, chief_complaints)
    
    print("\n--- Extracted HINTS Findings ---")
    print(f"  Head Impulse Test: {findings['head_impulse']}")
    print(f"  Nystagmus: {findings['nystagmus']}")
    print(f"  Skew Deviation: {findings['skew_deviation']}")
    
    if findings['additional_cns_signs']:
        print(f"  Additional CNS Signs: {', '.join(findings['additional_cns_signs'])}")
    
    # Step 3: Apply HINTS algorithm
    result = calculate_hints(
        head_impulse=findings["head_impulse"],
        nystagmus=findings["nystagmus"],
        skew_deviation=findings["skew_deviation"]
    )
    
    print("\n--- HINTS Assessment ---")
    for reason in result["reasons"]:
        print(f"  • {reason}")
    
    print(f"\n{'=' * 70}")
    print(f"HINTS Result: {result['hints_result'].upper()}")
    print(f"  Central findings: {result['central_findings_count']} | Peripheral findings: {result['peripheral_findings_count']}")
    
    if result["hints_result"] == "Dangerous":
        print("\n⚠️  URGENT: Findings suggest a CENTRAL lesion (e.g., posterior circulation stroke).")
        print("   Immediate stroke workup and neuroimaging are recommended.")
    else:
        print("\n✓  Findings suggest a PERIPHERAL vestibular disorder.")
        print("   Consider vestibular neuritis. Monitor for evolving symptoms.")
    
    # Additional warning for CNS signs independent of HINTS
    if findings['additional_cns_signs']:
        print(f"\n⚠️  ADDITIONAL WARNING: The following CNS signs are documented independent of HINTS:")
        for sign in findings['additional_cns_signs']:
            print(f"   • {sign.replace('_', ' ').title()}")
        print("   These findings independently raise concern for stroke regardless of HINTS results.")
    
    # Print diagnoses for context
    if data["diagnoses"]:
        print(f"\n--- Documented Diagnoses ---")
        for dx in data["diagnoses"]:
            if isinstance(dx, dict):
                main_flag = " (PRIMARY)" if dx.get("main_flag") == "1" else ""
                print(f"  • {dx.get('diagnosis_name', 'Unknown')}{main_flag} [{dx.get('diagnosis_class_name', '')}]")
    
    print(f"\n{'=' * 70}")
    
    # Return structured result
    output = {
        "patient_id": patient_id,
        "hints_result": result["hints_result"],
        "reasons": result["reasons"],
        "head_impulse": findings["head_impulse"],
        "nystagmus": findings["nystagmus"],
        "skew_deviation": findings["skew_deviation"],
        "additional_cns_signs": findings["additional_cns_signs"],
        "central_findings_count": result["central_findings_count"],
        "peripheral_findings_count": result["peripheral_findings_count"]
    }
    print(f"\nStructured Output:\n{json.dumps(output, indent=2)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="HINTS for Stroke in Acute Vestibular Syndrome")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))