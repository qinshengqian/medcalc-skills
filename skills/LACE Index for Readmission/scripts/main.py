#!/usr/bin/env python3
"""
LACE Index for Readmission Calculator

Predicts 30-day readmission or death risk using:
  L = Length of stay
  A = Acuity of admission (emergent)
  C = Comorbidities (Charlson Comorbidity Index)
  E = ED visits within 6 months
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


# ── Charlson Comorbidity Index condition groups ────────────────────────────
# Each group maps to a single Charlson condition; only the first matching
# keyword in a group is scored, preventing double-counting of synonyms.
# (group_name, keywords, points, overrides_group)
CHARLSON_GROUPS = [
    # 6-point conditions (check first – highest priority)
    ("metastatic", ["metastatic solid tumor", "metastasis", "metastases"], 6, None),
    ("aids", ["aids", "hiv"], 6, None),
    # 3-point conditions
    ("severe_liver", ["moderate or severe liver disease", "cirrhosis", "liver failure"], 3, None),
    # 2-point conditions
    ("hemiplegia", ["hemiplegia", "hemiparesis"], 2, None),
    ("ckd", ["moderate or severe renal disease", "chronic kidney disease", "ckd", "renal failure", "dialysis"], 2, None),
    ("diabetes_complicated", ["diabetes with end-organ damage", "diabetic nephropathy", "diabetic retinopathy"], 2, "diabetes"),
    ("cancer", ["solid tumor without metastasis", "cancer", "carcinoma", "malignancy", "tumor", "neoplasm"], 2, None),
    ("leukemia", ["leukemia"], 2, None),
    ("lymphoma", ["lymphoma"], 2, None),
    # 1-point conditions
    ("mi", ["myocardial infarction", "heart attack"], 1, None),
    ("chf", ["congestive heart failure", "chf", "heart failure"], 1, None),
    ("pvd", ["peripheral vascular disease", "pvd"], 1, None),
    ("cvd", ["cerebrovascular disease", "cvd", "stroke", "tia", "transient ischemic attack"], 1, None),
    ("dementia", ["dementia"], 1, None),
    ("copd", ["chronic obstructive pulmonary disease", "copd"], 1, None),
    ("ctd", ["connective tissue disease", "rheumatoid", "lupus", "sle"], 1, None),
    ("ulcer", ["peptic ulcer disease", "ulcer disease"], 1, None),
    ("mild_liver", ["mild liver disease"], 1, None),
    ("diabetes", ["diabetes"], 1, None),
]


def _word_match(keyword: str, text: str) -> bool:
    """Check if keyword appears as a whole word in text (case-insensitive)."""
    return bool(re.search(r'\b' + re.escape(keyword) + r'\b', text))


def calc_charlson_index(text: str) -> int:
    """Calculate Charlson Comorbidity Index from text using group-based matching."""
    if not text:
        return 0
    text_lower = text.lower()
    total = 0
    matched_groups = set()
    suppressed_groups = set()

    for group_name, keywords, points, overrides_group in CHARLSON_GROUPS:
        if group_name in matched_groups or group_name in suppressed_groups:
            continue
        for kw in keywords:
            if _word_match(kw, text_lower):
                matched_groups.add(group_name)
                total += points
                if overrides_group:
                    suppressed_groups.add(overrides_group)
                break

    return total


def length_of_stay_points(los_days: int) -> int:
    """Return LACE points for length of stay."""
    if los_days == 1:
        return 1
    elif los_days == 2:
        return 2
    elif los_days == 3:
        return 3
    elif 4 <= los_days <= 6:
        return 4
    elif 7 <= los_days <= 13:
        return 5
    elif los_days >= 14:
        return 7
    return 0


def acuity_points(admission_way: str) -> int:
    """Return LACE points for acuity of admission."""
    if admission_way and "emerg" in admission_way.lower():
        return 3
    return 0


def charlson_to_lace_points(charlson_score: int) -> int:
    """Map Charlson Comorbidity Index to LACE C-points."""
    if charlson_score == 0:
        return 0
    elif charlson_score == 1:
        return 1
    elif charlson_score == 2:
        return 2
    elif charlson_score == 3:
        return 3
    else:  # >= 4
        return 5


def ed_visits_points(ed_count: int) -> int:
    """Return LACE points for ED visits in the past 6 months."""
    if ed_count == 0:
        return 0
    elif ed_count == 1:
        return 1
    elif ed_count == 2:
        return 2
    elif ed_count == 3:
        return 3
    else:  # >= 4
        return 4


def risk_category(lace_score: int) -> str:
    """Return risk category based on LACE score."""
    if lace_score >= 10:
        return "high"
    elif lace_score >= 5:
        return "moderate"
    else:
        return "low"


def extract_ed_visits_from_text(text: str) -> int:
    """Extract number of ED visits in the past 6 months from clinical text."""
    if not text:
        return 0
    text_lower = text.lower()
    word_to_num = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
    patterns = [
        r'(\d+)\s*(?:ed|emergency\s*(?:department)?|er)\s*visits?\s*(?:in|within|over)\s*(?:the\s*)?(?:past|last|prior)\s*(?:6|six)\s*months?',
        r'(?:in|within|over)\s*(?:the\s*)?(?:past|last|prior)\s*(?:6|six)\s*months?[;,]?\s*(?:had|with)?\s*(\d+)\s*(?:ed|emergency\s*(?:department)?|er)\s*visits?',
        r'(' + '|'.join(word_to_num.keys()) + r')\s*(?:ed|emergency\s*(?:department)?|er)\s*visits?\s*(?:in|within|over)\s*(?:the\s*)?(?:past|last|prior)\s*(?:6|six)\s*months?',
        r'(?:in|within|over)\s*(?:the\s*)?(?:past|last|prior)\s*(?:6|six)\s*months?[;,]?\s*(?:had|with)?\s*(' + '|'.join(word_to_num.keys()) + r')\s*(?:ed|emergency\s*(?:department)?|er)\s*visits?',
    ]
    for pattern in patterns:
        match = re.search(pattern, text_lower)
        if match:
            num_str = match.group(1) if match.lastindex else match.group(0)
            if num_str.isdigit():
                return int(num_str)
            for word, num in word_to_num.items():
                if word in num_str:
                    return num
    # Pattern: "ED visit within 6 months: N" (number after months with colon/comma)
    post_num_match = re.search(
        r'(?:prior\s+)?(?:ed|emergency\s*(?:department)?|er)\s*visits?\s*'
        r'(?:in|within|over)\s*(?:the\s*)?(?:past|last|prior)?\s*'
        r'(?:6|six)\s*months?\s*[:;,]?\s*(\d+)',
        text_lower
    )
    if post_num_match:
        return int(post_num_match.group(1))
    # Word-number version
    post_word_match = re.search(
        r'(?:prior\s+)?(?:ed|emergency\s*(?:department)?|er)\s*visits?\s*'
        r'(?:in|within|over)\s*(?:the\s*)?(?:past|last|prior)?\s*'
        r'(?:6|six)\s*months?\s*[:;,]?\s*(' + '|'.join(word_to_num.keys()) + r')',
        text_lower
    )
    if post_word_match:
        num_str = post_word_match.group(1)
        for word, num in word_to_num.items():
            if word in num_str:
                return num
    # Look for "ED/ER visits x2" pattern (e.g., "Prior ED visits x2 in last 6 months")
    x_match = re.search(r'(?:ed|emergency|er)\s*visits?\s*x\s*(\d+)', text_lower)
    if x_match:
        return int(x_match.group(1))
    # Fallback phrases
    for phrase_num in [("2 ed visits", 2), ("two ed visits", 2),
                       ("3 ed visits", 3), ("three ed visits", 3),
                       ("1 ed visit", 1), ("one ed visit", 1),
                       ("2 emergency department visits", 2), ("two emergency department visits", 2),
                       ("3 emergency department visits", 3), ("three emergency department visits", 3),
                       ("1 emergency department visit", 1), ("one emergency department visit", 1)]:
        if phrase_num[0] in text_lower:
            return phrase_num[1]
    return 0


def extract_los_from_text(text: str) -> int:
    """Extract length of stay (hospital day) from clinical text."""
    if not text:
        return 0
    text_lower = text.lower()
    # Look for "hospital day X" pattern
    match = re.search(r'hospital\s*day\s*(\d+)', text_lower)
    if match:
        return int(match.group(1))
    # Look for "day X of admission/hospitalization"
    match = re.search(r'day\s*(\d+)\s*(?:of|in)\s*(?:admission|hospitalization|hospital)', text_lower)
    if match:
        return int(match.group(1))
    # Look for "admission X days ago" or "X days ago"
    match = re.search(r'admission\s*(\d+)\s*days?\s*ago', text_lower)
    if match:
        return int(match.group(1))
    match = re.search(r'(\d+)\s*days?\s*ago', text_lower)
    if match:
        return int(match.group(1))
    return 0


def _parse_mcp_result(raw_result):
    """Safely parse MCP tool result into a list of row dicts."""
    try:
        if isinstance(raw_result, str):
            parsed = json.loads(raw_result)
        else:
            parsed = raw_result
        if isinstance(parsed, list) and len(parsed) > 0:
            result = parsed[0].get("result")
            if isinstance(result, list):
                return result
        return []
    except (json.JSONDecodeError, TypeError, IndexError, KeyError):
        return []


async def main(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ── 1. Query visit_inpatient for admission_way and timestamps ────────
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT patient_id, visit_id, admission_time, discharge_time,
                       admission_way, admission_dept_name, visit_type
                FROM visit_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY admission_time DESC;
            """
        }
    )
    visits = _parse_mcp_result(visit_result)

    admission_way = ""
    los_days = 0
    if visits:
        v = visits[0]
        admission_way = v.get("admission_way", "") or ""
        adm_time = v.get("admission_time")
        dis_time = v.get("discharge_time")
        if adm_time and dis_time:
            adm_dt = datetime.fromisoformat(str(adm_time).replace("Z", "+00:00"))
            end_dt = datetime.fromisoformat(str(dis_time).replace("Z", "+00:00"))
            los_days = max(1, (end_dt - adm_dt).days + 1)

    # ── 2. Query admission_record for clinical details ──────────────────
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT patient_id, visit_id, past_medical_history, document_content,
                       chief_complaints, admission_diagnosis, present_illness
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true;
            """
        }
    )
    admissions = _parse_mcp_result(admission_result)

    combined_clinical_text = ""
    if admissions:
        a = admissions[0]
        combined_clinical_text = " ".join(filter(None, [
            a.get("past_medical_history", ""),
            a.get("document_content", ""),
            a.get("chief_complaints", ""),
            a.get("admission_diagnosis", ""),
            a.get("present_illness", ""),
        ]))

    # ── 3. Query diagnostic_record for comorbidities ───────────────────
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT diagnosis_name, diagnosis_class_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true;
            """
        }
    )
    diagnoses = _parse_mcp_result(diag_result)
    diag_text = " ".join([d.get("diagnosis_name", "") for d in diagnoses]) if diagnoses else ""

    # Combine all text sources for Charlson scoring
    all_clinical_text = " ".join([combined_clinical_text, diag_text])

    # ── 4. Query examination_report for additional clinical text ────────
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT medical_history, clinic_diag_name
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true;
            """
        }
    )
    exams = _parse_mcp_result(exam_result)
    if exams:
        exam_text = " ".join(filter(None, [e.get("medical_history", "") for e in exams]))
        all_clinical_text = " ".join([all_clinical_text, exam_text])

    # ── 5. Determine Length of Stay ──────────────────────────────────────
    # Priority: days_in_hospital from vital_signs > computed from timestamps > text extraction
    if los_days == 0:
        # For undischarged patients: use days_in_hospital from vital_signs
        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                    SELECT MAX(days_in_hospital) AS los
                    FROM vital_signs
                    WHERE patient_id = '{patient_id}' AND is_valid = true;
                """
            }
        )
        vs_rows = _parse_mcp_result(vs_result)
        if vs_rows and vs_rows[0].get("los") is not None:
            los_days = int(vs_rows[0]["los"])
        else:
            # Fallback: use latest measure_time - admission_time
            vs_ts_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={
                    "query": f"""
                        SELECT MAX(measure_time) AS latest_measure
                        FROM vital_signs
                        WHERE patient_id = '{patient_id}' AND is_valid = true
                          AND measure_time IS NOT NULL;
                    """
                }
            )
            vs_ts_rows = _parse_mcp_result(vs_ts_result)
            if vs_ts_rows and vs_ts_rows[0].get("latest_measure"):
                latest = datetime.fromisoformat(str(vs_ts_rows[0]["latest_measure"]).replace("Z", "+00:00"))
                if visits:
                    adm_time = visits[0].get("admission_time")
                    if adm_time:
                        adm_dt = datetime.fromisoformat(str(adm_time).replace("Z", "+00:00"))
                        los_days = max(1, (latest - adm_dt).days + 1)

    # Text-extracted LOS as additional fallback
    if los_days == 0:
        text_los = extract_los_from_text(all_clinical_text)
        if text_los > 0:
            los_days = text_los

    if los_days == 0:
        los_days = 1  # Default

    # ── 6. Calculate LACE components ────────────────────────────────────

    # L - Length of Stay
    l_points = length_of_stay_points(los_days)

    # A - Acuity
    a_points = acuity_points(admission_way)

    # C - Charlson Comorbidity Index → LACE points
    charlson = calc_charlson_index(all_clinical_text)
    c_points = charlson_to_lace_points(charlson)

    # E - ED visits in past 6 months (excluding current)
    ed_visits = extract_ed_visits_from_text(all_clinical_text)
    e_points = ed_visits_points(ed_visits)

    # ── 7. Compute total and interpret ──────────────────────────────────
    lace_score = l_points + a_points + c_points + e_points
    category = risk_category(lace_score)

    result = {
        "patient_id": patient_id,
        "lace_score": lace_score,
        "components": {
            "L_length_of_stay_days": los_days,
            "L_points": l_points,
            "A_acuity": admission_way if admission_way else "Unknown",
            "A_points": a_points,
            "C_charlson_index": charlson,
            "C_points": c_points,
            "E_ed_visits_6_months": ed_visits,
            "E_points": e_points,
        },
        "risk_category": category,
        "interpretation": (
            f"LACE = {lace_score} (L={l_points}, A={a_points}, C={c_points}, E={e_points}); "
            f"{category} risk of 30-day readmission."
            + (" High-risk scores (≥10) warrant enhanced discharge planning, "
               "early follow-up, and home services."
               if category == "high" else "")
        ),
    }

    print(json.dumps(result, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="LACE Index for Readmission")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
