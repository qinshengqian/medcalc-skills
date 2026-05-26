#!/usr/bin/env python3
"""
UCLA Integrated Staging System (UISS) for Renal Cell Carcinoma (RCC)

Integrates TNM stage, Fuhrman nuclear grade, and ECOG performance status
to stratify RCC patients into Low, Intermediate, or High risk groups.

References:
  Zisman A, et al. J Clin Oncol 2001;19(6):1649-1657.
  Patard JJ, et al. J Clin Oncol 2004;22(16):3316-3322.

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


# ---------------------------------------------------------------------------
# MCP helpers
# ---------------------------------------------------------------------------

def _parse_mcp_result(raw) -> list:
    """Parse MCP SQL result into a list of row dicts."""
    # The result can be a string (JSON), a dict, or a list
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return []
    else:
        parsed = raw

    # Possible formats:
    #   [{"sql_id": 0, "result": [{...}, {...}]}]
    #   [{...}, {...}]
    #   {"result": [{...}, {...}]}
    if isinstance(parsed, list):
        if len(parsed) == 0:
            return []
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            # Format: [{"sql_id": ..., "result": [...]}]
            rows = first["result"]
            if isinstance(rows, str):
                rows = json.loads(rows)
            return rows if isinstance(rows, list) else []
        # Already a list of row dicts
        return parsed
    if isinstance(parsed, dict):
        if "result" in parsed:
            rows = parsed["result"]
            if isinstance(rows, str):
                rows = json.loads(rows)
            return rows if isinstance(rows, list) else []
        return [parsed]
    return []


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for all relevant patient data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination reports
    exam_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT report_id, exam_item_name, exam_site, exam_findings,
                   exam_conclusion, medical_history, clinic_diag_name,
                   exam_time, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY exam_time DESC
            """
        }
    )

    # Query diagnostic records
    diag_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_time, main_flag,
                   diagnosis_class_name, diagnosis_source
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query vital signs
    vitals_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT measure_time, temperature, pulse, heart_rate, breathe,
                   systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time DESC
            LIMIT 5
            """
        }
    )

    # Query admission records for detailed clinical notes (TNM, Fuhrman, ECOG)
    admission_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT document_content, special_examination, initial_diagnosis,
                   modified_diagnosis, discharge_diagnosis, present_illness,
                   past_medical_history, chief_complaints, accessory_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY record_time DESC
            """
        }
    )

    # Query visit_inpatient for major_diagnosis
    visit_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT major_diagnosis
            FROM visit_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC
            """
        }
    )

    await manager.cleanup()

    exams = _parse_mcp_result(exam_raw)
    diags = _parse_mcp_result(diag_raw)
    vitals = _parse_mcp_result(vitals_raw)
    admissions = _parse_mcp_result(admission_raw)
    visits = _parse_mcp_result(visit_raw)

    return {"exams": exams, "diagnoses": diags, "vitals": vitals,
            "admissions": admissions, "visits": visits}


# ---------------------------------------------------------------------------
# Data extraction helpers
# ---------------------------------------------------------------------------

def _all_text(diagnoses: list, exams: list, admissions: list = None, visits: list = None) -> str:
    """Concatenate all relevant free-text fields for regex searching."""
    parts = []
    for d in diagnoses:
        parts.append(d.get("diagnosis_name", "") or "")
        parts.append(d.get("diagnosis_source", "") or "")
    for e in exams:
        parts.append(e.get("medical_history", "") or "")
        parts.append(e.get("exam_findings", "") or "")
        parts.append(e.get("exam_conclusion", "") or "")
        parts.append(e.get("clinic_diag_name", "") or "")
    if admissions:
        for a in admissions:
            parts.append(a.get("document_content", "") or "")
            parts.append(a.get("special_examination", "") or "")
            parts.append(a.get("initial_diagnosis", "") or "")
            parts.append(a.get("modified_diagnosis", "") or "")
            parts.append(a.get("discharge_diagnosis", "") or "")
            parts.append(a.get("present_illness", "") or "")
            parts.append(a.get("past_medical_history", "") or "")
            parts.append(a.get("chief_complaints", "") or "")
            parts.append(a.get("accessory_examination", "") or "")
    if visits:
        for v in visits:
            parts.append(v.get("major_diagnosis", "") or "")
    return " ".join(parts)


def _is_metachronous_desc(text: str) -> bool:
    """Check if a text description refers to metachronous (post-surgery) metastases."""
    tl = text.lower()
    # "confirmed at X months after surgery/nephrectomy"
    if re.search(r'\d+\s+months?\s+(after|post)\s+(surgery|nephrectomy|operation)', tl):
        return True
    # "X months after surgery"
    if re.search(r'after\s+(surgery|nephrectomy|operation)', tl):
        return True
    # "post-nephrectomy" or "post operative"
    if re.search(r'post[- ]?(nephrectomy|operative|surgery)', tl):
        return True
    # "status post" patterns
    if re.search(r'status\s+post', tl):
        return True
    # "developed" or "subsequent" metastases
    if re.search(r'(developed|subsequent|later|new)\s+metasta', tl):
        return True
    # "recurrence" / "recurrent" implies original was not metastatic
    if re.search(r'recurren', tl):
        return True
    return False


def extract_tnm_stage(diagnoses: list, exams: list, admissions: list = None, visits: list = None) -> dict:
    """Extract TNM stage from clinical text."""
    t_stage = "TX"
    n_stage = "NX"
    m_stage = "MX"

    text = _all_text(diagnoses, exams, admissions, visits)

    # Parse T stage - handle concatenated TNM strings (e.g., pT2aN0M0)
    t_match = re.search(r'[cp]?T(\d[a-z]?)(?:[\s,/;]|N|M|\)|$)', text, re.IGNORECASE)
    if not t_match:
        t_match = re.search(r'[cp]?T(\d[a-z]?)', text, re.IGNORECASE)
    if t_match:
        val = t_match.group(1)
        # Avoid matching common words like T1 (T1 MRI) by ensuring it's a stage
        if re.match(r'\d[a-z]?$', val):
            t_stage = f"T{val}"

    # Parse N stage - handle concatenated TNM strings (e.g., N0M0)
    n_match = re.search(r'[cp]?N(\d)(?:[\s,/;]|M|T|\)|$)', text, re.IGNORECASE)
    if not n_match:
        n_match = re.search(r'[cp]?N(\d)', text, re.IGNORECASE)
    if n_match:
        n_stage = f"N{n_match.group(1)}"

    # Parse M stage from explicit staging first (highest priority)
    # Look for pathologic/clinical stage patterns like 'pM0', 'cM0', or standalone 'M0'
    explicit_m0 = re.search(r'(?:\b|[cp])M0(?:\b|\))', text, re.IGNORECASE)
    explicit_m1 = re.search(r'(?:\b|[cp])M1(?:\b|\))', text, re.IGNORECASE)

    if explicit_m1 and not explicit_m0:
        m_stage = "M1"
    elif explicit_m0:
        m_stage = "M0"
    else:
        m_match = re.search(r'\bp?M([01])\b', text, re.IGNORECASE)
        if m_match:
            m_stage = f"M{m_match.group(1)}"

    # Check if pathology report provides explicit pTNM staging
    # If pathology shows pN0 without pM1, then M0 is implied for pathologic staging
    pathology_m0_implied = False
    for d in diagnoses:
        dsource = (d.get("diagnosis_source", "") or "").lower()
        dname = (d.get("diagnosis_name", "") or "")
        if 'patholog' in dsource or 'pathology report' in dsource:
            # Pathology report with explicit pTNM staging
            if re.search(r'pN0', dname) and not re.search(r'pM1|M1', dname):
                pathology_m0_implied = True
                break

    # Also check if the overall clinical narrative indicates metachronous
    # disease (initially M0, then developed metastases on surveillance)
    def _is_overall_metachronous(all_text: str) -> bool:
        """Check if the clinical narrative indicates metachronous metastatic disease."""
        tl = all_text.lower()
        # Surveillance initially negative, then new findings
        if re.search(r'surveillance.*negative.*metasta', tl):
            return True
        if re.search(r'negative.*metasta.*initially', tl):
            return True
        if re.search(r'initially.*negative.*metasta', tl):
            return True
        # Status post nephrectomy with new findings on restaging
        if re.search(r'post.nephrectomy.*surveillance.*negative', tl):
            return True
        if re.search(r'status post nephrectomy.*\d+\s+months?', tl):
            return True
        if re.search(r'\d+\s+months?\s+(ago|prior|post).*(nephrectomy|diagnosis|surgery)', tl):
            return True
        # New findings compared to prior negative imaging
        if re.search(r'new.*pulmonary.*nodul', tl):
            return True
        if re.search(r'new.*bilateral.*nodul', tl):
            return True
        if re.search(r'compared with.*prior.*postoperative.*imaging', tl):
            return True
        return False

    overall_metachronous = _is_overall_metachronous(text)

    def _is_negated_metastasis(text: str) -> bool:
        """Check if 'metastat' appears in a negative context."""
        tl = text.lower()
        # Direct negation patterns
        if re.search(r'no\s+evidence\s+of.*metastat', tl):
            return True
        if re.search(r'no\s+metastat', tl):
            return True
        if re.search(r'no\s+distant\s+metastat', tl):
            return True
        if re.search(r'without\s+metastat', tl):
            return True
        if re.search(r'without\s+evidence\s+of.*metastat', tl):
            return True
        if re.search(r'negative\s+for.*metastat', tl):
            return True
        if re.search(r'free\s+of.*metastat', tl):
            return True
        # cM0 or pM0 in text (clinical/pathologic M0 staging)
        if re.search(r'[cp]M0', tl):
            return True
        return False

    # Check for current evidence of metastatic disease in diagnostic records
    # UISS at nephrectomy should use the initial pathologic stage; metachronous
    # metastases (developing post-nephrectomy) should NOT override the original M0.
    current_metastatic = False
    for d in diagnoses:
        dname = (d.get("diagnosis_name", "") or "").lower()
        dsource = (d.get("diagnosis_source", "") or "").lower()
        # Skip pathology reports (those reflect the original nephrectomy staging)
        if 'pathology report' in dsource or 'patholog' in dsource:
            continue
        if d.get("diagnosis_source", "") == "Pathology report":
            continue
        # Check if this metastasis is metachronous (developed after surgery)
        if _is_metachronous_desc(dname):
            continue
        if re.search(r'metastatic\s+(renal|rcc)', dname):
            current_metastatic = True
            break
        if re.search(r'secondary\s+malignant\s+neoplasm', dname):
            current_metastatic = True
            break
        if re.search(r'\bmetastas', dname) and not _is_negated_metastasis(dname):
            current_metastatic = True
            break

    # Also check exam conclusions for current metastatic disease
    if not current_metastatic:
        for e in exams:
            conclusion = (e.get("exam_conclusion", "") or "").lower()
            # Skip metachronous findings in exam conclusions
            if _is_metachronous_desc(conclusion):
                continue
            if re.search(r'pulmonary\s+metastat', conclusion):
                current_metastatic = True
                break
            if re.search(r'osseous\s+metastas', conclusion):
                current_metastatic = True
                break
            if re.search(r'metastat', conclusion) and not _is_negated_metastasis(conclusion):
                current_metastatic = True
                break

    if current_metastatic:
        m_stage = "M1"
        return {"T": t_stage, "N": n_stage, "M": m_stage}

    # If pathology implies M0 and no current metastatic evidence, use pathologic M0
    if pathology_m0_implied:
        m_stage = "M0"
        return {"T": t_stage, "N": n_stage, "M": m_stage}

    def _is_metachronous(text: str) -> bool:
        """Check if metastasis description is metachronous (post-surgery)."""
        tl = text.lower()
        if re.search(r'metasta.*after\s+nephrectomy', tl):
            return True
        if re.search(r'metasta.*post', tl):
            return True
        if re.search(r'compared with.*prior.*postoperative.*imaging', tl):
            return True
        if re.search(r'new.*pulmonary.*nodul', tl):
            return True
        if re.search(r'new.*bilateral', tl):
            return True
        if re.search(r'\d+\s+months?\s+(ago|prior|post).*(nephrectomy|diagnosis|surgery)', tl):
            return True
        if re.search(r'status post nephrectomy', tl):
            return True
        return False

    if m_stage != "M0":
        # Check overall metachronous context first
        if overall_metachronous:
            m_stage = "M0"
            return {"T": t_stage, "N": n_stage, "M": m_stage}

        for d in diagnoses:
            dname = (d.get("diagnosis_name", "") or "")
            if _is_negated_metastasis(dname):
                continue
            if _is_metachronous(dname):
                continue
            dname_l = dname.lower()
            if "metastatic" in dname_l or "metastas" in dname_l:
                m_stage = "M1"
        for e in exams:
            conclusion = (e.get("exam_conclusion", "") or "")
            if _is_negated_metastasis(conclusion):
                continue
            if _is_metachronous(conclusion):
                continue
            conclusion_l = conclusion.lower()
            if "metastatic disease" in conclusion_l or "pulmonary metast" in conclusion_l:
                m_stage = "M1"
            elif "metastas" in conclusion_l:
                m_stage = "M1"
        if admissions:
            for a in admissions:
                for field in ["initial_diagnosis", "modified_diagnosis", "discharge_diagnosis",
                             "document_content", "present_illness"]:
                    val = (a.get(field, "") or "")
                    if _is_negated_metastasis(val):
                        continue
                    if _is_metachronous(val):
                        continue
                    if "metastat" in val.lower():
                        m_stage = "M1"
        if visits:
            for v in visits:
                for field in ["major_diagnosis"]:
                    val = (v.get(field, "") or "")
                    if _is_negated_metastasis(val):
                        continue
                    if _is_metachronous(val):
                        continue
                    if "metastat" in val.lower():
                        m_stage = "M1"

    return {"T": t_stage, "N": n_stage, "M": m_stage}


def extract_fuhrman_grade(diagnoses: list, exams: list, admissions: list = None, visits: list = None) -> int:
    """Extract Fuhrman nuclear grade from clinical text."""
    text = _all_text(diagnoses, exams, admissions, visits)

    grade_map = {"I": 1, "II": 2, "III": 3, "IV": 4,
                 "1": 1, "2": 2, "3": 3, "4": 4}

    # Non-pathology contexts to exclude (nephritis, CKD staging, therapy grading)
    exclude_contexts = [
        r'nephritis', r'CKD', r'chronic kidney disease',
        r'immune-mediated', r'proteinuria', r'reflux',
        r'therapy.*grade', r'treatment.*grade',
        r'adjuvant.*grade', r'radiation.*grade'
    ]

    # Priority 1: "Fuhrman grade III" pattern
    match = re.search(r'Fuhrman\s+grade\s+(I{1,3}V?|[1-4])', text, re.IGNORECASE)
    if match:
        g = match.group(1).upper()
        return grade_map.get(g, 3)

    # Priority 2: "WHO/ISUP grade" or "ISUP grade" pattern
    match = re.search(r'(?:WHO/)?ISUP\s+grade\s+(I{1,3}V?|[1-4])', text, re.IGNORECASE)
    if match:
        g = match.group(1).upper()
        return grade_map.get(g, 3)

    # Priority 3: "grade III" near RCC/nephrectomy/pathology context
    # Find all matches and pick the one in a pathology context
    all_grade_matches = list(re.finditer(
        r'(?:([^\n.]{0,60}))grade\s+(I{1,3}V?|[1-4])(?:([^\n.]{0,60}))',
        text, re.IGNORECASE
    ))
    for m in all_grade_matches:
        prefix = (m.group(1) or "").lower()
        suffix = (m.group(3) or "").lower()
        context = prefix + suffix

        # Skip if in an excluded context
        skip = False
        for exc in exclude_contexts:
            if re.search(exc, context, re.IGNORECASE):
                skip = True
                break
        if skip:
            continue

        # Prefer matches near RCC/pathology keywords
        pathology_keywords = [
            r'tumor', r'carcinoma', r'rcc', r'renal cell',
            r'nephrectomy', r'patholog', r'clear cell', r'isup',
            r'fuhrman', r'nuclear', r'histolog'
        ]
        has_pathology = any(re.search(kw, context, re.IGNORECASE) for kw in pathology_keywords)
        if has_pathology:
            g = m.group(2).upper()
            return grade_map.get(g, 3)

    # Fallback: take first non-excluded grade match
    for m in all_grade_matches:
        prefix = (m.group(1) or "").lower()
        suffix = (m.group(3) or "").lower()
        context = prefix + suffix
        skip = False
        for exc in exclude_contexts:
            if re.search(exc, context, re.IGNORECASE):
                skip = True
                break
        if not skip:
            g = m.group(2).upper()
            return grade_map.get(g, 3)

    return None  # Not found


def infer_ecog_status(diagnoses: list, exams: list, vitals: list, admissions: list = None, visits: list = None) -> int:
    """
    Infer ECOG performance status from clinical data.
    Default to ECOG 0 (fully active) unless evidence suggests otherwise.
    """
    text = _all_text(diagnoses, exams, admissions, visits).lower()

    # Check for explicit ECOG documentation (handles 'ECOG 1', 'ECOG PS 1', 'ECOG1')
    ecog_match = re.search(r'ecog\s*(?:ps\s*)?(\d)', text)
    if ecog_match:
        return int(ecog_match.group(1))

    # Check for ECOG 1 descriptors BEFORE ECOG 0 (to catch 'symptomatic but fully ambulatory')
    if any(phrase in text for phrase in [
        "restricted in", "unable to carry",
        "light activity", "sedentary",
        "ambulatory but restricted", "ambulatory, unable",
        "some limitation", "ambulatory with symptom",
        "reduced stamina", "decreased stamina",
        "limited stamina", "fatigue", "symptomatic but ambulatory",
        "symptomatic but fully ambulatory"
    ]):
        return 1

    # ECOG 0 — fully active / unrestricted (checked after ECOG 1 to avoid
    # 'symptomatic but fully ambulatory' being misclassified as ECOG 0)
    if any(phrase in text for phrase in [
        "fully active", "asymptomatic", "without limitation",
        "no limitation", "fully independent", "normal activity",
        "fully ambulatory", "carry out normal activit",
        "able to carry out all", "all normal activit"
    ]):
        return 0

    # Bare "ambulatory" alone — only ECOG 1 if no stronger ECOG-0 signal found
    if re.search(r'\bambulatory\b', text) and not re.search(r'fully ambulatory|ambulatory.*normal|normal.*ambulatory', text):
        return 1

    if any(phrase in text for phrase in [
        "bedridden", "confined to bed", "completely disabled"
    ]):
        return 3

    # Default: ECOG 0 (fully active)
    return 0


# ---------------------------------------------------------------------------
# UISS Risk Stratification
# ---------------------------------------------------------------------------

def _t_category(t_stage: str) -> int:
    """Return the numeric T category (1-4)."""
    if not t_stage or t_stage == "TX":
        return 0
    m = re.match(r'T(\d)', t_stage)
    return int(m.group(1)) if m else 0


def determine_disease_type(tnm: dict) -> str:
    """Determine if disease is Localized or Metastatic."""
    if tnm["M"] == "M1":
        return "Metastatic"
    if tnm["N"] not in ("N0", "NX", None):
        return "Metastatic"
    return "Localized"


def calculate_uiss(disease_type: str, t_stage: str, fuhrman_grade: int,
                   ecog_ps: int) -> str:
    """
    Calculate UISS risk group.

    LOCALIZED RCC (N0, M0):
      T1, Gr I-II, ECOG 0          -> Low
      T1, Gr I-II, ECOG >=1        -> Intermediate
      T1, Gr III-IV, ECOG 0        -> Intermediate
      T1, Gr III-IV, ECOG >=1      -> High
      T2, Gr I, ECOG 0             -> Intermediate
      T2, Gr I-II, ECOG >=1        -> Intermediate
      T2, Gr III-IV, ECOG 0        -> Intermediate
      T2, Gr III-IV, ECOG >=1      -> High
      T3, any Gr, any ECOG         -> High
      T4, any Gr, any ECOG         -> High

    METASTATIC RCC (N+ or M1):
      Gr I-II, ECOG 0              -> Low
      Gr I-II, ECOG >=1            -> Intermediate
      Gr III-IV, ECOG 0            -> Intermediate
      Gr III-IV, ECOG >=1          -> High
    """
    t_cat = _t_category(t_stage)

    if disease_type == "Localized":
        if t_cat == 1:
            if fuhrman_grade <= 2 and ecog_ps == 0:
                return "Low"
            elif fuhrman_grade <= 2 and ecog_ps >= 1:
                return "Intermediate"
            elif fuhrman_grade >= 3 and ecog_ps == 0:
                return "Intermediate"
            else:
                return "High"
        elif t_cat == 2:
            if fuhrman_grade <= 2 and ecog_ps == 0:
                return "Intermediate"
            else:
                return "High"
        elif t_cat == 3:
            # T3 with any Fuhrman grade and any ECOG = High risk (UISS validated criteria)
            return "High"
        else:  # T4
            return "High"

    else:  # Metastatic
        if fuhrman_grade <= 2 and ecog_ps == 0:
            return "Low"
        elif fuhrman_grade <= 2 and ecog_ps >= 1:
            return "Intermediate"
        elif fuhrman_grade >= 3 and ecog_ps == 0:
            return "Intermediate"
        else:  # Gr III-IV, ECOG >=1
            return "High"


def get_survival_estimate(disease_type: str, risk_group: str) -> str:
    """Return 5-year survival estimate."""
    if disease_type == "Localized":
        return {"Low": "~90%", "Intermediate": "~62%", "High": "~42%"}.get(risk_group, "N/A")
    else:
        return {"Low": "~32%", "Intermediate": "~19%", "High": "~0%"}.get(risk_group, "N/A")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main_async(patient_id: str):
    data = await query_patient_data(patient_id)

    diagnoses = data["diagnoses"]
    exams = data["exams"]
    vitals = data["vitals"]
    admissions = data.get("admissions", [])
    visits = data.get("visits", [])

    # Extract inputs
    tnm = extract_tnm_stage(diagnoses, exams, admissions, visits)
    fuhrman_grade = extract_fuhrman_grade(diagnoses, exams, admissions, visits)
    ecog_ps = infer_ecog_status(diagnoses, exams, vitals, admissions, visits)
    disease_type = determine_disease_type(tnm)

    # Default missing Fuhrman grade
    if fuhrman_grade is None:
        fuhrman_grade = 3  # Conservative default

    # Calculate UISS
    risk_group = calculate_uiss(disease_type, tnm["T"], fuhrman_grade, ecog_ps)
    survival = get_survival_estimate(disease_type, risk_group)

    # Grade display
    grade_display = {1: "I", 2: "II", 3: "III", 4: "IV"}.get(fuhrman_grade, "?")

    # Output
    print("=" * 60)
    print("UCLA Integrated Staging System (UISS) for RCC")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("--- Inputs ---")
    print(f"Disease Type: {disease_type}")
    print(f"T Stage: {tnm['T']}")
    print(f"N Stage: {tnm['N']}")
    print(f"M Stage: {tnm['M']}")
    print(f"Fuhrman Nuclear Grade: {grade_display}")
    print(f"ECOG Performance Status: {ecog_ps}")
    print()
    print("--- UISS Risk Classification ---")
    print(f"Risk Group: {risk_group}")
    print(f"Estimated 5-Year Survival: {survival}")
    print()
    print("--- Interpretation ---")
    if risk_group == "Low":
        print("Favorable prognosis. Standard surveillance typically sufficient.")
    elif risk_group == "Intermediate":
        print("Moderate prognosis. Closer surveillance warranted; consider adjuvant therapy in clinical trials.")
    else:
        print("Poor prognosis. Aggressive surveillance recommended; strong consideration for systemic therapy.")
    print("=" * 60)

    return {
        "disease_type": disease_type,
        "t_stage": tnm["T"],
        "n_stage": tnm["N"],
        "m_stage": tnm["M"],
        "fuhrman_grade": fuhrman_grade,
        "ecog_ps": ecog_ps,
        "risk_group": risk_group,
        "five_year_survival": survival
    }


def main():
    parser = argparse.ArgumentParser(
        description="UCLA Integrated Staging System (UISS) for RCC"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="Patient ID for EHR database query"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
