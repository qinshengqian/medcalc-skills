#!/usr/bin/env python3
"""
PSI/PORT Score: Pneumonia Severity Index for CAP

Estimates mortality for adult patients with community-acquired pneumonia.
Based on Fine MJ et al., N Engl J Med 1997;336(4):243-250.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re

from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all relevant patient data from EHR database for PSI/PORT calculation."""

    # Query patient demographics
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, patient_name, gender, birth_date 
            FROM patient_information 
            WHERE patient_id = '{patient_id}'"""
        }
    )
    patient_data = patient_result[0]["result"] if isinstance(patient_result, list) else json.loads(patient_result)[0]["result"]
    patient_info = patient_data[0] if patient_data else {}

    # Query age from examination_report (fallback if birth_date is null)
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_age FROM examination_report 
            WHERE patient_id = '{patient_id}' AND patient_age IS NOT NULL 
            LIMIT 1"""
        }
    )
    age_data = age_result[0]["result"] if isinstance(age_result, list) else json.loads(age_result)[0]["result"]
    patient_age = age_data[0]["patient_age"] if age_data else None

    # Query admission record for comorbidities, nursing home status, mental status, pleural effusion
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT past_medical_history, admission_diagnosis, initial_diagnosis, 
            supplementary_diagnosis, physical_examination, accessory_examination, 
            special_examination, document_content, personal_history
            FROM admission_record 
            WHERE patient_id = '{patient_id}' AND is_valid = true 
            ORDER BY create_time DESC LIMIT 1"""
        }
    )
    admission_data = admission_result[0]["result"] if isinstance(admission_result, list) else json.loads(admission_result)[0]["result"]
    admission = admission_data[0] if admission_data else {}

    # Query vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT breathe, pulse, heart_rate, temperature, 
            systolic_pressure, diastolic_pressure, measure_time
            FROM vital_signs 
            WHERE patient_id = '{patient_id}' AND is_valid = true 
            ORDER BY measure_time ASC"""
        }
    )
    vitals_data = vitals_result[0]["result"] if isinstance(vitals_result, list) else json.loads(vitals_result)[0]["result"]
    vitals = extract_worst_vitals(vitals_data)

    # Query laboratory results
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT test_item_name, test_result, unit, abnormal_flag
            FROM laboratory_result 
            WHERE patient_id = '{patient_id}' AND is_valid = true 
            ORDER BY report_time DESC"""
        }
    )
    labs_data = labs_result[0]["result"] if isinstance(labs_result, list) else json.loads(labs_result)[0]["result"]

    # Query examination reports for pleural effusion
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT exam_findings, exam_conclusion 
            FROM examination_report 
            WHERE patient_id = '{patient_id}' AND is_valid = true 
            ORDER BY report_time DESC LIMIT 5"""
        }
    )
    exam_data = exam_result[0]["result"] if isinstance(exam_result, list) else json.loads(exam_result)[0]["result"]

    return {
        "patient_info": patient_info,
        "patient_age": patient_age,
        "admission": admission,
        "vitals": vitals,
        "labs": labs_data,
        "exams": exam_data,
    }


def parse_lab_value(test_result: str) -> float:
    """Parse a lab test result string to float, handling special characters."""
    if not test_result:
        return None
    # Remove non-numeric prefix/suffix characters like '<', '>'
    cleaned = re.sub(r'[^0-9.]', '', str(test_result))
    try:
        return float(cleaned)
    except ValueError:
        return None


def extract_worst_vitals(vitals_data: list) -> dict:
    """Extract the worst vital sign values across all measurements for PSI/PORT scoring.
    
    For severity scoring, we want the sickest presentation values:
    - Highest respiratory rate
    - Highest heart rate / pulse
    - Lowest systolic blood pressure
    - Most extreme temperature (closest to <35 or >=40 thresholds)
    """
    if not vitals_data:
        return {}
    
    worst = {
        "breathe": None,       # Want highest (worst)
        "pulse": None,         # Want highest (worst)
        "heart_rate": None,    # Want highest (worst)
        "temperature": None,   # Want most extreme (closest to thresholds)
        "systolic_pressure": None,  # Want lowest (worst)
        "diastolic_pressure": None, # Not used in PSI, but keep lowest
    }
    
    for v in vitals_data:
        rr = parse_lab_value(v.get("breathe", ""))
        if rr is not None and (worst["breathe"] is None or rr > worst["breathe"]):
            worst["breathe"] = rr
        
        p = parse_lab_value(v.get("pulse", ""))
        if p is not None and (worst["pulse"] is None or p > worst["pulse"]):
            worst["pulse"] = p
        
        hr = parse_lab_value(v.get("heart_rate", ""))
        if hr is not None and (worst["heart_rate"] is None or hr > worst["heart_rate"]):
            worst["heart_rate"] = hr
        
        sbp = parse_lab_value(v.get("systolic_pressure", ""))
        if sbp is not None and (worst["systolic_pressure"] is None or sbp < worst["systolic_pressure"]):
            worst["systolic_pressure"] = sbp
        
        dbp = parse_lab_value(v.get("diastolic_pressure", ""))
        if dbp is not None and (worst["diastolic_pressure"] is None or dbp < worst["diastolic_pressure"]):
            worst["diastolic_pressure"] = dbp
        
        temp = parse_lab_value(v.get("temperature", ""))
        if temp is not None:
            if worst["temperature"] is None:
                worst["temperature"] = temp
            else:
                # Pick the more extreme temperature (furthest from normal 37°C)
                # or the one that triggers the PSI criterion (<35 or >=40)
                current_extreme = abs(temp - 37)
                worst_extreme = abs(worst["temperature"] - 37)
                # Prioritize: if either triggers the criterion, use that one
                temp_triggers = temp < 35 or temp >= 40
                worst_triggers = worst["temperature"] < 35 or worst["temperature"] >= 40
                if temp_triggers and not worst_triggers:
                    worst["temperature"] = temp
                elif worst_triggers and not temp_triggers:
                    pass  # Keep current worst
                elif current_extreme > worst_extreme:
                    worst["temperature"] = temp
    
    # Convert back to strings for compatibility with existing code
    return {k: str(v) if v is not None else "" for k, v in worst.items()}


def extract_comorbidities(admission: dict) -> dict:
    """Extract comorbidity flags from admission record text fields.
    
    PSI/PORT comorbidities refer to chronic/pre-existing conditions, NOT acute conditions.
    We primarily rely on past_medical_history to determine pre-existing conditions.
    We also check document_content for additional context.
    """
    # Primary source: past_medical_history - most reliable for chronic conditions
    pmh = (admission.get("past_medical_history", "") or "").lower()
    
    # Secondary source: document content
    doc = (admission.get("document_content", "") or "").lower()
    
    # Diagnoses
    diagnoses = " ".join([
        admission.get("admission_diagnosis", "") or "",
        admission.get("initial_diagnosis", "") or "",
        admission.get("supplementary_diagnosis", "") or "",
    ]).lower()

    def is_negated(text, term_patterns):
        """Check if any of the term patterns appear in a negated context in the text.
        Handles cases like 'No known X, Y, or Z' where negation applies to a list."""
        # Split text into sentences
        sentences = re.split(r'[.!?]', text)
        for sentence in sentences:
            # Check if this sentence contains a negation phrase
            has_negation = bool(re.search(
                r'\b(no|denies|denied|without|negative for|no history of)\b',
                sentence
            ))
            if has_negation:
                # Check if any term pattern is in this negated sentence
                for pattern in term_patterns:
                    if re.search(pattern, sentence):
                        return True
        return False

    def has_positive_mention(text, term_patterns):
        """Check if any term pattern appears in a non-negated context."""
        sentences = re.split(r'[.!?]', text)
        for sentence in sentences:
            # Skip negated sentences
            if re.search(
                r'\b(no|denies|denied|without|negative for|no history of)\b',
                sentence
            ):
                continue
            for pattern in term_patterns:
                if re.search(pattern, sentence):
                    return True
        return False

    # Define search patterns for each comorbidity
    comorbidity_patterns = {
        "neoplastic": [r'\bneoplastic\b', r'\bmalignan\b', r'\bcancer\b', r'\btumor\b', r'\boncolog\b', r'\bchemo\b'],
        "liver_disease": [r'chronic liver disease', r'\bcirrho\b', r'hepatocellular', r'end.stage liver'],
        "chf": [r'\bchf\b', r'congestive heart failure', r'\bheart failure\b'],
        "cerebrovascular": [r'\bcerebrovascular\b', r'\bstroke\b', r'\btia\b', r'cerebral vascular', r'cerebral infarct'],
        "renal_disease": [r'chronic kidney disease', r'\bckd\b', r'chronic renal', r'end.stage renal', r'\besrd\b'],
    }

    results = {}
    for condition, patterns in comorbidity_patterns.items():
        # Check if negated in past medical history (primary source)
        if is_negated(pmh, patterns):
            results[condition] = False
            continue
        
        # Check if negated in document content
        if is_negated(doc, patterns):
            results[condition] = False
            continue
        
        # Check for positive mentions in past medical history
        if has_positive_mention(pmh, patterns):
            results[condition] = True
            continue
        
        # Check for positive mentions in document content
        if has_positive_mention(doc, patterns):
            results[condition] = True
            continue
        
        # Check for positive mentions in diagnoses
        if has_positive_mention(diagnoses, patterns):
            results[condition] = True
            continue
        
        # Default: condition not present
        results[condition] = False

    return results


def extract_nursing_home(admission: dict) -> bool:
    """Check if patient is a nursing home resident."""
    personal = (admission.get("personal_history", "") or "").lower()
    doc = (admission.get("document_content", "") or "").lower()
    # Normalize dashes: replace en-dash and em-dash with regular hyphen
    combined = (personal + " " + doc).replace(chr(8211), "-").replace(chr(8212), "-")
    
    # Check for negation patterns first
    # Normalize unicode dashes to hyphens for consistent matching
    combined = re.sub(r'[\u2013\u2014\u2015]', '-', combined)
    if re.search(r'not a nursing home|not a resident|not from nursing|lives at home|community.dwell|non.?nursing|non.?resident|independent living', combined):
        return False
    
    # Check for positive patterns
    return bool(re.search(r'nursing home resident|from nursing home|long.term care facility|skilled nursing|extended care facility', combined))


def extract_altered_mental_status(admission: dict) -> bool:
    """Check for altered mental status / new confusion.
    PSI/PORT defines altered mental status as disorientation, confusion, lethargy,
    obtundation, or coma. GCS 14 (typically indicating confusion) qualifies as
    altered mental status unless the patient is explicitly described as alert and
    oriented. GCS 15 with full orientation is normal.
    """
    text_fields = [
        admission.get("physical_examination", "") or "",
        admission.get("document_content", "") or "",
        admission.get("accessory_examination", "") or "",
    ]
    combined = " ".join(text_fields).lower()

    # If patient is described as alert and oriented, do not flag altered mental status
    # Handle both "alert and oriented" and "alert, oriented" patterns
    if re.search(r'alert\s*(?:and|,)?\s*oriented', combined):
        return False

    # If GCS is explicitly 15 (normal), do not flag altered mental status
    if re.search(r'gcs\s*(?:of\s*)?15\b', combined):
        return False

    # Check for altered mental status indicators including GCS ≤14 (confused)
    # Use word boundaries and explicit patterns to avoid partial matching (e.g., '5' inside '15')
    return bool(re.search(r'(altered mental|confusion|confused|gcs\s*(?:1[0-4]|[3-9]|<\s*15)\b|altered sensorium|obtund|letharg|somnolent|stupor|coma|disorient)', combined))


def extract_pleural_effusion(admission: dict, exams: list) -> bool:
    """Check for pleural effusion on imaging, with negation handling."""
    # Check admission text fields
    text_fields = [
        admission.get("special_examination", "") or "",
        admission.get("supplementary_diagnosis", "") or "",
        admission.get("document_content", "") or "",
        admission.get("accessory_examination", "") or "",
    ]
    combined = " ".join(text_fields).lower()

    # Check for negated pleural effusion first
    if re.search(r'no pleural effusion|without pleural effusion|absent pleural effusion', combined):
        return False

    # Check for positive pleural effusion in admission text
    if re.search(r'pleural effusion', combined):
        return True

    # Check examination reports (with negation handling)
    for exam in exams:
        findings = (exam.get("exam_findings", "") or "").lower()
        conclusion = (exam.get("exam_conclusion", "") or "").lower()
        exam_text = findings + " " + conclusion
        if re.search(r'no pleural effusion|without pleural effusion|absent pleural effusion', exam_text):
            continue
        if re.search(r'pleural effusion', exam_text):
            return True

    return False


def get_lab_value(labs: list, item_names: list) -> float:
    """Get the first matching lab value from a list of possible item names.
    Uses substring matching so that 'BUN' matches 'Blood urea nitrogen (BUN)', etc.
    """
    for lab in labs:
        test_name = lab.get("test_item_name", "")
        for item in item_names:
            if item.lower() in test_name.lower():
                return parse_lab_value(lab.get("test_result", ""))
    return None


def get_min_lab_value(labs: list, item_names: list) -> float:
    """Get the minimum matching lab value from a list of possible item names.
    Used for values like PaO2 where the lowest (worst) value is clinically relevant,
    since PSI/PORT PaO2 criterion should use room-air or worst PaO2.
    """
    values = []
    for lab in labs:
        test_name = lab.get("test_item_name", "")
        for item in item_names:
            if item.lower() in test_name.lower():
                val = parse_lab_value(lab.get("test_result", ""))
                if val is not None:
                    values.append(val)
    return min(values) if values else None


def calculate_psi(
    age: int,
    gender: str,
    nursing_home: bool,
    comorbidities: dict,
    altered_mental_status: bool,
    respiratory_rate: float,
    systolic_bp: float,
    temperature: float,
    pulse: float,
    ph: float,
    bun: float,
    sodium: float,
    glucose: float,
    hematocrit: float,
    pao2: float,
    pleural_effusion: bool,
) -> dict:
    """Calculate the PSI/PORT score."""
    points = 0

    # Demographics
    points += age  # Age in years (add patient's age)
    if gender and gender.lower() == "female":
        points -= 10

    # Nursing home resident
    if nursing_home:
        points += 10

    # Comorbidities
    if comorbidities.get("neoplastic"):
        points += 30
    if comorbidities.get("liver_disease"):
        points += 20
    if comorbidities.get("chf"):
        points += 10
    if comorbidities.get("cerebrovascular"):
        points += 10
    if comorbidities.get("renal_disease"):
        points += 10

    # Physical exam findings
    if altered_mental_status:
        points += 20
    if respiratory_rate is not None and respiratory_rate >= 30:
        points += 20
    if systolic_bp is not None and systolic_bp < 90:
        points += 20
    if temperature is not None and (temperature < 35 or temperature >= 39.9):
        points += 15
    if pulse is not None and pulse >= 125:
        points += 10

    # Laboratory findings
    if ph is not None and ph < 7.35:
        points += 30
    if bun is not None and bun >= 30:
        points += 20
    if sodium is not None and sodium < 130:
        points += 20
    if glucose is not None and glucose >= 250:
        points += 10
    if hematocrit is not None and hematocrit < 30:
        points += 10
    if pao2 is not None and pao2 < 60:
        points += 10

    # Radiographic findings
    if pleural_effusion:
        points += 10

    # Determine risk class and mortality
    # Step 1: Check for Risk Class I eligibility
    step1_criteria = False
    if age <= 50:
        has_comorbidity = any(comorbidities.values())
        has_abnormal = (
            altered_mental_status
            or (pulse is not None and pulse >= 125)
            or (respiratory_rate is not None and respiratory_rate >= 30)
            or (systolic_bp is not None and systolic_bp < 90)
            or (temperature is not None and (temperature < 35 or temperature >= 40))
        )
        if not has_comorbidity and not has_abnormal:
            risk_class = "I"
            predicted_mortality = "0.1%"
            disposition = "Outpatient care"
            step1_criteria = True

    if not step1_criteria:
        if points <= 70:
            risk_class = "II"
            predicted_mortality = "0.6%"
            disposition = "Outpatient care"
        elif points <= 90:
            risk_class = "III"
            predicted_mortality = "0.9-2.8%"
            disposition = "Outpatient vs. Observation admission"
        elif points <= 130:
            risk_class = "IV"
            predicted_mortality = "4.0-9.3%"
            disposition = "Inpatient admission"
        else:
            risk_class = "V"
            predicted_mortality = "10.0-27.0%"
            disposition = "Inpatient admission (consider ICU)"

    return {
        "total_score": points,
        "risk_class": risk_class,
        "predicted_mortality": predicted_mortality,
        "disposition": disposition,
        "scoring_details": {
            "age_points": age,
            "sex_points": -10 if gender and gender.lower() == "female" else 0,
            "nursing_home_points": 10 if nursing_home else 0,
            "neoplastic_disease_points": 30 if comorbidities.get("neoplastic") else 0,
            "liver_disease_points": 20 if comorbidities.get("liver_disease") else 0,
            "chf_points": 10 if comorbidities.get("chf") else 0,
            "cerebrovascular_disease_points": 10 if comorbidities.get("cerebrovascular") else 0,
            "renal_disease_points": 10 if comorbidities.get("renal_disease") else 0,
            "altered_mental_status_points": 20 if altered_mental_status else 0,
            "respiratory_rate_ge_30_points": 20 if (respiratory_rate is not None and respiratory_rate >= 30) else 0,
            "systolic_bp_lt_90_points": 20 if (systolic_bp is not None and systolic_bp < 90) else 0,
            "temperature_extreme_points": 15 if (temperature is not None and (temperature < 35 or temperature >= 39.9)) else 0,
            "pulse_ge_125_points": 10 if (pulse is not None and pulse >= 125) else 0,
            "ph_lt_7_35_points": 30 if (ph is not None and ph < 7.35) else 0,
            "bun_ge_30_points": 20 if (bun is not None and bun >= 30) else 0,
            "sodium_lt_130_points": 20 if (sodium is not None and sodium < 130) else 0,
            "glucose_ge_250_points": 10 if (glucose is not None and glucose >= 250) else 0,
            "hematocrit_lt_30_points": 10 if (hematocrit is not None and hematocrit < 30) else 0,
            "pao2_lt_60_points": 10 if (pao2 is not None and pao2 < 60) else 0,
            "pleural_effusion_points": 10 if pleural_effusion else 0,
        },
    }


async def main(patient_id: str):
    """Main function to calculate PSI/PORT score for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Query patient data
        data = await query_patient_data(patient_id, manager)

        # Step 2: Extract parameters
        # Age
        age = data["patient_age"]
        if age is None:
            birth_date = data["patient_info"].get("birth_date")
            if birth_date:
                from datetime import datetime
                bd = datetime.strptime(birth_date, "%Y-%m-%d")
                age = (datetime.now() - bd).days // 365
            else:
                raise ValueError("Cannot determine patient age")

        # Gender
        gender = data["patient_info"].get("gender", "")

        # Nursing home
        nursing_home = extract_nursing_home(data["admission"])

        # Comorbidities
        comorbidities = extract_comorbidities(data["admission"])

        # Altered mental status
        altered_mental_status = extract_altered_mental_status(data["admission"])

        # Vital signs
        vitals = data["vitals"]
        respiratory_rate = parse_lab_value(vitals.get("breathe", ""))
        pulse = parse_lab_value(vitals.get("pulse", "") or vitals.get("heart_rate", ""))
        systolic_bp = parse_lab_value(vitals.get("systolic_pressure", ""))
        temperature = parse_lab_value(vitals.get("temperature", ""))

        # Lab values
        labs = data["labs"]
        ph = get_lab_value(labs, ["pH", "酸碱度"])
        bun = get_lab_value(labs, ["BUN", "尿素氮", "Urea nitrogen"])
        sodium = get_lab_value(labs, ["Sodium", "血清钠", "Na", "血钠"])
        glucose = get_lab_value(labs, ["Glucose", "血糖", "Glu"])
        hematocrit = get_lab_value(labs, ["Hematocrit", "HCT", "红细胞比容"])
        pao2 = get_min_lab_value(labs, ["PaO2", "pO2", "氧分压"])

        # Pleural effusion
        pleural_effusion = extract_pleural_effusion(data["admission"], data["exams"])

        # Step 3: Calculate PSI score
        result = calculate_psi(
            age=age,
            gender=gender,
            nursing_home=nursing_home,
            comorbidities=comorbidities,
            altered_mental_status=altered_mental_status,
            respiratory_rate=respiratory_rate,
            systolic_bp=systolic_bp,
            temperature=temperature,
            pulse=pulse,
            ph=ph,
            bun=bun,
            sodium=sodium,
            glucose=glucose,
            hematocrit=hematocrit,
            pao2=pao2,
            pleural_effusion=pleural_effusion,
        )

        # Output result
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PSI/PORT Score Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
