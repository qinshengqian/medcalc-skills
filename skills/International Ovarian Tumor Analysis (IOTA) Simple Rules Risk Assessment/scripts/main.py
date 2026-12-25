#!/usr/bin/env python3
"""
International Ovarian Tumor Analysis (IOTA) Simple Rules Risk Assessment

Classifies adnexal masses as Benign, Malignant, or Inconclusive based on
ultrasound features (B-features and M-features).
"""

import argparse
import asyncio
import json
import os
import re

from mymcp.manager import MCPManager


async def query_all_exams(manager: MCPManager, patient_id: str) -> list:
    """Query all examination_report records for a patient."""
    sql = f"""
        SELECT report_id, exam_type, exam_site, exam_item_name, exam_method,
               exam_findings, exam_conclusion, intact_exam_report, summary_note
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        ORDER BY exam_time DESC
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    # Result comes as JSON string in result field
    if isinstance(result, dict):
        raw = result.get("result", "[]")
        if isinstance(raw, str):
            parsed = json.loads(raw)
        else:
            parsed = raw
        # The SQL executor wraps results in a list with sql_id and result
        if isinstance(parsed, list) and len(parsed) > 0:
            if isinstance(parsed[0], dict) and "result" in parsed[0]:
                return parsed[0]["result"]
            return parsed
        return []
    elif isinstance(result, str):
        parsed = json.loads(result)
        if isinstance(parsed, list) and len(parsed) > 0:
            if isinstance(parsed[0], dict) and "result" in parsed[0]:
                return parsed[0]["result"]
            return parsed
        return []
    return []


def filter_ultrasound_exams(exam_records: list) -> list:
    """Filter examination records to find ultrasound exams related to adnexal/ovarian masses."""
    ultrasound_exams = []
    for rec in exam_records:
        exam_type = (rec.get("exam_type") or "").lower()
        exam_item = (rec.get("exam_item_name") or "").lower()
        exam_method = (rec.get("exam_method") or "").lower()
        exam_site = (rec.get("exam_site") or "").lower()
        findings = (rec.get("exam_findings") or "").lower()

        # Check if this is an ultrasound exam
        is_ultrasound = any([
            "ultrasound" in exam_type,
            "ultrasound" in exam_item,
            "sonography" in exam_item,
            "sonography" in exam_method,
            "ultrasound" in exam_method,
        ])

        # Check if related to pelvis/adnexa/ovary
        is_relevant_site = any([
            "pelvis" in exam_site,
            "adnexa" in exam_site,
            "ovarian" in exam_site,
            "ovary" in exam_site,
            "adnexa" in findings,
            "ovarian" in findings,
            "ovary" in findings,
        ])

        if is_ultrasound and is_relevant_site:
            ultrasound_exams.append(rec)

    return ultrasound_exams


def extract_iota_features(exam_records: list) -> dict:
    """
    Extract IOTA Simple Rules B-features and M-features from ultrasound
    examination findings text.

    B-features (benign):
      B1: Unilocular cyst
      B2: Solid components present but <7 mm
      B3: Acoustic shadows present
      B4: Smooth multilocular tumor with largest diameter <100 mm
      B5: No blood flow (color score 1)

    M-features (malignant):
      M1: Irregular solid tumor
      M2: Ascites present
      M3: At least 4 papillary structures
      M4: Irregular multilocular solid tumor with largest diameter >=100 mm
      M5: Very strong blood flow (color score 4)
    """
    # Combine all text fields for analysis
    text = ""
    for rec in exam_records:
        for key in ["exam_findings", "intact_exam_report", "exam_conclusion", "summary_note"]:
            val = rec.get(key, "") or ""
            text += " " + val
    text = text.lower()

    features = {
        # B-features
        "B1": False,  # unilocular cyst
        "B2": False,  # solid components < 7 mm
        "B3": False,  # acoustic shadows
        "B4": False,  # smooth multilocular tumor < 100 mm
        "B5": False,  # no blood flow (color score 1)
        # M-features
        "M1": False,  # irregular solid tumor
        "M2": False,  # ascites
        "M3": False,  # at least 4 papillary structures
        "M4": False,  # irregular multilocular solid tumor >= 100 mm
        "M5": False,  # very strong blood flow (color score 4)
    }

    # --- B1: Unilocular cyst ---
    if re.search(r'unilocular', text) and not re.search(r'multilocular', text):
        features["B1"] = True

    # --- B2: Solid components present but <7 mm ---
    if re.search(r'solid', text) and re.search(r'<\s*7\s*mm', text):
        features["B2"] = True

    # --- B3: Acoustic shadows ---
    if re.search(r'acoustic\s+shadow', text) and not re.search(r'no\s+acoustic\s+shadow', text):
        features["B3"] = True

    # --- B4: Smooth multilocular tumor <100 mm ---
    # "smooth multilocular" may appear as adjacent words or separated
    # (e.g., "multilocular ... with smooth walls")
    has_smooth = bool(re.search(r'smooth\s+(wall|surface|margin|inner|border|contour)', text))
    has_smooth_multilocular = bool(re.search(r'smooth\s+multilocular', text))
    has_multilocular = bool(re.search(r'multilocular', text))
    is_smooth_multilocular = has_smooth_multilocular or (has_smooth and has_multilocular)
    # Size < 100 mm: match "< 100 mm", "less than 100 mm", "under 10 cm", "< 10 cm"
    size_lt_100mm = bool(re.search(
        r'<\s*100\s*mm|less\s+than\s*100\s*mm|under\s*10\s*cm|<\s*10\s*cm'
        r'|less\s+than\s+10\s*cm|smaller\s+than\s*100\s*mm', text))
    # Make sure not >= 100 mm
    size_gte_100mm = bool(re.search(r'[≥>=]\s*100\s*mm|at\s+least\s+100\s*mm|10\s*cm\s+or\s+more', text))
    if is_smooth_multilocular and size_lt_100mm and not size_gte_100mm:
        features["B4"] = True

    # --- B5: No blood flow (color score 1) ---
    if re.search(r'no\s+blood\s+flow|color\s+score\s*1|no\s+vascularity|avascular', text):
        features["B5"] = True

    # --- M1: Irregular solid tumor ---
    if re.search(r'irregular\s+solid\s+(tumor|mass|adnexal|ovarian|lesion)', text):
        features["M1"] = True

    # --- M2: Ascites ---
    if re.search(r'ascites', text) and not re.search(r'no\s+ascites', text):
        features["M2"] = True

    # --- M3: At least 4 papillary structures ---
    if re.search(r'(at\s+least\s+)?4\s+papillar|≥\s*4\s+papillar|>=\s*4\s+papillar|four\s+papillar|multiple.*papillar|\(≥4\)\s*papillar', text):
        features["M3"] = True

    # --- M4: Irregular multilocular solid tumor >=100 mm ---
    if (re.search(r'irregular\s+multilocular\s+solid', text)
            and re.search(r'[≥>]\s*=?\s*100\s*mm', text)):
        features["M4"] = True

    # --- M5: Very strong blood flow (color score 4) ---
    # IOTA color score 4 = very strong flow. 'High-velocity flow' is NOT equivalent
    # to color score 4, so it should NOT trigger M5.
    # Check for explicit negation or moderate/low flow indicators
    m5_negated = re.search(
        r'no\s+very\s+strong\s+flow|without\s+very\s+strong\s+flow'
        r'|no\s+high-velocity\s+flow|without\s+high-velocity\s+flow'
        r'|not\s+very\s+strong\s+flow|absent\s+very\s+strong\s+flow'
        r'|moderate\s+(internal\s+)?vascularity|moderate\s+flow'
        r'|minimal\s+flow|low\s+flow|absent\s+flow',
        text
    )
    m5_present = re.search(
        r'very\s+strong\s+\w+\s+flow|very\s+strong\s+flow|color\s+score\s*4'
        r'|strong\s+(\w+\s+)?vascularity|strong\s+(\w+\s+)?doppler\s+flow'
        r'|strong\s+blood\s+flow|prominent\s+vascularity'
        r'|intense\s+vascularity|rich\s+vascularity'
        r'|highly\s+vascular|marked\s+(\w+\s+)?vascular|marked\s+(\w+\s+)?flow'
        r'|striking\s+(\w+\s+)?vascular|striking\s+(\w+\s+)?flow'
        r'|increased\s+(\w+\s+)?vascularity|high\s+vascularity'
        r'|high\s+(internal\s+)?vascular|high\s+vascular\s+flow'
        r'|abundant\s+vascularity|extensive\s+vascularity',
        text
    )
    if m5_present and not m5_negated:
        features["M5"] = True
    # Explicit override: moderate vascularity means NOT very strong flow
    if re.search(r'moderate\s+(internal\s+)?vascularity|moderate\s+flow', text):
        features["M5"] = False

    return features


def classify_iota(features: dict) -> str:
    """
    Apply IOTA Simple Rules classification.

    - Only B-features present → Benign
    - Only M-features present → Malignant
    - Both or neither → Inconclusive
    """
    b_features = [k for k in ["B1", "B2", "B3", "B4", "B5"] if features.get(k)]
    m_features = [k for k in ["M1", "M2", "M3", "M4", "M5"] if features.get(k)]

    has_b = len(b_features) > 0
    has_m = len(m_features) > 0

    if has_m and not has_b:
        return "Malignant"
    elif has_b and not has_m:
        return "Benign"
    else:
        return "Inconclusive"


async def main(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Query all exam records from EHR
        all_exams = await query_all_exams(manager, patient_id)

        if not all_exams:
            print(f"No examination records found for patient {patient_id}.")
            return

        # Step 2: Filter to ultrasound exams related to adnexal/ovarian masses
        ultrasound_exams = filter_ultrasound_exams(all_exams)

        if not ultrasound_exams:
            print(f"No relevant ultrasound examination records found for patient {patient_id}.")
            return

        # Step 3: Extract IOTA features from findings text
        features = extract_iota_features(ultrasound_exams)

        # Step 4: Classify using IOTA Simple Rules
        classification = classify_iota(features)

        # Step 5: Output results
        b_present = [k for k in ["B1", "B2", "B3", "B4", "B5"] if features[k]]
        m_present = [k for k in ["M1", "M2", "M3", "M4", "M5"] if features[k]]

        print("=" * 60)
        print("IOTA Simple Rules Risk Assessment")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Feature Assessment:")
        for feat in ["B1", "B2", "B3", "B4", "B5", "M1", "M2", "M3", "M4", "M5"]:
            status = "Present" if features[feat] else "Absent"
            print(f"  {feat}: {status}")
        print()
        print(f"Benign (B) features present: {b_present if b_present else 'None'}")
        print(f"Malignant (M) features present: {m_present if m_present else 'None'}")
        print()
        print(f"Classification: {classification}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="IOTA Simple Rules Risk Assessment for adnexal masses"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
