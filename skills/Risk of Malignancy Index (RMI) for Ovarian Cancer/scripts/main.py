#!/usr/bin/env python3
"""
Risk of Malignancy Index (RMI) for Ovarian Cancer Calculator

Calculates RMI = U × M × CA-125

U (Ultrasound Score):
  0 = no abnormal features
  1 = one abnormal feature
  3 = two or more abnormal features

Abnormal features:
  1. Multilocular cyst
  2. Solid areas
  3. Bilateral lesions
  4. Ascites
  5. Intra-abdominal metastases

M (Menopausal Status):
  1 = premenopausal
  3 = postmenopausal

CA-125: serum level in U/mL
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def safe_parse_json(result):
    """Safely parse JSON from MCP result.
    
    MCP returns format like:
    [{"sql_id": 0, "result": [...actual rows...]}]
    We need to unwrap to get the actual data rows.
    """
    if result is None:
        return []
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, ValueError):
            return []
    elif isinstance(result, list):
        parsed = result
    else:
        return []
    
    # Unwrap nested MCP structure: [{"sql_id": N, "result": [...rows...]}]
    if parsed and isinstance(parsed, list):
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            actual_rows = first["result"]
            return actual_rows if actual_rows else []
    
    return parsed if parsed else []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve ultrasound findings, menopausal status, and CA-125 from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {
        "patient_id": patient_id,
        "ultrasound_features": [],
        "menopausal_status": None,
        "ca125": None,
        "age": None,
        "ultrasound_findings_text": None,
    }

    # ---- CA-125 ----
    ca125_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, abnormal_flag, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%CA-125%'
                   OR test_item_name ILIKE '%CA125%'
                   OR test_item_name ILIKE '%CA 125%'
                   OR test_item_name ILIKE '%糖类抗原125%'
                   OR test_item_name ILIKE '%癌抗原125%')
            ORDER BY report_time DESC
            LIMIT 5
            """
        },
    )
    ca125_rows = safe_parse_json(ca125_result)
    if ca125_rows:
        for row in ca125_rows:
            result_str = str(row.get("test_result", ""))
            try:
                data["ca125"] = float(result_str)
                break
            except ValueError:
                continue

    # ---- Patient demographics ----
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )
    demo_rows = safe_parse_json(demo_result)
    if demo_rows:
        birth_date = demo_rows[0].get("birth_date")
        if birth_date:
            from datetime import datetime, date
            if isinstance(birth_date, str):
                birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
            today = date.today()
            age = today.year - birth_date.year - (
                (today.month, today.day) < (birth_date.month, birth_date.day)
            )
            data["age"] = age

    # ---- Ultrasound report ----
    us_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT report_id, exam_type, exam_item_name, exam_site,
                   exam_findings, exam_conclusion, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND (exam_type ILIKE '%超声%'
                   OR exam_type ILIKE '%ultrasound%'
                   OR exam_item_name ILIKE '%超声%'
                   OR exam_item_name ILIKE '%ultrasound%'
                   OR exam_site ILIKE '%附件%'
                   OR exam_site ILIKE '%adnexa%'
                   OR exam_site ILIKE '%卵巢%'
                   OR exam_site ILIKE '%ovary%'
                   OR exam_site ILIKE '%pelvis%'
                   OR exam_site ILIKE '%盆腔%')
            ORDER BY report_time DESC
            LIMIT 5
            """
        },
    )
    us_rows = safe_parse_json(us_result)
    findings = ""
    conclusion = ""
    if us_rows:
        findings = us_rows[0].get("exam_findings", "") or ""
        conclusion = us_rows[0].get("exam_conclusion", "") or ""
        data["ultrasound_findings_text"] = findings + " " + conclusion

    # ---- Diagnostic records for menopausal status ----
    dx_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
              AND (diagnosis_name ILIKE '%menopaus%'
                   OR diagnosis_name ILIKE '%绝经%')
            ORDER BY diagnosis_time DESC
            LIMIT 5
            """
        },
    )
    dx_rows = safe_parse_json(dx_result)

    # ---- Admission records for menopausal status ----
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, past_medical_history,
                   marital_obstetrical_history, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY create_time DESC
            LIMIT 3
            """
        },
    )
    adm_rows = safe_parse_json(adm_result)

    # ---- Attempt to determine menopausal status from text ----
    all_text_parts = [findings, conclusion]
    all_text_parts += [str(r.get("diagnosis_name", "")) for r in (dx_rows or [])]
    if adm_rows:
        for r in adm_rows:
            for k in ["chief_complaints", "present_illness", "past_medical_history",
                      "marital_obstetrical_history", "admission_diagnosis"]:
                val = r.get(k, "")
                if val:
                    all_text_parts.append(str(val))

    all_text = " ".join(all_text_parts).lower()

    if any(kw in all_text for kw in ["postmenopausal", "post-menopausal", "绝经后"]):
        data["menopausal_status"] = "postmenopausal"
    elif any(kw in all_text for kw in ["premenopausal", "pre-menopausal", "绝经前"]):
        data["menopausal_status"] = "premenopausal"
    elif data.get("age") is not None and data["age"] >= 50:
        data["menopausal_status"] = "postmenopausal"
    elif data.get("age") is not None and data["age"] < 50:
        data["menopausal_status"] = "premenopausal"

    # ---- Parse ultrasound features from findings text ----
    findings_lower = (findings + " " + conclusion).lower()
    features = []

    # 1. Multilocular
    if any(kw in findings_lower for kw in ["multilocular", "multiloculated", "多房", "多分隔"]):
        if any(neg in findings_lower for neg in ["no multilocular", "no multiloculated", "without multilocular", "无多房", "无多分隔"]):
            pass
        else:
            features.append("multilocular")

    # 2. Solid areas (includes papillary projections, solid components)
    if any(
        kw in findings_lower
        for kw in ["solid", "papillary", "nodule", "实性", "乳头", "结节"]
    ):
        features.append("solid_areas")

    # 3. Bilateral
    if any(kw in findings_lower for kw in ["bilateral", "双侧"]):
        if any(neg in findings_lower for neg in ["no bilateral", "not bilateral", "无双侧"]):
            pass
        else:
            features.append("bilateral")

    # 4. Ascites
    if any(kw in findings_lower for kw in ["ascites", "腹水"]):
        if any(neg in findings_lower for neg in ["no ascites", "without ascites", "无腹水"]):
            pass
        else:
            features.append("ascites")

    # 5. Intra-abdominal metastases
    if any(
        kw in findings_lower
        for kw in ["metasta", "deposit", "转移", "种植"]
    ):
        if any(
            neg in findings_lower
            for neg in [
                "no metast", "no deposit", "without metast",
                "no evidence of metast", "no evidence of deposit",
                "no sonographic evidence",
                "no definite", "no visible", "not visualized",
                "无转移", "无种植", "未见转移", "未见种植",
            ]
        ):
            pass
        else:
            features.append("metastases")

    data["ultrasound_features"] = features

    await manager.cleanup()
    return data


def calculate_rmi(ultrasound_features: list, menopausal_status: str, ca125: float) -> dict:
    """
    Calculate RMI = U × M × CA-125

    U: 0 if no abnormal features, 1 if one, 3 if >=2
    M: 1 if premenopausal, 3 if postmenopausal
    CA-125: raw value
    """
    num_features = len(ultrasound_features)

    if num_features == 0:
        u_score = 0
    elif num_features == 1:
        u_score = 1
    else:
        u_score = 3

    if menopausal_status == "postmenopausal":
        m_score = 3
    else:
        m_score = 1

    rmi = u_score * m_score * ca125

    if rmi < 25:
        risk_category = "Low"
        management = "General gynecologist management; routine follow-up acceptable"
    elif rmi <= 250:
        risk_category = "Moderate"
        management = "Consider referral to gynecologic oncology; further imaging may be warranted"
    else:
        risk_category = "High"
        management = "Direct referral to gynecologic oncology for surgical staging and debulking"

    return {
        "ultrasound_score_U": u_score,
        "num_abnormal_features": num_features,
        "abnormal_features_found": ultrasound_features,
        "menopausal_score_M": m_score,
        "menopausal_status": menopausal_status,
        "ca125": ca125,
        "rmi_score": rmi,
        "risk_category": risk_category,
        "recommended_management": management,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Calculate Risk of Malignancy Index (RMI) for Ovarian Cancer"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True, help="Patient ID"
    )
    args = parser.parse_args()

    patient_id = args.patient_id

    # Fetch data from EHR
    data = await get_patient_data(patient_id)

    # Validate required inputs
    if data["ca125"] is None:
        print("ERROR: CA-125 value not found in laboratory results.")
        sys.exit(1)
    if data["menopausal_status"] is None:
        print("ERROR: Menopausal status could not be determined.")
        sys.exit(1)
    if not data["ultrasound_features"] and data["ultrasound_findings_text"] is None:
        print("WARNING: No ultrasound report found. Defaulting to U=0 (no abnormal features).")

    # Calculate RMI
    result = calculate_rmi(
        ultrasound_features=data["ultrasound_features"],
        menopausal_status=data["menopausal_status"],
        ca125=data["ca125"],
    )

    # Print results
    print("=" * 60)
    print("RISK OF MALIGNANCY INDEX (RMI) FOR OVARIAN CANCER")
    print("=" * 60)
    print(f"Patient ID:              {patient_id}")
    if data["age"]:
        print(f"Age:                     {data['age']} years")
    print()
    print("--- INPUTS ---")
    print(f"Ultrasound Findings:     {data['ultrasound_findings_text'] or 'N/A'}")
    print(f"Abnormal Features ({result['num_abnormal_features']}):  {', '.join(result['abnormal_features_found']) if result['abnormal_features_found'] else 'None'}")
    print(f"Ultrasound Score (U):    {result['ultrasound_score_U']}")
    print(f"Menopausal Status:       {result['menopausal_status'].capitalize()}")
    print(f"Menopausal Score (M):    {result['menopausal_score_M']}")
    print(f"CA-125:                  {result['ca125']:.1f} U/mL")
    print()
    print("--- CALCULATION ---")
    print(f"RMI = U × M × CA-125")
    print(f"RMI = {result['ultrasound_score_U']} × {result['menopausal_score_M']} × {result['ca125']:.1f}")
    print(f"RMI = {result['rmi_score']:.1f}")
    print()
    print("--- INTERPRETATION ---")
    print(f"Risk Category:           {result['risk_category']}")
    print(f"Recommended Management:  {result['recommended_management']}")
    print()
    print("Reference RMI thresholds:")
    print("  < 25   = Low risk")
    print("  25-250 = Moderate risk")
    print("  > 250  = High risk")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
