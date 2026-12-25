#!/usr/bin/env python3
"""
Framingham Heart Failure Diagnostic Criteria Calculator

Diagnoses heart failure based on major and minor clinical criteria from the Framingham Heart Study.
A diagnosis of heart failure requires either:
  - 2 major criteria, OR
  - 1 major criterion + 2 minor criteria

Major Criteria:
1. Acute pulmonary edema
2. Cardiomegaly
3. Hepatojugular reflux
4. Neck vein distention (jugular venous distension)
5. Paroxysmal nocturnal dyspnea or orthopnea
6. Pulmonary rales
7. Third heart sound (S3 gallop rhythm)
8. Weight loss >4.5 kg in 5 days in response to treatment

Minor Criteria:
1. Ankle edema
2. Dyspnea on exertion
3. Hepatomegaly
4. Nocturnal cough
5. Pleural effusion
6. Tachycardia (HR >120 bpm)
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def query_sql(manager, sql):
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    # Parse result - MCP run_read_only_sql returns: [{"sql_id": 0, "result": [<rows>]}]
    parsed = result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []

    # Extract inner result list from MCP format
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            return inner if isinstance(inner, list) else []
        # Already a list of row dicts (no sql_id wrapper)
        return parsed

    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except json.JSONDecodeError:
                return []
        return inner if isinstance(inner, list) else []

    return []


def text_contains_any(text, keywords, case_insensitive=True):
    """Check if text contains any of the keywords."""
    if not text:
        return False
    flags = re.IGNORECASE if case_insensitive else 0
    for kw in keywords:
        if re.search(kw, text, flags):
            return True
    return False


def evaluate_framingham(admission_data, exam_reports, vital_signs, diagnostic_data):
    """
    Evaluate Framingham Heart Failure Diagnostic Criteria based on patient data.
    
    Returns dict with major/minor criteria details and diagnosis.
    """
    major_criteria = {
        "Acute pulmonary edema": False,
        "Cardiomegaly": False,
        "Hepatojugular reflux": False,
        "Neck vein distention (JVD)": False,
        "Paroxysmal nocturnal dyspnea or orthopnea": False,
        "Pulmonary rales": False,
        "Third heart sound (S3 gallop)": False,
        "Weight loss >4.5 kg in 5 days in response to treatment": False,
    }
    
    minor_criteria = {
        "Ankle edema": False,
        "Dyspnea on exertion": False,
        "Hepatomegaly": False,
        "Nocturnal cough": False,
        "Pleural effusion": False,
        "Tachycardia (HR >120 bpm)": False,
    }
    
    # Combine all text sources for keyword searching
    all_text_parts = []
    
    # From admission record
    for record in admission_data:
        for field in ["chief_complaints", "present_illness", "physical_examination", 
                      "intact_physical_examination", "accessory_examination",
                      "admission_diagnosis", "discharge_diagnosis", "initial_diagnosis",
                      "modified_diagnosis", "supplementary_diagnosis"]:
            val = record.get(field)
            if val:
                all_text_parts.append(str(val))
    
    # From examination reports
    for report in exam_reports:
        for field in ["exam_findings", "exam_conclusion", "clinic_diag_name", 
                      "medical_history", "intact_exam_report", "summary_note"]:
            val = report.get(field)
            if val:
                all_text_parts.append(str(val))
    
    # From diagnostic records
    for diag in diagnostic_data:
        val = diag.get("diagnosis_name")
        if val:
            all_text_parts.append(str(val))
    
    combined_text = " ".join(all_text_parts)
    
    # ---- Evaluate Major Criteria ----
    
    # 1. Acute pulmonary edema
    if text_contains_any(combined_text, [
        r"pulmonary\s+edema",
        r"acute\s+pulmonary\s+edema",
        r"flash\s+pulmonary\s+edema",
    ]):
        major_criteria["Acute pulmonary edema"] = True
    
    # 2. Cardiomegaly
    if text_contains_any(combined_text, [
        r"cardiomegaly",
        r"cardiomegalic",
        r"enlarged\s+heart",
        r"cardiac\s+enlargement",
        r"heart\s+enlargement",
        r"increased\s+cardiac\s+silihouette",
        r"cardiothoracic\s+ratio.*increased",
        r"ctr.*increased",
    ]):
        major_criteria["Cardiomegaly"] = True
    
    # 3. Hepatojugular reflux
    if text_contains_any(combined_text, [
        r"hepatojugular\s+reflux",
        r"hepatojugular\s+reflex",
        r"positive\s+hepatojugular",
        r"hjr",
    ]):
        major_criteria["Hepatojugular reflux"] = True
    
    # 4. Neck vein distention (JVD)
    if text_contains_any(combined_text, [
        r"jugular\s+venous\s+disten",
        r"jvd",
        r"neck\s+vein\s+disten",
        r"elevated\s+jugular\s+venous",
        r"jugular\s+venous\s+distention",
        r"jugular\s+venous\s+engorgement",
        r"distended\s+neck\s+veins",
        r"distended\s+jugular",
    ]):
        major_criteria["Neck vein distention (JVD)"] = True
    
    # 5. Paroxysmal nocturnal dyspnea or orthopnea
    if text_contains_any(combined_text, [
        r"paroxysmal\s+nocturnal\s+dyspnea",
        r"\bpnd\b",
        r"orthopnea",
        r"orthopnic",
    ]):
        major_criteria["Paroxysmal nocturnal dyspnea or orthopnea"] = True
    
    # 6. Pulmonary rales
    if text_contains_any(combined_text, [
        r"\brales\b",
        r"crackles",
        r"pulmonary\s+rales",
        r"basilar\s+crackles",
        r"bibasilar\s+crackles",
        r"basilar\s+rales",
        r"bibasilar\s+rales",
    ]):
        major_criteria["Pulmonary rales"] = True
    
    # 7. Third heart sound (S3 gallop)
    if text_contains_any(combined_text, [
        r"\bs3\b",
        r"s3\s+gallop",
        r"third\s+heart\s+sound",
        r"gallop\s+rhythm",
        r"ventricular\s+gallop",
    ]):
        # Check for negation
        if not text_contains_any(combined_text, [
            r"without\s+s3",
            r"no\s+s3",
            r"absent\s+s3",
            r"s3\s+not\s+present",
            r"s3\s+not\s+heard",
            r"no\s+s3\s+gallop",
            r"without\s+s3\s+gallop",
        ]):
            major_criteria["Third heart sound (S3 gallop)"] = True
    
    # 8. Weight loss >4.5 kg in 5 days in response to treatment
    # This is typically determined after treatment; check for explicit mention
    if text_contains_any(combined_text, [
        r"weight\s+loss.*4\.5\s*kg",
        r"diuresis.*4\.5",
        r"weight\s+reduction.*response.*treatment",
    ]):
        major_criteria["Weight loss >4.5 kg in 5 days in response to treatment"] = True
    
    # ---- Evaluate Minor Criteria ----
    
    # 1. Ankle edema
    if text_contains_any(combined_text, [
        r"ankle\s+edema",
        r"pedal\s+edema",
        r"ankle\s+swelling",
        r"bilateral\s+ankle.*edema",
        r"pitting\s+edema.*ankle",
        r"ankle.*pitting\s+edema",
        r"bilateral\s+ankle.*pitting",
        r"lower\s+extremity\s+edema",
        r"peripheral\s+edema",
    ]):
        minor_criteria["Ankle edema"] = True
    
    # 2. Dyspnea on exertion
    if text_contains_any(combined_text, [
        r"dyspnea\s+on\s+exertion",
        r"exertional\s+dyspnea",
        r"doe",
        r"shortness\s+of\s+breath.*exertion",
        r"dyspnea.*exertion",
        r"exertion.*dyspnea",
    ]):
        minor_criteria["Dyspnea on exertion"] = True
    
    # 3. Hepatomegaly
    if text_contains_any(combined_text, [
        r"hepatomegaly",
        r"enlarged\s+liver",
        r"liver\s+enlargement",
        r"hepatic\s+enlargement",
    ]):
        minor_criteria["Hepatomegaly"] = True
    
    # 4. Nocturnal cough
    if text_contains_any(combined_text, [
        r"nocturnal\s+cough",
        r"nighttime\s+cough",
        r"night\s+time\s+cough",
        r"cough.*night",
        r"cough.*nocturnal",
    ]):
        minor_criteria["Nocturnal cough"] = True
    
    # 5. Pleural effusion
    if text_contains_any(combined_text, [
        r"pleural\s+effusion",
        r"fluid\s+in\s+pleural",
        r"pleural\s+fluid",
        r"hydrothorax",
    ]):
        minor_criteria["Pleural effusion"] = True
    
    # 6. Tachycardia (HR >120 bpm) - check vital signs
    tachycardia = False
    for vs in vital_signs:
        hr_str = vs.get("heart_rate") or vs.get("pulse") or ""
        hr_match = re.search(r'(\d+)', str(hr_str))
        if hr_match:
            hr = int(hr_match.group(1))
            if hr > 120:
                tachycardia = True
                break
    if not tachycardia:
        # Also check combined text for mentions
        if text_contains_any(combined_text, [
            r"tachycardia",
            r"heart\s+rate.*12[0-9]",
            r"hr.*12[0-9]",
        ]):
            # Make sure it's not negated
            if not text_contains_any(combined_text, [
                r"no\s+tachycardia",
                r"without\s+tachycardia",
            ]):
                tachycardia = True
    minor_criteria["Tachycardia (HR >120 bpm)"] = tachycardia
    
    # ---- Count and Diagnose ----
    major_present = {k: v for k, v in major_criteria.items() if v}
    minor_present = {k: v for k, v in minor_criteria.items() if v}
    
    num_major = len(major_present)
    num_minor = len(minor_present)
    
    # Diagnosis rule: 2 major OR 1 major + 2 minor
    diagnosis_positive = (num_major >= 2) or (num_major >= 1 and num_minor >= 2)
    
    return {
        "framingham_diagnosis": "Positive" if diagnosis_positive else "Negative",
        "major_criteria_present": num_major,
        "minor_criteria_present": num_minor,
        "major_criteria_details": ", ".join(major_present.keys()) if major_present else "None",
        "minor_criteria_details": ", ".join(minor_present.keys()) if minor_present else "None",
        "all_major_criteria": major_criteria,
        "all_minor_criteria": minor_criteria,
    }


async def main(patient_id: str):
    """Main function to run the Framingham HF criteria calculator."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # Query admission record
        admission_sql = f"""
            SELECT chief_complaints, present_illness, physical_examination, 
                   intact_physical_examination, accessory_examination,
                   admission_diagnosis, discharge_diagnosis, initial_diagnosis,
                   modified_diagnosis, supplementary_diagnosis
            FROM admission_record 
            WHERE patient_id = '{patient_id}' AND is_valid = true
        """
        admission_data = await query_sql(manager, admission_sql)
        
        # Query examination reports
        exam_sql = f"""
            SELECT exam_findings, exam_conclusion, clinic_diag_name, 
                   medical_history, intact_exam_report, summary_note
            FROM examination_report 
            WHERE patient_id = '{patient_id}' AND is_valid = true
        """
        exam_reports = await query_sql(manager, exam_sql)
        
        # Query vital signs
        vital_sql = f"""
            SELECT heart_rate, pulse, systolic_pressure, diastolic_pressure, 
                   weight, breathe
            FROM vital_signs 
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC
        """
        vital_signs = await query_sql(manager, vital_sql)
        
        # Query diagnostic records
        diag_sql = f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag
            FROM diagnostic_record 
            WHERE patient_id = '{patient_id}' AND is_valid = true
        """
        diagnostic_data = await query_sql(manager, diag_sql)
        
        # Evaluate Framingham criteria
        result = evaluate_framingham(admission_data, exam_reports, vital_signs, diagnostic_data)
        
        # Print results
        print("=" * 60)
        print("FRAMINGHAM HEART FAILURE DIAGNOSTIC CRITERIA")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        
        print("MAJOR CRITERIA:")
        for criterion, present in result["all_major_criteria"].items():
            status = "✓ PRESENT" if present else "✗ Absent"
            print(f"  {status} - {criterion}")
        print()
        
        print("MINOR CRITERIA:")
        for criterion, present in result["all_minor_criteria"].items():
            status = "✓ PRESENT" if present else "✗ Absent"
            print(f"  {status} - {criterion}")
        print()
        
        print("-" * 60)
        print(f"Major Criteria Present: {result['major_criteria_present']}")
        print(f"  -> {result['major_criteria_details']}")
        print(f"Minor Criteria Present: {result['minor_criteria_present']}")
        print(f"  -> {result['minor_criteria_details']}")
        print()
        print(f"DIAGNOSIS: Framingham Criteria for Heart Failure = {result['framingham_diagnosis']}")
        if result['framingham_diagnosis'] == "Positive":
            if result['major_criteria_present'] >= 2:
                print("  (Meets criteria: >= 2 major criteria)")
            else:
                print("  (Meets criteria: 1 major + >= 2 minor criteria)")
        else:
            print("  (Does not meet: needs >= 2 major OR 1 major + 2 minor)")
        print("=" * 60)
        
    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Framingham Heart Failure Diagnostic Criteria")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
