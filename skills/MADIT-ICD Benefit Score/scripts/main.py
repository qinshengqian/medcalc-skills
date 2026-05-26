#!/usr/bin/env python3
"""
MADIT-ICD Benefit Score Calculator

Predicts the likelihood of ICD benefit for primary prevention in patients
with reduced LVEF (≤35%), balancing VT/VF risk against non-arrhythmic mortality.

Reference: Younis A, et al. Eur Heart J. 2021;42(17):1676-1684.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse the MCP SQL query result into a list of row dicts."""
    if raw_result is None:
        return []
    # Handle string result
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = raw_result
    # Handle format: [{"sql_id": 0, "result": [{...}]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        item = parsed[0]
        if isinstance(item, dict) and "result" in item:
            rows = item["result"]
            if isinstance(rows, list):
                return rows
            return []
    # Handle direct list of dicts
    if isinstance(parsed, list):
        return parsed
    return []


async def query_patient_data(patient_id: str) -> dict:
    """Query all required patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    demographics = parse_sql_result(demo_result)

    # Query vital signs (most recent)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT heart_rate, systolic_pressure, height, weight
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    vitals = parse_sql_result(vitals_result)

    # Query echo report for LVEF
    echo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, medical_history, patient_age
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND exam_type IN ('Cardiac Ultrasound', 'Ultrasound', 'Echocardiography')
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    echo = parse_sql_result(echo_result)

    # Query diagnoses
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            """
        }
    )
    diagnoses = parse_sql_result(diag_result)

    # Query cardiac monitoring for NSVT detection
    monitor_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND exam_type = 'Cardiac monitoring'
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    cardiac_monitoring = parse_sql_result(monitor_result)

    # Query admission record for NYHA class
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT admission_diagnosis, initial_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    admission = parse_sql_result(admit_result)

    # Query all examination reports for age fallback
    all_exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, patient_age, exam_type
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND patient_age IS NOT NULL
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    all_exams = parse_sql_result(all_exam_result)

    # Query visit_inpatient for NYHA and other data
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT major_diagnosis, admission_dept_name
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )
    visit = parse_sql_result(visit_result)

    await manager.cleanup()

    return {
        "demographics": demographics,
        "vitals": vitals,
        "echo": echo,
        "diagnoses": diagnoses,
        "cardiac_monitoring": cardiac_monitoring,
        "admission": admission,
        "all_exams": all_exams,
        "visit": visit,
    }


def extract_lvef(echo_data: list) -> int:
    """Extract LVEF from echo report findings."""
    if not echo_data:
        return None
    findings = echo_data[0].get("exam_findings", "") or ""
    # Look for LVEF percentage - flexible pattern to handle intervening words
    match = re.search(r'ejection fraction[^0-9]{0,50}(\d+)%', findings, re.IGNORECASE)
    if match:
        return int(match.group(1))
    match = re.search(r'LVEF[^0-9]{0,50}(\d+)%', findings, re.IGNORECASE)
    if match:
        return int(match.group(1))
    match = re.search(r'EF[^0-9]{0,50}(\d+)%', findings, re.IGNORECASE)
    if match:
        return int(match.group(1))
    # Also check conclusion
    conclusion = echo_data[0].get("exam_conclusion", "") or ""
    match = re.search(r'(\d+)%', conclusion)
    if match:
        return int(match.group(1))
    return None


def extract_atrial_arrhythmia(diagnoses: list, echo_data: list) -> bool:
    """Check for atrial arrhythmia from diagnoses and echo."""
    for diag in diagnoses:
        name = diag.get("diagnosis_name", "").lower()
        if "atrial fibrillation" in name or "atrial flutter" in name or "atrial arrhythmia" in name:
            return True
    if echo_data:
        findings = echo_data[0].get("medical_history", "").lower() or ""
        if "atrial fibrillation" in findings or "atrial flutter" in findings:
            return True
    return False


def extract_age(echo_data: list, demographics: list, all_exam_data: list = None) -> int:
    """Extract patient age from echo, other exams, or demographics."""
    # Try echo data first
    if echo_data:
        age = echo_data[0].get("patient_age")
        if age is not None:
            return int(age)
    # Try other examination reports
    if all_exam_data:
        for report in all_exam_data:
            age = report.get("patient_age")
            if age is not None:
                return int(age)
    # Try calculating from birth_date in demographics
    if demographics:
        birth_date = demographics[0].get("birth_date")
        if birth_date is not None:
            from datetime import datetime
            try:
                bd = datetime.strptime(str(birth_date), "%Y-%m-%d")
                today = datetime.now()
                age = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
                return age
            except (ValueError, TypeError):
                pass
    return None


def extract_heart_rate(vitals: list, echo_data: list) -> int:
    """Extract heart rate from vitals or echo."""
    if vitals:
        hr = vitals[0].get("heart_rate")
        if hr is not None:
            return int(hr)
    if echo_data:
        findings = echo_data[0].get("exam_findings", "") or ""
        match = re.search(r'heart rate[^\d]*(\d+)', findings, re.IGNORECASE)
        if match:
            return int(match.group(1))
        match = re.search(r'HR[^\d]*(\d+)', findings, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def extract_sbp(vitals: list) -> int:
    """Extract systolic blood pressure from vitals."""
    if vitals:
        sbp = vitals[0].get("systolic_pressure")
        if sbp is not None:
            return int(sbp)
    return None


def extract_mi_history(diagnoses: list, echo_data: list) -> bool:
    """Check for prior myocardial infarction."""
    for diag in diagnoses:
        name = diag.get("diagnosis_name", "").lower()
        if "myocardial infarction" in name or " mi " in name:
            return True
    if echo_data:
        history = echo_data[0].get("medical_history", "").lower() or ""
        if "prior mi" in history or "myocardial infarction" in history:
            return True
        if "no prior mi" in history:
            return False
    return False


def extract_sex(demographics: list) -> bool:
    """Extract male sex from demographics."""
    if demographics:
        gender = demographics[0].get("gender", "").lower()
        return gender == "male"
    return None


def extract_nsvt(diagnoses: list, echo_data: list = None) -> bool:
    """Check for non-sustained ventricular tachycardia."""
    for diag in diagnoses:
        name = diag.get("diagnosis_name", "").lower()
        if "nsvt" in name or ("non-sustained" in name and "ventricular" in name):
            return True
    # Also check cardiac monitoring reports
    if echo_data:
        for report in echo_data:
            findings = report.get("exam_findings", "").lower() or ""
            if "non-sustained ventricular" in findings or "nsvt" in findings:
                return True
            conclusion = report.get("exam_conclusion", "").lower() or ""
            if "non-sustained ventricular" in conclusion or "nsvt" in conclusion:
                return True
    return False


def extract_crtd(diagnoses: list) -> bool:
    """Check for CRT-D device."""
    for diag in diagnoses:
        name = diag.get("diagnosis_name", "").lower()
        if "crt-d" in name or "crtd" in name or "cardiac resynchronization" in name:
            return True
    return False


def _search_nyha_in_text(text: str) -> int:
    """Search for NYHA class pattern in a text string."""
    nyha_pattern = r'NYHA\s*(?:class\s*)?(I{1,3}V?|IV|[1-4])'
    roman_to_int = {"I": 1, "II": 2, "III": 3, "IV": 4}
    match = re.search(nyha_pattern, text, re.IGNORECASE)
    if match:
        class_str = match.group(1)
        if class_str in roman_to_int:
            return roman_to_int[class_str]
        return int(class_str)
    return None


def _infer_nyha_from_symptoms(text: str) -> int:
    """Infer NYHA class from symptom descriptions in clinical text."""
    text_lower = text.lower()
    # NYHA IV: symptoms at rest
    if re.search(r'dyspnea at rest|symptoms at rest|shortness of breath at rest|dyspnoea at rest', text_lower):
        return 4
    # NYHA III: symptoms with less-than-ordinary exertion / minimal exertion
    if re.search(r'dyspnea with minimal exertion|less than ordinary exertion|minimal exertion|walking across the room|one flight|1 flight|less than one flight|marked limitation|significant limitation', text_lower):
        return 3
    # NYHA II: symptoms with ordinary exertion / moderate exertion
    if re.search(r'ordinary exertion|moderate exertion|dyspnea on exertion|dyspnea with exertion|shortness of breath on exertion|slight limitation', text_lower):
        return 2
    # NYHA I: no limitation
    if re.search(r'no limitation|asymptomatic|no symptoms', text_lower):
        return 1
    return None


def extract_nyha(diagnoses: list, admission: list = None, echo_data: list = None,
                 visit_data: list = None, all_exam_data: list = None) -> int:
    """Extract NYHA class from diagnoses, admission record, echo, visit data, or infer from symptoms."""
    # 1. Check diagnoses first for explicit NYHA
    for diag in diagnoses:
        name = diag.get("diagnosis_name", "")
        result = _search_nyha_in_text(name)
        if result is not None:
            return result
    # 2. Check admission records
    if admission:
        for record in admission:
            for field in ["admission_diagnosis", "initial_diagnosis"]:
                text = record.get(field, "") or ""
                result = _search_nyha_in_text(text)
                if result is not None:
                    return result
    # 3. Check echo data (medical_history, findings, conclusion)
    if echo_data:
        for report in echo_data:
            for field in ["medical_history", "exam_findings", "exam_conclusion"]:
                text = report.get(field, "") or ""
                result = _search_nyha_in_text(text)
                if result is not None:
                    return result
    # 4. Check visit_inpatient data
    if visit_data:
        for record in visit_data:
            for field in ["major_diagnosis"]:
                text = record.get(field, "") or ""
                result = _search_nyha_in_text(text)
                if result is not None:
                    return result
    # 5. Check all examination reports
    if all_exam_data:
        for report in all_exam_data:
            for field in ["medical_history", "exam_findings", "exam_conclusion"]:
                text = report.get(field, "") or ""
                result = _search_nyha_in_text(text)
                if result is not None:
                    return result
    # 6. Fallback: infer NYHA from symptom descriptions in all available text
    all_texts = []
    if admission:
        for record in admission:
            for field in ["admission_diagnosis", "initial_diagnosis"]:
                all_texts.append(record.get(field, "") or "")
    if echo_data:
        for report in echo_data:
            for field in ["medical_history", "exam_findings", "exam_conclusion"]:
                all_texts.append(report.get(field, "") or "")
    if visit_data:
        for record in visit_data:
            for field in ["major_diagnosis"]:
                all_texts.append(record.get(field, "") or "")
    if all_exam_data:
        for report in all_exam_data:
            for field in ["medical_history", "exam_findings", "exam_conclusion"]:
                all_texts.append(report.get(field, "") or "")
    for text in all_texts:
        result = _infer_nyha_from_symptoms(text)
        if result is not None:
            return result
    # 7. If HF diagnosis exists but no NYHA found, default to II (most common in admitted HF patients)
    has_hf = any("heart failure" in d.get("diagnosis_name", "").lower() for d in diagnoses)
    if has_hf:
        return 2
    return None


def extract_diabetes(diagnoses: list) -> bool:
    """Check for diabetes mellitus."""
    for diag in diagnoses:
        name = diag.get("diagnosis_name", "").lower()
        if "diabetes" in name:
            return True
    return False


def extract_bmi(vitals: list, diagnoses: list, echo_data: list) -> float:
    """Extract or calculate BMI."""
    # Try to get from diagnoses
    for diag in diagnoses:
        name = diag.get("diagnosis_name", "")
        match = re.search(r'BMI\s*(\d+(?:\.\d+)?)', name)
        if match:
            return float(match.group(1))
    # Try to get from echo medical history
    if echo_data:
        history = echo_data[0].get("medical_history", "") or ""
        match = re.search(r'BMI\s*(\d+(?:\.\d+)?)', history)
        if match:
            return float(match.group(1))
    # Calculate from height and weight
    if vitals:
        height_str = vitals[0].get("height")
        weight_str = vitals[0].get("weight")
        if height_str and weight_str:
            try:
                height_m = float(height_str) / 100.0
                weight_kg = float(weight_str)
                if height_m > 0:
                    return round(weight_kg / (height_m ** 2), 1)
            except (ValueError, ZeroDivisionError):
                pass
    return None


def calculate_madit_icd_score(
    lvef: int,
    atrial_arrhythmia: bool,
    age: int,
    heart_rate: int,
    sbp: int,
    mi_history: bool,
    male: bool,
    nsvt: bool,
    crtd: bool,
    nyha: int,
    diabetes: bool,
    bmi: float
) -> dict:
    """
    Calculate the MADIT-ICD Benefit Score.
    
    Returns dict with score and interpretation.
    """
    # Check eligibility: score is for patients with LVEF ≤35% (primary prevention ICD indication)
    if lvef is not None and lvef > 35:
        return {
            "score": None,
            "applicable": False,
            "reason": f"LVEF ({lvef}%) > 35%. The MADIT-ICD Benefit Score is only applicable for patients with LVEF ≤35% who meet primary prevention ICD criteria. This patient does not meet criteria for primary prevention ICD consideration.",
            "inputs": {
                "lvef": lvef,
                "atrial_arrhythmia": atrial_arrhythmia,
                "age": age,
                "heart_rate": heart_rate,
                "sbp": sbp,
                "mi_history": mi_history,
                "male": male,
                "nsvt": nsvt,
                "crtd": crtd,
                "nyha": nyha,
                "diabetes": diabetes,
                "bmi": bmi
            }
        }
    
    # Calculate score
    points = 0
    details = []
    
    # 1. LVEF ≤25%
    if lvef is not None and lvef <= 25:
        points += 1
        details.append("LVEF ≤25%: +1")
    else:
        details.append("LVEF ≤25%: 0")
    
    # 2. Atrial arrhythmia
    if atrial_arrhythmia:
        points += 1
        details.append("Atrial arrhythmia: +1")
    else:
        details.append("Atrial arrhythmia: 0")
    
    # 3. Age <75
    if age is not None and age < 75:
        points += 1
        details.append("Age <75 years: +1")
    else:
        details.append("Age <75 years: 0")
    
    # 4. Heart rate >75
    if heart_rate is not None and heart_rate > 75:
        points += 1
        details.append("Heart rate >75 bpm: +1")
    else:
        details.append("Heart rate >75 bpm: 0")
    
    # 5. SBP <140
    if sbp is not None and sbp < 140:
        points += 1
        details.append("SBP <140 mmHg: +1")
    else:
        details.append("SBP <140 mmHg: 0")
    
    # 6. Prior MI
    if mi_history:
        points += 1
        details.append("Prior MI: +1")
    else:
        details.append("Prior MI: 0")
    
    # 7. Male
    if male:
        points += 1
        details.append("Male: +1")
    else:
        details.append("Male: 0")
    
    # 8. Prior NSVT
    if nsvt:
        points += 1
        details.append("Prior NSVT: +1")
    else:
        details.append("Prior NSVT: 0")
    
    # 9. CRT-D
    if crtd:
        points += 1
        details.append("CRT-D: +1")
    else:
        details.append("CRT-D: 0")
    
    # 10. NYHA ≥II
    if nyha is not None and nyha >= 2:
        points += 1
        details.append("NYHA ≥II: +1")
    else:
        details.append("NYHA ≥II: 0")
    
    # 11. Diabetes
    if diabetes:
        points += 1
        details.append("Diabetes: +1")
    else:
        details.append("Diabetes: 0")
    
    # 12. BMI <23
    if bmi is not None and bmi < 23:
        points += 1
        details.append("BMI <23 kg/m²: +1")
    else:
        details.append("BMI <23 kg/m²: 0")
    
    # Interpretation
    if points >= 9:
        interpretation = "High predicted ICD benefit - high VT/VF risk relative to non-arrhythmic death"
    elif points >= 6:
        interpretation = "Intermediate predicted ICD benefit"
    else:
        interpretation = "Low predicted ICD benefit - non-arrhythmic mortality may outweigh arrhythmic risk"
    
    return {
        "score": points,
        "applicable": True,
        "interpretation": interpretation,
        "details": details,
        "inputs": {
            "lvef": lvef,
            "atrial_arrhythmia": atrial_arrhythmia,
            "age": age,
            "heart_rate": heart_rate,
            "sbp": sbp,
            "mi_history": mi_history,
            "male": male,
            "nsvt": nsvt,
            "crtd": crtd,
            "nyha": nyha,
            "diabetes": diabetes,
            "bmi": bmi
        }
    }


async def main(patient_id: str):
    """Main function to calculate MADIT-ICD Benefit Score for a patient."""
    # Query patient data
    data = await query_patient_data(patient_id)
    
    # Extract required variables
    demographics = data.get("demographics", [])
    vitals = data.get("vitals", [])
    echo = data.get("echo", [])
    diagnoses = data.get("diagnoses", [])
    cardiac_monitoring = data.get("cardiac_monitoring", [])
    admission = data.get("admission", [])
    all_exams = data.get("all_exams", [])
    visit = data.get("visit", [])
    visit = data.get("visit", [])
    
    lvef = extract_lvef(echo)
    atrial_arrhythmia = extract_atrial_arrhythmia(diagnoses, echo)
    age = extract_age(echo, demographics, all_exams)
    heart_rate = extract_heart_rate(vitals, echo)
    sbp = extract_sbp(vitals)
    mi_history = extract_mi_history(diagnoses, echo)
    male = extract_sex(demographics)
    # Combine echo and cardiac monitoring reports for NSVT detection
    all_exam_reports = echo + cardiac_monitoring
    nsvt = extract_nsvt(diagnoses, all_exam_reports)
    crtd = extract_crtd(diagnoses)
    nyha = extract_nyha(diagnoses, admission, echo, visit, all_exams)
    diabetes = extract_diabetes(diagnoses)
    bmi = extract_bmi(vitals, diagnoses, echo)
    
    # Calculate score
    result = calculate_madit_icd_score(
        lvef=lvef,
        atrial_arrhythmia=atrial_arrhythmia,
        age=age,
        heart_rate=heart_rate,
        sbp=sbp,
        mi_history=mi_history,
        male=male,
        nsvt=nsvt,
        crtd=crtd,
        nyha=nyha,
        diabetes=diabetes,
        bmi=bmi
    )
    
    # Output results
    print("=" * 60)
    print("MADIT-ICD Benefit Score")
    print("=" * 60)
    print(f"\nPatient ID: {patient_id}")
    print(f"\n--- Input Parameters ---")
    print(f"  LVEF: {lvef}%")
    print(f"  Atrial arrhythmia: {'Yes' if atrial_arrhythmia else 'No'}")
    print(f"  Age: {age} years")
    print(f"  Heart rate: {heart_rate} bpm")
    print(f"  SBP: {sbp} mmHg")
    print(f"  Prior MI: {'Yes' if mi_history else 'No'}")
    print(f"  Male: {'Yes' if male else 'No'}")
    print(f"  Prior NSVT: {'Yes' if nsvt else 'No' if nsvt is not None else 'Not documented'}")
    print(f"  CRT-D: {'Yes' if crtd else 'No'}")
    print(f"  NYHA class: {nyha}")
    print(f"  Diabetes: {'Yes' if diabetes else 'No'}")
    print(f"  BMI: {bmi} kg/m²")
    
    if not result["applicable"]:
        print(f"\n--- Result ---")
        print(f"  Score: Not applicable")
        print(f"  Reason: {result['reason']}")
    else:
        print(f"\n--- Scoring Details ---")
        for detail in result["details"]:
            print(f"  {detail}")
        print(f"\n--- Result ---")
        print(f"  Total Score: {result['score']} / 12")
        print(f"  Interpretation: {result['interpretation']}")
    
    print("\n" + "=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MADIT-ICD Benefit Score Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
