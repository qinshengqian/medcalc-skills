import os
import asyncio
import argparse
import json
import re
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description="NEXUS Criteria for C-Spine Imaging")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for clinical data
    sql_query = f"""
    SELECT chief_complaints, present_illness, past_medical_history,
           physical_examination, admission_diagnosis, initial_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    LIMIT 5
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    # Parse result - handle various formats from MCP
    parsed = result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            print(f"Error parsing result as JSON: {result[:200]}")
            await manager.cleanup()
            return

    # Try to extract the rows list
    # MCP returns format like: [{"sql_id": 0, "result": [{...actual row data...}]}]
    rows = None
    if isinstance(parsed, list):
        # Check if this is the outer wrapper with sql_id/result
        if len(parsed) > 0 and isinstance(parsed[0], dict) and 'result' in parsed[0]:
            inner_result = parsed[0]['result']
            if isinstance(inner_result, str):
                try:
                    inner_result = json.loads(inner_result)
                except:
                    pass
            if isinstance(inner_result, list):
                rows = inner_result
            elif isinstance(inner_result, dict):
                rows = [inner_result]
        elif len(parsed) > 0 and isinstance(parsed[0], dict) and ('chief_complaints' in parsed[0] or 'physical_examination' in parsed[0]):
            rows = parsed
        else:
            rows = parsed
    elif isinstance(parsed, dict):
        if 'result' in parsed:
            inner = parsed['result']
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except:
                    pass
            # Could be nested: {"result": [{"sql_id": 0, "result": [...]}]}
            if isinstance(inner, list) and len(inner) > 0 and isinstance(inner[0], dict) and 'result' in inner[0]:
                inner2 = inner[0]['result']
                if isinstance(inner2, str):
                    try:
                        inner2 = json.loads(inner2)
                    except:
                        pass
                if isinstance(inner2, list):
                    rows = inner2
                elif isinstance(inner2, dict):
                    rows = [inner2]
            elif isinstance(inner, list):
                rows = inner
            elif isinstance(inner, dict):
                rows = [inner]
        elif 'chief_complaints' in parsed or 'physical_examination' in parsed:
            rows = [parsed]

    if not rows:
        print(f"No admission record found for patient {patient_id}")
        await manager.cleanup()
        return

    row = rows[0]

    # Extract text fields
    def get_text(r, key):
        val = r.get(key, "") or ""
        if isinstance(val, str):
            return val
        return str(val)

    chief_complaints = get_text(row, "chief_complaints")
    present_illness = get_text(row, "present_illness")
    past_medical_history = get_text(row, "past_medical_history")
    physical_examination = get_text(row, "physical_examination")
    admission_diagnosis = get_text(row, "admission_diagnosis")
    initial_diagnosis = get_text(row, "initial_diagnosis")

    # Combine all clinical text for analysis
    clinical_text = f"{chief_complaints} {present_illness} {past_medical_history} {physical_examination} {admission_diagnosis} {initial_diagnosis}".lower()


    # --- NEXUS Criterion 1: No posterior midline cervical spine tenderness ---
    midline_tenderness = "No"
    tenderness_keywords = ["midline tenderness", "c-spine tenderness", "cervical spine tenderness",
                          "midline cervical tenderness", "posterior midline tenderness",
                          "spinous process tenderness", "cervical tenderness",
                          "tenderness at c", "tenderness c", "midline tenderness at",
                          "midline tenderness maximal"]
    for kw in tenderness_keywords:
        if kw in clinical_text:
            midline_tenderness = "Yes"
            break
    # Also check for neck pain with midline reference
    if "midline" in clinical_text and "tenderness" in clinical_text:
        midline_tenderness = "Yes"
    # Check for specific cervical level tenderness
    if re.search(r'tenderness at c\d', clinical_text) or re.search(r'tenderness.*c\d', clinical_text):
        midline_tenderness = "Yes"
    # Check for tenderness at cervical level with hyphen (e.g., C6-C7)
    if re.search(r'tenderness.*c\d+-?c?\d*', clinical_text):
        midline_tenderness = "Yes"
    # "collar in place" + midline tenderness pattern
    if re.search(r'c.?collar.*midline.*tenderness', clinical_text):
        midline_tenderness = "Yes"
    if re.search(r'midline tenderness at [a-z]', clinical_text):
        midline_tenderness = "Yes"

    # --- NEXUS Criterion 2: No focal neurologic deficit ---
    focal_neuro_deficit = "No"
    neuro_keywords = ["radiculopathy", "focal neurologic deficit", "focal neurological deficit",
                     "motor weakness", "sensory deficit", "sensory loss", "decreased sensation",
                     "numbness", "paresthesia", "paraesthesia", "paresthesias",
                     "reflex reduced", "reflex absent", "hyporeflexia", "hyperreflexia",
                     "motor deficit", "weakness in", "decreased motor", "dermatome",
                     "tingling"]
    for kw in neuro_keywords:
        if kw in clinical_text:
            focal_neuro_deficit = "Yes"
            break
    # Check for specific motor findings (not 5/5)
    if re.search(r'motor.*\d/5', clinical_text):
        if not re.search(r'motor 5/5', clinical_text) and not re.search(r'motor: 5/5', clinical_text):
            focal_neuro_deficit = "Yes"
    # Check for decreased sensation or reflex
    if "sensation decreased" in clinical_text or "sensory decreased" in clinical_text:
        focal_neuro_deficit = "Yes"
    if "reflex reduced" in clinical_text or "reflex absent" in clinical_text:
        focal_neuro_deficit = "Yes"
    # Left arm tingling / paresthesias
    if "tingling" in clinical_text and ("arm" in clinical_text or "hand" in clinical_text):
        focal_neuro_deficit = "Yes"
    # Motor grade less than 5
    if re.search(r'\d\+/5', clinical_text) or re.search(r'\d/5(?!.*5/5)', clinical_text):
        focal_neuro_deficit = "Yes"

    # --- NEXUS Criterion 3: Normal level of alertness (GCS 15) ---
    altered_alertness = "No"
    altered_keywords = ["altered mental status", "decreased level of consciousness",
                       "gcs < 15", "gcs<15", "obtunded", "lethargic", "somnolent",
                       "stupor", "coma", "not oriented", "disoriented",
                       "altered alertness", "depressed mental status",
                       "confused", "confusion", "not alert", "agitated", "delirium"]
    for kw in altered_keywords:
        if kw in clinical_text:
            altered_alertness = "Yes"
            break
    # Check GCS explicitly
    gcs_match = re.search(r'gcs\s*(\d+)', clinical_text)
    if gcs_match:
        gcs_score = int(gcs_match.group(1))
        if gcs_score < 15:
            altered_alertness = "Yes"
    # Also check for explicit GCS 15 which confirms normal alertness
    if "gcs 15" in clinical_text or "gcs15" in clinical_text:
        altered_alertness = "No"  # Confirmed normal

    # --- NEXUS Criterion 4: No evidence of intoxication ---
    intoxication = "No"
    intoxication_keywords = ["intoxicated", "intoxication", "alcohol", "etoh",
                            "drunk", "inebriated", "under the influence",
                            "substance abuse", "drug use", "illicit drug",
                            "blood alcohol", "positive tox", "toxicology positive"]
    for kw in intoxication_keywords:
        if kw in clinical_text:
            intoxication = "Yes"
            break
    # Check BAC as a standalone word (not substring of 'back')
    if re.search(r'\bbac\b', clinical_text):
        intoxication = "Yes"

    # --- NEXUS Criterion 5: No painful distracting injuries ---
    painful_distracting_injury = "No"
    distracting_keywords = ["fracture", "burst fracture", "compression fracture",
                           "long bone fracture", "femur fracture", "tibial fracture",
                           "humeral fracture", "pelvic fracture", "rib fracture",
                           "flail chest", "large laceration", "deglowing injury",
                           "crush injury", "severe burns", "thoracolumbar fracture",
                           "lumbar fracture", "thoracic spine fracture",
                           "visceral injury", "solid organ injury", "splenic injury",
                           "liver laceration", "pneumothorax", "hemothorax",
                           "thoracolumbar spine", "l1 burst", "l2 burst",
                           "tl spine", "tl-spine", "thoracolumbar"]
    for kw in distracting_keywords:
        if kw in clinical_text:
            painful_distracting_injury = "Yes"
            break
    # Specific check for lumbar/thoracolumbar injuries as distracting
    if re.search(r'l\d+ (burst|compression|fracture)', clinical_text):
        painful_distracting_injury = "Yes"
    if re.search(r't\d+ (burst|compression|fracture)', clinical_text):
        painful_distracting_injury = "Yes"
    if "thoracolumbar" in clinical_text and ("tenderness" in clinical_text or "fracture" in clinical_text or "spine" in clinical_text):
        painful_distracting_injury = "Yes"
    # mid-back pain + fracture = distracting
    if "mid-back" in clinical_text and "fracture" in clinical_text:
        painful_distracting_injury = "Yes"
    if "midline tenderness" in clinical_text and "l" in clinical_text and re.search(r'l\d', clinical_text):
        painful_distracting_injury = "Yes"

    # --- Determine overall NEXUS result ---
    all_criteria_met = (midline_tenderness == "No" and
                        focal_neuro_deficit == "No" and
                        altered_alertness == "No" and
                        intoxication == "No" and
                        painful_distracting_injury == "No")

    nEXUS_criteria_met = "Yes" if all_criteria_met else "No"
    imaging_required = "No" if all_criteria_met else "Yes"

    # Build results
    results = {
        "patient_id": patient_id,
        "NEXUS Criteria Assessment": {
            "1. No posterior midline cervical spine tenderness": {
                "result": midline_tenderness,
                "interpretation": "Pass (no tenderness)" if midline_tenderness == "No" else "Fail (tenderness present)"
            },
            "2. No focal neurologic deficit": {
                "result": focal_neuro_deficit,
                "interpretation": "Pass (no deficit)" if focal_neuro_deficit == "No" else "Fail (deficit present)"
            },
            "3. Normal level of alertness": {
                "result": altered_alertness,
                "interpretation": "Pass (alert/oriented)" if altered_alertness == "No" else "Fail (altered alertness)"
            },
            "4. No evidence of intoxication": {
                "result": intoxication,
                "interpretation": "Pass (no intoxication)" if intoxication == "No" else "Fail (intoxicated)"
            },
            "5. No painful distracting injuries": {
                "result": painful_distracting_injury,
                "interpretation": "Pass (no distracting injury)" if painful_distracting_injury == "No" else "Fail (distracting injury present)"
            }
        },
        "All NEXUS low-risk criteria met": nEXUS_criteria_met,
        "Cervical spine imaging required": imaging_required
    }

    if imaging_required == "Yes":
        failed = []
        if midline_tenderness == "Yes":
            failed.append("Posterior midline cervical spine tenderness")
        if focal_neuro_deficit == "Yes":
            failed.append("Focal neurologic deficit")
        if altered_alertness == "Yes":
            failed.append("Altered level of alertness")
        if intoxication == "Yes":
            failed.append("Evidence of intoxication")
        if painful_distracting_injury == "Yes":
            failed.append("Painful distracting injury")
        results["Failed criteria"] = failed
        results["Clinical interpretation"] = (
            f"Patient does NOT meet all NEXUS low-risk criteria. "
            f"Failed criteria: {', '.join(failed)}. "
            f"Cervical spine imaging IS required."
        )
    else:
        results["Clinical interpretation"] = (
            "Patient meets ALL NEXUS low-risk criteria. "
            "Cervical spine imaging can be safely omitted. "
            "Clinical clearance of the cervical spine is appropriate."
        )

    print(json.dumps(results, indent=2, ensure_ascii=False))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
