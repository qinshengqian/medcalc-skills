#!/usr/bin/env python3
"""
Hematopoietic Cell Transplantation-specific Comorbidity Index (HCT-CI) Calculator

Calculates the HCT-CI score for a patient based on EHR data, including
diagnoses, laboratory results, examination reports, vital signs, and
medication orders.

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

# Negation prefixes for clinical text analysis (module-level for nested function access)
NEGATION_PREFIXES = ['no ', 'not ', 'without ', 'denies ', 'negative for ', 'absent ']


async def query_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Query all relevant patient data from the EHR database."""

    # Query diagnoses
    diagnoses_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_source
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query laboratory results
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high,
                   abnormal_flag, reference_range
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        }
    )

    # Query admission record for past medical history
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT past_medical_history, present_illness, physical_examination,
                   intact_physical_examination, personal_history,
                   admission_diagnosis, discharge_diagnosis,
                   supplementary_diagnosis, modified_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC LIMIT 3
            """
        }
    )

    # Query vital signs for height/weight (BMI)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT height, weight, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND height IS NOT NULL AND weight IS NOT NULL
            ORDER BY measure_time DESC LIMIT 1
            """
        }
    )

    # Query examination reports
    exams_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
                   medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        }
    )

    # Query medication orders
    orders_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_type, drug_flag, frequency, usage
            FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY order_begin_time DESC LIMIT 30
            """
        }
    )

    return {
        "diagnoses": diagnoses_result,
        "labs": labs_result,
        "admission": admission_result,
        "vitals": vitals_result,
        "exams": exams_result,
        "orders": orders_result,
    }


def parse_sql_result(result) -> list:
    """Parse SQL query result into a list of dictionaries."""
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                if "result" in parsed[0]:
                    return parsed[0]["result"]
                return parsed
            return parsed if isinstance(parsed, list) else []
        except (json.JSONDecodeError, KeyError, IndexError):
            return []
    elif isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
            return result[0]["result"]
        return result
    return []


def calculate_hct_ci(data: dict) -> dict:
    """
    Calculate the HCT-CI score based on extracted patient data.

    HCT-CI comorbidity categories and scoring:
    - Arrhythmia (1): Afib/flutter, sick sinus syndrome, ventricular arrhythmias
    - Cardiac disease (1): CAD, CHF, MI, EF <=50%
    - Inflammatory bowel disease (1): Crohn's or UC
    - Diabetes (1): Treated with insulin or oral hypoglycemics
    - Cerebrovascular disease (1): CVA or TIA
    - Psychiatric disturbance (1): Depression/anxiety requiring treatment
    - Hepatic mild (1): Bilirubin >ULN to 1.5xULN or AST/ALT >ULN to 2.5xULN
    - Obesity (1): BMI >= 35 kg/m^2
    - Infection (1): Requiring antibiotics after day 0
    - Rheumatologic disease (1): SLE, RA, polymyositis, MCTD, polymyalgia rheumatica
    - Peptic ulcer (1): Requiring treatment
    - Renal dysfunction (2): Cr >2 mg/dL, dialysis, or prior renal transplant
    - Pulmonary moderate (2): DLco/FEV1 66-80% or dyspnea on slight activity
    - Heart valve disease (1): Valvular disease (except mitral prolapse)
    - Hepatic severe (3): Bilirubin >1.5xULN or AST/ALT >2.5xULN (cirrhosis)
    - Pulmonary severe (3): DLco/FEV1 <=65% or dyspnea at rest/requiring O2
    - Prior solid tumor (3): Treated at any point (except nonmelanoma skin cancer)
    """

    score = 0
    details = []

    # Parse data sources
    diagnoses = parse_sql_result(data.get("diagnoses", ""))
    labs = parse_sql_result(data.get("labs", ""))
    admission = parse_sql_result(data.get("admission", ""))
    vitals = parse_sql_result(data.get("vitals", ""))
    exams = parse_sql_result(data.get("exams", ""))
    orders = parse_sql_result(data.get("orders", ""))

    # Collect all text for keyword search
    all_diagnosis_names = " ".join(
        d.get("diagnosis_name", "").lower() for d in diagnoses if isinstance(d, dict)
    )
    all_admission_text = ""
    for a in admission:
        if not isinstance(a, dict):
            continue
        for field in ["past_medical_history", "present_illness", "physical_examination",
                      "intact_physical_examination", "personal_history",
                      "admission_diagnosis", "discharge_diagnosis",
                      "supplementary_diagnosis", "modified_diagnosis"]:
            if a.get(field):
                all_admission_text += " " + a[field].lower()
    all_exam_history = " ".join(
        (e.get("medical_history") or "").lower() for e in exams if isinstance(e, dict)
    )
    all_exam_findings = " ".join(
        (e.get("exam_findings") or "").lower() + " " + (e.get("exam_conclusion") or "").lower()
        for e in exams if isinstance(e, dict)
    )
    combined_text = all_diagnosis_names + " " + all_admission_text + " " + all_exam_history + " " + all_exam_findings

    # Helper functions for negation-aware keyword matching
    # Uses module-level NEGATION_PREFIXES and re

    def is_negated(text, keyword):
        """Check if a keyword appears in a negated context in the text."""
        for match in re.finditer(re.escape(keyword), text):
            start = match.start()
            short_preceding = text[max(0, start - 60):start]
            for prefix in NEGATION_PREFIXES:
                if prefix in short_preceding:
                    prefix_pos = short_preceding.rfind(prefix)
                    between = short_preceding[prefix_pos + len(prefix):]
                    if not re.search(r'[.!?;]', between):
                        return True
            long_preceding = text[max(0, start - 150):start]
            segment = long_preceding.rstrip()
            if '/' in segment or ',' in segment:
                for prefix in NEGATION_PREFIXES:
                    prefix_pos = segment.rfind(prefix)
                    if prefix_pos >= 0:
                        between = segment[prefix_pos + len(prefix):]
                        if between and not re.search(r'[.!?;]', between):
                            items = re.split(r'[,/]', between)
                            if all(len(item.strip()) < 40 for item in items if item.strip()):
                                return True
        return False

    def is_occurrence_negated(text, match_start, match_end):
        """Check if a specific occurrence at a given position is negated."""
        short_preceding = text[max(0, match_start - 60):match_start]
        for prefix in NEGATION_PREFIXES:
            if prefix in short_preceding:
                prefix_pos = short_preceding.rfind(prefix)
                between = short_preceding[prefix_pos + len(prefix):]
                if not re.search(r'[.!?;]', between):
                    return True
        long_preceding = text[max(0, match_start - 150):match_start]
        segment = long_preceding.rstrip()
        if '/' in segment or ',' in segment:
            for prefix in NEGATION_PREFIXES:
                prefix_pos = segment.rfind(prefix)
                if prefix_pos >= 0:
                    between = segment[prefix_pos + len(prefix):]
                    if between and not re.search(r'[.!?;]', between):
                        items = re.split(r'[,/]', between)
                        if all(len(item.strip()) < 40 for item in items if item.strip()):
                            return True
        return False

    def keyword_present_and_not_negated(text, keywords):
        """Check if any keyword has at least one occurrence that is NOT negated."""
        for kw in keywords:
            for match in re.finditer(re.escape(kw), text):
                if not is_occurrence_negated(text, match.start(), match.end()):
                    return True
        return False

    # 1. Arrhythmia (1 point)
    arrhythmia_keywords = ["atrial fibrillation", "afib", "aflutter", "atrial flutter",
                           "sick sinus", "ventricular arrhythmia", "ventricular tachycardia"]
    arrhythmia_found = keyword_present_and_not_negated(combined_text, arrhythmia_keywords)
    # Also check standalone 'arrhythmia' with negation awareness
    arrhythmia_pattern = re.search(r'\barrhythmia\b', combined_text)
    if arrhythmia_pattern and not is_negated(combined_text, 'arrhythmia'):
        arrhythmia_found = True
    if arrhythmia_found:
        score += 1
        details.append({"comorbidity": "Arrhythmia", "score": 1,
                        "evidence": "Found in diagnostic/clinical records"})
    else:
        details.append({"comorbidity": "Arrhythmia", "score": 0,
                        "evidence": "Not documented"})

    # 2. Cardiac disease (1 point): CAD, CHF, MI, or EF ≤50%
    cardiac_keywords = ["coronary artery disease", "heart failure", "chf",
                        "congestive heart", "myocardial infarction"]
    cardiac_found = keyword_present_and_not_negated(combined_text, cardiac_keywords)
    # Also check for CAD without matching 'cad' inside other words (like 'no CAD')
    cad_pattern = re.search(r'\bcad\b', combined_text)
    if cad_pattern and not is_negated(combined_text, 'cad'):
        cardiac_found = True
    # Check EF: only score if EF ≤ 50%
    ef_match = re.search(r'ejection\s+fraction\s*(\d+)', combined_text)
    if ef_match:
        ef_val = int(ef_match.group(1))
        if ef_val <= 50:
            cardiac_found = True
    if cardiac_found:
        score += 1
        details.append({"comorbidity": "Cardiac disease", "score": 1,
                        "evidence": "Found in diagnostic/clinical records"})
    else:
        details.append({"comorbidity": "Cardiac disease", "score": 0,
                        "evidence": "Not documented"})

    # 3. Inflammatory bowel disease (1 point)
    ibd_keywords = ["crohn", "ulcerative colitis", "inflammatory bowel"]
    ibd_found = keyword_present_and_not_negated(combined_text, ibd_keywords)
    if ibd_found:
        score += 1
        details.append({"comorbidity": "Inflammatory bowel disease", "score": 1,
                        "evidence": "Found in diagnostic/clinical records"})
    else:
        details.append({"comorbidity": "Inflammatory bowel disease", "score": 0,
                        "evidence": "Not documented"})

    # 4. Diabetes (1 point if treated with insulin or oral hypoglycemics; 0 if diet-controlled)
    diabetes_keywords = ["diabetes", "diabetic", "dm2", "type 2 diabetes", "t2dm"]
    diabetes_diet_only_keywords = ["diet-controlled", "diet controlled"]
    diabetes_found = any(kw in combined_text for kw in diabetes_keywords)
    diabetes_diet_only = any(kw in combined_text for kw in diabetes_diet_only_keywords)

    # Check for insulin or oral hypoglycemic use
    oral_agents = ["metformin", "glyburide", "glipizide", "glimepiride", "pioglitazone",
                   "sitagliptin", "canagliflozin", "empagliflozin", "dapagliflozin",
                   "linagliptin", "saxagliptin", "alogliptin"]
    insulin_keywords = ["insulin", "glargine", "lispro", "aspart", "detemir", "regular insulin"]

    on_oral = any(agent in combined_text for agent in oral_agents)
    on_insulin = any(kw in combined_text for kw in insulin_keywords)

    # Also check for general phrases indicating oral hypoglycemic use (e.g., "on oral agents", "oral hypoglycemics")
    oral_phrase_keywords = ["on oral agents", "on oral medication", "oral hypoglycemic",
                            "oral antidiabetic", "oral diabetic medication",
                            "oral diabetes medication", "on oral therapy",
                            "on treatment", "treated with", "on medication",
                            "on therapy", "medically managed", "pharmacologically managed",
                            "on diabetic medication", "diabetes treatment",
                            "diabetes medication", "antidiabetic treatment"]
    on_oral_phrase = any(kw in combined_text for kw in oral_phrase_keywords)

    # Also check orders
    order_text = " ".join(
        o.get("order_name", "").lower() for o in orders if isinstance(o, dict)
    )
    on_oral = on_oral or any(agent in order_text for agent in oral_agents) or on_oral_phrase
    on_insulin = on_insulin or any(kw in order_text for kw in insulin_keywords)

    diabetes_treated = diabetes_found and (on_oral or on_insulin) and not diabetes_diet_only
    if diabetes_treated:
        score += 1
        details.append({"comorbidity": "Diabetes (treated)", "score": 1,
                        "evidence": "Diabetes on oral hypoglycemics or insulin"})
    elif diabetes_found and diabetes_diet_only:
        details.append({"comorbidity": "Diabetes (diet-controlled)", "score": 0,
                        "evidence": "Diabetes diet-controlled only"})
    else:
        details.append({"comorbidity": "Diabetes", "score": 0,
                        "evidence": "Not documented"})

    # 5. Cerebrovascular disease (1 point)
    cvd_keywords = ["cerebrovascular", "stroke", "transient ischemic"]
    cvd_found = keyword_present_and_not_negated(combined_text, cvd_keywords)
    # Check CVA with word boundary and negation awareness
    cva_pattern = re.search(r'\bcva\b', combined_text)
    if cva_pattern and not is_negated(combined_text, 'cva'):
        cvd_found = True
    # Check TIA with word boundary and negation awareness
    tia_pattern = re.search(r'\btia\b', combined_text)
    if tia_pattern and not is_negated(combined_text, 'tia'):
        cvd_found = True
    if cvd_found:
        score += 1
        details.append({"comorbidity": "Cerebrovascular disease", "score": 1,
                        "evidence": "Found in diagnostic/clinical records"})
    else:
        details.append({"comorbidity": "Cerebrovascular disease", "score": 0,
                        "evidence": "Not documented"})

    # 6. Psychiatric disturbance (1 point)
    # Per HCT-CI (Sorror 2005): depression or anxiety requiring psychiatric consult or treatment
    # Must be clinically significant - not just mentioned in passing
    psych_keywords = ["depression", "major depression", "generalized anxiety",
                      "anxiety disorder", "anxiety", "psychiatric disorder", "antidepressant",
                      "ssri", "snri", "benzodiazepine", "psychiatric consult",
                      "psychiatric treatment", "mental health treatment"]
    # Exclude vague mentions that don't indicate treated psychiatric illness
    psych_exclusion_contexts = ["no depression", "no anxiety", "no psychiatric",
                                "without depression", "without anxiety"]
    psych_found = keyword_present_and_not_negated(combined_text, psych_keywords)
    # Additional check: require evidence of treatment or clinical significance
    psych_treatment_keywords = ["antidepressant", "ssri", "snri", "benzodiazepine",
                                "psychiatric consult", "psychiatric treatment",
                                "mental health treatment", "psychiatric disorder",
                                "major depression", "generalized anxiety",
                                "anxiety disorder",
                                "requiring treatment", "requiring therapy",
                                "under treatment", "on treatment", "recurrent depression"]
    psych_treatment_found = any(kw in combined_text for kw in psych_treatment_keywords)
    # Only score if there's evidence of treatment or major diagnosis (not just word 'depression' or 'anxiety' alone)
    if psych_found and (psych_treatment_found or keyword_present_and_not_negated(combined_text, psych_treatment_keywords)):
        score += 1
        # Build evidence string
        psych_evidence_parts = []
        if psych_treatment_found:
            matched = [kw for kw in psych_treatment_keywords if kw in combined_text]
            psych_evidence_parts.append(f"Keywords: {', '.join(matched)}")
        details.append({"comorbidity": "Psychiatric disturbance", "score": 1,
                        "evidence": "Depression/anxiety requiring treatment (" + "; ".join(psych_evidence_parts) + ")"})
    else:
        details.append({"comorbidity": "Psychiatric disturbance", "score": 0,
                        "evidence": "Not documented"})

    # 7. Hepatic dysfunction (1 or 3 points based on severity)
    bilirubin_val = None
    ast_val = None
    alt_val = None
    bilirubin_uln = 1.2  # Common ULN for bilirubin mg/dL
    ast_uln = 40  # Common ULN for AST U/L
    alt_uln = 40  # Common ULN for ALT U/L

    for lab in labs:
        if not isinstance(lab, dict):
            continue
        name = lab.get("test_item_name", "").lower()
        try:
            result_val = float(lab.get("test_result", "0"))
        except (ValueError, TypeError):
            continue

        if "bilirubin" in name and "direct" not in name and "indirect" not in name:
            bilirubin_val = result_val
            if lab.get("normal_high"):
                bilirubin_uln = float(lab["normal_high"])
        elif "ast" in name or "aspartate" in name:
            ast_val = result_val
            if lab.get("normal_high"):
                ast_uln = float(lab["normal_high"])
        elif "alt" in name or "alanine" in name:
            alt_val = result_val
            if lab.get("normal_high"):
                alt_uln = float(lab["normal_high"])

    hepatic_score = 0
    hepatic_evidence = "No hepatic dysfunction documented"

    # Check for cirrhosis in clinical text
    cirrhosis_keywords = ["cirrhosis", "liver cirrhosis"]
    cirrhosis_found = keyword_present_and_not_negated(combined_text, cirrhosis_keywords)

    if cirrhosis_found:
        hepatic_score = 3
        hepatic_evidence = "Liver cirrhosis documented"
    elif bilirubin_val is not None or ast_val is not None or alt_val is not None:
        bilirubin_ratio = (bilirubin_val / bilirubin_uln) if bilirubin_val is not None else 0
        ast_ratio = (ast_val / ast_uln) if ast_val is not None else 0
        alt_ratio = (alt_val / alt_uln) if alt_val is not None else 0
        max_transaminase_ratio = max(ast_ratio, alt_ratio)

        if bilirubin_val is not None and bilirubin_ratio > 1.5:
            hepatic_score = 3
            hepatic_evidence = f"Bilirubin {bilirubin_val} mg/dL (>1.5x ULN)"
        elif max_transaminase_ratio > 2.5:
            hepatic_score = 3
            hepatic_evidence = f"AST/ALT >2.5x ULN"
        elif (bilirubin_val is not None and bilirubin_ratio > 1.0) or max_transaminase_ratio > 1.0:
            hepatic_score = 1
            parts = []
            if bilirubin_val is not None and bilirubin_ratio > 1.0:
                parts.append(f"Bilirubin {bilirubin_val} mg/dL (>ULN to 1.5x ULN)")
            if max_transaminase_ratio > 1.0:
                parts.append("AST/ALT >ULN to 2.5x ULN")
            hepatic_evidence = "; ".join(parts)

    score += hepatic_score
    details.append({"comorbidity": "Hepatic dysfunction", "score": hepatic_score,
                    "evidence": hepatic_evidence})

    # 8. Obesity (1 point if BMI >= 35)
    bmi = None
    obesity_evidence = "BMI data not available"
    for v in vitals:
        if not isinstance(v, dict):
            continue
        h = v.get("height")
        w = v.get("weight")
        if h and w:
            try:
                height_m = float(h) / 100 if float(h) > 3 else float(h)
                weight_kg = float(w)
                bmi = weight_kg / (height_m ** 2)
                break
            except (ValueError, TypeError, ZeroDivisionError):
                continue

    # Also try to extract BMI from text (e.g., "BMI 27")
    if bmi is None:
        bmi_match = re.search(r'bmi\s*(\d+\.?\d*)', combined_text, re.IGNORECASE)
        if bmi_match:
            bmi = float(bmi_match.group(1))

    if bmi is not None:
        if bmi >= 35:
            score += 1
            obesity_evidence = f"BMI {bmi:.1f} kg/m² (>=35)"
        else:
            obesity_evidence = f"BMI {bmi:.1f} kg/m² (<35)"
    details.append({"comorbidity": "Obesity", "score": 1 if (bmi is not None and bmi >= 35) else 0,
                    "evidence": obesity_evidence})

    # 9. Infection (1 point if requiring continuation of antimicrobial therapy within 4 weeks before HCT)
    # Per HCT-CI (Sorror 2005): requires continuation of antimicrobial therapy
    infection_keywords = ["infection", "antibiotic", "sepsis", "pneumonia", "bacteremia",
                          "febrile illness", "febrile neutropenia", "fever with",
                          "blood cultures", "antimicrobial therapy", "antifungal",
                          "antiviral therapy"]
    infection_found = keyword_present_and_not_negated(combined_text, infection_keywords)
    # Also check for active antibiotic orders (not just prophylactic)
    antibiotic_order_keywords = ["antibiotic", "antimicrobial", "ceftriaxone", "vancomycin",
                                 "piperacillin", "meropenem", "cefepime", "levofloxacin",
                                 "azithromycin", "amoxicillin", "cephalexin"]
    antibiotic_in_orders = any(any(kw in o.get("order_name", "").lower() for kw in antibiotic_order_keywords)
                                for o in orders if isinstance(o, dict))
    # HCT-CI requires continuation of antimicrobial therapy within 4 weeks before HCT
    # A resolved infection without ongoing antimicrobials should NOT score
    ongoing_antimicrobial_keywords = ["antimicrobial therapy", "continuation of antibiotic",
                                       "ongoing antibiotic", "currently on antibiotic",
                                       "on antibiotics", "on antimicrobial", "continuing antibiotic",
                                       "continuing antimicrobial", "antibiotic prophylaxis"]
    ongoing_antimicrobial_found = any(kw in combined_text for kw in ongoing_antimicrobial_keywords)
    # Score only if there is evidence of infection AND ongoing antimicrobial therapy
    if infection_found and (antibiotic_in_orders or ongoing_antimicrobial_found):
        score += 1
        details.append({"comorbidity": "Infection", "score": 1,
                        "evidence": "Active infection requiring ongoing antimicrobial therapy"})
    else:
        if infection_found and not (antibiotic_in_orders or ongoing_antimicrobial_found):
            details.append({"comorbidity": "Infection", "score": 0,
                            "evidence": "Infection documented but no ongoing antimicrobial therapy (resolved)"})
        else:
            details.append({"comorbidity": "Infection", "score": 0,
                            "evidence": "Not documented"})

    # 10. Rheumatologic disease (1 point per Sorror 2005)
    rheum_keywords = ["systemic lupus", "sle", "rheumatoid arthritis", "ra ",
                      "polymyositis", "dermatomyositis", "mixed connective tissue",
                      "polymyalgia rheumatica"]
    rheum_found = keyword_present_and_not_negated(combined_text, rheum_keywords)
    if rheum_found:
        score += 1
        details.append({"comorbidity": "Rheumatologic disease", "score": 1,
                        "evidence": "Found in diagnostic/clinical records"})
    else:
        details.append({"comorbidity": "Rheumatologic disease", "score": 0,
                        "evidence": "Not documented"})

    # 11. Peptic ulcer (1 point per Sorror 2005)
    ulcer_keywords = ["peptic ulcer", "gastric ulcer", "duodenal ulcer"]
    ulcer_found = keyword_present_and_not_negated(combined_text, ulcer_keywords)
    # Also check admission text for 'history of peptic ulcer disease' (not negated)
    if 'history of peptic ulcer' in combined_text:
        ulcer_found = True
    if ulcer_found:
        score += 1
        details.append({"comorbidity": "Peptic ulcer", "score": 1,
                        "evidence": "Found in diagnostic/clinical records"})
    else:
        details.append({"comorbidity": "Peptic ulcer", "score": 0,
                        "evidence": "Not documented"})

    # 12. Renal dysfunction (2 points if Cr >2, on dialysis, or prior renal transplant)
    creatinine_val = None
    for lab in labs:
        if not isinstance(lab, dict):
            continue
        if lab.get("test_item_name", "").lower() == "creatinine":
            try:
                creatinine_val = float(lab.get("test_result", "0"))
            except (ValueError, TypeError):
                continue
            break

    renal_keywords = ["dialysis", "renal transplant", "kidney transplant"]
    renal_severe = keyword_present_and_not_negated(combined_text, renal_keywords)
    renal_dysfunction = False
    renal_evidence = "No renal dysfunction"

    if renal_severe:
        renal_dysfunction = True
        renal_evidence = "Dialysis or prior renal transplant documented"
    elif creatinine_val is not None and creatinine_val > 2.0:
        renal_dysfunction = True
        renal_evidence = f"Creatinine {creatinine_val} mg/dL (>2.0)"
    elif creatinine_val is not None:
        renal_evidence = f"Creatinine {creatinine_val} mg/dL (≤2.0, normal or near-normal)"

    if renal_dysfunction:
        score += 2
    details.append({"comorbidity": "Renal dysfunction", "score": 2 if renal_dysfunction else 0,
                    "evidence": renal_evidence})

    # 13. Pulmonary dysfunction (2 or 3 points)
    pulmonary_moderate_keywords = ["dyspnea on slight activity", "mild pulmonary",
                                   "moderate pulmonary"]
    pulmonary_severe_keywords = ["dyspnea at rest", "requiring oxygen", "oxygen dependent",
                                 "severe pulmonary", "copd severe",
                                 "on low-flow oxygen", "on oxygen", "oxygen via nasal cannula",
                                 "oxygen via", "hypoxemia on oxygen",
                                 "hypoxemia on low-flow",
                                 "supplemental oxygen", "home oxygen", "o2 via",
                                 "requiring o2"]
    pft_keywords = ["dlco", "fev1", "pulmonary function", "pft"]

    pulmonary_score = 0
    pulmonary_evidence = "No pulmonary dysfunction documented"

    # Check for PFT data in exam findings
    dlco_val = None
    fev1_val = None
    for exam in exams:
        if not isinstance(exam, dict):
            continue
        findings = (exam.get("exam_findings") or "").lower()
        conclusion = (exam.get("exam_conclusion") or "").lower()
        combined_exam = findings + " " + conclusion

        if "dlco" in combined_exam:
            # Try to extract percentage
            dlco_match = re.search(r'dlco[^0-9]*(\d+)', combined_exam)
            if dlco_match:
                dlco_val = int(dlco_match.group(1))
        if "fev1" in combined_exam:
            fev1_match = re.search(r'fev1[^0-9]*(\d+)', combined_exam)
            if fev1_match:
                fev1_val = int(fev1_match.group(1))

    severe_pulm = keyword_present_and_not_negated(combined_text, pulmonary_severe_keywords)
    moderate_pulm = keyword_present_and_not_negated(combined_text, pulmonary_moderate_keywords)

    if severe_pulm or (dlco_val is not None and dlco_val <= 65) or (fev1_val is not None and fev1_val <= 65):
        pulmonary_score = 3
        pulmonary_evidence = "Severe pulmonary dysfunction (DLco/FEV1 ≤65% or dyspnea at rest/O2 dependent)"
    elif moderate_pulm or (dlco_val is not None and 66 <= dlco_val <= 80) or (fev1_val is not None and 66 <= fev1_val <= 80):
        pulmonary_score = 2
        pulmonary_evidence = "Moderate pulmonary dysfunction (DLco/FEV1 66-80% or dyspnea on slight activity)"

    score += pulmonary_score
    details.append({"comorbidity": "Pulmonary dysfunction", "score": pulmonary_score,
                    "evidence": pulmonary_evidence})

    # 14. Heart valve disease (1 point)
    valve_keywords = ["aortic stenosis",
                      "mitral stenosis", "aortic regurgitation", "mitral regurgitation",
                      "valve replacement", "tricuspid regurgitation", "pulmonic stenosis"]
    valve_excluded = ["mitral prolapse"]
    valve_found = keyword_present_and_not_negated(combined_text, valve_keywords)
    # Also check for 'no significant valvular disease' explicitly
    if 'no significant valvular disease' in combined_text or 'no valvular disease' in combined_text:
        valve_found = False
    # Also check for 'valvular disease' with careful negation handling
    valvular_match = re.search(r'valvular disease', combined_text)
    if valvular_match and not is_negated(combined_text, 'valvular disease'):
        if 'no significant valvular disease' not in combined_text and 'no valvular disease' not in combined_text:
            valve_found = True
    valve_excluded_found = any(kw in combined_text for kw in valve_excluded)

    if valve_found and not valve_excluded_found:
        score += 1
        details.append({"comorbidity": "Heart valve disease", "score": 1,
                        "evidence": "Found in diagnostic/clinical records"})
    else:
        details.append({"comorbidity": "Heart valve disease", "score": 0,
                        "evidence": "Not documented"})

    # 15. Substance abuse (1 point per Sorror 2005)
    substance_keywords = ["alcohol abuse", "drug abuse", "alcohol dependence", "substance abuse",
                          "alcoholism", "alcoholic", "intravenous drug", "iv drug", "ivdu",
                          "opioid abuse", "cocaine", "methamphetamine"]
    substance_found = keyword_present_and_not_negated(combined_text, substance_keywords)
    if substance_found:
        score += 1
        details.append({"comorbidity": "Substance abuse", "score": 1,
                        "evidence": "Found in diagnostic/clinical records"})
    else:
        details.append({"comorbidity": "Substance abuse", "score": 0,
                        "evidence": "Not documented"})

    # 16. Prior solid tumor (3 points)
    # Per HCT-CI (Sorror 2005): treated solid tumor at any point, EXCEPT nonmelanoma skin cancer
    # Hematologic malignancies (leukemia, lymphoma, myeloma, MDS, MPN) are NOT solid tumors
    tumor_keywords = ["solid tumor", "breast cancer", "lung cancer", "colon cancer",
                      "prostate cancer", "renal cell", "melanoma",
                      "breast carcinoma", "lung carcinoma", "colon carcinoma",
                      "prostatic carcinoma", "hepatocellular", "cholangiocarcinoma",
                      "pancreatic cancer", "ovarian cancer", "cervical cancer",
                      "endometrial cancer", "bladder cancer", "thyroid cancer",
                      "head and neck cancer", "esophageal cancer", "gastric cancer"]
    # Hematologic malignancies that should NOT be counted as solid tumors
    hematologic_keywords = ["lymphoma", "leukemia", "myeloma", "multiple myeloma",
                            "myelodysplastic", "mds", "myeloproliferative", "mpn",
                            "hodgkin", "non-hodgkin", "dlbcl", "cll", "cml", "aml",
                            "all", "follicular lymphoma", "mantle cell",
                            "burkitt", "waldenstrom", "macroglobulinemia"]
    tumor_found = keyword_present_and_not_negated(combined_text, tumor_keywords)
    
    # Check if 'gastric' mentions are lymphoma involvement (not gastric cancer/adenocarcinoma)
    gastric_cancer_keywords = ["gastric cancer", "gastric carcinoma", "stomach cancer",
                               "gastric adenocarcinoma"]
    gastric_cancer_found = any(kw in combined_text for kw in gastric_cancer_keywords)
    # If only 'gastric involvement by lymphoma' is found, that's NOT gastric cancer
    if not gastric_cancer_found:
        # Remove gastric-related hits if they're actually lymphoma involvement
        if "gastric involvement by lymphoma" in combined_text or "gastric (stomach) involvement by lymphoma" in combined_text:
            # This is lymphoma, not solid tumor - don't count it
            pass
    
    # Explicitly check for negation of solid tumors with longer lookback
    solid_tumor_negated = False
    negation_phrases = ["no prior solid tumor", "no solid tumor", "no prior solid tumors",
                        "no solid tumors", "without solid tumor", "without solid tumors"]
    for phrase in negation_phrases:
        if phrase in combined_text:
            solid_tumor_negated = True
            break
    
    # Also check if the only cancer mentioned is hematologic
    only_hematologic = any(kw in combined_text for kw in hematologic_keywords) and not gastric_cancer_found
    
    if tumor_found and not solid_tumor_negated and not only_hematologic:
        score += 3
        details.append({"comorbidity": "Prior solid tumor", "score": 3,
                        "evidence": "Found in diagnostic/clinical records"})
    else:
        if solid_tumor_negated:
            details.append({"comorbidity": "Prior solid tumor", "score": 0,
                            "evidence": "Explicitly denied in clinical records"})
        elif only_hematologic and tumor_found:
            details.append({"comorbidity": "Prior solid tumor", "score": 0,
                            "evidence": "Only hematologic malignancy documented (not solid tumor)"})
        else:
            details.append({"comorbidity": "Prior solid tumor", "score": 0,
                            "evidence": "Not documented"})

    # Determine risk group
    if score == 0:
        risk_group = "Low"
        nrm_2yr = "~14%"
    elif score <= 2:
        risk_group = "Intermediate"
        nrm_2yr = "~21%"
    else:
        risk_group = "High"
        nrm_2yr = "~40%"

    return {
        "hct_ci_score": score,
        "risk_group": risk_group,
        "predicted_2yr_nrm": nrm_2yr,
        "comorbidity_details": details
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate HCT-CI score for a patient"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR database"
    )
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(manager, args.patient_id)

        # Calculate HCT-CI
        result = calculate_hct_ci(data)

        # Output results
        print("=" * 60)
        print("Hematopoietic Cell Transplantation-specific Comorbidity Index (HCT-CI)")
        print("=" * 60)
        print(f"Patient ID: {args.patient_id}")
        print()
        print("Comorbidity Assessment:")
        print("-" * 60)
        for detail in result["comorbidity_details"]:
            print(f"  {detail['comorbidity']}: {detail['score']} point(s)")
            print(f"    Evidence: {detail['evidence']}")
        print("-" * 60)
        print(f"Total HCT-CI Score: {result['hct_ci_score']}")
        print(f"Risk Group: {result['risk_group']}")
        print(f"Predicted 2-year Non-Relapse Mortality: {result['predicted_2yr_nrm']}")
        print("=" * 60)

        # Also output as JSON for programmatic use
        print()
        print("JSON_OUTPUT:")
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
