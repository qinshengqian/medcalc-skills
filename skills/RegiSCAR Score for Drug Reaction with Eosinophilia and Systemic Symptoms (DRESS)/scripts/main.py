#!/usr/bin/env python3
"""
RegiSCAR Score for Drug Reaction with Eosinophilia and Systemic Symptoms (DRESS)

Calculates the RegiSCAR score based on EHR data for a given patient.
Uses MCP tools to query the database for relevant clinical and laboratory findings.
"""

import os
import sys
import json
import argparse
import asyncio

# Add the skills root to path so mymcp can be imported
sys.path.insert(0, os.environ.get('SKILLS_ROOT_PATH', '/skills'))

from mymcp.manager import MCPManager


async def query_sql(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    # Parse the JSON result
    if isinstance(result, str):
        parsed = json.loads(result)
        if isinstance(parsed, list) and len(parsed) > 0:
            if "result" in parsed[0]:
                return parsed[0]["result"]
            return parsed
    return result


async def get_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Gather all relevant clinical data from the EHR for RegiSCAR scoring."""
    data = {}

    # --- Vital Signs (temperature) ---
    vitals_sql = f"""
    SELECT temperature, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    ORDER BY measure_time DESC LIMIT 5
    """
    data["vitals"] = await query_sql(manager, vitals_sql)

    # --- Laboratory Results ---
    labs_sql = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC
    """
    data["labs"] = await query_sql(manager, labs_sql)

    # --- Admission Record (clinical findings) ---
    admit_sql = f"""
    SELECT physical_examination, present_illness, admission_diagnosis, chief_complaints,
           special_examination, accessory_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC LIMIT 1
    """
    data["admission"] = await query_sql(manager, admit_sql)

    # --- Examination Reports (biopsy, histopathology) ---
    exam_sql = f"""
    SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, report_time
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC
    """
    data["exams"] = await query_sql(manager, exam_sql)

    # --- Diagnostic Records ---
    diag_sql = f"""
    SELECT diagnosis_name, diagnosis_code, main_flag
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    ORDER BY diagnosis_time DESC
    """
    data["diagnoses"] = await query_sql(manager, diag_sql)

    return data


def extract_lab_value(labs: list, item_name_substr: str) -> dict:
    """Find the most recent lab result matching a substring of test_item_name."""
    for lab in labs:
        if isinstance(lab, dict) and item_name_substr.lower() in lab.get("test_item_name", "").lower():
            return lab
    return {}


def calculate_regiscar(data: dict) -> dict:
    """
    Calculate the RegiSCAR score from gathered EHR data.

    RegiSCAR Criteria and Scoring:
    1. Fever >=38.5°C: No/Unknown = -1, Yes = 0
    2. Enlarged lymph nodes (>=2 sites, >1 cm): No/Unknown = 0, Yes = +1
    3. Atypical lymphocytes: No/Unknown = 0, Yes = +1
    4. Eosinophilia: 0-699/µL or <10% = 0; 700-1499/µL or 10-19.9% = +1; >=1500/µL or >=20% = +2
    5. Skin rash extent >50% BSA: No/Unknown = 0, Yes = +1
    6. At least two of: edema, infiltration, purpura, scaling: No = -1, Yes = +1, Unknown = 0
    7. Biopsy suggesting DRESS: No = -1, Yes/Unknown = 0
    8. Internal organ involved: 0 organs = 0, 1 organ = +1, >=2 organs = +2
    9. Resolution in >=15 days: No/Unknown = -1, Yes = 0
    10. Alternative diagnoses excluded (>=3 biological investigations): No/Unknown = 0, Yes = +1
    """
    scores = {}
    details = {}
    labs = data.get("labs", [])
    vitals = data.get("vitals", [])
    admission = data.get("admission", [])
    exams = data.get("exams", [])

    # --- 1. Fever >= 38.5°C ---
    fever_present = False
    max_temp = None
    for v in vitals:
        if isinstance(v, dict):
            temp_str = v.get("temperature")
            if temp_str:
                try:
                    temp_val = float(temp_str)
                    if max_temp is None or temp_val > max_temp:
                        max_temp = temp_val
                    if temp_val >= 38.5:
                        fever_present = True
                except (ValueError, TypeError):
                    pass
    if fever_present:
        scores["fever"] = 0
        details["fever"] = f"Fever present (max temp {max_temp}°C >= 38.5°C): score 0"
    else:
        scores["fever"] = -1
        details["fever"] = f"No/unknown fever (max temp {max_temp}°C): score -1"

    # --- 2. Enlarged lymph nodes (>=2 sites, >1 cm) ---
    lymphadenopathy = False
    for adm in admission:
        if isinstance(adm, dict):
            phys_exam = (adm.get("physical_examination", "") or "").lower()
            present_illness = (adm.get("present_illness", "") or "").lower()
            combined = phys_exam + " " + present_illness
            if "lymphadenopathy" in combined or "lad" in combined or "lymphaden" in combined:
                # Check for multiple sites
                site_count = 0
                for site in ["cervical", "axillary", "inguinal", "supraclavicular", "epitrochlear"]:
                    if site in combined:
                        site_count += 1
                if site_count >= 2:
                    lymphadenopathy = True
    if lymphadenopathy:
        scores["lymphadenopathy"] = 1
        details["lymphadenopathy"] = "Enlarged lymph nodes at >=2 sites >1 cm: score +1"
    else:
        scores["lymphadenopathy"] = 0
        details["lymphadenopathy"] = "No/unknown lymphadenopathy at >=2 sites: score 0"

    # --- 3. Atypical lymphocytes ---
    atypical_lymph = False
    atypical_lab = extract_lab_value(labs, "atypical lymphocyte")
    if atypical_lab:
        result_str = str(atypical_lab.get("test_result", "")).lower()
        if result_str in ["present", "yes", "positive", "1", "+"]:
            atypical_lymph = True
        elif "present" in result_str:
            atypical_lymph = True
    if atypical_lymph:
        scores["atypical_lymphocytes"] = 1
        details["atypical_lymphocytes"] = "Atypical lymphocytes present: score +1"
    else:
        scores["atypical_lymphocytes"] = 0
        details["atypical_lymphocytes"] = "Atypical lymphocytes absent/unknown: score 0"

    # --- 4. Eosinophilia ---
    eos_abs = extract_lab_value(labs, "eosinophils absolute")
    eos_pct = extract_lab_value(labs, "eosinophils percent")

    eos_abs_val = None
    eos_pct_val = None

    if eos_abs:
        try:
            eos_abs_val = float(eos_abs.get("test_result", "").replace(",", ""))
        except (ValueError, TypeError):
            pass

    if eos_pct:
        try:
            eos_pct_val = float(eos_pct.get("test_result", "").replace(",", ""))
        except (ValueError, TypeError):
            pass

    # Determine score from both absolute and percentage
    abs_score = 0
    pct_score = 0

    if eos_abs_val is not None:
        # Convert to cells/µL (if unit is x10^3/uL, multiply by 1000)
        unit = (eos_abs.get("unit", "") or "").lower()
        if "10^3" in unit or "10³" in unit or "thousand" in unit:
            eos_abs_cells = eos_abs_val * 1000
        else:
            eos_abs_cells = eos_abs_val

        if eos_abs_cells < 700:
            abs_score = 0
        elif eos_abs_cells < 1500:
            abs_score = 1
        else:
            abs_score = 2

    if eos_pct_val is not None:
        if eos_pct_val < 10:
            pct_score = 0
        elif eos_pct_val < 20:
            pct_score = 1
        else:
            pct_score = 2

    eos_score = max(abs_score, pct_score)
    scores["eosinophilia"] = eos_score

    eos_detail_parts = []
    if eos_abs_val is not None:
        eos_detail_parts.append(f"absolute {eos_abs_val} {eos_abs.get('unit', '')}")
    if eos_pct_val is not None:
        eos_detail_parts.append(f"percent {eos_pct_val}%")
    details["eosinophilia"] = f"Eosinophilia ({', '.join(eos_detail_parts)}): score +{eos_score}"

    # --- 5. Skin rash extent >50% BSA ---
    rash_gt_50 = False
    for adm in admission:
        if isinstance(adm, dict):
            for field in ["physical_examination", "present_illness", "chief_complaints"]:
                text = (adm.get(field, "") or "").lower()
                # Look for BSA percentage mentions
                import re
                bsa_matches = re.findall(r'(\d+)%\s*bsa', text)
                for bsa_val in bsa_matches:
                    if int(bsa_val) > 50:
                        rash_gt_50 = True
                # Also check for descriptive terms
                if "widespread" in text or "diffuse" in text or "generalized" in text:
                    if "60%" in text or "70%" in text or "80%" in text or "90%" in text:
                        rash_gt_50 = True
    if rash_gt_50:
        scores["rash_extent"] = 1
        details["rash_extent"] = "Skin rash extent >50% BSA: score +1"
    else:
        scores["rash_extent"] = 0
        details["rash_extent"] = "Skin rash extent <=50% BSA or unknown: score 0"

    # --- 6. At least two of: edema, infiltration, purpura, scaling ---
    skin_features = {"edema": False, "infiltration": False, "purpura": False, "scaling": False}
    for adm in admission:
        if isinstance(adm, dict):
            for field in ["physical_examination", "present_illness"]:
                text = (adm.get(field, "") or "").lower()
                if "edema" in text or "oedema" in text:
                    skin_features["edema"] = True
                if "infiltration" in text or "infiltrated" in text:
                    skin_features["infiltration"] = True
                if "purpura" in text or "purpuric" in text:
                    skin_features["purpura"] = True
                if "scaling" in text or "desquamation" in text or "scale" in text:
                    skin_features["scaling"] = True

    feature_count = sum(skin_features.values())
    if feature_count >= 2:
        scores["skin_features"] = 1
        present_features = [k for k, v in skin_features.items() if v]
        details["skin_features"] = f"At least 2 skin features present ({', '.join(present_features)}): score +1"
    elif feature_count == 0:
        scores["skin_features"] = -1
        details["skin_features"] = "No qualifying skin features: score -1"
    else:
        scores["skin_features"] = 0
        details["skin_features"] = f"Only 1 skin feature: score 0"

    # --- 7. Biopsy suggesting DRESS ---
    biopsy_suggests_dress = None  # None = unknown
    for exam in exams:
        if isinstance(exam, dict):
            exam_type = (exam.get("exam_type", "") or "").lower()
            exam_item = (exam.get("exam_item_name", "") or "").lower()
            conclusion = (exam.get("exam_conclusion", "") or "").lower()
            findings = (exam.get("exam_findings", "") or "").lower()
            if "biopsy" in exam_type or "biopsy" in exam_item or "pathology" in exam_type or "histopath" in exam_type:
                if "dress" in conclusion or "drug reaction" in conclusion or "hypersensitivity" in conclusion:
                    biopsy_suggests_dress = True
                elif "non-specific" in conclusion or "nonspecific" in conclusion or "normal" in conclusion:
                    biopsy_suggests_dress = False

    # Also check admission special_examination
    for adm in admission:
        if isinstance(adm, dict):
            spec_exam = (adm.get("special_examination", "") or "").lower()
            if "not performed" in spec_exam or "not done" in spec_exam:
                biopsy_suggests_dress = None  # Unknown / not done

    if biopsy_suggests_dress is True:
        scores["biopsy"] = 0
        details["biopsy"] = "Biopsy suggests DRESS: score 0"
    elif biopsy_suggests_dress is False:
        scores["biopsy"] = -1
        details["biopsy"] = "Biopsy does not suggest DRESS: score -1"
    else:
        scores["biopsy"] = 0  # Unknown = 0
        details["biopsy"] = "Biopsy not performed / unknown: score 0"

    # --- 8. Internal organ involved ---
    organ_involved_count = 0
    organs_involved = []

    # Check liver involvement (ALT/AST elevated >2x ULN or > baseline)
    alt_lab = extract_lab_value(labs, "alt")
    ast_lab = extract_lab_value(labs, "ast")
    liver_involved = False

    if alt_lab:
        try:
            alt_val = float(alt_lab.get("test_result", ""))
            alt_uln = alt_lab.get("normal_high")
            if alt_uln and alt_val > 2 * float(alt_uln):
                liver_involved = True
                organs_involved.append(f"liver (ALT {alt_val} U/L > 2x ULN)")
        except (ValueError, TypeError):
            pass

    if not liver_involved and ast_lab:
        try:
            ast_val = float(ast_lab.get("test_result", ""))
            ast_uln = ast_lab.get("normal_high")
            if ast_uln and ast_val > 2 * float(ast_uln):
                liver_involved = True
                organs_involved.append(f"liver (AST {ast_val} U/L > 2x ULN)")
        except (ValueError, TypeError):
            pass

    if liver_involved:
        organ_involved_count += 1

    # Check kidney involvement (creatinine elevated >1.5x ULN or baseline)
    cr_lab = extract_lab_value(labs, "creatinine")
    kidney_involved = False
    if cr_lab:
        try:
            cr_val = float(cr_lab.get("test_result", ""))
            cr_uln = cr_lab.get("normal_high")
            if cr_uln and cr_val > 1.5 * float(cr_uln):
                kidney_involved = True
                organ_involved_count += 1
                organs_involved.append(f"kidney (Cr {cr_val} mg/dL > 1.5x ULN)")
        except (ValueError, TypeError):
            pass

    # Check for other organ involvement in clinical notes
    for adm in admission:
        if isinstance(adm, dict):
            for field in ["present_illness", "physical_examination", "admission_diagnosis"]:
                text = (adm.get(field, "") or "").lower()
                if "pneumonitis" in text or "pulmonary" in text or "interstitial lung" in text:
                    if "lung" not in organs_involved and "pulmonary" not in organs_involved:
                        organ_involved_count += 1
                        organs_involved.append("lung/pulmonary")
                if "myocarditis" in text or "cardiac involvement" in text:
                    organ_involved_count += 1
                    organs_involved.append("cardiac")
                if "nephritis" in text or "renal" in text:
                    if not kidney_involved:
                        organ_involved_count += 1
                        organs_involved.append("renal")

    if organ_involved_count >= 2:
        scores["organ_involvement"] = 2
        details["organ_involvement"] = f">=2 organs involved ({', '.join(organs_involved)}): score +2"
    elif organ_involved_count == 1:
        scores["organ_involvement"] = 1
        details["organ_involvement"] = f"1 organ involved ({', '.join(organs_involved)}): score +1"
    else:
        scores["organ_involvement"] = 0
        details["organ_involvement"] = "No organ involvement identified: score 0"

    # --- 9. Resolution in >=15 days ---
    # Typically unknown at time of acute assessment; default to No/Unknown = -1
    scores["resolution"] = -1
    details["resolution"] = "Resolution in >=15 days: Unknown (acute presentation): score -1"

    # --- 10. Alternative diagnoses excluded (>=3 biological investigations) ---
    exclusion_tests = []
    for lab in labs:
        if isinstance(lab, dict):
            name = (lab.get("test_item_name", "") or "").lower()
            result = str(lab.get("test_result", "")).lower()
            # Check for negative/not detected exclusion tests
            if any(x in name for x in ["ebv", "cmv", "hepatitis a", "hepatitis b", "hepatitis c",
                                        "hav", "hbsag", "hcv", "blood culture", "ana",
                                        "hiv", "rpr", "vdrl"]):
                if "not detected" in result or "nonreactive" in result or "negative" in result or "no growth" in result:
                    exclusion_tests.append(name)

    # Deduplicate
    exclusion_tests = list(set(exclusion_tests))
    if len(exclusion_tests) >= 3:
        scores["alt_diagnosis_excluded"] = 1
        details["alt_diagnosis_excluded"] = f"Alternative diagnoses excluded ({len(exclusion_tests)} negative investigations: {', '.join(exclusion_tests[:5])}): score +1"
    else:
        scores["alt_diagnosis_excluded"] = 0
        details["alt_diagnosis_excluded"] = f"Alternative diagnoses not fully excluded ({len(exclusion_tests)} investigations): score 0"

    # --- Calculate total score ---
    total_score = sum(scores.values())

    # --- Interpretation ---
    if total_score < 2:
        classification = "No case"
    elif total_score <= 3:
        classification = "Possible DRESS"
    elif total_score <= 5:
        classification = "Probable DRESS"
    else:
        classification = "Definite DRESS"

    return {
        "total_score": total_score,
        "classification": classification,
        "criterion_scores": scores,
        "criterion_details": details
    }


async def main():
    parser = argparse.ArgumentParser(description="RegiSCAR Score for DRESS")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Gather patient data from EHR
        data = await get_patient_data(manager, args.patient_id)

        # Step 2: Calculate RegiSCAR score
        result = calculate_regiscar(data)

        # Step 3: Output results
        print("=" * 70)
        print("RegiSCAR Score for DRESS")
        print("=" * 70)
        print()
        print("CRITERION BREAKDOWN:")
        print("-" * 70)
        for criterion, detail in result["criterion_details"].items():
            score_val = result["criterion_scores"][criterion]
            print(f"  {criterion}: {score_val:+d}  |  {detail}")
        print("-" * 70)
        print()
        print(f"TOTAL REGISCAR SCORE: {result['total_score']}")
        print(f"CLASSIFICATION: {result['classification']}")
        print()
        print("INTERPRETATION GUIDE:")
        print("  Score < 2   : No case")
        print("  Score 2-3   : Possible DRESS")
        print("  Score 4-5   : Probable DRESS")
        print("  Score >= 6  : Definite DRESS")
        print("=" * 70)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())