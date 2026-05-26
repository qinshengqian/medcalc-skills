#!/usr/bin/env python3
"""
Cumulative Illness Rating Scale-Geriatric (CIRS-G) Calculator

Quantifies burden of disease in elderly patients across 14 organ systems,
each rated 0-4 for severity.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


CIRS_G_SYSTEMS = [
    "Heart", "Vascular", "Hematopoietic", "Respiratory",
    "EENT", "Upper GI", "Lower GI", "Liver_Pancreas_Biliary",
    "Renal", "Genitourinary", "Musculoskeletal_Skin",
    "Neurologic", "Endocrine_Breast", "Psychiatric",
]


def safe_float(val, default=None):
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def score_heart(diagnoses, pmh, meds):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["unstable angina", "intractable chf", "intractable congestive"]):
        return 4
    if any(x in all_text for x in ["mi ", "myocardial infarction", "stemi", "nstemi",
                                     "cabg", "ptca", "pci", "stent",
                                     "abnormal stress test"]):
        return 3
    if any(x in all_text for x in ["atrial fibrillation", "a. fib", "afib", "a-fib",
                                     "chf", "congestive heart failure",
                                     "left ventricular hypertrophy", "lvh",
                                     "bundle branch block",
                                     "daily antianginal", "antiarrhythmic"]):
        return 2
    if any(x in all_text for x in ["angina", "mi >5 years"]):
        return 1
    return 0


def score_vascular(diagnoses, pmh, meds):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["vascular surgery", "aortic aneurysm >=4", "aortic aneurysm ≥4"]):
        return 4
    atherosclerotic_symptoms = sum(1 for x in ["claudication", "bruit", "amaurosis fugax",
                                                  "absent pedal pulses", "peripheral arterial"]
                                    if x in all_text)
    if atherosclerotic_symptoms >= 2:
        return 3
    if any(x in all_text for x in ["hypertension"]):
        if any(x in all_text for x in ["antihypertensive", "medication", "meds", "controlled"]):
            return 2
        return 1
    if any(x in all_text for x in ["cholesterol", "hyperlipidemia", "hypercholesterolemia", "atheroscleros"]):
        return 1
    return 0


def score_hematopoietic(diagnoses, pmh, labs):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["leukemia", "lymphoma"]):
        return 4
    has_mds = any(x in all_text for x in ["myelodysplastic", "mds"])
    hgb = labs.get("hemoglobin")
    wbc = labs.get("wbc")
    if has_mds:
        if (hgb is not None and hgb < 8) or (wbc is not None and wbc < 2.0):
            return 3
        elif (hgb is not None and 8 <= hgb < 10) or (wbc is not None and 2.0 <= wbc < 4.0):
            return 2
        else:
            return 2
    if hgb is not None and wbc is not None:
        if hgb < 8 or wbc < 2.0:
            return 3
        elif (8 <= hgb < 10) or (2.0 <= wbc < 4.0):
            return 2
        elif (10 <= hgb < 12) or (hgb >= 12 and "anemia" in all_text):
            return 1
    if any(x in all_text for x in ["anemia"]):
        if hgb is not None and 10 <= hgb < 12:
            return 1
        return 1
    return 0


def score_respiratory(diagnoses, pmh, meds):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["supplemental oxygen", "lung cancer", "respiratory failure"]):
        return 4
    if any(x in all_text for x in ["oral steroids for lung", "limited ambulation secondary to respiratory"]):
        return 3
    if any(x in all_text for x in ["copd", "emphysema", "chronic obstructive pulmonary",
                                     "pneumonia two or more", "pneumonia 2 or more"]):
        return 2
    if any(x in all_text for x in ["bronchitis", "asthma"]):
        return 1
    return 0


def score_eent(diagnoses, pmh, meds):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["functional blindness", "functional deafness", "laryngectomy"]):
        return 4
    if any(x in all_text for x in ["partially blind", "unable to read newsprint",
                                     "conversational hearing still impaired with hearing aid"]):
        return 3
    if any(x in all_text for x in ["hearing aid", "hearing loss, unspecified, bilateral",
                                     "bilateral hearing loss", "bilateral hearing impairment",
                                     "sensorineural hearing loss, bilateral",
                                     "vision 20/60", "sinonasal"]):
        return 2
    if any(x in all_text for x in ["mild hearing loss", "chronic sinusitis",
                                     "hearing loss"]):
        return 1
    return 0


def score_upper_gi(diagnoses, pmh, meds):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["gastric cancer", "perforated ulcer", "melena",
                                     "hematochezia from upper gi"]):
        return 4
    if any(x in all_text for x in ["active ulcer", "guaiac positive", "dysphagia", "swallowing disorder"]):
        return 3
    if any(x in all_text for x in ["gerd", "gastro-esophageal reflux", "gastroesophageal reflux",
                                     "h2 blocker", "antacid", "pppi", "proton pump",
                                     "ulcer within 5 years", "duodenal ulcer"]):
        return 2
    if any(x in all_text for x in ["hiatal hernia", "heartburn"]):
        return 1
    return 0


def score_lower_gi(diagnoses, pmh, meds):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["hematochezia from lower gi", "currently impacted",
                                     "diverticulitis flare", "bowel obstruction",
                                     "bowel carcinoma", "colorectal cancer"]):
        return 4
    if any(x in all_text for x in ["bowel impaction", "stimulant laxatives", "enemas"]):
        return 3
    if any(x in all_text for x in ["bulk laxatives", "stool softeners", "diverticulosis", "untreated hernia"]):
        return 2
    if any(x in all_text for x in ["constipation", "hemorrhoids", "hernia repair"]):
        return 1
    return 0


def score_liver_pancreas_biliary(diagnoses, pmh, labs):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["biliary obstruction", "biliary tree carcinoma",
                                     "cholecystitis", "pancreatitis", "active hepatitis"]):
        return 4
    alt = labs.get("alt")
    bilirubin = labs.get("total_bilirubin")
    alt_normal_high = labs.get("alt_normal_high", 40.0)
    if bilirubin is not None and bilirubin > 2.0:
        return 3
    if alt is not None and alt > 1.5 * alt_normal_high:
        return 3
    if any(x in all_text for x in ["hepatitis within 5 years", "cholelithiasis", "gallstone", "heavy alcohol"]):
        return 2
    if any(x in all_text for x in ["hepatitis", "cholecystectomy"]):
        return 1
    if alt is not None and alt_normal_high < alt <= 1.5 * alt_normal_high:
        return 1
    return 0


def score_renal(diagnoses, pmh, labs):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["dialysis", "renal carcinoma"]):
        return 4
    cr = labs.get("creatinine")
    crcl = labs.get("crcl")
    if cr is not None and cr > 3.0:
        return 3
    if cr is not None and cr > 1.5:
        if any(x in all_text for x in ["diuretic", "antihypertensive"]):
            return 3
        return 2
    # Use CrCl/eGFR if available to detect renal impairment not reflected by creatinine alone
    if crcl is not None:
        if crcl < 30:
            return 3
        elif crcl < 60:
            if any(x in all_text for x in ["diuretic", "antihypertensive", "hypertension"]):
                return 2
            return 2
        elif crcl < 90:
            return 1
    if any(x in all_text for x in ["kidney stone", "pyelonephritis"]):
        return 1
    return 0


def score_genitourinary(diagnoses, pmh, meds):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["acute urinary retention", "gu carcinoma", "bladder cancer", "renal cell"]):
        return 4
    if any(x in all_text for x in ["prostate cancer in situ", "vaginal bleeding",
                                     "cervical carcinoma in situ", "hematuria", "urosepsis"]):
        return 3
    if any(x in all_text for x in ["urge incontinence", "urinary incontinence",
                                     "frequent uti", "bph with hesitancy", "bph with frequency", "turp"]):
        return 2
    if any(x in all_text for x in ["stress incontinence", "bph without", "abnormal pap"]):
        return 1
    return 0


def score_musculoskeletal_skin(diagnoses, pmh, meds):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["wheelchair bound", "osteomyelitis", "bone carcinoma",
                                     "muscle carcinoma", "metastatic melanoma"]):
        return 4
    if any(x in all_text for x in ["severely impaired adl", "steroids for arthrit",
                                     "vertebral compression fracture"]):
        return 3
    if any(x in all_text for x in ["osteoarthritis", "arthritis", "cane",
                                     "assistive device", "walker", "moderate limitation"]):
        return 2
    if any(x in all_text for x in ["mildly limited", "skin infection"]):
        return 1
    return 0


def score_neurologic(diagnoses, pmh, meds):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["hemiparesis", "aphasia", "severe neurodegenerative"]):
        return 4
    if any(x in all_text for x in ["cva with mild residual", "moderate neurodegenerative", "cns neurosurgical"]):
        return 3
    if any(x in all_text for x in ["cva without significant residual", "stroke without",
                                     "mild parkinson", "mild ms", "mild als", "mild neurodegenerative"]):
        return 2
    if any(x in all_text for x in ["transient ischemic", " tia ", " tia,", " tia.", "(tia)"]):
        return 1
    if any(x in all_text for x in ["headache"]):
        return 1
    return 0


def score_endocrine_breast(diagnoses, pmh, meds):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["diabetic coma", "brittle diabetes", "adrenal hormone replacement",
                                     "adrenal carcinoma", "thyroid carcinoma", "breast carcinoma"]):
        return 4
    if any(x in all_text for x in ["electrolyte disturbance requiring hospital", "morbid obesity"]):
        return 3
    if any(x in all_text for x in ["diabetes mellitus", "diabetes requiring insulin",
                                     "diabetes requiring oral", "fibrocystic breast"]):
        return 2
    if any(x in all_text for x in ["hypothyroidism", "thyroid hormone replacement",
                                     "thyroid replacement", "obesity", "bmi >30"]):
        return 1
    return 0


def score_psychiatric(diagnoses, pmh, meds):
    all_text = (diagnoses + " " + pmh).lower()
    if any(x in all_text for x in ["psychiatric hospitalization", "severe depression",
                                     "suicidal", "acute psychosis", "severe dementia",
                                     "severe substance abuse", "intensive outpatient"]):
        return 4
    if any(x in all_text for x in ["major depressive disorder, recurrent",
                                     "recurrent major depressive",
                                     "moderate dementia",
                                     "daily anti-anxiety",
                                     "current substance abuse",
                                     "daily antipsychotic"]):
        return 3
    if any(x in all_text for x in ["major depression", "mild dementia",
                                     "psychiatric hospitalization",
                                     "psychotic episode", "substance abuse history"]):
        return 2
    if any(x in all_text for x in ["depression", "anxiety", "dementia", "minor tranquilizer"]):
        return 1
    return 0


def parse_mcp_result(result):
    """Parse MCP execute result which may be a string or dict.
    
    Expected format (as JSON string):
    [{"sql_id": 0, "result": [{row_key: row_val, ...}, ...]}]
    
    Returns the list of row dicts from inside the nested structure.
    """
    if result is None:
        return []
    # Convert to string if needed
    if isinstance(result, dict):
        raw = json.dumps(result)
    elif isinstance(result, str):
        raw = result
    elif isinstance(result, list):
        # Already a list - might be the outer wrapper or the rows
        if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
            # It's the outer wrapper with sql_id and result keys
            inner = result[0].get("result", [])
            return inner if isinstance(inner, list) else [inner]
        return result
    else:
        raw = str(result)
    
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            if len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
                # Outer wrapper: [{"sql_id": 0, "result": [{row}]}]
                inner = parsed[0].get("result", [])
                return inner if isinstance(inner, list) else [inner]
            return parsed
        return [parsed]
    except (json.JSONDecodeError, TypeError):
        return []


async def main(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # 1. Fetch diagnostic records
        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT string_agg(diagnosis_name, ' | ') as all_diagnoses
                    FROM diagnostic_record
                    WHERE patient_id = '{patient_id}' AND is_valid = true;
                """
            }
        )
        diagnoses = ""
        rows = parse_mcp_result(diag_result)
        if rows and rows[0].get("all_diagnoses"):
            diagnoses = rows[0]["all_diagnoses"]

        # 2. Fetch admission record (past medical history)
        pmh_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT past_medical_history, present_illness
                    FROM admission_record
                    WHERE patient_id = '{patient_id}' AND is_valid = true
                    ORDER BY admission_time DESC LIMIT 1;
                """
            }
        )
        pmh = ""
        present_illness = ""
        rows = parse_mcp_result(pmh_result)
        if rows:
            pmh = rows[0].get("past_medical_history", "") or ""
            present_illness = rows[0].get("present_illness", "") or ""

        # Combine all clinical text
        all_clinical_text = diagnoses + " " + pmh + " " + present_illness

        # 3. Fetch key lab values
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT test_item_name, test_result, normal_high
                    FROM laboratory_result
                    WHERE patient_id = '{patient_id}' AND is_valid = true
                    ORDER BY report_time DESC;
                """
            }
        )
        labs = {}
        rows = parse_mcp_result(lab_result)
        seen = set()
        for row in rows:
            item = row.get("test_item_name", "").lower().strip()
            if item in seen:
                continue
            val = safe_float(row.get("test_result"))
            normal_high = safe_float(row.get("normal_high"))
            if val is not None:
                if "hemoglobin" in item or item == "hgb" or item == "hb":
                    labs["hemoglobin"] = val
                    seen.add(item)
                elif item == "wbc":
                    labs["wbc"] = val
                    seen.add(item)
                elif item == "creatinine" or "creat" in item:
                    if "clearance" not in item:
                        labs["creatinine"] = val
                        seen.add(item)
                    else:
                        labs["crcl"] = val
                        seen.add(item)
                elif item == "alt" or "alanine" in item:
                    labs["alt"] = val
                    labs["alt_normal_high"] = normal_high if normal_high else 40.0
                    seen.add(item)
                elif "bilirubin" in item and "total" in item:
                    labs["total_bilirubin"] = val
                    seen.add(item)
                elif "bilirubin" in item and "total_bilirubin" not in labs:
                    labs["total_bilirubin"] = val
                    seen.add(item)

        # 4. Score each organ system
        system_scores = {}
        system_scores["Heart"] = score_heart(diagnoses, pmh, "")
        system_scores["Vascular"] = score_vascular(diagnoses, pmh, "")
        system_scores["Hematopoietic"] = score_hematopoietic(diagnoses, pmh, labs)
        system_scores["Respiratory"] = score_respiratory(diagnoses, pmh, "")
        system_scores["EENT"] = score_eent(diagnoses, pmh, "")
        system_scores["Upper GI"] = score_upper_gi(diagnoses, pmh, "")
        system_scores["Lower GI"] = score_lower_gi(diagnoses, pmh, "")
        system_scores["Liver_Pancreas_Biliary"] = score_liver_pancreas_biliary(diagnoses, pmh, labs)
        system_scores["Renal"] = score_renal(diagnoses, pmh, labs)
        system_scores["Genitourinary"] = score_genitourinary(diagnoses, pmh, "")
        system_scores["Musculoskeletal_Skin"] = score_musculoskeletal_skin(diagnoses, pmh, "")
        system_scores["Neurologic"] = score_neurologic(diagnoses, pmh, "")
        system_scores["Endocrine_Breast"] = score_endocrine_breast(diagnoses, pmh, "")
        system_scores["Psychiatric"] = score_psychiatric(diagnoses, pmh, "")

        # 5. Calculate summary metrics
        total_score = sum(system_scores.values())
        affected_systems = sum(1 for v in system_scores.values() if v > 0)
        maximum_score = max(system_scores.values())
        severity_index = round(total_score / affected_systems, 2) if affected_systems > 0 else 0.0

        # 6. Output results
        print("=" * 60)
        print("CIRS-G (Cumulative Illness Rating Scale - Geriatric)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Organ System Scores:")
        print("-" * 45)
        for system, score in system_scores.items():
            print(f"  {system:30s}: {score}")
        print("-" * 45)
        print()
        print(f"Total Score:              {total_score} / 56")
        print(f"Affected Systems:         {affected_systems} / 14")
        print(f"Maximum Score (any):      {maximum_score}")
        print(f"Severity Index:           {severity_index}")
        print()
        print("Interpretation:")
        if total_score > 10:
            print("  - Significant comorbidity burden (total score > 10)")
        else:
            print("  - Low comorbidity burden (total score <= 10)")
        if maximum_score >= 3:
            print("  - At least one severely affected organ system (max score >= 3)")
        systems_with_score_3plus = [s for s, v in system_scores.items() if v >= 3]
        if systems_with_score_3plus:
            print(f"  - Severely affected systems: {', '.join(systems_with_score_3plus)}")
        print()

        result = {
            "patient_id": patient_id,
            "system_scores": system_scores,
            "total_score": total_score,
            "affected_systems": affected_systems,
            "maximum_score": maximum_score,
            "severity_index": severity_index
        }
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate CIRS-G score")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
