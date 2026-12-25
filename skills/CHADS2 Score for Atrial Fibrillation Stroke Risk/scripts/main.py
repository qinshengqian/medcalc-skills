import argparse
import asyncio
import os
import json
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description="CHADS2 Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query 1: Get diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT diagnosis_name, main_flag, diagnosis_class_name FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY diagnosis_time DESC;"
        }
    )
    def parse_result(raw):
        """Parse MCP executor result into list of row dicts."""
        data = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(data, list) and len(data) > 0:
            # Format: [{"sql_id": 0, "result": [...]}]
            if "result" in data[0]:
                return data[0]["result"]
            # Format: [{"diagnosis_name": ...}, ...]
            if "diagnosis_name" in data[0] or "patient_age" in data[0] or "past_medical_history" in data[0] or "exam_findings" in data[0]:
                return data
        if isinstance(data, dict) and "result" in data:
            return data["result"]
        return []

    diag_rows = parse_result(diag_result)
    diagnoses = [row["diagnosis_name"].lower() for row in diag_rows if "diagnosis_name" in row]

    # Query 2: Get patient age
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT vi.patient_age, vi.patient_age_unit FROM visit_inpatient vi WHERE vi.patient_id = '{patient_id}' AND vi.is_valid = true LIMIT 1;"
        }
    )
    age_rows = parse_result(age_result)
    patient_age = age_rows[0]["patient_age"] if age_rows and "patient_age" in age_rows[0] else None

    # Query 3: Get admission record for past medical history (especially CHF)
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT past_medical_history, admission_diagnosis, discharge_diagnosis FROM admission_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY admission_time DESC LIMIT 3;"
        }
    )
    admit_rows = parse_result(admit_result)
    past_history = " ".join([
        str(row.get("past_medical_history", "")) + " " + str(row.get("admission_diagnosis", "")) + " " + str(row.get("discharge_diagnosis", ""))
        for row in admit_rows
    ]).lower()

    # Also get examination reports for CHF evidence
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT exam_findings, exam_conclusion FROM examination_report WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY report_time DESC LIMIT 5;"
        }
    )
    exam_rows = parse_result(exam_result)
    exam_text = " ".join([
        str(row.get("exam_findings", "")) + " " + str(row.get("exam_conclusion", ""))
        for row in exam_rows
    ]).lower()

    # Combine all text for searching
    all_text = " ".join(diagnoses) + " " + past_history + " " + exam_text

    # Calculate CHADS2 components
    score_details = {}

    # C - Congestive Heart Failure (1 point)
    chf_keywords = ["congestive heart failure", "chf", "heart failure", "lv dysfunction", "left ventricular dysfunction", "reduced ejection fraction", "cardiomyopathy"]
    no_chf_keywords = ["no chf", "no heart failure", "no congestive heart failure"]
    has_no_chf = any(kw in all_text for kw in no_chf_keywords)
    has_chf = any(kw in all_text for kw in chf_keywords) and not has_no_chf
    c_score = 1 if has_chf else 0
    score_details["C_Congestive_Heart_Failure"] = {"present": has_chf, "points": c_score}

    # H - Hypertension (1 point)
    ht_keywords = ["hypertension", "hypertensive", "high blood pressure", "primary hypertension", "secondary hypertension"]
    has_ht = any(kw in all_text for kw in ht_keywords)
    h_score = 1 if has_ht else 0
    score_details["H_Hypertension"] = {"present": has_ht, "points": h_score}

    # A - Age >= 75 (1 point)
    age_75_plus = patient_age is not None and patient_age >= 75
    a_score = 1 if age_75_plus else 0
    score_details["A_Age_75_plus"] = {"present": age_75_plus, "points": a_score, "age": patient_age}

    # D - Diabetes (1 point)
    dm_keywords = ["diabetes", "diabetic", "diabetes mellitus", "type 2 diabetes", "type 1 diabetes", "type 1 diabetes mellitus", "type 2 diabetes mellitus"]
    no_dm_keywords = ["no diabetes", "no diabetic", "no diabetes mellitus", "no type 2 diabetes", "no type 1 diabetes", "without diabetes", "non-diabetic", "nondiabetic"]
    has_no_dm = any(kw in all_text for kw in no_dm_keywords)
    has_dm = any(kw in all_text for kw in dm_keywords) and not has_no_dm
    d_score = 1 if has_dm else 0
    score_details["D_Diabetes"] = {"present": has_dm, "points": d_score}

    # S2 - Prior Stroke/TIA/Thromboembolism (2 points)
    stroke_keywords = ["ischemic stroke", "cerebral infarction", "transient ischemic attack", "transient ischemic", "thromboembolism", "cerebral thrombosis", "cerebral embolism", "cerebrovascular accident", "cva"]
    no_stroke_keywords = ["no stroke", "no tia", "no prior stroke", "no prior tia", "no history of stroke", "no history of tia", "no cerebrovascular", "no prior stroke/tia", "stroke/tia/systemic embolism"]
    has_no_stroke = any(kw in all_text for kw in no_stroke_keywords)
    has_stroke = any(kw in all_text for kw in stroke_keywords) and not has_no_stroke
    s2_score = 2 if has_stroke else 0
    score_details["S2_Stroke_TIA"] = {"present": has_stroke, "points": s2_score}

    # Total score
    total_score = c_score + h_score + a_score + d_score + s2_score

    # Risk category and annual stroke risk
    if total_score == 0:
        risk_category = "Low"
        annual_stroke_risk = "~1.9%"
    elif total_score == 1:
        risk_category = "Moderate"
        annual_stroke_risk = "~2.8%"
    else:
        risk_category = "High"
        stroke_risks = {2: "~4.0%", 3: "~5.9%", 4: "~8.5%", 5: "~12.5%", 6: "~18.2%"}
        annual_stroke_risk = stroke_risks.get(total_score, ">18.2%")

    result = {
        "patient_id": patient_id,
        "calculator": "CHADS2 Score for Atrial Fibrillation Stroke Risk",
        "components": score_details,
        "total_score": total_score,
        "risk_category": risk_category,
        "annual_stroke_risk": annual_stroke_risk,
        "interpretation": f"CHADS2 Score = {total_score} ({risk_category} risk). Annual stroke risk {annual_stroke_risk}. Anticoagulation {'recommended' if total_score >= 2 else 'considered' if total_score == 1 else 'may not be required'}."
    }

    print(json.dumps(result, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())