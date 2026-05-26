#!/usr/bin/env python3
"""
NCCN-IPI Calculator for Diffuse Large B-Cell Lymphoma

Calculates the National Comprehensive Cancer Network International
Prognostic Index score based on patient EHR data.

Reference: Zhou Z, et al. Blood 2014;123(6):837-842.

Usage:
    python "National Comprehensive Cancer Network International Prognostic Index (NCCN-IPI)/scripts/main.py" --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime

from mymcp.manager import MCPManager


# NCCN-IPI high-risk extranodal sites ONLY (per mdcalc.com / Zhou et al. Blood 2014):
# bone marrow, CNS, liver/GI tract, or lungs
HIGH_RISK_EXTRANODAL_KEYWORDS = {
    "bone marrow": "bone marrow",
    "marrow": "bone marrow",
    "central nervous system": "CNS",
    "cns": "CNS",
    "brain": "CNS",
    "intracranial": "CNS",
    "leptomeningeal": "CNS",
    "liver": "liver/GI tract",
    "hepatic": "liver/GI tract",
    "stomach": "liver/GI tract",
    "gastric": "liver/GI tract",
    "intestinal": "liver/GI tract",
    "intestine": "liver/GI tract",
    "bowel": "liver/GI tract",
    "gastrointestinal": "liver/GI tract",
    "gi tract": "liver/GI tract",
    "colon": "liver/GI tract",
    "duodenal": "liver/GI tract",
    "esophageal": "liver/GI tract",
    "lung": "lung",
    "pulmonary": "lung",
}

# General extranodal keywords for detection (for display purposes)
ALL_EXTRANODAL_KEYWORDS = {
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

NON_INVOLVEMENT_PATTERNS = {
    "kidney": ["renal function", "kidney function", "renal clearance", "creatinine clearance",
               "kidney disease", "renal disease", "renal insufficiency", "kidney failure",
               "renal failure", "ckd", "renal transplant"],
    "renal": ["renal function", "renal clearance", "creatinine clearance", "renal disease",
              "renal insufficiency", "renal failure", "ckd", "renal transplant"],
    "adrenal": ["adrenal function", "adrenal insufficiency", "adrenal crisis",
                "adrenal hyperplasia", "adrenal cortex"],
    "liver": ["liver function", "liver enzymes", "liver disease"],
    "hepatic": ["hepatic function", "hepatic enzymes", "hepatic disease"],
    "stomach": ["stomach pain", "stomach upset", "stomach discomfort"],
    "gastric": ["gastric ulcer", "gastritis", "gastric reflux"],
    "lung": ["lung function", "lung capacity", "lung sound", "lung exam"],
    "pulmonary": ["pulmonary function", "pulmonary embolism", "pulmonary hypertension",
                  "pulmonary edema", "pulmonary fibrosis", "pulmonary artery"],
    "bone": ["bone density", "bone mineral", "bone fracture", "bone mass"],
    "bone marrow": ["bone marrow biopsy", "bone marrow aspirate"],
}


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


def is_negated(text, keyword):
    """Check if a keyword is negated in the surrounding text context."""
    text_lower = text.lower()
    kw_lower = keyword.lower()
    idx = text_lower.find(kw_lower)
    while idx != -1:
        prefix = text_lower[max(0, idx - 40):idx]
        negated = any(neg in prefix for neg in NEGATION_WORDS)
        if not negated:
            return False
        idx = text_lower.find(kw_lower, idx + len(kw_lower))
    return True


def is_non_involvement_context(text, keyword):
    """Check if keyword appears only in non-involvement context."""
    text_lower = text.lower()
    kw_lower = keyword.lower()
    non_involvement_phrases = NON_INVOLVEMENT_PATTERNS.get(kw_lower, [])
    idx = text_lower.find(kw_lower)
    has_involvement_mention = False
    while idx != -1:
        in_non_inv_context = False
        for phrase in non_involvement_phrases:
            if phrase in text_lower:
                phrase_idx = text_lower.find(phrase)
                while phrase_idx != -1:
                    if phrase_idx <= idx < phrase_idx + len(phrase):
                        in_non_inv_context = True
                        break
                    phrase_idx = text_lower.find(phrase, phrase_idx + 1)
        if not in_non_inv_context:
            prefix = text_lower[max(0, idx - 40):idx]
            if not any(neg in prefix for neg in NEGATION_WORDS):
                has_involvement_mention = True
                break
        idx = text_lower.find(kw_lower, idx + len(kw_lower))
    return not has_involvement_mention


async def query_patient_data(patient_id: str) -> dict:
    """Query all necessary patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {
        "age": None,
        "ldh_value": None,
        "ldh_uln": None,
        "ldh_ratio": None,
        "ecog_ps": None,
        "stage": None,
        "extranodal_sites": [],
        "high_risk_extranodal_sites": [],
    }

    # 1. Query patient age
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.birth_date, pi.gender
            FROM patient_information pi
            WHERE pi.patient_id = '{patient_id}'
            LIMIT 1
            """
        },
    )
    age_row = parse_mcp_result(age_result, all_rows=False)
    if age_row:
        if age_row.get("birth_date"):
            birth = datetime.strptime(age_row["birth_date"], "%Y-%m-%d")
            data["age"] = (datetime.now() - birth).days // 365

    # Fallback: check examination_report for patient_age
    if data["age"] is None:
        age_fallback = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_age, patient_age_unit
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                  AND patient_age IS NOT NULL
                  AND is_valid = true
                LIMIT 1
                """
            },
        )
        age_fb_row = parse_mcp_result(age_fallback, all_rows=False)
        if age_fb_row and age_fb_row.get("patient_age"):
            age_val = int(age_fb_row["patient_age"])
            unit = (age_fb_row.get("patient_age_unit") or "").lower()
            if "year" in unit or unit == "":
                data["age"] = age_val

    # 2. Query LDH with reference range
    ldh_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%LDH%'
                   OR test_item_name ILIKE '%lactate dehydrogenase%'
                   OR test_item_name ILIKE '%乳酸脱氢酶%')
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
        uln = ldh_row.get("normal_high")
        if uln is not None:
            try:
                data["ldh_uln"] = float(uln)
            except (ValueError, TypeError):
                data["ldh_uln"] = None
        if data["ldh_value"] and data["ldh_uln"] and data["ldh_uln"] > 0:
            data["ldh_ratio"] = round(data["ldh_value"] / data["ldh_uln"], 2)

    # 3. Query diagnostic records for stage, ECOG PS, and extranodal sites
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND is_valid = true
            ORDER BY diagnosis_time DESC
            """
        },
    )
    diag_rows = parse_mcp_result(diag_result, all_rows=True)
    diag_text = ""
    if diag_rows:
        for row in diag_rows:
            diag_text += " " + (row.get("diagnosis_name", "") or "")
    diag_text_lower = diag_text.lower()

    # Parse Ann Arbor Stage from diagnostic records
    if diag_text_lower:
        stage_match = re.search(r'stage\s*(i{1,3}v?|iv|[1-4])', diag_text_lower)
        if stage_match:
            stage_str = stage_match.group(1)
            stage_map = {"1": "I", "2": "II", "3": "III", "4": "IV",
                        "i": "I", "ii": "II", "iii": "III", "iv": "IV"}
            data["stage"] = stage_map.get(stage_str.lower(), stage_str.upper())

        # Parse ECOG Performance Status from diagnostic records
        ecog_match = re.search(r'(?:ecog|performance\s+status)[^0-9]*([0-4])', diag_text_lower)
        if ecog_match:
            data["ecog_ps"] = int(ecog_match.group(1))

        # Parse all extranodal sites from diagnostic records (for display)
        detected_sites = set()
        for keyword, site_name in ALL_EXTRANODAL_KEYWORDS.items():
            if keyword in diag_text_lower and not is_negated(diag_text_lower, keyword) and not is_non_involvement_context(diag_text_lower, keyword):
                detected_sites.add(site_name)
        data["extranodal_sites"] = list(detected_sites)

        # Parse high-risk NCCN-IPI extranodal sites (for scoring)
        high_risk_sites = set()
        for keyword, site_category in HIGH_RISK_EXTRANODAL_KEYWORDS.items():
            if keyword in diag_text_lower and not is_negated(diag_text_lower, keyword) and not is_non_involvement_context(diag_text_lower, keyword):
                high_risk_sites.add(site_category)
        data["high_risk_extranodal_sites"] = list(high_risk_sites)

    # 4. Query admission records for additional info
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
    if adm_rows:
        combined_text = ""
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
        combined_text_lower = combined_text.lower()

        # Parse stage if not already found
        if data["stage"] is None:
            stage_match = re.search(r'stage\s*(i{1,3}v?|iv|[1-4])', combined_text_lower)
            if stage_match:
                stage_str = stage_match.group(1)
                stage_map = {"1": "I", "2": "II", "3": "III", "4": "IV",
                            "i": "I", "ii": "II", "iii": "III", "iv": "IV"}
                data["stage"] = stage_map.get(stage_str.lower(), stage_str.upper())

        # Parse ECOG PS if not already found
        if data["ecog_ps"] is None:
            ecog_match = re.search(r'(?:ecog|performance\s+status)[^0-9]*([0-4])', combined_text_lower)
            if ecog_match:
                data["ecog_ps"] = int(ecog_match.group(1))

        # Check for additional extranodal sites (all, for display)
        for keyword, site_name in ALL_EXTRANODAL_KEYWORDS.items():
            if keyword in combined_text_lower and not is_negated(combined_text_lower, keyword) and not is_non_involvement_context(combined_text_lower, keyword):
                if site_name not in data["extranodal_sites"]:
                    data["extranodal_sites"].append(site_name)

        # Check for additional high-risk NCCN-IPI extranodal sites (for scoring)
        for keyword, site_category in HIGH_RISK_EXTRANODAL_KEYWORDS.items():
            if keyword in combined_text_lower and not is_negated(combined_text_lower, keyword) and not is_non_involvement_context(combined_text_lower, keyword):
                if site_category not in data["high_risk_extranodal_sites"]:
                    data["high_risk_extranodal_sites"].append(site_category)

    # 5. Query examination reports for additional confirmation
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

            # Check stage if not already found
            if data["stage"] is None:
                stage_match = re.search(r'stage\s*(i{1,3}v?|iv|[1-4])', exam_text)
                if stage_match:
                    stage_str = stage_match.group(1)
                    stage_map = {"1": "I", "2": "II", "3": "III", "4": "IV",
                                "i": "I", "ii": "II", "iii": "III", "iv": "IV"}
                    data["stage"] = stage_map.get(stage_str.lower(), stage_str.upper())

            # Parse ECOG PS if not already found
            if data["ecog_ps"] is None:
                ecog_match = re.search(r'(?:ecog|performance\s+status)[^0-9]*([0-4])', exam_text)
                if ecog_match:
                    data["ecog_ps"] = int(ecog_match.group(1))

            # Check for additional extranodal sites (all, for display)
            for keyword, site_name in ALL_EXTRANODAL_KEYWORDS.items():
                if keyword in exam_text and not is_negated(exam_text, keyword) and not is_non_involvement_context(exam_text, keyword):
                    if site_name not in data["extranodal_sites"]:
                        data["extranodal_sites"].append(site_name)

            # Check for additional high-risk NCCN-IPI extranodal sites (for scoring)
            for keyword, site_category in HIGH_RISK_EXTRANODAL_KEYWORDS.items():
                if keyword in exam_text and not is_negated(exam_text, keyword) and not is_non_involvement_context(exam_text, keyword):
                    if site_category not in data["high_risk_extranodal_sites"]:
                        data["high_risk_extranodal_sites"].append(site_category)

    await manager.cleanup()
    return data


def calculate_nccn_ipi(age, ldh_value, ldh_uln, ecog_ps, stage, extranodal_sites, high_risk_extranodal_sites):
    """
    Calculate NCCN-IPI score.

    Components (per mdcalc.com / Zhou et al. Blood 2014):
      Age: ≤40=0, 41-60=1, 61-75=2, >75=3
      LDH ratio: ≤1×ULN=0, >1-3×ULN=1, >3×ULN=2
      ECOG PS: <2=0, ≥2=1
      Stage: I/II=0, III/IV=1
      Extranodal (>1 high-risk site among bone marrow, CNS, liver/GI tract, lungs): 0 or 1

    Returns: dict with score breakdown, total, risk category, 5-year OS
    """
    components = {}

    # 1. Age score (0-3)
    if age is not None:
        if age <= 40:
            age_score = 0
        elif age <= 60:
            age_score = 1
        elif age <= 75:
            age_score = 2
        else:  # > 75
            age_score = 3
    else:
        age_score = 0
    components["age"] = {
        "value": age,
        "score": age_score,
        "detail": f"Age {age} years → {age_score} point{'s' if age_score != 1 else ''}"
    }

    # 2. LDH score (0-2)
    if ldh_value is not None and ldh_uln is not None and ldh_uln > 0:
        ldh_ratio = ldh_value / ldh_uln
        if ldh_ratio <= 1.0:
            ldh_score = 0
        elif ldh_ratio <= 3.0:
            ldh_score = 1
        else:  # > 3x ULN
            ldh_score = 2
    else:
        ldh_ratio = None
        ldh_score = 0
    ldh_detail = f"LDH {ldh_value} U/L (ULN {ldh_uln} U/L, ratio {round(ldh_ratio, 2) if ldh_ratio else 'N/A'}) → {ldh_score} point{'s' if ldh_score != 1 else ''}"
    components["ldh"] = {
        "value": ldh_value,
        "uln": ldh_uln,
        "ratio": round(ldh_ratio, 2) if ldh_ratio else None,
        "score": ldh_score,
        "detail": ldh_detail,
    }

    # 3. ECOG Performance Status score (0-1)
    if ecog_ps is not None and ecog_ps >= 2:
        ecog_score = 1
    else:
        ecog_score = 0
    components["ecog_ps"] = {
        "value": ecog_ps,
        "score": ecog_score,
        "detail": f"ECOG PS {ecog_ps} → {ecog_score} point{'s' if ecog_score != 1 else ''}"
    }

    # 4. Stage score (0-1)
    if stage in ("III", "IV", "3", "4"):
        stage_score = 1
    else:
        stage_score = 0
    components["stage"] = {
        "value": stage,
        "score": stage_score,
        "detail": f"Stage {stage} → {stage_score} point{'s' if stage_score != 1 else ''}"
    }

    # 5. High-risk extranodal sites score (0-1)
    # Only count NCCN-IPI high-risk sites: bone marrow, CNS, liver/GI tract, lungs
    # Score +1 if MORE THAN 1 high-risk site is involved
    high_risk_count = len(high_risk_extranodal_sites) if high_risk_extranodal_sites else 0
    if high_risk_count > 1:
        extranodal_score = 1
    else:
        extranodal_score = 0
    components["extranodal"] = {
        "all_sites": extranodal_sites,
        "high_risk_sites": high_risk_extranodal_sites,
        "high_risk_count": high_risk_count,
        "score": extranodal_score,
        "detail": f"High-risk extranodal sites (bone marrow/CNS/liver-GI/lung): {', '.join(high_risk_extranodal_sites) if high_risk_extranodal_sites else 'none'} ({high_risk_count} site(s)) → {extranodal_score} point{'s' if extranodal_score != 1 else ''}"
    }

    # Total score
    total_score = age_score + ldh_score + ecog_score + stage_score + extranodal_score

    # Risk category and 5-year OS (Zhou et al. Blood 2014)
    if total_score <= 1:
        risk_category = "Low"
        five_year_os = "96%"
    elif total_score <= 3:
        risk_category = "Low-Intermediate"
        five_year_os = "85%"
    elif total_score <= 5:
        risk_category = "High-Intermediate"
        five_year_os = "69%"
    else:
        risk_category = "High"
        five_year_os = "49%"

    return {
        "components": components,
        "total_score": total_score,
        "risk_category": risk_category,
        "five_year_os": five_year_os,
    }


async def main_async():
    parser = argparse.ArgumentParser(description="NCCN-IPI Calculator for DLBCL")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    print("=" * 60)
    print("NCCN-IPI Calculator for DLBCL")
    print(f"Patient ID: {patient_id}")
    print("=" * 60)

    # Query patient data
    patient_data = await query_patient_data(patient_id)

    print("\n--- Patient Data ---")
    print(f"Age: {patient_data['age']} years")
    print(f"LDH: {patient_data['ldh_value']} U/L (ULN: {patient_data['ldh_uln']})")
    if patient_data.get('ldh_ratio'):
        print(f"LDH/ULN ratio: {patient_data['ldh_ratio']}")
    print(f"ECOG Performance Status: {patient_data['ecog_ps']}")
    print(f"Ann Arbor Stage: {patient_data['stage']}")
    print(f"All Extranodal sites: {', '.join(patient_data['extranodal_sites']) if patient_data['extranodal_sites'] else 'none identified'} ({len(patient_data['extranodal_sites'])} site(s))")
    print(f"High-Risk NCCN-IPI Extranodal sites: {', '.join(patient_data['high_risk_extranodal_sites']) if patient_data['high_risk_extranodal_sites'] else 'none identified'} ({len(patient_data['high_risk_extranodal_sites'])} site(s))")

    # Calculate NCCN-IPI
    result = calculate_nccn_ipi(
        age=patient_data["age"],
        ldh_value=patient_data["ldh_value"],
        ldh_uln=patient_data["ldh_uln"],
        ecog_ps=patient_data["ecog_ps"],
        stage=patient_data["stage"],
        extranodal_sites=patient_data["extranodal_sites"],
        high_risk_extranodal_sites=patient_data["high_risk_extranodal_sites"],
    )

    print("\n--- NCCN-IPI Score Components ---")
    for comp_name, comp_data in result["components"].items():
        status = "[+]" if comp_data["score"] > 0 else "[-]"
        print(f"  {status} {comp_data['detail']}")

    print("\n--- Results ---")
    print(f"Total NCCN-IPI Score: {result['total_score']} out of 8")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Expected 5-Year Overall Survival: {result['five_year_os']}")

    print("\n--- Clinical Implications ---")
    if result["risk_category"] == "Low":
        print("Low risk: Favorable prognosis with R-CHOP chemoimmunotherapy.")
    elif result["risk_category"] == "Low-Intermediate":
        print("Low-intermediate risk: Standard R-CHOP therapy with careful monitoring.")
    elif result["risk_category"] == "High-Intermediate":
        print("High-intermediate risk: Consider enhanced supportive care and close toxicity monitoring; discuss treatment goals.")
    else:
        print("High risk: Significant risk of treatment failure; consider treatment intensity modifications, clinical trials, and parallel goals-of-care discussions.")

    print("\n" + "=" * 60)


def main():
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
