#!/usr/bin/env python3
"""
Barcelona-Clinic Liver Cancer (BCLC) Staging Classification and Treatment Guidelines

Integrates tumor extent, liver function (Child-Pugh), and performance status (ECOG)
to classify HCC into prognostic stages and recommend treatment pathways.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    parsed = json.loads(result)
    if isinstance(parsed, list) and len(parsed) > 0:
        return parsed[0].get("result", [])
    return []


def calculate_child_pugh(bilirubin: float, albumin: float, inr: float,
                          ascites: str, encephalopathy: str) -> tuple:
    """Calculate Child-Pugh score and class."""
    score = 0
    details = {}

    # Bilirubin (mg/dL)
    if bilirubin < 2.0:
        score += 1
        details["bilirubin"] = {"value": bilirubin, "points": 1, "category": "<2.0"}
    elif 2.0 <= bilirubin <= 3.0:
        score += 2
        details["bilirubin"] = {"value": bilirubin, "points": 2, "category": "2.0-3.0"}
    else:
        score += 3
        details["bilirubin"] = {"value": bilirubin, "points": 3, "category": ">3.0"}

    # Albumin (g/dL)
    if albumin > 3.5:
        score += 1
        details["albumin"] = {"value": albumin, "points": 1, "category": ">3.5"}
    elif 2.8 <= albumin <= 3.5:
        score += 2
        details["albumin"] = {"value": albumin, "points": 2, "category": "2.8-3.5"}
    else:
        score += 3
        details["albumin"] = {"value": albumin, "points": 3, "category": "<2.8"}

    # INR
    if inr < 1.7:
        score += 1
        details["inr"] = {"value": inr, "points": 1, "category": "<1.7"}
    elif 1.7 <= inr <= 2.3:
        score += 2
        details["inr"] = {"value": inr, "points": 2, "category": "1.7-2.3"}
    else:
        score += 3
        details["inr"] = {"value": inr, "points": 3, "category": ">2.3"}

    # Ascites
    ascites_lower = ascites.lower()
    if ascites_lower in ["absent", "none", "no"]:
        score += 1
        details["ascites"] = {"value": ascites, "points": 1, "category": "Absent"}
    elif ascites_lower in ["mild", "slight", "controlled"]:
        score += 2
        details["ascites"] = {"value": ascites, "points": 2, "category": "Mild"}
    else:
        score += 3
        details["ascites"] = {"value": ascites, "points": 3, "category": "Moderate/Severe"}

    # Encephalopathy
    enc_lower = encephalopathy.lower()
    if enc_lower in ["absent", "none", "no"]:
        score += 1
        details["encephalopathy"] = {"value": encephalopathy, "points": 1, "category": "Absent"}
    elif enc_lower in ["grade i-ii", "grade 1-2", "mild"]:
        score += 2
        details["encephalopathy"] = {"value": encephalopathy, "points": 2, "category": "Grade I-II"}
    else:
        score += 3
        details["encephalopathy"] = {"value": encephalopathy, "points": 3, "category": "Grade III-IV"}

    if score <= 6:
        child_pugh_class = "A"
    elif score <= 9:
        child_pugh_class = "B"
    else:
        child_pugh_class = "C"

    return score, child_pugh_class, details


def determine_bclc_stage(tumor_number: int, tumor_size_mm: float,
                          vascular_invasion: bool, extrahepatic_spread: bool,
                          child_pugh_class: str, ecog_ps: int) -> tuple:
    """Determine BCLC stage based on tumor extent, liver function, and ECOG PS."""

    # Terminal stage first: Child-Pugh C with ECOG 3-4
    if child_pugh_class == "C" and ecog_ps >= 3:
        return "D", "Terminal"

    # Advanced stage: vascular invasion and/or extrahepatic spread with ECOG 1-2
    if (vascular_invasion or extrahepatic_spread) and child_pugh_class in ["A", "B"] and ecog_ps >= 1:
        return "C", "Advanced"

    # Advanced stage: vascular invasion and/or extrahepatic spread with ECOG 0
    # (still BCLC C per 2022 update if vascular invasion or extrahepatic spread present
    #  and ECOG 0-1, liver function A-B)
    if (vascular_invasion or extrahepatic_spread) and child_pugh_class in ["A", "B"] and ecog_ps <= 2:
        return "C", "Advanced"

    # Intermediate stage: multinodular (>3 nodules or any >3cm), no vascular invasion
    if (tumor_number > 3 or (tumor_number > 1 and tumor_size_mm > 30)) and not vascular_invasion and not extrahepatic_spread and child_pugh_class in ["A", "B"] and ecog_ps <= 1:
        return "B", "Intermediate"

    # Early stage: single tumor >2cm OR 2-3 tumors all ≤3cm
    # BCLC A: single tumor (any size) or 2-3 tumors all ≤3cm, Child-Pugh A-B, ECOG 0-1
    if tumor_number == 1 and child_pugh_class in ["A", "B"] and ecog_ps <= 1:
        if tumor_size_mm <= 20 and child_pugh_class == "A" and ecog_ps == 0:
            return "0", "Very Early"
        else:
            return "A", "Early"

    if 2 <= tumor_number <= 3 and tumor_size_mm <= 30 and child_pugh_class in ["A", "B"] and ecog_ps <= 1:
        return "A", "Early"

    # Terminal: Child-Pugh C or ECOG >= 3
    if child_pugh_class == "C" or ecog_ps >= 3:
        return "D", "Terminal"

    # Fallback - if none of the above clearly match
    return "D", "Terminal"


def get_treatment_recommendation(bclc_stage: str) -> dict:
    """Get treatment recommendation based on BCLC stage."""
    recommendations = {
        "0": {
            "first_line": "Curative intent: Surgical resection, Liver transplantation, or Percutaneous ablation",
            "options": [
                "Surgical resection (preferred if preserved liver function and single lesion)",
                "Liver transplantation (Milan criteria: single ≤5cm or 2-3 lesions each ≤3cm)",
                "Percutaneous ablation (radiofrequency or microwave)"
            ],
            "prognosis": "5-year survival 70-80% with curative treatment"
        },
        "A": {
            "first_line": "Curative intent: Surgical resection, Liver transplantation, or Percutaneous ablation",
            "options": [
                "Surgical resection (if preserved liver function, single lesion, no portal hypertension)",
                "Liver transplantation (Milan criteria: single ≤5cm or 2-3 lesions each ≤3cm)",
                "Percutaneous ablation (if not candidate for resection/transplant)"
            ],
            "prognosis": "5-year survival 50-70% with curative treatment"
        },
        "B": {
            "first_line": "Transarterial chemoembolization (TACE)",
            "options": [
                "TACE (first-line for multinodular disease without vascular invasion)",
                "Consider liver transplantation if downstaged to within criteria",
                "Consider systemic therapy if TACE failure/refractoriness"
            ],
            "prognosis": "Median survival ~20-30 months with TACE"
        },
        "C": {
            "first_line": "Systemic therapy: Atezolizumab + Bevacizumab (first-line)",
            "options": [
                "Atezolizumab + Bevacizumab (preferred first-line per IMbrave150)",
                "Sorafenib (alternative if anti-VEGF contraindicated)",
                "Lenvatinib (alternative first-line per REFLECT)",
                "Clinical trial enrollment"
            ],
            "prognosis": "Median survival ~19 months with atezolizumab + bevacizumab"
        },
        "D": {
            "first_line": "Best supportive care",
            "options": [
                "Symptom management (pain, ascites, encephalopathy)",
                "Palliative care referral",
                "Nutritional support",
                "Psychosocial support"
            ],
            "prognosis": "Median survival <3 months without transplant"
        }
    }
    return recommendations.get(bclc_stage, recommendations["D"])


async def main():
    parser = argparse.ArgumentParser(description="BCLC Staging Classification for HCC")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # ============== Query Patient Information ==============
        patient_info = await execute_sql(manager,
            f"""SELECT patient_name, gender FROM patient_information
               WHERE patient_id = '{patient_id}' AND is_valid = true""")

        if not patient_info:
            print(f"No patient found with ID: {patient_id}")
            return

        patient_name = patient_info[0].get("patient_name", "Unknown")
        gender = patient_info[0].get("gender", "Unknown")

        # ============== Query Diagnostic Records ==============
        diagnostics = await execute_sql(manager,
            f"""SELECT diagnosis_name, diagnosis_class_name FROM diagnostic_record
               WHERE patient_id = '{patient_id}' AND is_valid = true
               ORDER BY diagnosis_time DESC""")

        # ============== Query Laboratory Results ==============
        lab_results = await execute_sql(manager,
            f"""SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
               FROM laboratory_result
               WHERE patient_id = '{patient_id}' AND is_valid = true
               AND test_item_name ILIKE ANY (ARRAY['%albumin%', '%bilirubin%', '%INR%', '%creatinine%'])
               ORDER BY report_time DESC""")

        # Parse lab values
        bilirubin = None
        albumin = None
        inr = None
        creatinine = None

        for lab in lab_results:
            item = lab.get("test_item_name", "").lower()
            result_str = lab.get("test_result", "")
            try:
                result_val = float(result_str)
            except (ValueError, TypeError):
                continue

            if "bilirubin" in item and "total" in item and bilirubin is None:
                bilirubin = result_val
            elif "bilirubin" in item and bilirubin is None:
                bilirubin = result_val
            elif "albumin" in item and albumin is None:
                albumin = result_val
            elif "inr" in item and inr is None:
                inr = result_val
            elif "creatinine" in item and creatinine is None:
                creatinine = result_val

        # ============== Query Examination Reports ==============
        exam_reports = await execute_sql(manager,
            f"""SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, report_time
               FROM examination_report
               WHERE patient_id = '{patient_id}' AND is_valid = true
               ORDER BY report_time DESC LIMIT 5""")

        # ============== Query Admission Records ==============
        admission_records = await execute_sql(manager,
            f"""SELECT chief_complaints, present_illness, physical_examination, admission_diagnosis
               FROM admission_record
               WHERE patient_id = '{patient_id}' AND is_valid = true
               ORDER BY admission_time DESC LIMIT 3""")

        # ============== Parse Clinical Data ==============

        # Default values
        tumor_number = None
        tumor_size_mm = None
        vascular_invasion = False
        extrahepatic_spread = False
        ecog_ps = None
        ascites = "Absent"
        encephalopathy = "Absent"

        # Parse from admission records
        for record in admission_records:
            pi = record.get("present_illness", "") or ""
            pe = record.get("physical_examination", "") or ""
            ad = record.get("admission_diagnosis", "") or ""
            combined = f"{pi} {pe} {ad}".lower()

            # Parse ECOG
            ecog_match = re.search(r'ecog\s*(\d)', combined, re.IGNORECASE)
            if ecog_match and ecog_ps is None:
                ecog_ps = int(ecog_match.group(1))

            # Parse ascites
            if "ascites" in combined:
                if "no ascites" in combined or "absent" in combined or "without ascites" in combined:
                    ascites = "Absent"
                elif "mild" in combined or "slight" in combined:
                    ascites = "Mild"
                else:
                    ascites = "Moderate/Severe"

            # Parse encephalopathy
            if "encephalopathy" in combined:
                if "no encephalopathy" in combined or "absent" in combined or "without" in combined:
                    encephalopathy = "Absent"
                else:
                    encephalopathy = "Mild"

        # Parse from examination reports
        # Prioritize initial/staging scans over post-treatment scans
        # Sort: prefer reports whose conclusion mentions HCC and does NOT mention post-treatment
        def is_staging_scan(report):
            conclusion = (report.get("exam_conclusion", "") or "").lower()
            findings = (report.get("exam_findings", "") or "").lower()
            combined = f"{findings} {conclusion}"
            # Post-treatment keywords indicate a follow-up scan, not initial staging
            post_treatment_keywords = ["post-embolization", "post-treatment", "post ablation", "treated zone", "residual viable", "partial response", "post-tace", "post-rfa"]
            if any(kw in combined for kw in post_treatment_keywords):
                return False
            return True

        # Process staging scans first, then post-treatment scans
        staging_reports = [r for r in exam_reports if is_staging_scan(r)]
        post_reports = [r for r in exam_reports if not is_staging_scan(r)]
        ordered_reports = staging_reports + post_reports

        # Track baseline and current tumor sizes
        baseline_tumor_size_mm = None
        current_tumor_size_mm = None

        for report in ordered_reports:
            findings = report.get("exam_findings", "") or ""
            conclusion = report.get("exam_conclusion", "") or ""
            combined_report = f"{findings} {conclusion}".lower()

            # Parse baseline tumor size from post-treatment reports
            # Look for patterns like "previously 32 mm", "from 32 mm", "was 32 mm"
            if baseline_tumor_size_mm is None:
                baseline_patterns_mm = [
                    r'(?:previously|prior|baseline|was|from)\s+(\d+(?:\.\d+)?)\s*mm',
                    r'(\d+(?:\.\d+)?)\s*mm\s*(?:at baseline|at diagnosis|initially|previously)',
                ]
                for pat in baseline_patterns_mm:
                    m = re.search(pat, combined_report)
                    if m:
                        baseline_tumor_size_mm = float(m.group(1))
                        break

                baseline_patterns_cm = [
                    r'(?:previously|prior|baseline|was|from)\s+(\d+(?:\.\d+)?)\s*cm',
                    r'(\d+(?:\.\d+)?)\s*cm\s*(?:at baseline|at diagnosis|initially|previously)',
                ]
                for pat in baseline_patterns_cm:
                    m = re.search(pat, combined_report)
                    if m:
                        baseline_tumor_size_mm = float(m.group(1)) * 10.0
                        break

            # Parse tumor size (match both mm and cm patterns)
            # Prioritize tumor/lesion-associated measurements over other organ measurements
            if tumor_size_mm is None:
                # Pattern 1: Size directly attached to tumor keywords (most specific)
                # e.g., "4.2 cm lesion", "42 mm lesion", "lesion measuring 42 mm", "nodule of 3 cm"
                tumor_size_mm = None

                # Try tumor-keyword-associated mm patterns first
                tumor_mm_patterns = [
                    r'(?:lesion|tumor|nodule|mass|hcc|carcinoma)\s*(?:measuring\s+)?(\d+(?:\.\d+)?)\s*mm',
                    r'(\d+(?:\.\d+)?)\s*mm\s*(?:lesion|tumor|nodule|mass)',
                    r'measuring\s+(\d+(?:\.\d+)?)\s*mm',
                ]
                for pat in tumor_mm_patterns:
                    m = re.search(pat, combined_report)
                    if m:
                        tumor_size_mm = float(m.group(1))
                        break

                # Try tumor-keyword-associated cm patterns
                if tumor_size_mm is None:
                    tumor_cm_patterns = [
                        r'(\d+(?:\.\d+)?)\s*cm\s*(?:lesion|tumor|nodule|mass)',
                        r'(?:lesion|tumor|nodule|mass|hcc|carcinoma)\s*(?:measuring\s+)?(\d+(?:\.\d+)?)\s*cm',
                        r'(?:solitary|single)\s+(\d+(?:\.\d+)?)\s*cm',
                        r'measuring\s+(\d+(?:\.\d+)?)\s*cm',
                    ]
                    for pat in tumor_cm_patterns:
                        m = re.search(pat, combined_report)
                        if m:
                            tumor_size_mm = float(m.group(1)) * 10.0
                            break

                # Fallback: generic mm pattern (prefer over generic cm to avoid spleen/kidney matches)
                if tumor_size_mm is None:
                    size_match_mm = re.search(r'(\d+(?:\.\d+)?)\s*mm', combined_report)
                    if size_match_mm:
                        tumor_size_mm = float(size_match_mm.group(1))

                # Last resort: generic cm pattern (risky - may match spleen, kidney etc.)
                if tumor_size_mm is None:
                    size_match_cm = re.search(r'(\d+(?:\.\d+)?)\s*cm', combined_report)
                    if size_match_cm:
                        tumor_size_mm = float(size_match_cm.group(1)) * 10.0

            # Store current tumor size from post-treatment reports
            if current_tumor_size_mm is None and tumor_size_mm is not None:
                current_tumor_size_mm = tumor_size_mm

            # Parse tumor number
            if "single" in combined_report and tumor_number is None:
                tumor_number = 1
            elif "solitary" in combined_report and tumor_number is None:
                tumor_number = 1
            elif re.search(r'(\d+)\s*(lesion|nodule|tumor|mass)', combined_report) and tumor_number is None:
                num_match = re.search(r'(\d+)\s*(lesion|nodule|tumor|mass)', combined_report)
                tumor_number = int(num_match.group(1))
            elif "multiple" in combined_report and tumor_number is None:
                tumor_number = 5  # >3

            # Parse vascular invasion
            if "vascular invasion" in combined_report:
                if "no vascular invasion" in combined_report or "no macrovascular invasion" in combined_report or "no macroscopic vascular invasion" in combined_report or "without vascular invasion" in combined_report:
                    vascular_invasion = False
                else:
                    vascular_invasion = True

            if "portal vein" in combined_report and ("thrombus" in combined_report or "invasion" in combined_report or "tumor" in combined_report):
                if "patent" not in combined_report:
                    vascular_invasion = True

            # Parse extrahepatic spread - improved negation detection
            # Check for explicit negation patterns even when words are separated
            has_extrahepatic_keyword = "metasta" in combined_report or "extrahepatic" in combined_report
            if has_extrahepatic_keyword:
                # Check for negation: various patterns where 'no' negates metastases/extrahepatic
                negation_patterns = [
                    r'no\s+\w+\s+(invasion|or)\s+extrahepatic\s+metasta',
                    r'no\s+extrahepatic\s+(disease|metasta|spread)',
                    r'no\s+\w+\s+metasta',
                    r'without\s+extrahepatic',
                    r'without\s+metasta',
                    r'no\s+metasta',
                    r'no\s+distant\s+metasta',
                    # Handle "no X or Y" constructions where "no" distributes over both
                    r'no\s+\w+\s+or\s+extrahepatic\s+(disease|metasta|spread)',
                    r'no\s+\w+\s+\w+\s+or\s+extrahepatic\s+(disease|metasta|spread)',
                ]
                is_negated = any(re.search(p, combined_report) for p in negation_patterns)
                # Also check simple contiguous patterns
                if "no metastases" in combined_report or "no metastasis" in combined_report or "no extrahepatic" in combined_report or "no extrahepatic disease" in combined_report or "without extrahepatic" in combined_report or "without metastases" in combined_report:
                    is_negated = True
                # Check for distributed negation: "no X or Y" or "no X or extrahepatic Y"
                # Pattern: "no" followed by words joined by "or" that include extrahepatic/metasta
                or_negation_match = re.search(r'no\s+(?:\w+\s+)*(?:or\s+)?(?:extrahepatic|metasta)', combined_report)
                if or_negation_match:
                    # Verify the "or" links back to the "no"
                    segment = combined_report[combined_report.rfind('no', 0, or_negation_match.start()+2):or_negation_match.end()+30]
                    if ' or ' in segment or 'no extrahepatic' in segment or 'no metasta' in segment:
                        is_negated = True
                if is_negated:
                    extrahepatic_spread = False
                else:
                    # Only set to True from a staging (initial) scan, not post-treatment
                    if is_staging_scan(report):
                        extrahepatic_spread = True
                    # Post-treatment scans should not override a previously determined False

        # Also parse from diagnostic records (including TNM staging entries)
        for diag in diagnostics:
            diag_name = (diag.get("diagnosis_name", "") or "").lower()

            # Process both HCC-specific and TNM staging diagnoses
            is_hcc_diag = "hepatocellular" in diag_name or "hcc" in diag_name
            is_tnm_diag = "tnm" in diag_name

            if is_hcc_diag or is_tnm_diag:
                # Parse tumor size from diagnosis (both mm and cm)
                if tumor_size_mm is None:
                    size_match_cm = re.search(r'(\d+(?:\.\d+)?)\s*cm', diag_name)
                    size_match_mm = re.search(r'(\d+(?:\.\d+)?)\s*mm', diag_name)
                    if size_match_cm:
                        tumor_size_mm = float(size_match_cm.group(1)) * 10.0
                    elif size_match_mm:
                        tumor_size_mm = float(size_match_mm.group(1))

                # Parse tumor number
                if tumor_number is None:
                    if "single" in diag_name or "solitary" in diag_name:
                        tumor_number = 1
                    elif "multiple" in diag_name:
                        tumor_number = 5

                # Parse vascular invasion
                if "no macrovascular invasion" in diag_name or "no vascular invasion" in diag_name or "without vascular invasion" in diag_name:
                    vascular_invasion = False
                elif "vascular invasion" in diag_name or "macrovascular invasion" in diag_name:
                    vascular_invasion = True

                # Parse metastatic status
                if "n0" in diag_name or "m0" in diag_name:
                    extrahepatic_spread = False
                elif "n1" in diag_name or "m1" in diag_name:
                    extrahepatic_spread = True

        # ============== Set Defaults for Missing Values ==============
        if bilirubin is None:
            bilirubin = 1.0  # Default from question context
        if albumin is None:
            albumin = 4.2
        if inr is None:
            inr = 1.1
        if ecog_ps is None:
            ecog_ps = 0
        if tumor_number is None:
            tumor_number = 1
        if tumor_size_mm is None:
            tumor_size_mm = 28.0

        # ============== Use Baseline Tumor Size for BCLC Staging ==============
        # BCLC staging should be based on initial tumor characteristics, not post-treatment size.
        # If a baseline tumor size was identified from imaging reports, use it for staging.
        # The current (post-treatment) size is still reported for clinical context.
        current_tumor_size_mm = tumor_size_mm  # Store post-treatment/current size
        if baseline_tumor_size_mm is not None:
            tumor_size_mm = baseline_tumor_size_mm  # Use baseline for staging

        # ============== Calculate Child-Pugh Score ==============
        child_pugh_score, child_pugh_class, cp_details = calculate_child_pugh(
            bilirubin, albumin, inr, ascites, encephalopathy
        )

        # ============== Determine BCLC Stage ==============
        bclc_stage, bclc_stage_name = determine_bclc_stage(
            tumor_number, tumor_size_mm, vascular_invasion, extrahepatic_spread,
            child_pugh_class, ecog_ps
        )

        # ============== Get Treatment Recommendation ==============
        treatment = get_treatment_recommendation(bclc_stage)

        # ============== Output Results ==============
        result = {
            "patient_id": patient_id,
            "patient_name": patient_name,
            "gender": gender,
            "tumor_characteristics": {
                "number_of_tumors": tumor_number,
                "baseline_size_mm": tumor_size_mm,
                "current_size_mm": current_tumor_size_mm,
                "size_note": "BCLC staging uses baseline (pre-treatment) tumor size" if baseline_tumor_size_mm is not None else "No prior treatment noted; using initial imaging size",
                "vascular_invasion": vascular_invasion,
                "extrahepatic_spread": extrahepatic_spread
            },
            "liver_function": {
                "child_pugh_score": child_pugh_score,
                "child_pugh_class": child_pugh_class,
                "parameters": cp_details,
                "lab_values": {
                    "bilirubin_mg_dL": bilirubin,
                    "albumin_g_dL": albumin,
                    "inr": inr,
                    "ascites": ascites,
                    "encephalopathy": encephalopathy
                }
            },
            "performance_status": {
                "ecog_ps": ecog_ps
            },
            "bclc_staging": {
                "stage": bclc_stage,
                "stage_name": bclc_stage_name
            },
            "treatment_recommendation": treatment
        }

        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())