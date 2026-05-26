#!/usr/bin/env python3
"""
Renal Cell Carcinoma TNM Staging Calculator
AJCC 8th Edition (2017)

Determines the anatomic stage for renal cell carcinoma based on
primary tumor extent (T), regional lymph node involvement (N),
and distant metastasis (M).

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


def parse_mcp_result(raw_result) -> list:
    """Parse the result from MCP manager execute() into a list of dicts."""
    if raw_result is None:
        return []

    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
            return parse_mcp_result(parsed)
        except (json.JSONDecodeError, TypeError):
            return []

    if isinstance(raw_result, dict):
        if "result" in raw_result:
            inner = raw_result["result"]
            if isinstance(inner, list):
                return inner
            return parse_mcp_result(inner)
        return []

    if isinstance(raw_result, list):
        all_rows = []
        for item in raw_result:
            if isinstance(item, dict) and "result" in item and isinstance(item["result"], list):
                all_rows.extend(item["result"])
            elif isinstance(item, dict):
                all_rows.append(item)
            else:
                all_rows.append(item)
        return all_rows

    return []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all relevant patient data from the EHR database."""

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, diagnosis_source, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_seq
            """
        }
    )

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_site, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
            """
        }
    )

    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, special_examination, present_illness,
                   initial_diagnosis, modified_diagnosis, discharge_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY record_time DESC
            """
        }
    )

    diagnoses = parse_mcp_result(diag_result)
    exams = parse_mcp_result(exam_result)
    admissions = parse_mcp_result(admit_result)

    return {"diagnoses": diagnoses, "exams": exams, "admissions": admissions}


def _collect_text(diagnoses: list, exams: list = None, admissions: list = None) -> str:
    """Collect all relevant text from diagnoses, exams, and admissions."""
    all_text = ""
    for diag in diagnoses:
        name = diag.get("diagnosis_name", "")
        source = diag.get("diagnosis_source", "")
        class_name = diag.get("diagnosis_class_name", "")
        all_text += " " + name + " " + source + " " + class_name
    if exams:
        for exam in exams:
            conclusion = exam.get("exam_conclusion", "")
            findings = exam.get("exam_findings", "")
            all_text += " " + conclusion + " " + findings
    if admissions:
        for adm in admissions:
            for field in ["document_content", "special_examination", "present_illness",
                         "initial_diagnosis", "modified_diagnosis", "discharge_diagnosis"]:
                val = adm.get(field, "") or ""
                all_text += " " + val
    return all_text


def determine_t_category(diagnoses: list, admissions: list = None) -> dict:
    """Determine the T category from pathology and diagnostic data.

    AJCC 8th Edition T categories for RCC:
    - T1a: <=4 cm, limited to kidney
    - T1b: >4 cm but <=7 cm, limited to kidney
    - T2a: >7 cm but <=10 cm, limited to kidney
    - T2b: >10 cm, limited to kidney
    - T3a: Renal vein or perinephric/renal sinus fat invasion (not beyond Gerota fascia)
    - T3b: IVC below diaphragm
    - T3c: IVC above diaphragm or IVC wall invasion
    - T4: Beyond Gerota fascia / ipsilateral adrenal gland invasion
    """
    details = {
        "t_category": "TX",
        "tumor_size_cm": None,
        "renal_vein_invasion": False,
        "ivc_invasion": False,
        "perinephric_fat_invasion": False,
        "renal_sinus_invasion": False,
        "beyond_gerota_fascia": False,
        "adrenal_invasion": False,
        "reasoning": []
    }

    all_text = _collect_text(diagnoses, admissions=admissions)

    all_text_lower = all_text.lower()

    # First: Check for explicit pT designation in any diagnosis text
    pt_match = re.search(r'p?t([1234][a-c]?)', all_text_lower)
    if pt_match:
        t_val = pt_match.group(1)
        details["t_category"] = f"T{t_val}"
        details["reasoning"].append(f"Explicit pT designation found: pT{t_val}")

    # Extract tumor size
    size_match = re.search(r'(\d+\.?\d*)\s*cm', all_text)
    if size_match:
        details["tumor_size_cm"] = float(size_match.group(1))

    # Helper: check if a keyword is negated in the text
    def is_negated_t(text, keyword):
        """Check if a keyword is preceded by a negation within a window."""
        negation_terms = ['no ', 'without ', 'not ', 'negative for ', 'absent ', 'no evidence of ',
                          'free of ', 'does not ']
        idx = text.find(keyword)
        while idx != -1:
            prefix = text[max(0, idx - 50):idx]
            for neg in negation_terms:
                if neg in prefix:
                    return True
            idx = text.find(keyword, idx + 1)
        return False

    # Check invasion patterns (with negation handling)
    if any(kw in all_text_lower for kw in ['renal vein']):
        # Only flag if not negated
        for kw in ['renal vein']:
            if kw in all_text_lower and not is_negated_t(all_text_lower, kw):
                details["renal_vein_invasion"] = True
                break
    if any(kw in all_text_lower for kw in ['ivc', 'inferior vena cava']):
        for kw in ['ivc', 'inferior vena cava']:
            if kw in all_text_lower and not is_negated_t(all_text_lower, kw):
                details["ivc_invasion"] = True
                break
    if any(kw in all_text_lower for kw in ['perinephric fat', 'perirenal fat', 'perinephric']):
        for kw in ['perinephric fat', 'perirenal fat', 'perinephric']:
            if kw in all_text_lower and not is_negated_t(all_text_lower, kw):
                details["perinephric_fat_invasion"] = True
                break
    if any(kw in all_text_lower for kw in ['renal sinus']):
        for kw in ['renal sinus']:
            if kw in all_text_lower and not is_negated_t(all_text_lower, kw):
                details["renal_sinus_invasion"] = True
                break
    beyond_gerota_keywords = ['beyond gerota', 'beyond gerota\'s fascia', 'beyond gerota fascia']
    if any(kw in all_text_lower for kw in beyond_gerota_keywords):
        for kw in beyond_gerota_keywords:
            if kw in all_text_lower and not is_negated_t(all_text_lower, kw):
                details["beyond_gerota_fascia"] = True
                break
    if any(kw in all_text_lower for kw in ['adrenal', 'adrenal gland']):
        for kw in ['adrenal invasion', 'adrenal gland invasion', 'involves adrenal', 'involving adrenal']:
            if kw in all_text_lower and not is_negated_t(all_text_lower, kw):
                details["adrenal_invasion"] = True
                break

    # If no explicit pT found, infer from findings
    if details["t_category"] == "TX":
        if details["beyond_gerota_fascia"] or details["adrenal_invasion"]:
            details["t_category"] = "T4"
            details["reasoning"].append("T4: Invasion beyond Gerota fascia or adrenal gland")
        elif details["ivc_invasion"]:
            details["t_category"] = "T3b"
            details["reasoning"].append("T3b: IVC invasion below diaphragm")
        elif details["renal_vein_invasion"] or details["perinephric_fat_invasion"] or details["renal_sinus_invasion"]:
            details["t_category"] = "T3a"
            reasons = []
            if details["renal_vein_invasion"]:
                reasons.append("renal vein invasion")
            if details["perinephric_fat_invasion"]:
                reasons.append("perinephric fat invasion")
            if details["renal_sinus_invasion"]:
                reasons.append("renal sinus invasion")
            details["reasoning"].append(f"T3a: {' and '.join(reasons)}")
        elif details["tumor_size_cm"] is not None:
            size = details["tumor_size_cm"]
            if size <= 4:
                details["t_category"] = "T1a"
            elif size <= 7:
                details["t_category"] = "T1b"
            elif size <= 10:
                details["t_category"] = "T2a"
            else:
                details["t_category"] = "T2b"
            details["reasoning"].append(f"{details['t_category']}: Tumor {size} cm, limited to kidney")

    return details


def determine_n_category(diagnoses: list, admissions: list = None) -> dict:
    """Determine the N category from pathology and diagnostic data.

    - N0: No regional lymph node metastasis
    - N1: Metastasis in regional lymph node(s)
    """
    details = {
        "n_category": "NX",
        "reasoning": []
    }

    all_text = _collect_text(diagnoses, admissions=admissions)

    all_text_lower = all_text.lower()

    # First: Check for explicit pN designation in any text
    pn_match = re.search(r'p?n([01])', all_text_lower)
    if pn_match:
        n_val = pn_match.group(1)
        details["n_category"] = f"N{n_val}"
        details["reasoning"].append(f"Explicit pN designation found: pN{n_val}")
        return details

    # Check for lymph node involvement keywords
    if any(term in all_text_lower for term in ["lymph node metastasis", "nodal metastasis",
                                                "positive lymph nodes", "positive nodes"]):
        details["n_category"] = "N1"
        details["reasoning"].append("N1: Evidence of regional lymph node metastasis")
    elif any(term in all_text_lower for term in ["nodes negative", "lymph nodes negative",
                                                  "no lymph node", "no nodal",
                                                  "pN0"]):
        details["n_category"] = "N0"
        details["reasoning"].append("N0: No regional lymph node metastasis identified")
    elif re.search(r'0/\d+\s*nodes?', all_text_lower):
        details["n_category"] = "N0"
        details["reasoning"].append("N0: 0 positive nodes on pathology")
    else:
        details["reasoning"].append("NX: Regional lymph nodes cannot be assessed from available data")

    return details


def determine_m_category(diagnoses: list, exams: list, admissions: list = None) -> dict:
    """Determine the M category from diagnostic and imaging data.

    - M0: No distant metastasis
    - M1: Distant metastasis present

    Important: For pathologic staging, only metastases present at the time of
    initial diagnosis/surgery should be considered. Metastases that develop
    later (recurrence) should NOT change the initial pathologic M category.
    """
    details = {
        "m_category": "M0",
        "distant_met_sites": [],
        "reasoning": []
    }

    all_text = _collect_text(diagnoses, exams=exams, admissions=admissions)

    all_text_lower = all_text.lower()

    # Helper: check if a keyword phrase is negated in the text
    def is_negated(text, keyword):
        """Check if a keyword is preceded by a negation within the same sentence/clause."""
        negation_terms = ['no ', 'without ', 'not ', 'negative for ', 'absent ', 'no evidence of ',
                          'cleared of ', 'free of ', 'denies ']
        # Sentence/clause delimiters
        delimiters = ['. ', '; ', '.\n', ';\n']
        idx = text.find(keyword)
        while idx != -1:
            # Find the start of the current sentence/clause
            sentence_start = 0
            for delim in delimiters:
                last_delim = text.rfind(delim, 0, idx)
                if last_delim != -1:
                    sentence_start = max(sentence_start, last_delim + len(delim))
            # Look at the preceding text within the same sentence only
            prefix = text[sentence_start:idx]
            for neg in negation_terms:
                if neg in prefix:
                    # Found a negation in the same sentence - check the next occurrence
                    break
            else:
                # No negation found in this sentence for this occurrence
                return False
            idx = text.find(keyword, idx + 1)
        # All occurrences are negated
        return True

    # Helper: check if a metastasis mention is a late recurrence (not at initial staging)
    def is_late_recurrence(text, keyword):
        """Check if a metastasis keyword appears in context indicating it occurred
        after initial surgery/diagnosis (i.e., a recurrence, not present at staging)."""
        idx = text.find(keyword)
        while idx != -1:
            # Look at surrounding context (~120 chars before and after)
            start = max(0, idx - 120)
            end = min(len(text), idx + len(keyword) + 120)
            context = text[start:end]
            # Patterns indicating recurrence rather than initial presentation
            # Note: ambiguous patterns like 'postoperat', 'after nephrect', 'after surg'
            # are excluded because they commonly appear in postoperative staging reports
            # for synchronous metastases (which should be counted as M1).
            recurrence_patterns = [
                r'months after', r'years after', r'weeks after',
                r'recurren', r'relapse', r'developed',
                r'at \d+\s*months? (after|post)', r'at \d+\s*years? (after|post)',
                r'confirmed at \d+\s*months?', r'subsequent (development|onset|finding)',
                r'new (metast|lesion|nodule) (developed|appeared|noted)',
                r'follow.up imaging', r'follow.up clinical', r'follow.up assessment',
                r'follow.up/clinical', r'follow.up\\?/clinical'
            ]
            for pattern in recurrence_patterns:
                if re.search(pattern, context):
                    return True
            idx = text.find(keyword, idx + 1)
        return False

    # Check for explicit M0 or no-distant-metastasis in imaging (preoperative CT)
    imaging_no_mets = False
    if exams:
        for exam in exams:
            conclusion = (exam.get("exam_conclusion", "") or "").lower()
            findings = (exam.get("exam_findings", "") or "").lower()
            exam_text = conclusion + " " + findings
            if any(kw in exam_text for kw in ['no distant metastasis', 'no distant metastatic',
                                               'no metastatic disease', 'no evidence of distant',
                                               'no evidence of metast',
                                               'no evidence of thoracic metastases',
                                               'no thoracic metastases']):
                imaging_no_mets = True
                break

    # Check for explicit M0 designation in formal staging/pathology context
    # Only consider M0 from formal staging sources (pathology report, discharge diagnosis),
    # not from follow-up sources
    m0_explicit = False
    m0_from_staging = False
    for diag in diagnoses:
        name = (diag.get("diagnosis_name", "") or "").lower()
        source = (diag.get("diagnosis_source", "") or "").lower()
        class_name = (diag.get("diagnosis_class_name", "") or "").lower()
        # Check formal staging sources
        is_formal_staging = any(s in source for s in ['pathology report', 'pathology', 'surgical pathology']) or \
                            any(c in class_name for c in ['staging', 'pathology final diagnosis'])
        if re.search(r'\bm0\b', name) and is_formal_staging:
            m0_explicit = True
            m0_from_staging = True
            break
    # Also check admission records for M0 in discharge/modified diagnosis
    if not m0_from_staging and admissions:
        for adm in admissions:
            for field in ['discharge_diagnosis', 'modified_diagnosis', 'initial_diagnosis']:
                val = (adm.get(field, "") or "").lower()
                if re.search(r'\bm0\b', val):
                    m0_explicit = True
                    m0_from_staging = True
                    break
            if m0_from_staging:
                break
    if not m0_explicit:
        m0_explicit = bool(re.search(r'\bm0\b', all_text_lower))

    # Check for explicit M1 designation in pathology/diagnosis (at initial staging)
    m1_explicit = False
    m1_from_staging = False
    for diag in diagnoses:
        name = (diag.get("diagnosis_name", "") or "").lower()
        source = (diag.get("diagnosis_source", "") or "").lower()
        class_name = (diag.get("diagnosis_class_name", "") or "").lower()
        is_formal_staging = any(s in source for s in ['pathology report', 'pathology', 'surgical pathology']) or \
                            any(c in class_name for c in ['staging', 'pathology final diagnosis'])
        if re.search(r'\bm1\b', name) and is_formal_staging:
            m1_explicit = True
            m1_from_staging = True
            break
    if not m1_from_staging and admissions:
        for adm in admissions:
            for field in ['discharge_diagnosis', 'modified_diagnosis', 'initial_diagnosis']:
                val = (adm.get(field, "") or "").lower()
                if re.search(r'\bm1\b', val):
                    m1_explicit = True
                    m1_from_staging = True
                    break
            if m1_from_staging:
                break
    if not m1_explicit:
        m1_explicit = bool(re.search(r'\bm1\b', all_text_lower))

    # Helper: check if a metastasis mention is from a follow-up source (not at initial staging)
    def is_followup_diagnosis(diagnoses_list, keyword):
        """Check if a metastasis keyword appears in a follow-up diagnosis source."""
        for diag in diagnoses_list:
            name = (diag.get("diagnosis_name", "") or "").lower()
            source = (diag.get("diagnosis_source", "") or "").lower()
            class_name = (diag.get("diagnosis_class_name", "") or "").lower()
            if keyword in name:
                followup_indicators = ['follow-up', 'followup', 'follow up', 'surveillance',
                                       'recurrence', 'repeat', 'subsequent']
                if any(ind in source for ind in followup_indicators) or \
                   any(ind in class_name for ind in followup_indicators):
                    return True
        return False

    # Check for distant metastasis keywords (with negation, recurrence, and follow-up handling)
    metastatic_sites = []

    # Definitive lung metastasis keywords (always indicate M1 if not negated)
    lung_definitive_keywords = ['pulmonary metastasis', 'pulmonary metastases', 'pulmonary metastatic',
                                'lung metastasis', 'lung metastases', 'metastatic to lung',
                                'metastatic pulmonary nodule', 'metastatic pulmonary nodules',
                                'metastatic lung nodule', 'metastatic lung nodules']
    # Indeterminate lung keywords (require confirmation; not sufficient alone for M1)
    lung_indeterminate_keywords = ['pulmonary nodule', 'pulmonary nodules']

    lung_met_confirmed = False
    # First check definitive keywords
    if any(kw in all_text_lower for kw in lung_definitive_keywords):
        for kw in lung_definitive_keywords:
            if kw in all_text_lower and not is_negated(all_text_lower, kw):
                if is_late_recurrence(all_text_lower, kw):
                    details["reasoning"].append(
                        f"Note: '{kw}' found but appears to be a late recurrence (after surgery), "
                        f"not present at initial pathologic staging — not counted for M category"
                    )
                elif is_followup_diagnosis(diagnoses, kw):
                    details["reasoning"].append(
                        f"Note: '{kw}' found in a follow-up/surveillance diagnosis — "
                        f"this represents disease progression after initial staging, "
                        f"not present at initial pathologic staging — not counted for M category"
                    )
                else:
                    metastatic_sites.append("lung")
                    lung_met_confirmed = True
                break

    # Then check indeterminate keywords — only classify as M1 if NOT described as indeterminate
    if not lung_met_confirmed and any(kw in all_text_lower for kw in lung_indeterminate_keywords):
        for kw in lung_indeterminate_keywords:
            if kw in all_text_lower and not is_negated(all_text_lower, kw):
                # Check if these nodules are described as indeterminate in context
                # Search for 'indeterminate' near the pulmonary nodule mention
                idx = all_text_lower.find(kw)
                is_indeterminate = False
                while idx != -1:
                    # Look in surrounding context (300 chars before and after)
                    start = max(0, idx - 300)
                    end = min(len(all_text_lower), idx + len(kw) + 300)
                    context = all_text_lower[start:end]
                    if 'indeterminate' in context:
                        is_indeterminate = True
                        break
                    idx = all_text_lower.find(kw, idx + 1)

                if is_indeterminate:
                    details["reasoning"].append(
                        f"Note: '{kw}' found but described as 'indeterminate' — "
                        f"cannot confirm metastatic disease; not counted as M1. "
                        f"Short-interval follow-up recommended to assess stability."
                    )
                elif is_late_recurrence(all_text_lower, kw):
                    details["reasoning"].append(
                        f"Note: '{kw}' found but appears to be a late recurrence, "
                        f"not present at initial pathologic staging — not counted for M category"
                    )
                elif is_followup_diagnosis(diagnoses, kw):
                    details["reasoning"].append(
                        f"Note: '{kw}' found in a follow-up/surveillance diagnosis — "
                        f"not counted for M category"
                    )
                else:
                    metastatic_sites.append("lung")
                break

    liver_keywords = ['hepatic metastasis', 'hepatic metastases', 'liver metastasis', 'liver metastases', 'liver lesion']
    if any(kw in all_text_lower for kw in liver_keywords):
        for kw in liver_keywords:
            if kw in all_text_lower and not is_negated(all_text_lower, kw):
                if is_late_recurrence(all_text_lower, kw):
                    details["reasoning"].append(
                        f"Note: '{kw}' found but appears to be a late recurrence, "
                        f"not present at initial pathologic staging — not counted for M category"
                    )
                elif is_followup_diagnosis(diagnoses, kw):
                    details["reasoning"].append(
                        f"Note: '{kw}' found in a follow-up/surveillance diagnosis — "
                        f"not counted for M category"
                    )
                else:
                    metastatic_sites.append("liver")
                break

    bone_keywords = ['bone metastasis', 'bone metastases', 'osseous metastasis', 'osseous metastases', 'bone lesion']
    if any(kw in all_text_lower for kw in bone_keywords):
        for kw in bone_keywords:
            if kw in all_text_lower and not is_negated(all_text_lower, kw):
                if is_late_recurrence(all_text_lower, kw):
                    details["reasoning"].append(
                        f"Note: '{kw}' found but appears to be a late recurrence, "
                        f"not present at initial pathologic staging — not counted for M category"
                    )
                elif is_followup_diagnosis(diagnoses, kw):
                    details["reasoning"].append(
                        f"Note: '{kw}' found in a follow-up/surveillance diagnosis — "
                        f"not counted for M category"
                    )
                else:
                    metastatic_sites.append("bone")
                break

    brain_keywords = ['brain metastasis', 'brain metastases', 'cerebral metastasis', 'cerebral metastases']
    if any(kw in all_text_lower for kw in brain_keywords):
        for kw in brain_keywords:
            if kw in all_text_lower and not is_negated(all_text_lower, kw):
                if is_late_recurrence(all_text_lower, kw):
                    details["reasoning"].append(
                        f"Note: '{kw}' found but appears to be a late recurrence, "
                        f"not present at initial pathologic staging — not counted for M category"
                    )
                elif is_followup_diagnosis(diagnoses, kw):
                    details["reasoning"].append(
                        f"Note: '{kw}' found in a follow-up/surveillance diagnosis — "
                        f"not counted for M category"
                    )
                else:
                    metastatic_sites.append("brain")
                break

    # Determine M category
    # Priority: formal staging M0/M1 > metastatic sites from initial presentation > imaging
    if m1_from_staging:
        # Explicit M1 in formal pathology/staging at initial staging
        details["m_category"] = "M1"
        details["distant_met_sites"] = metastatic_sites if metastatic_sites else ["unspecified"]
        details["reasoning"].append(f"M1: Explicit M1 designation found in formal staging records")
    elif m0_from_staging:
        # Explicit M0 in formal pathology/staging — takes priority over follow-up findings
        details["m_category"] = "M0"
        details["reasoning"].append("M0: Explicit M0 designation found in formal staging/pathology records")
    elif metastatic_sites:
        details["m_category"] = "M1"
        details["distant_met_sites"] = metastatic_sites
        details["reasoning"].append(f"M1: Distant metastasis identified at initial staging in: {', '.join(metastatic_sites)}")
    elif imaging_no_mets:
        details["m_category"] = "M0"
        details["reasoning"].append("M0: Preoperative imaging confirms no distant metastatic disease")
    elif m0_explicit:
        details["m_category"] = "M0"
        details["reasoning"].append("M0: Explicit M0 designation found in records")
    elif any(kw in all_text_lower for kw in ['no distant metastasis', 'no evidence of distant',
                                              'no metastatic']):
        details["m_category"] = "M0"
        details["reasoning"].append("M0: No evidence of distant metastasis")
    else:
        details["m_category"] = "M0"
        details["reasoning"].append("M0: No evidence of distant metastasis on available imaging")

    return details


def calculate_anatomic_stage(t: str, n: str, m: str) -> dict:
    """Calculate the overall anatomic stage per AJCC 8th Edition.

    Stage I:   T1, N0, M0
    Stage II:  T2, N0, M0
    Stage III: T1-2, N1, M0  OR  T3, N0-1, M0
    Stage IV:  T4, Any N, M0  OR  Any T, Any N, M1
    """
    result = {
        "anatomic_stage": "Unknown",
        "reasoning": []
    }

    # Extract base T category (e.g., T3a -> T3)
    t_base = re.match(r'T(\d)', t)
    t_num = int(t_base.group(1)) if t_base else 0

    # M1 always means Stage IV
    if m == "M1":
        result["anatomic_stage"] = "IV"
        result["reasoning"].append(f"Stage IV: {t}, {n}, M1")
        return result

    # M0 cases
    if m == "M0":
        if t_num == 1 and n == "N0":
            result["anatomic_stage"] = "I"
            result["reasoning"].append(f"Stage I: {t}, N0, M0")
        elif t_num == 2 and n == "N0":
            result["anatomic_stage"] = "II"
            result["reasoning"].append(f"Stage II: {t}, N0, M0")
        elif t_num <= 2 and n == "N1":
            result["anatomic_stage"] = "III"
            result["reasoning"].append(f"Stage III: {t}, N1, M0")
        elif t_num == 3 and n in ["N0", "N1"]:
            result["anatomic_stage"] = "III"
            result["reasoning"].append(f"Stage III: {t}, {n}, M0")
        elif t_num == 4:
            result["anatomic_stage"] = "IV"
            result["reasoning"].append(f"Stage IV: T4, {n}, M0")

    return result


async def main_async():
    parser = argparse.ArgumentParser(
        description="Renal Cell Carcinoma TNM Staging (AJCC 8th Edition, 2017)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await query_patient_data(args.patient_id, manager)

        t_result = determine_t_category(data["diagnoses"], data.get("admissions"))
        n_result = determine_n_category(data["diagnoses"], data.get("admissions"))
        m_result = determine_m_category(data["diagnoses"], data["exams"], data.get("admissions"))
        stage_result = calculate_anatomic_stage(
            t_result["t_category"], n_result["n_category"], m_result["m_category"]
        )

        print("=" * 60)
        print("RENAL CELL CARCINOMA TNM STAGING")
        print("AJCC 8th Edition (2017)")
        print("=" * 60)
        print(f"\nPatient ID: {args.patient_id}")

        print(f"\n--- T Category: {t_result['t_category']} ---")
        for r in t_result['reasoning']:
            print(f"  * {r}")
        print(f"  Tumor size: {t_result['tumor_size_cm']} cm")
        print(f"  Renal vein invasion: {t_result['renal_vein_invasion']}")
        print(f"  IVC invasion: {t_result['ivc_invasion']}")
        print(f"  Perinephric fat invasion: {t_result['perinephric_fat_invasion']}")
        print(f"  Renal sinus invasion: {t_result['renal_sinus_invasion']}")
        print(f"  Beyond Gerota fascia: {t_result['beyond_gerota_fascia']}")
        print(f"  Adrenal invasion: {t_result['adrenal_invasion']}")

        print(f"\n--- N Category: {n_result['n_category']} ---")
        for r in n_result['reasoning']:
            print(f"  * {r}")

        print(f"\n--- M Category: {m_result['m_category']} ---")
        for r in m_result['reasoning']:
            print(f"  * {r}")
        if m_result['distant_met_sites']:
            print(f"  Metastatic sites: {', '.join(m_result['distant_met_sites'])}")

        print(f"\n--- Anatomic Stage: {stage_result['anatomic_stage']} ---")
        for r in stage_result['reasoning']:
            print(f"  * {r}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main_async())
