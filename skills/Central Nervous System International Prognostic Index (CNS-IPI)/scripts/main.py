#!/usr/bin/env python3
"""
Central Nervous System International Prognostic Index (CNS-IPI) Calculator

Predicts the risk of CNS relapse in patients with diffuse large B-cell lymphoma (DLBCL).

Reference: Schmitz N, et al. J Clin Oncol. 2016;34(26):3150-3156.

Usage:
    python "Central Nervous System International Prognostic Index (CNS-IPI)/scripts/main.py" --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime

from mymcp.manager import MCPManager


EXTRANODAL_KEYWORDS = {
    "bone marrow": "bone marrow",
    "kidney": "kidney",
    "renal": "kidney",
    "adrenal": "adrenal",
    "liver": "liver",
    "hepatic": "liver",
    "lung": "lung",
    "pulmonary": "lung",
    "bone": "bone",
    "skeletal": "bone",
    "testis": "testis",
    "testicular": "testis",
    "breast": "breast",
    "central nervous system": "CNS",
    "cns": "CNS",
    "brain": "CNS",
    "pancreas": "pancreas",
    "pancreatic": "pancreas",
    "spleen": "spleen",
    "splenic": "spleen",
    "stomach": "stomach",
    "gastric": "stomach",
    "intestinal": "intestine",
    "bowel": "intestine",
    "skin": "skin",
    "cutaneous": "skin",
}


NEGATION_WORDS = ["no ", "not ", "without ", "negative for ", "spared", "uninvolved", "free of ", "no evidence of "]

# Non-involvement contexts: mentions of organ function/testing, not lymphomatous involvement
NON_INVOLVEMENT_PATTERNS = {
    "kidney": ["renal function", "kidney function", "renal clearance", "creatinine clearance", "kidney disease", "renal disease", "renal insufficiency", "kidney failure", "renal failure", "ckd", "renal transplant"],
    "renal": ["renal function", "renal clearance", "creatinine clearance", "renal disease", "renal insufficiency", "renal failure", "ckd", "renal transplant"],
    "adrenal": ["adrenal function", "adrenal insufficiency", "adrenal crisis", "adrenal hyperplasia", "adrenal cortex"],
}


def is_negated(text, keyword):
    """Check if a keyword is negated in the surrounding text context."""
    text_lower = text.lower()
    kw_lower = keyword.lower()
    idx = text_lower.find(kw_lower)
    while idx != -1:
        # Check the 40 characters before the keyword for negation cues
        prefix = text_lower[max(0, idx - 40):idx]
        negated = any(neg in prefix for neg in NEGATION_WORDS)
        if not negated:
            return False  # Found a non-negated occurrence
        idx = text_lower.find(kw_lower, idx + len(kw_lower))
    return True  # All occurrences are negated or keyword not found


def is_non_involvement_context(text, keyword):
    """Check if a keyword appears only in a non-involvement context (e.g., 'renal function' rather than 'renal involvement')."""
    text_lower = text.lower()
    kw_lower = keyword.lower()
    non_involvement_phrases = NON_INVOLVEMENT_PATTERNS.get(kw_lower, [])
    
    idx = text_lower.find(kw_lower)
    has_involvement_mention = False
    while idx != -1:
        # Check if this occurrence is part of a non-involvement phrase
        in_non_inv_context = False
        for phrase in non_involvement_phrases:
            if phrase in text_lower:
                # Check if the keyword is part of this phrase
                phrase_idx = text_lower.find(phrase)
                while phrase_idx != -1:
                    if phrase_idx <= idx < phrase_idx + len(phrase):
                        in_non_inv_context = True
                        break
                    phrase_idx = text_lower.find(phrase, phrase_idx + 1)
        
        if not in_non_inv_context:
            # Also check if negated
            prefix = text_lower[max(0, idx - 40):idx]
            if not any(neg in prefix for neg in NEGATION_WORDS):
                has_involvement_mention = True
                break
        
        idx = text_lower.find(kw_lower, idx + len(kw_lower))
    
    return not has_involvement_mention


def parse_mcp_result(raw_result, all_rows=False):
    """Parse MCP tool result into usable data rows."""
    if isinstance(raw_result, str):
        parsed = json.loads(raw_result)
    elif isinstance(raw_result, dict):
        parsed = [raw_result]
    else:
        parsed = raw_result
    if isinstance(parsed, list) and len(parsed) > 0:
        inner = parsed[0]
        if isinstance(inner, dict) and "result" in inner:
            rows = inner["result"]
            if isinstance(rows, list) and len(rows) > 0:
                return rows if all_rows else rows[0]
    return [] if all_rows else {}


async def query_patient_data(patient_id: str) -> dict:
    """Query all necessary patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {
        "age": None,
        "ldh_value": None,
        "ldh_upper_limit": None,
        "ldh_elevated": False,
        "ecog_ps": None,
        "stage": None,
        "extranodal_sites": [],
        "kidney_adrenal_involvement": False,
    }

    # 1. Query patient age
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.birth_date, pi.gender, vi.patient_age
            FROM patient_information pi
            LEFT JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            WHERE pi.patient_id = '{patient_id}'
            LIMIT 1
            """
        },
    )
    age_row = parse_mcp_result(age_result, all_rows=False)
    if age_row:
        if age_row.get("patient_age"):
            data["age"] = int(age_row["patient_age"])
        elif age_row.get("birth_date"):
            birth = datetime.strptime(age_row["birth_date"], "%Y-%m-%d")
            data["age"] = (datetime.now() - birth).days // 365

    # 2. Query LDH
    ldh_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%LDH%' OR test_item_name ILIKE '%乳酸脱氢酶%' OR test_item_name ILIKE '%Lactate Dehydrogenase%')
              AND is_valid = true
            ORDER BY report_time DESC
            LIMIT 5
            """
        },
    )
    ldh_row = parse_mcp_result(ldh_result, all_rows=False)
    if ldh_row:
        try:
            data["ldh_value"] = float(ldh_row["test_result"])
        except (ValueError, TypeError):
            data["ldh_value"] = None
        data["ldh_upper_limit"] = ldh_row.get("normal_high")
        if data["ldh_upper_limit"] and data["ldh_value"]:
            data["ldh_elevated"] = data["ldh_value"] > data["ldh_upper_limit"]
        elif ldh_row.get("abnormal_flag") and str(ldh_row["abnormal_flag"]).upper() in ["H", "HH"]:
            data["ldh_elevated"] = True

    # 3. Query admission records for ECOG, stage, extranodal sites, kidney/adrenal
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, admission_diagnosis, initial_diagnosis, modified_diagnosis,
                   supplementary_diagnosis, present_illness, accessory_examination,
                   special_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY create_time DESC
            LIMIT 5
            """
        },
    )
    adm_rows = parse_mcp_result(adm_result, all_rows=True)
    combined_text = ""
    if adm_rows:
        for adm_row in adm_rows:
            text_fields = [
                adm_row.get("admission_diagnosis", "") or "",
                adm_row.get("initial_diagnosis", "") or "",
                adm_row.get("modified_diagnosis", "") or "",
                adm_row.get("supplementary_diagnosis", "") or "",
                adm_row.get("present_illness", "") or "",
                adm_row.get("accessory_examination", "") or "",
                adm_row.get("special_examination", "") or "",
            ]
            combined_text += " " + " ".join(text_fields)
    combined_text = combined_text.lower()

    # 3b. Query diagnostic_record for stage and additional info
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY create_time DESC
            """
        },
    )
    diag_rows = parse_mcp_result(diag_result, all_rows=True)
    diag_text = ""
    if diag_rows:
        for diag_row in diag_rows:
            diag_text += " " + (diag_row.get("diagnosis_name", "") or "")
    diag_text_lower = diag_text.lower()
    combined_text = combined_text + " " + diag_text_lower

    # Parse ECOG - first try explicit numeric value
    if combined_text:
        ecog_match = re.search(r'ecog\s*(ps|performance\s*status)?\s*(\d)', combined_text)
        if ecog_match:
            data["ecog_ps"] = int(ecog_match.group(2))
        else:
            # Try to infer ECOG from clinical descriptions
            if any(phrase in combined_text for phrase in ['bedbound', 'completely disabled', 'totally dependent']):
                data["ecog_ps"] = 4
            elif any(phrase in combined_text for phrase in ['confined to bed', 'severely limited', 'largely confined']):
                data["ecog_ps"] = 3
            elif any(phrase in combined_text for phrase in [
                'unable to work', 'ambulatory but unable to work',
                'limited walking', 'difficulty walking more than a block',
                'limited activity', 'ambulatory with limitation',
                'ambulatory with mild limitation', 'slows with exertion',
                'up and about more than 50%', 'restricted activity'
            ]):
                data["ecog_ps"] = 2
            elif any(phrase in combined_text for phrase in [
                'able to carry out', 'restricted in physically strenuous activity',
                'ambulatory and able to carry out', 'normal activity with effort',
                'ambulatory and independent', 'independent in daily living',
                'independent in daily activities', 'ambulatory and independent'
            ]):
                data["ecog_ps"] = 1
            elif any(phrase in combined_text for phrase in [
                'fully active', 'no restrictions', 'normal activity'
            ]):
                data["ecog_ps"] = 0

        # Parse Ann Arbor Stage
        stage_match = re.search(r'stage\s*(i{1,3}v?|iv|[1-4])', combined_text)
        if stage_match:
            stage_str = stage_match.group(1)
            stage_map = {"1": "I", "2": "II", "3": "III", "4": "IV",
                        "i": "I", "ii": "II", "iii": "III", "iv": "IV"}
            data["stage"] = stage_map.get(stage_str.lower(), stage_str.upper())

        # Parse extranodal sites
        detected_sites = set()
        for keyword, site_name in EXTRANODAL_KEYWORDS.items():
            if keyword in combined_text and not is_negated(combined_text, keyword) and not is_non_involvement_context(combined_text, keyword):
                detected_sites.add(site_name)
        data["extranodal_sites"] = list(detected_sites)

        # Check kidney/adrenal involvement
        ka_keywords = ["kidney", "renal", "adrenal"]
        ka_positive = any(
            kw in combined_text
            and not is_negated(combined_text, kw)
            and not is_non_involvement_context(combined_text, kw)
            for kw in ka_keywords
        )
        if ka_positive:
            data["kidney_adrenal_involvement"] = True

    # 3b. Query diagnostic records for stage information
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY diagnosis_seq ASC
            """
        },
    )
    diag_rows = parse_mcp_result(diag_result, all_rows=True)
    if diag_rows:
        diag_text = " ".join([r.get("diagnosis_name", "") or "" for r in diag_rows]).lower()
        # Parse stage from diagnostic records if not already found
        if data["stage"] is None:
            stage_match = re.search(r'stage\s*(i{1,3}v?|iv|[1-4])', diag_text)
            if stage_match:
                stage_str = stage_match.group(1)
                stage_map = {"1": "I", "2": "II", "3": "III", "4": "IV",
                            "i": "I", "ii": "II", "iii": "III", "iv": "IV"}
                data["stage"] = stage_map.get(stage_str.lower(), stage_str.upper())

        # Parse ECOG from diagnostic records if not already found
        if data["ecog_ps"] is None:
            ecog_match = re.search(r'ecog\s*(ps|performance\s*status)?\s*(\d)', diag_text)
            if ecog_match:
                data["ecog_ps"] = int(ecog_match.group(2))

    # 4. Query examination reports for additional confirmation
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, exam_type, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY report_time DESC
            LIMIT 10
            """
        },
    )
    exam_rows = parse_mcp_result(exam_result, all_rows=True)
    if exam_rows:
        for exam_row in exam_rows:
            exam_text = (" ".join([
                exam_row.get("exam_findings", "") or "",
                exam_row.get("exam_conclusion", "") or "",
            ])).lower()

            # Check for additional extranodal sites not already found
            for keyword, site_name in EXTRANODAL_KEYWORDS.items():
                if keyword in exam_text and not is_negated(exam_text, keyword) and not is_non_involvement_context(exam_text, keyword):
                    if site_name not in data["extranodal_sites"]:
                        data["extranodal_sites"].append(site_name)

            # Check kidney/adrenal
            ka_keywords = ["kidney", "renal", "adrenal"]
            ka_positive = any(
                kw in exam_text
                and not is_negated(exam_text, kw)
                and not is_non_involvement_context(exam_text, kw)
                for kw in ka_keywords
            )
            if ka_positive:
                data["kidney_adrenal_involvement"] = True

            # Check stage if not already found
            if data["stage"] is None:
                stage_match = re.search(r'stage\s*(i{1,3}v?|iv|[1-4])', exam_text)
                if stage_match:
                    stage_str = stage_match.group(1)
                    stage_map = {"1": "I", "2": "II", "3": "III", "4": "IV",
                                "i": "I", "ii": "II", "iii": "III", "iv": "IV"}
                    data["stage"] = stage_map.get(stage_str.lower(), stage_str.upper())

            # Check ECOG PS if not already found
            if data["ecog_ps"] is None:
                ecog_match = re.search(r'ecog\s*(ps|performance\s*status)?\s*(\d)', exam_text)
                if ecog_match:
                    data["ecog_ps"] = int(ecog_match.group(2))
                else:
                    if any(phrase in exam_text for phrase in ['bedbound', 'completely disabled', 'totally dependent']):
                        data["ecog_ps"] = 4
                    elif any(phrase in exam_text for phrase in ['confined to bed', 'severely limited', 'largely confined']):
                        data["ecog_ps"] = 3
                    elif any(phrase in exam_text for phrase in [
                        'unable to work', 'ambulatory but unable to work',
                        'limited walking', 'difficulty walking more than a block',
                        'limited activity', 'ambulatory with limitation',
                        'ambulatory with mild limitation', 'slows with exertion',
                        'restricted activity'
                    ]):
                        data["ecog_ps"] = 2
                    elif any(phrase in exam_text for phrase in [
                        'able to carry out', 'restricted in physically strenuous activity',
                        'ambulatory and able to carry out', 'normal activity with effort'
                    ]):
                        data["ecog_ps"] = 1
                    elif any(phrase in exam_text for phrase in ['fully active', 'no restrictions', 'normal activity']):
                        data["ecog_ps"] = 0

    await manager.cleanup()
    return data


def calculate_cns_ipi(patient_data: dict) -> dict:
    """Calculate CNS-IPI score and risk category."""
    score = 0
    components = {}

    # 1. Age >60
    age_over_60 = patient_data["age"] is not None and patient_data["age"] > 60
    components["age_over_60"] = {
        "value": age_over_60,
        "points": 1 if age_over_60 else 0,
        "detail": f"Age {patient_data['age']} years"
    }
    score += components["age_over_60"]["points"]

    # 2. Elevated LDH
    ldh_elevated = patient_data["ldh_elevated"]
    ldh_detail = f"LDH {patient_data['ldh_value']} U/L"
    if patient_data["ldh_upper_limit"]:
        ldh_detail += f" (ULN {patient_data['ldh_upper_limit']} U/L)"
    components["ldh_elevated"] = {
        "value": ldh_elevated,
        "points": 1 if ldh_elevated else 0,
        "detail": ldh_detail
    }
    score += components["ldh_elevated"]["points"]

    # 3. ECOG PS >= 2
    ecog_ge2 = patient_data["ecog_ps"] is not None and patient_data["ecog_ps"] >= 2
    components["ecog_ge_2"] = {
        "value": ecog_ge2,
        "points": 1 if ecog_ge2 else 0,
        "detail": f"ECOG PS {patient_data['ecog_ps'] if patient_data['ecog_ps'] is not None else 'unknown'}"
    }
    score += components["ecog_ge_2"]["points"]

    # 4. Ann Arbor Stage III or IV
    stage_3_or_4 = patient_data["stage"] in ["III", "IV", "3", "4"]
    components["stage_3_or_4"] = {
        "value": stage_3_or_4,
        "points": 1 if stage_3_or_4 else 0,
        "detail": f"Stage {patient_data['stage'] if patient_data['stage'] else 'unknown'}"
    }
    score += components["stage_3_or_4"]["points"]

    # 5. Extranodal involvement >1 site
    extranodal_sites = patient_data["extranodal_sites"]
    extranodal_gt1 = len(extranodal_sites) > 1
    components["extranodal_gt1"] = {
        "value": extranodal_gt1,
        "points": 1 if extranodal_gt1 else 0,
        "detail": f"Extranodal sites: {', '.join(extranodal_sites) if extranodal_sites else 'none identified'} ({len(extranodal_sites)} site(s))"
    }
    score += components["extranodal_gt1"]["points"]

    # 6. Kidney and/or adrenal involvement
    kidney_adrenal = patient_data["kidney_adrenal_involvement"]
    components["kidney_adrenal"] = {
        "value": kidney_adrenal,
        "points": 1 if kidney_adrenal else 0,
        "detail": "Kidney and/or adrenal involvement present" if kidney_adrenal else "No kidney/adrenal involvement"
    }
    score += components["kidney_adrenal"]["points"]

    # Determine risk category and 2-year CNS relapse rate
    if score <= 1:
        risk_category = "Low"
        cns_relapse_risk_2yr = 0.6
    elif score <= 3:
        risk_category = "Intermediate"
        cns_relapse_risk_2yr = 3.4
    else:
        risk_category = "High"
        cns_relapse_risk_2yr = 10.2

    return {
        "score": score,
        "risk_category": risk_category,
        "cns_relapse_risk_2yr_percent": cns_relapse_risk_2yr,
        "components": components,
    }


async def main_async():
    parser = argparse.ArgumentParser(description="CNS-IPI Calculator for DLBCL")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    print("=" * 60)
    print("CNS-IPI Calculator for DLBCL")
    print(f"Patient ID: {patient_id}")
    print("=" * 60)

    # Query patient data
    patient_data = await query_patient_data(patient_id)

    print("\n--- Patient Data ---")
    print(f"Age: {patient_data['age']} years")
    print(f"LDH: {patient_data['ldh_value']} U/L (ULN: {patient_data['ldh_upper_limit']}) => Elevated: {patient_data['ldh_elevated']}")
    print(f"ECOG PS: {patient_data['ecog_ps']}")
    print(f"Stage: {patient_data['stage']}")
    print(f"Extranodal sites: {', '.join(patient_data['extranodal_sites']) if patient_data['extranodal_sites'] else 'none identified'}")
    print(f"Kidney/Adrenal involvement: {patient_data['kidney_adrenal_involvement']}")

    # Calculate CNS-IPI
    result = calculate_cns_ipi(patient_data)

    print("\n--- CNS-IPI Score Components ---")
    for comp_name, comp_data in result["components"].items():
        status = "[+]" if comp_data["points"] == 1 else "[-]"
        print(f"  {status} {comp_name}: {comp_data['detail']} ({comp_data['points']} point{'s' if comp_data['points'] != 1 else ''})")

    print("\n--- Results ---")
    print(f"CNS-IPI Score: {result['score']} out of 6")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Estimated 2-Year CNS Relapse Risk: {result['cns_relapse_risk_2yr_percent']}%")

    print("\n--- Clinical Implications ---")
    if result["risk_category"] == "Low":
        print("Low risk: CNS prophylaxis generally not indicated; routine surveillance sufficient.")
    elif result["risk_category"] == "Intermediate":
        print("Intermediate risk: Consider CNS prophylaxis, especially if additional high-risk features present.")
    else:
        print("High risk: CNS prophylaxis strongly recommended; consider high-dose methotrexate-based systemic prophylaxis or intrathecal therapy.")

    print("\n" + "=" * 60)


def main():
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
