#!/usr/bin/env python3
"""
Licurse Score for Renal Ultrasound

Predicts probability of hydronephrosis on renal ultrasonography (RUS)
requiring urologic intervention in adult patients with acute kidney injury.

7-variable model from:
Licurse A, Kim MC, Dziura JD, et al. Renal ultrasonography in the evaluation
of acute kidney injury: development of a risk stratification framework.
Arch Intern Med. 2010;170(21):1900-1907.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission records for past medical history, diagnoses, and exam reports
    admission_query = """
    SELECT
        a.past_medical_history,
        a.admission_diagnosis,
        a.document_content,
        a.chief_complaints,
        a.present_illness,
        a.initial_diagnosis,
        a.modified_diagnosis,
        a.supplementary_diagnosis,
        a.discharge_diagnosis
    FROM admission_record a
    WHERE a.patient_id = '%s' AND a.is_valid IS NOT FALSE
    """ % patient_id

    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admission_query}
    )

    # Query diagnostic records
    diag_query = """
    SELECT diagnosis_name, diagnosis_code, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '%s' AND is_valid IS NOT FALSE
    """ % patient_id

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    # Query examination reports
    exam_query = """
    SELECT exam_findings, exam_conclusion, clinic_diag_name, medical_history
    FROM examination_report
    WHERE patient_id = '%s' AND is_valid IS NOT FALSE
    """ % patient_id

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    # Query patient demographics (race/ethnicity)
    demo_query = """
    SELECT gender, ethnicity
    FROM patient_information
    WHERE patient_id = '%s' AND is_valid IS NOT FALSE
    """ % patient_id

    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": demo_query}
    )

    # Query medication orders for nephrotoxic drugs and CHF medications
    med_query = """
    SELECT order_name, order_class, drug_flag
    FROM order_inpatient
    WHERE patient_id = '%s' AND is_valid IS NOT FALSE
    """ % patient_id

    med_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": med_query}
    )

    try:
        await manager.cleanup()
    except Exception:
        pass

    return {
        "admission": admission_result,
        "diagnoses": diag_result,
        "exams": exam_result,
        "demographics": demo_result,
        "medications": med_result
    }


def extract_text(data) -> str:
    """Extract all text from data structure into a single lowercase string."""
    if isinstance(data, dict):
        return json.dumps(data).lower()
    elif isinstance(data, str):
        return data.lower()
    elif isinstance(data, list):
        return json.dumps(data).lower()
    else:
        return str(data).lower()


def check_hydronephrosis_history(all_text: str) -> bool:
    """Check if the patient has a documented history of hydronephrosis."""
    hn_keywords = [
        'hydronephrosis', 'hydroonephrosis', 'hydronephrotic',
        'obstructive uropathy', 'urinary obstruction', 'ureteral obstruction',
        'pelvicaliectasis', 'pelviectasis', 'caliectasis',
        'n13',  # ICD-10 code for obstructive and reflux uropathy
    ]

    for keyword in hn_keywords:
        if keyword.lower() in all_text:
            negation_patterns = [
                rf'no\s+(?:history\s+of\s+)?{keyword}',
                rf'no\s+documented\s+{keyword}',
                rf'without\s+{keyword}',
                rf'denies\s+{keyword}',
                rf'negative\s+for\s+{keyword}',
                rf'no\s+evidence\s+of\s+{keyword}',
                rf'no\s+prior\s+{keyword}',
                rf'no\s+known\s+{keyword}',
            ]
            is_negated = False
            for pattern in negation_patterns:
                if re.search(pattern, all_text):
                    is_negated = True
                    break
            if not is_negated:
                return True
    return False


def check_nonblack_race(all_text: str, demographics: dict) -> bool:
    """Check if patient is of nonblack race."""
    # Check demographics for race/ethnicity
    demo_text = extract_text(demographics)
    
    # If we have explicit black/African American race, return False
    black_indicators = ['black', 'african american', 'african-american']
    for indicator in black_indicators:
        if indicator in demo_text:
            return False
    
    # If race is documented as something other than black
    race_indicators = ['white', 'caucasian', 'asian', 'hispanic', 'latino', 
                       'native american', 'pacific islander']
    for indicator in race_indicators:
        if indicator in demo_text:
            return True
    
    # If no race data available, we cannot determine - default to unknown
    # In clinical practice, this would need to be manually confirmed
    return False  # Conservative: assume not nonblack if unknown


def check_recurrent_uti(all_text: str) -> bool:
    """Check if the patient has a history of recurrent urinary tract infections."""
    uti_keywords = [
        'recurrent urinary tract infection',
        'recurrent uti',
        'repeated urinary tract infection',
        'repeated uti',
        'chronic urinary tract infection',
        'chronic uti',
        'recurrent cystitis',
        'recurrent pyelonephritis',
    ]

    for keyword in uti_keywords:
        if keyword in all_text:
            return True
    return False


def check_diagnosis_consistent_with_obstruction(all_text: str) -> bool:
    """Check for diagnoses consistent with possible obstruction.
    
    Includes: BPH, abdominal/pelvic cancer, neurogenic bladder,
    single functional kidney, or previous pelvic surgery.
    """
    obstruction_keywords = [
        'benign prostatic hyperplasia', 'bph', 'enlarged prostate',
        'prostate hyperplasia', 'prostatic enlargement',
        'abdominal cancer', 'pelvic cancer',
        'abdominal malignancy', 'pelvic malignancy',
        'colon cancer', 'rectal cancer', 'bladder cancer',
        'prostate cancer', 'cervical cancer', 'uterine cancer',
        'ovarian cancer', 'neurogenic bladder',
        'single functional kidney', 'solitary kidney',
        'pelvic surgery', 'previous pelvic surgery',
        'prior pelvic surgery',
    ]

    for keyword in obstruction_keywords:
        if keyword in all_text:
            return True
    return False


def check_absence_of_nephrotoxic_medications(all_text: str, medications: dict) -> bool:
    """Check if patient has NO exposure to inpatient nephrotoxic medications.
    
    Nephrotoxic medications in the Licurse model include:
    - Aspirin >81 mg/d
    - Diuretics (furosemide, lasix, etc.)
    - ACE inhibitors
    - IV vancomycin
    
    Returns True if NO nephrotoxic medications (patient gets 1 point).
    Returns False if nephrotoxic medications present (patient gets 0 points).
    """
    med_text = extract_text(medications)
    combined_text = all_text + ' ' + med_text
    
    nephrotoxic_keywords = [
        'furosemide', 'lasix', 'bumetanide', 'torsemide',
        'chlorothiazide', 'hydrochlorothiazide', 'hctz',
        'metolazone', 'spironolactone', 'chlorthalidone',
        'lisinopril', 'enalapril', 'captopril', 'ramipril',
        'benazepril', 'fosinopril', 'quinapril', 'trandolapril',
        'losartan', 'valsartan', 'candesartan', 'irbesartan',
        'vancomycin',
        'aspirin', 'asa',
        'nsaid', 'ibuprofen', 'naproxen', 'ketorolac',
        'amphotericin', 'acyclovir', 'cisplatin',
        'aminoglycoside', 'gentamicin', 'tobramycin', 'amikacin',
    ]
    
    for keyword in nephrotoxic_keywords:
        if keyword in combined_text:
            # Check for negation or past tense ("was on" vs "currently on")
            # For simplicity, if the medication appears, we assume exposure
            return False  # Nephrotoxic medication present -> no point
    
    return True  # No nephrotoxic medications found -> 1 point


def check_absence_of_chf(all_text: str) -> bool:
    """Check if patient has NO history of congestive heart failure.
    
    Returns True if NO CHF (patient gets 1 point).
    Returns False if CHF present (patient gets 0 points).
    """
    chf_keywords = [
        'congestive heart failure', 'chf',
        'heart failure', 'cardiac failure',
        'ejection fraction', 'reduced ejection fraction',
        'hfref', 'hfpef', 'hfrEF', 'hfpEF',
        'systolic heart failure', 'diastolic heart failure',
    ]
    
    # Exclude negations
    negation_prefixes = ['no history of', 'no ', 'without', 'denies', 'no evidence of']
    
    for keyword in chf_keywords:
        if keyword in all_text:
            # Check for negation
            is_negated = False
            for prefix in negation_prefixes:
                pattern = rf'{prefix}\s*(?:history\s+of\s+)?{keyword}'
                if re.search(pattern, all_text):
                    is_negated = True
                    break
            if not is_negated:
                return False  # CHF present -> no point
    
    return True  # No CHF found -> 1 point


def check_absence_of_prerenal_aki(all_text: str) -> bool:
    """Check if patient has NO prerenal AKI.
    
    Prerenal AKI indicators: use of pressors, sepsis, hypovolemia
    from hemorrhage or dehydration.
    
    Returns True if NO prerenal AKI (patient gets 1 point).
    Returns False if prerenal AKI present (patient gets 0 points).
    """
    prerenal_keywords = [
        'prerenal', 'pre-renal',
        'pressor', 'vasopressor', 'norepinephrine', 'vasopressin',
        'phenylephrine', 'dopamine', 'epinephrine',
        'sepsis', 'septic', 'septic shock',
        'hypovolemia', 'hypovolemic',
        'hemorrhagic shock', 'hemorrhage',
        'severe dehydration',
    ]
    
    # Need to distinguish prerenal AKI from intrinsic/postrenal
    # If the primary diagnosis is intrinsic (e.g., rhabdomyolysis, ATN),
    # then prerenal AKI is absent
    intrinsic_keywords = [
        'rhabdomyolysis', 'atn', 'acute tubular necrosis',
        'interstitial nephritis', 'ain', 'glomerulonephritis',
        'intrinsic', 'nephrotoxic',
    ]
    
    for keyword in intrinsic_keywords:
        if keyword in all_text:
            # If intrinsic cause is identified, prerenal is not the primary etiology
            # But patient could still have concurrent prerenal component
            # For the Licurse score, we check for the presence/absence of prerenal factors
            pass
    
    for keyword in prerenal_keywords:
        if keyword in all_text:
            # Check for negation
            negation_patterns = [
                rf'no\s+(?:evidence\s+of\s+)?{keyword}',
                rf'without\s+{keyword}',
                rf'no\s+{keyword}',
            ]
            is_negated = False
            for pattern in negation_patterns:
                if re.search(pattern, all_text):
                    is_negated = True
                    break
            if not is_negated:
                return False  # Prerenal AKI present -> no point
    
    return True  # No prerenal AKI found -> 1 point


def calculate_licurse_score(
    history_of_hydronephrosis: bool,
    nonblack_race: bool,
    recurrent_uti: bool,
    diagnosis_consistent_with_obstruction: bool,
    absence_of_nephrotoxic_medications: bool,
    absence_of_chf: bool,
    absence_of_prerenal_aki: bool
) -> dict:
    """Calculate the Licurse Score and determine risk category.

    Scoring (from original 2010 paper):
    - History of hydronephrosis: Yes = 4 points
    - Nonblack race: Yes = 1 point
    - Recurrent UTIs: Yes = 1 point
    - Diagnosis consistent with obstruction: Yes = 1 point
    - Absence of nephrotoxic medications: Yes = 1 point
    - Absence of CHF: Yes = 1 point
    - Absence of prerenal AKI: Yes = 1 point

    Risk Stratification:
    - Low risk (score <= 2): ~1-20% prevalence of HN
    - Medium risk (score = 3): ~20-40% prevalence of HN
    - High risk (score > 3): >40% prevalence of HN
    """
    score = 0
    score_details = {}

    # History of hydronephrosis = 4 points
    hn_points = 4 if history_of_hydronephrosis else 0
    score += hn_points
    score_details['history_of_hydronephrosis'] = {
        'present': history_of_hydronephrosis,
        'points': hn_points
    }

    # Nonblack race = 1 point
    race_points = 1 if nonblack_race else 0
    score += race_points
    score_details['nonblack_race'] = {
        'present': nonblack_race,
        'points': race_points
    }

    # Recurrent UTIs = 1 point
    uti_points = 1 if recurrent_uti else 0
    score += uti_points
    score_details['recurrent_uti'] = {
        'present': recurrent_uti,
        'points': uti_points
    }

    # Diagnosis consistent with obstruction = 1 point
    obs_points = 1 if diagnosis_consistent_with_obstruction else 0
    score += obs_points
    score_details['diagnosis_consistent_with_obstruction'] = {
        'present': diagnosis_consistent_with_obstruction,
        'points': obs_points
    }

    # Absence of nephrotoxic medications = 1 point
    neph_points = 1 if absence_of_nephrotoxic_medications else 0
    score += neph_points
    score_details['absence_of_nephrotoxic_medications'] = {
        'present': absence_of_nephrotoxic_medications,
        'points': neph_points
    }

    # Absence of CHF = 1 point
    chf_points = 1 if absence_of_chf else 0
    score += chf_points
    score_details['absence_of_chf'] = {
        'present': absence_of_chf,
        'points': chf_points
    }

    # Absence of prerenal AKI = 1 point
    prerenal_points = 1 if absence_of_prerenal_aki else 0
    score += prerenal_points
    score_details['absence_of_prerenal_aki'] = {
        'present': absence_of_prerenal_aki,
        'points': prerenal_points
    }

    # Determine risk category
    if score <= 2:
        risk_category = "Low risk"
        probability = "~1-20% probability of hydronephrosis"
        recommendation = (
            "Consider deferring renal ultrasound. "
            "Focus evaluation and management on prerenal and intrinsic causes. "
            "Reassess if the clinical picture changes or AKI persists "
            "despite appropriate treatment for prerenal/intrinsic etiologies. "
            "NPV ~96-97% for HN, ~99% for HN requiring intervention."
        )
    elif score == 3:
        risk_category = "Medium risk"
        probability = "~20-40% probability of hydronephrosis"
        recommendation = (
            "Weigh the need for imaging against other clinical clues. "
            "Consider nephrology consultation."
        )
    else:
        risk_category = "High risk"
        probability = ">40% probability of hydronephrosis"
        recommendation = (
            "Obtain a renal ultrasound. "
            "Consult urology if obstruction is suspected or confirmed. "
            "If confirmed, proceed to decompression (e.g., catheter, nephrostomy, stent) "
            "and address reversible contributors."
        )

    return {
        "licurse_score": score,
        "score_details": score_details,
        "risk_category": risk_category,
        "probability_hn": probability,
        "recommendation": recommendation
    }


async def main(patient_id: str):
    """Main function to calculate Licurse Score for a given patient."""
    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    # Combine all text for keyword searching
    all_text = extract_text(data)

    # Evaluate each variable
    history_of_hn = check_hydronephrosis_history(all_text)
    nonblack_race = check_nonblack_race(all_text, data.get("demographics", {}))
    recurrent_uti = check_recurrent_uti(all_text)
    diagnosis_obstruction = check_diagnosis_consistent_with_obstruction(all_text)
    absence_nephrotoxic = check_absence_of_nephrotoxic_medications(
        all_text, data.get("medications", {})
    )
    absence_chf = check_absence_of_chf(all_text)
    absence_prerenal = check_absence_of_prerenal_aki(all_text)

    # Calculate the Licurse Score
    result = calculate_licurse_score(
        history_of_hydronephrosis=history_of_hn,
        nonblack_race=nonblack_race,
        recurrent_uti=recurrent_uti,
        diagnosis_consistent_with_obstruction=diagnosis_obstruction,
        absence_of_nephrotoxic_medications=absence_nephrotoxic,
        absence_of_chf=absence_chf,
        absence_of_prerenal_aki=absence_prerenal
    )

    # Output results
    print("=" * 60)
    print("Licurse Score for Renal Ultrasound")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Variable Assessment:")
    print(f"  1. History of hydronephrosis:          {'Yes' if history_of_hn else 'No'} ({result['score_details']['history_of_hydronephrosis']['points']} pt)")
    print(f"  2. Nonblack race:                      {'Yes' if nonblack_race else 'No'} ({result['score_details']['nonblack_race']['points']} pt)")
    print(f"  3. Recurrent UTIs:                     {'Yes' if recurrent_uti else 'No'} ({result['score_details']['recurrent_uti']['points']} pt)")
    print(f"  4. Diagnosis consistent w/ obstruction: {'Yes' if diagnosis_obstruction else 'No'} ({result['score_details']['diagnosis_consistent_with_obstruction']['points']} pt)")
    print(f"  5. Absence of nephrotoxic medications: {'Yes' if absence_nephrotoxic else 'No'} ({result['score_details']['absence_of_nephrotoxic_medications']['points']} pt)")
    print(f"  6. Absence of CHF:                     {'Yes' if absence_chf else 'No'} ({result['score_details']['absence_of_chf']['points']} pt)")
    print(f"  7. Absence of prerenal AKI:            {'Yes' if absence_prerenal else 'No'} ({result['score_details']['absence_of_prerenal_aki']['points']} pt)")
    print()
    print(f"Licurse Score: {result['licurse_score']} points")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Probability of HN: {result['probability_hn']}")
    print(f"Recommendation: {result['recommendation']}")

    # Important caveats
    print()
    print("Important Caveats:")
    print("- Patients with known renal abnormalities (horseshoe kidney, solitary kidney,")
    print("  renal transplant) are high-risk and should undergo renal ultrasound")
    print("  irrespective of score.")
    print("- History of hydronephrosis alone (4 points) automatically places the patient")
    print("  in the high-risk category.")
    print("- Interpret the score alongside clinical findings; if obstruction is strongly")
    print("  suspected, obtain imaging regardless of score.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Licurse Score for Renal Ultrasound - "
                    "Predicts probability of hydronephrosis requiring urologic intervention in AKI"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to calculate the Licurse Score for"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
