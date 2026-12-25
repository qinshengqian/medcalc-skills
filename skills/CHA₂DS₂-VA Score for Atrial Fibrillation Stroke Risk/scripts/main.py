import argparse
import asyncio
import os
import json
from mymcp.manager import MCPManager


async def main():
    parser = argparse.ArgumentParser(description="CHA2DS2-VA Score Calculator")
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
            if "result" in data[0]:
                return data[0]["result"]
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

    # Query 3: Get admission record for past medical history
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

    # Also get examination reports for CHF and vascular disease evidence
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

    # Calculate CHA2DS2-VA components (sex-neutral - no Sc component)
    score_details = {}

    # C - Congestive Heart Failure (1 point)
    chf_keywords = ["congestive heart failure", "chf", "heart failure", "lv dysfunction", "left ventricular dysfunction", "reduced ejection fraction", "cardiomyopathy"]
    no_chf_keywords = ["no chf", "no heart failure", "no congestive heart failure"]
    has_no_chf = any(kw in all_text for kw in no_chf_keywords)
    has_chf = any(kw in all_text for kw in chf_keywords) and not has_no_chf
    c_score = 1 if has_chf else 0
    score_details["C_Congestive_Heart_Failure"] = {"present": has_chf, "points": c_score}

    # H - Hypertension (1 point)
    ht_keywords = ["hypertension", "hypertensive", "high blood pressure", "primary hypertension", "secondary hypertension", "essential hypertension"]
    has_ht = any(kw in all_text for kw in ht_keywords)
    h_score = 1 if has_ht else 0
    score_details["H_Hypertension"] = {"present": has_ht, "points": h_score}

    # A2 - Age >= 75 (2 points)
    age_75_plus = patient_age is not None and patient_age >= 75
    a2_score = 2 if age_75_plus else 0
    score_details["A2_Age_75_plus"] = {"present": age_75_plus, "points": a2_score, "age": patient_age}

    # D - Diabetes (1 point)
    dm_keywords = ["diabetes", "diabetic", "diabetes mellitus", "type 2 diabetes", "type 1 diabetes", "type 1 diabetes mellitus", "type 2 diabetes mellitus"]
    has_dm = any(kw in all_text for kw in dm_keywords)
    d_score = 1 if has_dm else 0
    score_details["D_Diabetes"] = {"present": has_dm, "points": d_score}

    # S2 - Prior Stroke/TIA/Thromboembolism (2 points)
    stroke_keywords = ["stroke", "ischemic stroke", "cerebral infarction", "tia", "transient ischemic", "thromboembolism", "cerebral thrombosis", "cerebral embolism", "cerebrovascular accident", "cva"]
    # Exclude non-definite transient symptoms - "transient neurologic symptoms" alone is not TIA
    no_stroke_keywords = ["no prior stroke", "no prior tia", "no stroke", "no tia", "no systemic embolism", "transient neurologic symptoms, resolved"]
    has_no_stroke = any(kw in all_text for kw in no_stroke_keywords)
    has_stroke = any(kw in all_text for kw in stroke_keywords) and not has_no_stroke
    s2_score = 2 if has_stroke else 0
    score_details["S2_Stroke_TIA_Thromboembolism"] = {"present": has_stroke, "points": s2_score}

    # V - Vascular Disease (1 point)
    vasc_keywords = ["myocardial infarction", "mi ", "peripheral artery disease", "pad", "aortic plaque", "coronary artery disease", "cad", "peripheral vascular disease", "pvd", "ischemic heart disease", "angina"]
    no_vasc_keywords = ["no vascular disease", "no coronary artery disease", "no pad", "no pvd"]
    has_no_vasc = any(kw in all_text for kw in no_vasc_keywords)
    has_vasc = any(kw in all_text for kw in vasc_keywords) and not has_no_vasc
    v_score = 1 if has_vasc else 0
    score_details["V_Vascular_Disease"] = {"present": has_vasc, "points": v_score}

    # A - Age 65-74 (1 point)
    age_65_74 = patient_age is not None and 65 <= patient_age <= 74
    a_score = 1 if age_65_74 else 0
    score_details["A_Age_65_74"] = {"present": age_65_74, "points": a_score, "age": patient_age}

    # Note: No Sex Category (Sc) component - this is the key difference from CHA2DS2-VASc

    # Total score
    total_score = c_score + h_score + a2_score + d_score + s2_score + v_score + a_score

    # Risk category and recommendations
    if total_score == 0:
        risk_category = "Low"
        recommendation = "No anticoagulation; consider aspirin or no therapy"
    elif total_score == 1:
        risk_category = "Borderline/Moderate"
        recommendation = "Consider anticoagulation; individualize decision based on patient factors"
    else:
        risk_category = "High"
        recommendation = "Anticoagulation recommended"

    result = {
        "patient_id": patient_id,
        "calculator": "CHA2DS2-VA Score for Atrial Fibrillation Stroke Risk",
        "components": score_details,
        "total_score": total_score,
        "risk_category": risk_category,
        "recommendation": recommendation,
        "note": "CHA2DS2-VA is a sex-neutral version of CHA2DS2-VASc (no Sex Category point assigned). This score removes the sex-based risk adjustment to assess stroke risk independent of sex.",
        "interpretation": f"CHA2DS2-VA Score = {total_score} ({risk_category} risk). {recommendation}."
    }

    print(json.dumps(result, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())