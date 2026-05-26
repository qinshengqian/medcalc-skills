#!/usr/bin/env python3
"""
RegiSCAR Score for Drug Reaction with Eosinophilia and Systemic Symptoms (DRESS)

Calculates the RegiSCAR score to classify suspected DRESS cases.
Accepts patient_id as command-line argument, queries the EHR database,
and outputs the total score and DRESS likelihood classification.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import json
import os
import re
import sys

import psycopg2


# Database connection
DB_DSN = os.environ.get(
    "DB_DSN",
    "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
)


def get_db_connection():
    """Establish a database connection."""
    return psycopg2.connect(DB_DSN)


def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from EHR tables for RegiSCAR scoring."""
    conn = get_db_connection()
    cur = conn.cursor()
    data = {}

    try:
        # 1. Admission record for clinical narrative
        cur.execute("""
            SELECT chief_complaints, present_illness, physical_examination,
                   accessory_examination, admission_diagnosis, intact_physical_examination
            FROM admission_record
            WHERE patient_id = %s
            ORDER BY record_time DESC LIMIT 1;
        """, (patient_id,))
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        data["admission"] = [dict(zip(cols, row)) for row in rows]

        # 2. Laboratory results
        cur.execute("""
            SELECT test_item_name, test_result, unit, abnormal_flag,
                   normal_low, normal_high, reference_range,
                   sample_name, report_time
            FROM laboratory_result
            WHERE patient_id = %s
            ORDER BY report_time DESC;
        """, (patient_id,))
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        data["labs"] = [dict(zip(cols, row)) for row in rows]

        # 3. Vital signs (temperature)
        cur.execute("""
            SELECT temperature, measure_time
            FROM vital_signs
            WHERE patient_id = %s
            ORDER BY measure_time DESC LIMIT 5;
        """, (patient_id,))
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        data["vitals"] = [dict(zip(cols, row)) for row in rows]

        # 4. Diagnostic records
        cur.execute("""
            SELECT diagnosis_name, diagnosis_code, diagnosis_class_name, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = %s
            ORDER BY diagnosis_time DESC;
        """, (patient_id,))
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        data["diagnoses"] = [dict(zip(cols, row)) for row in rows]

        # 5. Examination reports
        cur.execute("""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
                   intact_exam_report, report_time
            FROM examination_report
            WHERE patient_id = %s
            ORDER BY report_time DESC;
        """, (patient_id,))
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        data["exams"] = [dict(zip(cols, row)) for row in rows]

    finally:
        cur.close()
        conn.close()

    return data


def parse_lab_results(lab_records: list) -> dict:
    """Parse laboratory results into structured data for RegiSCAR scoring."""
    parsed = {
        "eosinophil_absolute": None,
        "eosinophil_percent": None,
        "atypical_lymphocytes": None,
        "alt": None,
        "ast": None,
        "alt_normal_high": 56,
        "ast_normal_high": 40,
        "bilirubin_total": None,
        "creatinine": None,
        "blood_culture": None,
        "ebv_pcr": None,
        "cmv_pcr": None,
        "hcv_ab": None,
        "hbv_sag": None,
        "hav_igm": None,
        "infectious_workup_count": 0,
        "infectious_negative_count": 0,
        "organ_involvement_list": []
    }

    for record in lab_records:
        item_name = (record.get("test_item_name") or "").lower()
        test_result = record.get("test_result", "")
        abnormal_flag = record.get("abnormal_flag", "")
        normal_high = record.get("normal_high")

        # Eosinophils Absolute
        if "eosinophil" in item_name and "absolute" in item_name:
            try:
                parsed["eosinophil_absolute"] = float(test_result)
            except (ValueError, TypeError):
                pass

        # Eosinophils Percent
        if "eosinophil" in item_name and ("percent" in item_name or "%" in item_name):
            try:
                parsed["eosinophil_percent"] = float(test_result)
            except (ValueError, TypeError):
                pass

        # Atypical Lymphocytes
        if "atypical" in item_name and "lymphocyte" in item_name:
            result_lower = str(test_result).lower()
            parsed["atypical_lymphocytes"] = result_lower in [
                "present", "yes", "positive", "1", "true"
            ]

        # ALT
        if "alt" in item_name or "sgpt" in item_name:
            try:
                parsed["alt"] = float(test_result)
                if normal_high:
                    parsed["alt_normal_high"] = float(normal_high)
            except (ValueError, TypeError):
                pass

        # AST
        if "ast" in item_name or "sgot" in item_name:
            try:
                parsed["ast"] = float(test_result)
                if normal_high:
                    parsed["ast_normal_high"] = float(normal_high)
            except (ValueError, TypeError):
                pass

        # Bilirubin Total
        if "bilirubin" in item_name and "total" in item_name:
            try:
                parsed["bilirubin_total"] = float(test_result)
            except (ValueError, TypeError):
                pass

        # Creatinine
        if "creatinine" in item_name:
            try:
                parsed["creatinine"] = float(test_result)
            except (ValueError, TypeError):
                pass

        # Infectious workup - count negative/non-reactive/not detected results
        infectious_tests = [
            "blood culture", "ebv", "cmv",
            "hepatitis c", "hepatitis b", "hepatitis a"
        ]
        if any(t in item_name for t in infectious_tests):
            parsed["infectious_workup_count"] += 1
            result_lower = str(test_result).lower()
            if any(neg in result_lower for neg in [
                "no growth", "not detected", "nonreactive",
                "negative", "non-reactive"
            ]):
                parsed["infectious_negative_count"] += 1

        # Blood culture
        if "blood culture" in item_name:
            parsed["blood_culture"] = str(test_result).lower()

        # Viral PCR
        if "ebv" in item_name and "pcr" in item_name:
            parsed["ebv_pcr"] = str(test_result).lower()
        if "cmv" in item_name and "pcr" in item_name:
            parsed["cmv_pcr"] = str(test_result).lower()

        # Hepatitis serologies
        if "hepatitis c" in item_name:
            parsed["hcv_ab"] = str(test_result).lower()
        if "hepatitis b" in item_name and "surface" in item_name:
            parsed["hbv_sag"] = str(test_result).lower()
        if "hepatitis a" in item_name and "igm" in item_name:
            parsed["hav_igm"] = str(test_result).lower()

    # Determine organ involvement
    organ_count = 0
    organ_list = []

    # Liver involvement: ALT > ULN (any elevation above normal counts as organ involvement
    # for DRESS; >2x ULN is more definitive but RegiSCAR counts any liver involvement)
    if parsed["alt"] is not None and parsed["alt"] > parsed["alt_normal_high"]:
        organ_count += 1
        organ_list.append("Liver (transaminitis: ALT {})".format(parsed["alt"]))
    elif parsed["ast"] is not None and parsed["ast"] > parsed["ast_normal_high"]:
        organ_count += 1
        organ_list.append("Liver (elevated AST {})".format(parsed["ast"]))

    # Renal involvement: elevated creatinine
    if parsed["creatinine"] is not None and parsed["creatinine"] > 1.1:
        organ_count += 1
        organ_list.append("Kidney (elevated creatinine)")

    parsed["organ_involvement_count"] = organ_count
    parsed["organ_involvement_list"] = organ_list

    return parsed


def parse_vitals(vitals_records: list) -> dict:
    """Parse vital signs data for fever detection."""
    parsed = {"max_temperature": None}
    max_temp = None

    for record in vitals_records:
        temp_str = record.get("temperature")
        if temp_str:
            try:
                temp = float(temp_str)
                if max_temp is None or temp > max_temp:
                    max_temp = temp
            except (ValueError, TypeError):
                pass

    parsed["max_temperature"] = max_temp
    return parsed


def parse_admission(admission_records: list, exam_records: list) -> dict:
    """Parse admission record and exam reports for clinical features."""
    parsed = {
        "rash_extent_percent": None,
        "rash_morphology": [],
        "lymphadenopathy": None,
        "biopsy_suggestive_dress": None,
        "resolution_days": None
    }

    # Combine all text fields for keyword search
    combined_text = ""
    for record in admission_records:
        for field in [
            "present_illness", "physical_examination",
            "intact_physical_examination", "accessory_examination",
            "chief_complaints", "admission_diagnosis"
        ]:
            val = record.get(field, "")
            if val:
                combined_text += " " + str(val).lower()

    # Also include exam reports
    for record in exam_records:
        for field in ["exam_findings", "exam_conclusion", "intact_exam_report"]:
            val = record.get(field, "")
            if val:
                combined_text += " " + str(val).lower()

    # Rash extent - look for BSA percentage
    bsa_match = re.search(r'(\d+)\s*%\s*(bsa|body surface)', combined_text)
    if bsa_match:
        parsed["rash_extent_percent"] = int(bsa_match.group(1))
    else:
        # Look for pattern like "~60%" near rash-related words
        rash_words = ["rash", "eruption", "morbilliform", "skin"]
        if any(w in combined_text for w in rash_words):
            bsa_match2 = re.search(r'[~]?\s*(\d+)%', combined_text)
            if bsa_match2:
                parsed["rash_extent_percent"] = int(bsa_match2.group(1))

    # Rash morphology features
    morphology_features = ["edema", "infiltration", "purpura", "scaling"]
    found_features = []
    for feature in morphology_features:
        if feature in combined_text:
            found_features.append(feature)
    parsed["rash_morphology"] = found_features

    # Lymphadenopathy
    if "lymphadenopathy" in combined_text:
        parsed["lymphadenopathy"] = True
    elif "lad" in combined_text.split() or "lymphadenopathy" in combined_text:
        parsed["lymphadenopathy"] = True
    elif "cervical" in combined_text and "axillary" in combined_text and ("lymph" in combined_text or "lad" in combined_text):
        parsed["lymphadenopathy"] = True
    elif "enlarg" in combined_text and "lymph" in combined_text:
        parsed["lymphadenopathy"] = True
    elif "no lymph" in combined_text or "without lymphadenopathy" in combined_text:
        parsed["lymphadenopathy"] = False

    # Check for LAD or lymph node descriptions in text
    if parsed["lymphadenopathy"] is None:
        if re.search(r'(cervical|axillary|inguinal).{0,30}(lymph|lad|node)', combined_text):
            parsed["lymphadenopathy"] = True
        elif re.search(r'(lymph|lad).{0,30}(cervical|axillary|inguinal|enlarg)', combined_text):
            parsed["lymphadenopathy"] = True

    # Biopsy
    if "biopsy" in combined_text:
        if "not performed" in combined_text or "pending" in combined_text:
            parsed["biopsy_suggestive_dress"] = None  # Unknown
        elif "suggest" in combined_text or "consistent with dress" in combined_text:
            parsed["biopsy_suggestive_dress"] = True
        else:
            parsed["biopsy_suggestive_dress"] = False
    else:
        parsed["biopsy_suggestive_dress"] = None  # Unknown/Not done

    # Resolution >= 15 days - typically unknown at acute presentation
    if "resolv" in combined_text or "resolution" in combined_text:
        days_match = re.search(r'(\d+)\s*day', combined_text)
        if days_match:
            parsed["resolution_days"] = int(days_match.group(1))

    return parsed


def calculate_regiscar_score(
    fever: float,
    lymphadenopathy: bool,
    atypical_lymphocytes: bool,
    eosinophil_absolute: float,
    eosinophil_percent: float,
    rash_extent_percent: int,
    rash_morphology: list,
    biopsy_suggestive: bool,
    organ_involvement_count: int,
    resolution_days: int,
    alternative_diagnoses_excluded: bool
) -> dict:
    """
    Calculate the RegiSCAR score for DRESS.

    Returns dict with individual scores, total score, and classification.
    """
    scores = {}
    total = 0

    # 1. Fever >= 38.5 C
    if fever is not None and fever >= 38.5:
        scores["fever"] = 0
        scores["fever_detail"] = f"Temperature {fever}°C ≥ 38.5°C"
    else:
        scores["fever"] = -1
        scores["fever_detail"] = (
            f"Temperature {fever}°C < 38.5°C or unknown"
            if fever is not None else "Fever unknown"
        )
    total += scores["fever"]

    # 2. Enlarged lymph nodes (>=2 sites, >1 cm)
    if lymphadenopathy is True:
        scores["lymphadenopathy"] = 1
        scores["lymphadenopathy_detail"] = "Enlarged lymph nodes ≥2 sites, >1 cm"
    else:
        scores["lymphadenopathy"] = 0
        scores["lymphadenopathy_detail"] = "No/Unknown lymphadenopathy"
    total += scores["lymphadenopathy"]

    # 3. Atypical lymphocytes
    if atypical_lymphocytes is True:
        scores["atypical_lymphocytes"] = 1
        scores["atypical_lymphocytes_detail"] = "Atypical lymphocytes present"
    else:
        scores["atypical_lymphocytes"] = 0
        scores["atypical_lymphocytes_detail"] = "Atypical lymphocytes absent/unknown"
    total += scores["atypical_lymphocytes"]

    # 4. Eosinophilia
    if eosinophil_absolute is not None and eosinophil_absolute >= 1.5:
        scores["eosinophilia"] = 2
        scores["eosinophilia_detail"] = (
            f"Absolute eosinophils {eosinophil_absolute} x10³/µL ≥ 1.5 (≥1500 cells/µL)"
        )
    elif eosinophil_percent is not None and eosinophil_percent >= 20:
        scores["eosinophilia"] = 2
        scores["eosinophilia_detail"] = (
            f"Eosinophil percentage {eosinophil_percent}% ≥ 20%"
        )
    elif (eosinophil_absolute is not None and 0.7 <= eosinophil_absolute < 1.5) or \
         (eosinophil_percent is not None and 10 <= eosinophil_percent < 20):
        scores["eosinophilia"] = 1
        detail_parts = []
        if eosinophil_absolute is not None:
            detail_parts.append(f"Absolute eosinophils {eosinophil_absolute} x10³/µL")
        if eosinophil_percent is not None:
            detail_parts.append(f"Eosinophil percentage {eosinophil_percent}%")
        scores["eosinophilia_detail"] = (
            f"{' | '.join(detail_parts)} — moderate eosinophilia"
        )
    else:
        scores["eosinophilia"] = 0
        scores["eosinophilia_detail"] = "No significant eosinophilia (0-699 cells/µL or <10%)"
    total += scores["eosinophilia"]

    # 5. Skin rash extent >50%
    if rash_extent_percent is not None and rash_extent_percent > 50:
        scores["rash_extent"] = 1
        scores["rash_extent_detail"] = f"Rash extent {rash_extent_percent}% BSA > 50%"
    else:
        scores["rash_extent"] = 0
        scores["rash_extent_detail"] = (
            f"Rash extent {rash_extent_percent}% BSA ≤ 50% or unknown"
            if rash_extent_percent is not None
            else "Rash extent unknown"
        )
    total += scores["rash_extent"]

    # 6. At least two of: edema, infiltration, purpura, scaling
    target_features = ["edema", "infiltration", "purpura", "scaling"]
    found_count = sum(1 for f in target_features if f in rash_morphology)
    if found_count >= 2:
        scores["rash_morphology"] = 1
        scores["rash_morphology_detail"] = (
            f"{found_count} morphology features found: "
            f"{[f for f in target_features if f in rash_morphology]}"
        )
    elif found_count == 0:
        scores["rash_morphology"] = -1
        scores["rash_morphology_detail"] = (
            "No morphology features of edema/infiltration/purpura/scaling"
        )
    else:
        scores["rash_morphology"] = 0
        scores["rash_morphology_detail"] = (
            f"Only {found_count} morphology feature(s) found"
        )
    total += scores["rash_morphology"]

    # 7. Biopsy suggesting DRESS
    if biopsy_suggestive is True:
        scores["biopsy"] = 0  # Yes → 0 points
        scores["biopsy_detail"] = "Biopsy suggestive of DRESS"
    elif biopsy_suggestive is False:
        scores["biopsy"] = -1  # No → -1 point
        scores["biopsy_detail"] = "Biopsy not suggestive of DRESS"
    else:
        scores["biopsy"] = 0  # Unknown/Not done → 0 points (Yes/Unknown)
        scores["biopsy_detail"] = "Biopsy not performed / unknown"
    total += scores["biopsy"]

    # 8. Internal organ involved
    if organ_involvement_count >= 2:
        scores["organ_involvement"] = 2
        scores["organ_involvement_detail"] = (
            f"≥2 organs involved (count: {organ_involvement_count})"
        )
    elif organ_involvement_count == 1:
        scores["organ_involvement"] = 1
        scores["organ_involvement_detail"] = "1 organ involved"
    else:
        scores["organ_involvement"] = 0
        scores["organ_involvement_detail"] = "No internal organ involvement documented"
    total += scores["organ_involvement"]

    # 9. Resolution in >=15 days
    if resolution_days is not None and resolution_days >= 15:
        scores["resolution"] = 0  # Yes → 0 points
        scores["resolution_detail"] = f"Resolution in {resolution_days} days (≥15)"
    else:
        scores["resolution"] = -1  # No/Unknown → -1 point
        scores["resolution_detail"] = "Not yet resolved or resolution <15 days or unknown"
    total += scores["resolution"]

    # 10. Alternative diagnoses excluded (by >=3 biological investigations)
    if alternative_diagnoses_excluded:
        scores["alternative_excluded"] = 1
        scores["alternative_excluded_detail"] = (
            "Alternative diagnoses excluded by ≥3 biological investigations"
        )
    else:
        scores["alternative_excluded"] = 0
        scores["alternative_excluded_detail"] = (
            "Alternative diagnoses not excluded or unknown"
        )
    total += scores["alternative_excluded"]

    # Classification
    if total < 0:
        classification = "No DRESS"
    elif total <= 1:
        classification = "Possible DRESS"
    elif total == 2:
        classification = "Probable DRESS"
    else:
        classification = "Definite DRESS"

    return {
        "individual_scores": scores,
        "total_score": total,
        "classification": classification
    }


def main(patient_id: str):
    """Main function to calculate RegiSCAR DRESS score for a given patient."""

    # Fetch patient data from EHR
    data = fetch_patient_data(patient_id)

    # Parse clinical data
    labs = parse_lab_results(data.get("labs", []))
    vitals = parse_vitals(data.get("vitals", []))
    admission = parse_admission(
        data.get("admission", []),
        data.get("exams", [])
    )

    # Determine alternative diagnoses excluded
    # Criteria: >=3 infectious/biological investigations performed AND all negative
    infectious_workup_count = labs.get("infectious_workup_count", 0)
    infectious_negative_count = labs.get("infectious_negative_count", 0)
    alt_excluded = (
        infectious_workup_count >= 3 and
        infectious_negative_count >= 3
    )

    # Calculate RegiSCAR score
    result = calculate_regiscar_score(
        fever=vitals.get("max_temperature"),
        lymphadenopathy=admission.get("lymphadenopathy"),
        atypical_lymphocytes=labs.get("atypical_lymphocytes"),
        eosinophil_absolute=labs.get("eosinophil_absolute"),
        eosinophil_percent=labs.get("eosinophil_percent"),
        rash_extent_percent=admission.get("rash_extent_percent"),
        rash_morphology=admission.get("rash_morphology", []),
        biopsy_suggestive=admission.get("biopsy_suggestive_dress"),
        organ_involvement_count=labs.get("organ_involvement_count", 0),
        resolution_days=admission.get("resolution_days"),
        alternative_diagnoses_excluded=alt_excluded
    )

    # Print results
    print("=" * 70)
    print("RegiSCAR Score for Drug Reaction with Eosinophilia and")
    print("Systemic Symptoms (DRESS)")
    print("=" * 70)
    print(f"Patient ID: {patient_id}")
    print()
    print("INDIVIDUAL CRITERIA SCORING:")
    print("-" * 50)

    criteria_names = [
        "fever", "lymphadenopathy", "atypical_lymphocytes",
        "eosinophilia", "rash_extent", "rash_morphology",
        "biopsy", "organ_involvement", "resolution", "alternative_excluded"
    ]

    for criterion in criteria_names:
        score_val = result["individual_scores"].get(criterion, "N/A")
        detail_val = result["individual_scores"].get(f"{criterion}_detail", "")
        print(f"  {criterion.replace('_', ' ').title():30s} : {score_val:+3d}  ({detail_val})")

    print("-" * 50)
    print(f"  {'TOTAL SCORE':30s} : {result['total_score']:+3d}")
    print()
    print(f"  CLASSIFICATION: {result['classification']}")
    print("=" * 70)

    # Clinical guidance
    if result["classification"] == "Definite DRESS":
        print()
        print("⚠️  URGENT: Definite DRESS - Immediately discontinue all suspected")
        print("   causative medications. Initiate supportive care and consider")
        print("   systemic corticosteroids. Monitor for organ dysfunction.")
    elif result["classification"] == "Probable DRESS":
        print()
        print("⚠️  Probable DRESS - Strongly consider discontinuing suspected")
        print("   causative drugs. Initiate supportive care and monitoring.")
    elif result["classification"] == "Possible DRESS":
        print()
        print("⚡ Possible DRESS - Continue evaluation. Monitor for evolving")
        print("   features and repeat scoring as new data becomes available.")
    else:
        print()
        print("No DRESS - Evaluate for alternative diagnoses.")

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate RegiSCAR Score for DRESS"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()

    main(args.patient_id)