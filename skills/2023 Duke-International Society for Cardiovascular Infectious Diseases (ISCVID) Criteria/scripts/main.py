#!/usr/bin/env python3
"""
2023 Duke-International Society for Cardiovascular Infectious Diseases (ISCVID) Criteria
Diagnostic criteria for infective endocarditis (IE).

Classifies suspected IE as Definite, Possible, or Rejected based on
major and minor criteria incorporating microbiologic, imaging, surgical,
and clinical data.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# ============================================================================
# Typical IE organisms per 2023 Duke-ISCVID criteria
# ============================================================================
TYPICAL_IE_ORGANISMS = [
    "staphylococcus aureus",
    "viridans group streptococci",
    "streptococcus bovis",
    "streptococcus gallolyticus",
    "enterococcus",
    "hacek",
    "haemophilus",
    "aggregatibacter",
    "cardiobacterium",
    "eikenella",
    "kingella",
]


# ============================================================================
# Negation handling
# ============================================================================
NEGATION_PATTERNS = [
    "no ", "not ", "without ", "denies ", "denied ",
    "negative for ", "absence of ", "no evidence of ",
    "no periannular ", "no perivalvular ",
]


def is_negated(text: str, keyword: str, window: int = 80) -> bool:
    """Check if a keyword is negated in the given text.
    Looks for negation words within a window before the keyword.
    """
    text_lower = text.lower()
    kw_lower = keyword.lower()
    kw_pos = text_lower.find(kw_lower)
    if kw_pos == -1:
        return False
    prefix = text_lower[max(0, kw_pos - window):kw_pos]
    for neg in NEGATION_PATTERNS:
        if neg in prefix:
            return True
    return False


async def query_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Query all relevant EHR data for the Duke-ISCVID criteria."""

    # Query laboratory results (blood cultures, rheumatoid factor, etc.)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT report_id, report_item_id, test_report_name, test_item_name,
                   test_result, test_method, sample_name, report_time, comment,
                   abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (is_valid IS NULL OR is_valid = true)
            ORDER BY report_time DESC
            """
        },
    )

    # Query examination reports (echocardiography, CT, PET)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT report_id, exam_type, exam_item_name, exam_method, exam_site,
                   exam_findings, exam_conclusion, medical_history,
                   exam_abnormal_flag, report_time, clinic_diag_name,
                   summary_note, intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND (is_valid IS NULL OR is_valid = true)
            ORDER BY report_time DESC
            """
        },
    )

    # Query vital signs (temperature for fever criterion)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT temperature, pulse, heart_rate, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
              AND (is_valid IS NULL OR is_valid = true)
            ORDER BY measure_time DESC
            """
        },
    )

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND (is_valid IS NULL OR is_valid = true)
            ORDER BY diagnosis_time DESC
            """
        },
    )

    # Query admission records for physical exam findings (Janeway lesions, Osler nodes, etc.)
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT physical_examination, intact_physical_examination,
                   present_illness, past_medical_history, chief_complaints,
                   document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND (is_valid IS NULL OR is_valid = true)
            ORDER BY admission_time DESC
            """
        },
    )

    def parse_sql_result(raw):
        """Parse SQL result from MCP manager response."""
        if isinstance(raw, str):
            parsed = json.loads(raw)
        else:
            parsed = raw
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                return first["result"]
        return parsed if isinstance(parsed, list) else []

    labs = parse_sql_result(lab_result)
    exams = parse_sql_result(exam_result)
    vitals = parse_sql_result(vitals_result)
    diags = parse_sql_result(diag_result)
    admissions = parse_sql_result(admission_result)

    return {
        "labs": labs,
        "exams": exams,
        "vitals": vitals,
        "diagnoses": diags,
        "admissions": admissions,
    }


def extract_blood_cultures(labs: list) -> dict:
    """Extract blood culture information from laboratory results.

    Groups blood culture items by report_id (each report = one culture set).
    Also parses comment text for set counts like '3 of 3 sets positive'.
    """
    bc_info = {
        "positive_sets": 0,
        "organisms": [],
        "set_details": [],
        "typical_organism": False,
    }

    blood_culture_items = []
    for lab in labs:
        test_name = (lab.get("test_item_name") or "").lower()
        test_report = (lab.get("test_report_name") or "").lower()
        sample = (lab.get("sample_name") or "").lower()

        if "blood culture" in test_report or "blood culture" in test_name or sample == "blood":
            blood_culture_items.append(lab)

    # First, try to extract set count from comments (e.g., "3/3 sets positive")
    max_sets_from_comment = 0
    all_bc_text = ""
    for lab in blood_culture_items:
        comment = (lab.get("comment") or "").lower()
        result_text = (lab.get("test_result") or "").lower()
        all_bc_text += " " + comment + " " + result_text
        # Try "X/Y sets" format
        sets_match = re.search(
            r'(\d+)/\d+\s+sets?\s+(?:positive|obtained|grown)',
            comment + " " + result_text
        )
        if sets_match:
            max_sets_from_comment = max(max_sets_from_comment, int(sets_match.group(1)))
        # Try "X of Y sets" format (e.g., "2 of 2 sets collected >12 hours apart")
        sets_match2 = re.search(
            r'(\d+)\s+of\s+\d+\s+sets?',
            comment + " " + result_text
        )
        if sets_match2:
            max_sets_from_comment = max(max_sets_from_comment, int(sets_match2.group(1)))

    # Group by report_id (each report = one culture set)
    sets_by_report = {}
    for item in blood_culture_items:
        rid = item.get("report_id", "unknown")
        if rid not in sets_by_report:
            sets_by_report[rid] = []
        sets_by_report[rid].append(item)

    # Analyze each set
    for rid, items in sets_by_report.items():
        set_positive = False
        set_organism = None

        for item in items:
            test_name = (item.get("test_item_name") or "").lower()
            test_result = (item.get("test_result") or "").lower()

            # Check if culture is positive
            positivity_keywords = ["positive", "isolated", "identified", "detected", "grown"]
            is_positive = any(kw in test_result for kw in positivity_keywords)
            # Also check abnormal_flag
            abn = (item.get("abnormal_flag") or "").upper()
            if abn in ("POSITIVE", "A", "ABNORMAL"):
                is_positive = True
            if "blood culture" in test_name and is_positive:
                set_positive = True
                # Try to extract organism from result text like "Positive: Staphylococcus aureus"
                org_match = re.search(r'(?:positive|isolated|identified)[:\s]+(.+)', test_result)
                if org_match:
                    set_organism = org_match.group(1).strip()

            # Check for organism identification in separate field
            if "organism" in test_name and test_result:
                set_organism = item.get("test_result", "")

        set_detail = {
            "report_id": rid,
            "positive": set_positive,
            "organism": set_organism,
        }
        bc_info["set_details"].append(set_detail)

        if set_positive:
            bc_info["positive_sets"] += 1
        if set_organism:
            bc_info["organisms"].append(set_organism)

    # Override positive_sets with comment-based count if higher
    if max_sets_from_comment > bc_info["positive_sets"]:
        bc_info["positive_sets"] = max_sets_from_comment

    # Determine if typical organism from all blood culture text
    all_bc_text_lower = all_bc_text.lower()
    for typical in TYPICAL_IE_ORGANISMS:
        if typical in all_bc_text_lower:
            bc_info["typical_organism"] = True
            break

    # Also check organisms list
    for org in bc_info["organisms"]:
        org_lower = org.lower()
        for typical in TYPICAL_IE_ORGANISMS:
            if typical in org_lower:
                bc_info["typical_organism"] = True
                break

    return bc_info


def evaluate_microbiologic_major(bc_info: dict) -> dict:
    """Evaluate microbiologic major criteria."""
    result = {
        "typical_organism_2plus_sets": False,
        "nontypical_organism_3plus_sets": False,
        "details": [],
    }

    # Typical organism from ≥2 separate blood culture sets
    if bc_info["typical_organism"] and bc_info["positive_sets"] >= 2:
        result["typical_organism_2plus_sets"] = True
        organisms_str = ", ".join(set(bc_info["organisms"]))
        result["details"].append(
            f"Typical organism ({organisms_str}) isolated from "
            f"{bc_info['positive_sets']} separate blood culture sets"
        )

    return result


def evaluate_imaging_major(exams: list) -> dict:
    """Evaluate imaging major criteria from examination reports."""
    result = {
        "vegetation": False,
        "perforation": False,
        "aneurysm": False,
        "abscess": False,
        "pseudoaneurysm": False,
        "fistula": False,
        "new_regurgitation": False,
        "prosthetic_dehiscence": False,
        "fdg_pet_positive": False,
        "any_imaging_major": False,
        "details": [],
    }

    keywords = {
        "vegetation": ["vegetation"],
        "perforation": ["perforation", "perforated"],
        "aneurysm": ["valvular aneurysm", "leaflet aneurysm"],
        "abscess": ["abscess"],
        "pseudoaneurysm": ["pseudoaneurysm", "pseudo-aneurysm"],
        "fistula": ["fistula"],
        "prosthetic_dehiscence": ["dehiscence"],
    }

    for exam in exams:
        findings = (exam.get("exam_findings") or "")
        conclusion = (exam.get("exam_conclusion") or "")
        summary = (exam.get("summary_note") or "") if exam.get("summary_note") else ""
        clinic_diag = (exam.get("clinic_diag_name") or "") if exam.get("clinic_diag_name") else ""
        intact_report = (exam.get("intact_exam_report") or "") if exam.get("intact_exam_report") else ""

        combined_text = f"{findings} {conclusion} {summary} {intact_report}"
        combined_lower = combined_text.lower()
        clinic_diag_lower = clinic_diag.lower()

        exam_type = (exam.get("exam_type") or "").lower()
        exam_item = (exam.get("exam_item_name") or "").lower()

        # Check for vegetation, perforation, abscess, etc.
        for criterion, kws in keywords.items():
            for kw in kws:
                if kw.lower() in combined_lower:
                    if not is_negated(combined_text, kw):
                        result[criterion] = True
                        result["details"].append(
                            f"{criterion.capitalize()} found in {exam.get('exam_item_name', 'imaging')}"
                        )
                    break

        # Check for new valvular regurgitation
        regurgitation_keywords = ["regurgitation", "mitral regurgitation", "aortic regurgitation",
                                  "tricuspid regurgitation", "pulmonic regurgitation"]
        regurg_abbrevs = [" mr", " ar", " tr", " pr"]

        has_new = "new" in combined_lower or "new" in clinic_diag_lower
        has_regurg = any(kw in combined_lower for kw in regurgitation_keywords)
        if not has_regurg:
            for abbrev in regurg_abbrevs:
                if abbrev in combined_lower:
                    has_regurg = True
                    break

        if has_new and has_regurg:
            result["new_regurgitation"] = True
            result["details"].append(
                f"New valvular regurgitation found in {exam.get('exam_item_name', 'imaging')}"
            )

        # Check for FDG PET/CT
        if "pet" in exam_type or "pet" in exam_item:
            if "abnormal" in combined_lower and ("metabolic" in combined_lower or "fdg" in combined_lower):
                result["fdg_pet_positive"] = True
                result["details"].append("Abnormal FDG PET/CT finding")

    # Any imaging major criterion
    imaging_major_fields = [
        "vegetation", "perforation", "aneurysm", "abscess",
        "pseudoaneurysm", "fistula", "new_regurgitation",
        "prosthetic_dehiscence", "fdg_pet_positive",
    ]
    result["any_imaging_major"] = any(result[f] for f in imaging_major_fields)

    return result


def evaluate_minor_criteria(
    labs: list, vitals: list, diagnoses: list, exams: list, admissions: list = None
) -> dict:
    """Evaluate minor criteria."""
    result = {
        "prior_ie": False,
        "prosthetic_valve": False,
        "prior_valve_repair": False,
        "congenital_heart_disease": False,
        "more_than_mild_regurg_stenosis": False,
        "cied": False,
        "hocm": False,
        "injection_drug_use": False,
        "fever": False,
        "vascular_phenomena": False,
        "immunologic_phenomena": False,
        "positive_bc_not_major": False,
        "other_sterile_site_culture": False,
        "abnormal_fdg_early_implant": False,
        "new_regurg_auscultation": False,
        "details": [],
    }

    # Fever >38.0°C
    for v in vitals:
        temp_str = v.get("temperature", "")
        try:
            temp = float(temp_str)
            if temp > 38.0:
                result["fever"] = True
                result["details"].append(f"Fever: {temp}°C")
                break
        except (ValueError, TypeError):
            pass

    # Predisposing conditions from diagnoses and medical history
    diag_names = " ".join(
        d.get("diagnosis_name", "") for d in diagnoses
    )
    med_history = " ".join(
        e.get("medical_history", "") for e in exams if e.get("medical_history")
    )
    combined = f"{diag_names} {med_history}"
    combined_lower = combined.lower()

    # Also include admission record data for predisposing conditions and physical exam
    admission_text = ""
    admission_physical_exam = ""
    if admissions:
        for adm in admissions:
            for field in ["physical_examination", "intact_physical_examination",
                         "present_illness", "past_medical_history", "document_content"]:
                val = adm.get(field, "") or ""
                admission_text += " " + val
            admission_physical_exam += " " + (adm.get("physical_examination", "") or "")
            admission_physical_exam += " " + (adm.get("intact_physical_examination", "") or "")
    admission_text_lower = admission_text.lower()
    admission_physical_lower = admission_physical_exam.lower()

    # Prosthetic valve
    if any(kw in combined_lower for kw in ["prosthetic valve", "prosthetic mitral", "prosthetic aortic"]):
        if not is_negated(combined, "prosthetic valve") and not is_negated(combined, "prosthetic"):
            result["prosthetic_valve"] = True
            result["details"].append("Prosthetic valve")

    # Prior valve repair
    if "valve repair" in combined_lower:
        if not is_negated(combined, "valve repair"):
            result["prior_valve_repair"] = True
            result["details"].append("Prior valve repair")

    # Congenital heart disease
    if any(kw in combined_lower for kw in ["congenital heart", "congenital valve"]):
        if not is_negated(combined, "congenital"):
            result["congenital_heart_disease"] = True
            result["details"].append("Congenital heart disease")

    # Injection drug use - need to check for negation
    idu_keywords = ["injection drug", "ivdu", "iv drug use", "intravenous drug"]
    for kw in idu_keywords:
        if kw in combined_lower or kw in admission_text_lower:
            search_text = combined if kw in combined_lower else admission_text
            if not is_negated(search_text, kw):
                result["injection_drug_use"] = True
                result["details"].append("Injection drug use")
                break

    # Prior IE
    ie_keywords = ["prior endocarditis", "history of endocarditis", "previous ie", "previous endocarditis"]
    for kw in ie_keywords:
        if kw in combined_lower:
            if not is_negated(combined, kw):
                result["prior_ie"] = True
                result["details"].append("Previous history of IE")
                break

    # CIED (cardiac implantable electronic device) - pacemaker, ICD, CRT
    cied_keywords = ["pacemaker", "icd", "implantable cardioverter", "cied",
                     "cardiac resynchronization", "crt", "defibrillator"]
    for kw in cied_keywords:
        if kw in combined_lower or kw in admission_text_lower:
            search_text = combined if kw in combined_lower else admission_text
            if not is_negated(search_text, kw):
                result["cied"] = True
                result["details"].append("Endovascular CIED")
                break

    # More than mild regurgitation or stenosis
    exam_findings_all = " ".join(
        e.get("exam_findings", "") for e in exams
    )
    exam_conclusions_all = " ".join(
        e.get("exam_conclusion", "") for e in exams
    )
    valve_text = f"{exam_findings_all} {exam_conclusions_all} {combined}"
    valve_text_lower = valve_text.lower()
    # Match patterns like "moderate aortic regurgitation", "severe mitral stenosis", etc.
    # Also match "moderate regurgitation" directly
    regurg_stenosis_patterns = [
        r"moderate\s+(\w+\s+)?regurgitation",
        r"severe\s+(\w+\s+)?regurgitation",
        r"moderate\s+(\w+\s+)?stenosis",
        r"severe\s+(\w+\s+)?stenosis",
    ]
    for pattern in regurg_stenosis_patterns:
        match = re.search(pattern, valve_text_lower)
        if match:
            matched_text = match.group(0)
            if not is_negated(valve_text, matched_text):
                result["more_than_mild_regurg_stenosis"] = True
                result["details"].append("More than mild valvular regurgitation or stenosis")
                break

    # Immunologic phenomena: rheumatoid factor, Osler nodes, Roth spots
    for lab in labs:
        test_name = (lab.get("test_item_name") or "").lower()
        test_result = (lab.get("test_result") or "").lower()
        if "rheumatoid factor" in test_name and "positive" in test_result:
            result["immunologic_phenomena"] = True
            result["details"].append("Positive rheumatoid factor")

    # Check for Osler nodes and Roth spots in admission physical exam
    immunologic_keywords = ["osler node", "roth spot", "osler's node", "roth's spot"]
    for kw in immunologic_keywords:
        if kw in admission_physical_lower:
            if not is_negated(admission_physical_exam, kw):
                result["immunologic_phenomena"] = True
                result["details"].append(f"Immunologic phenomenon: {kw}")
                break

    # Vascular phenomena from exam findings, diagnoses, and admission physical exam
    vascular_search_text = f"{diag_names} {exam_findings_all} {admission_physical_exam}"
    vascular_keywords = [
        "embol", "septic embol", "septic pulmonary infarct",
        "mycotic aneurysm", "intracranial hemorrhage",
        "conjunctival hemorrhage", "janeway", "purpura",
        "splenic infarct", "arterial embol",
    ]
    for kw in vascular_keywords:
        if kw in vascular_search_text.lower():
            if not is_negated(vascular_search_text, kw):
                result["vascular_phenomena"] = True
                result["details"].append(f"Vascular phenomenon: {kw}")
                break

    # Check for abscess as vascular phenomenon (not cardiac/perivalvular)
    if "abscess" in vascular_search_text.lower():
        non_cardiac_abscess = [
            "cerebral abscess", "splenic abscess", "brain abscess",
            "hepatic abscess", "renal abscess",
        ]
        for kw in non_cardiac_abscess:
            if kw in vascular_search_text.lower():
                result["vascular_phenomena"] = True
                result["details"].append(f"Vascular phenomenon: {kw}")
                break

    # New valvular regurgitation on auscultation (if echo unavailable)
    # Check admission physical exam for new murmur
    murmur_keywords = ["new murmur", "new diastolic murmur", "new systolic murmur",
                       "new regurgitant murmur"]
    for kw in murmur_keywords:
        if kw in admission_physical_lower:
            if not is_negated(admission_physical_exam, kw):
                result["new_regurg_auscultation"] = True
                result["details"].append("New valvular regurgitation on auscultation")
                break

    return result


def classify_ie(
    micro_major: dict, imaging_major: dict, minor: dict
) -> str:
    """Classify IE based on criteria met."""
    # Count major criteria
    major_count = 0
    major_details = []

    if micro_major["typical_organism_2plus_sets"]:
        major_count += 1
        major_details.extend(micro_major["details"])

    if micro_major["nontypical_organism_3plus_sets"]:
        major_count += 1
        major_details.extend(micro_major["details"])

    # Imaging findings are grouped as one major criterion
    # (any combination of imaging findings = 1 imaging major criterion)
    if imaging_major["any_imaging_major"]:
        major_count += 1
        major_details.extend(imaging_major["details"])

    # Count minor criteria
    minor_fields = [
        "prior_ie", "prosthetic_valve", "prior_valve_repair",
        "congenital_heart_disease", "more_than_mild_regurg_stenosis",
        "cied", "hocm", "injection_drug_use", "fever",
        "vascular_phenomena", "immunologic_phenomena",
        "positive_bc_not_major", "other_sterile_site_culture",
        "abnormal_fdg_early_implant", "new_regurg_auscultation",
    ]
    minor_count = sum(1 for f in minor_fields if minor[f])
    minor_details = minor["details"]

    # Classification per 2023 Duke-ISCVID:
    # Definite IE: ≥2 major OR 1 major + ≥1 minor OR pathologic criteria
    # Possible IE: 1 major alone OR 0 major + ≥1 minor (with clinical suspicion)
    # Rejected IE: no major and no minor criteria, or firm alternative diagnosis
    if major_count >= 2:
        classification = "Definite IE"
    elif major_count == 1 and minor_count >= 1:
        classification = "Definite IE"
    elif major_count == 1 and minor_count == 0:
        classification = "Possible IE"
    elif major_count == 0 and minor_count >= 1:
        classification = "Possible IE"
    elif major_count == 0 and minor_count == 0:
        classification = "Rejected IE"
    else:
        classification = "Possible IE"

    return {
        "classification": classification,
        "major_criteria_count": major_count,
        "major_criteria_details": major_details,
        "minor_criteria_count": minor_count,
        "minor_criteria_details": minor_details,
    }


async def main(patient_id: str):
    """Main function to calculate Duke-ISCVID 2023 criteria."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(manager, patient_id)

        labs = data["labs"]
        exams = data["exams"]
        vitals = data["vitals"]
        diagnoses = data["diagnoses"]
        admissions = data.get("admissions", [])

        # Extract blood culture information
        bc_info = extract_blood_cultures(labs)

        # Evaluate major criteria
        micro_major = evaluate_microbiologic_major(bc_info)
        imaging_major = evaluate_imaging_major(exams)

        # Evaluate minor criteria
        minor = evaluate_minor_criteria(labs, vitals, diagnoses, exams, admissions)

        # Classify IE
        result = classify_ie(micro_major, imaging_major, minor)

        # Output
        print("=" * 60)
        print("2023 Duke-ISCVID Criteria for Infective Endocarditis")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print(f"Major Criteria Met: {result['major_criteria_count']}")
        for detail in result["major_criteria_details"]:
            print(f"  - {detail}")
        print()
        print(f"Minor Criteria Met: {result['minor_criteria_count']}")
        for detail in result["minor_criteria_details"]:
            print(f"  - {detail}")
        print()
        print(f"Classification: {result['classification']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="2023 Duke-ISCVID Criteria for Infective Endocarditis"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
