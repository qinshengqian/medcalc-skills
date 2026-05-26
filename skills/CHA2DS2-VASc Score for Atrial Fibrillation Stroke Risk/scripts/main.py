import argparse
import asyncio
import os
import json
from mymcp.manager import MCPManager


def parse_result(raw):
    """Parse MCP executor result into list of row dicts."""
    data = json.loads(raw) if isinstance(raw, str) else raw
    if isinstance(data, list) and len(data) > 0:
        if "result" in data[0]:
            return data[0]["result"]
        if isinstance(data[0], dict) and ("diagnosis_name" in data[0] or "patient_age" in data[0] or "past_medical_history" in data[0]):
            return data
    if isinstance(data, dict) and "result" in data:
        return data["result"]
    return []


async def main():
    parser = argparse.ArgumentParser(description="CHA2DS2-VASc Score Calculator")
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
    diag_rows = parse_result(diag_result)
    diagnoses = [row["diagnosis_name"].lower() for row in diag_rows if "diagnosis_name" in row]

    # Query 2: Get patient age and gender from visit_inpatient
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT vi.patient_age, vi.patient_age_unit, vi.gender FROM visit_inpatient vi WHERE vi.patient_id = '{patient_id}' AND vi.is_valid = true LIMIT 1;"
        }
    )
    age_rows = parse_result(age_result)
    patient_age = age_rows[0]["patient_age"] if age_rows and "patient_age" in age_rows[0] else None
    visit_gender = age_rows[0]["gender"].lower() if age_rows and "gender" in age_rows[0] else None

    # Query 3: Get patient gender from patient_information as backup
    gender_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT gender FROM patient_information WHERE patient_id = '{patient_id}' LIMIT 1;"
        }
    )
    gender_rows = parse_result(gender_result)
    patient_gender = gender_rows[0]["gender"].lower() if gender_rows and "gender" in gender_rows[0] else visit_gender

    # Query 4: Get admission record for past medical history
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

    # Query 5: Get examination reports for additional clinical evidence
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

    # Helper: detect denied conditions from comma-separated denial lists
    # e.g. "denies heart failure, diabetes, stroke, vascular disease" -> all are denied
    import re
    denied_conditions = set()
    # Find denial segments: text following "denies" or "no" until end of sentence
    denial_patterns = re.finditer(r'(denies|without|no history of|no evidence of|no prior)\s+([^.;]+)', all_text)
    for match in denial_patterns:
        denial_segment = match.group(2).lower()
        # Parse individual conditions from comma/"or" separated list
        items = re.split(r'[,;/]|\bor\b', denial_segment)
        for item in items:
            item = item.strip()
            if item:
                denied_conditions.add(item)

    def is_denied(condition_keywords):
        """Check if any condition keyword appears in the denied conditions set."""
        for kw in condition_keywords:
            for denied in denied_conditions:
                if kw in denied or denied in kw:
                    return True
        return False

    def check_condition(all_text, pos_keywords, condition_keywords_for_denial=None):
        """Check if a condition is present, respecting denial context.
        pos_keywords: keywords to search for presence in all_text
        condition_keywords_for_denial: keywords to check against denied_conditions
        """
        if condition_keywords_for_denial is None:
            condition_keywords_for_denial = pos_keywords
        # First check if the condition is explicitly denied
        if is_denied(condition_keywords_for_denial):
            # Even if denied, check if there's a positive diagnosis in the diagnostic records
            # (a formal diagnosis overrides a denial in the history text)
            diag_text = " ".join(diagnoses)
            if any(kw in diag_text for kw in pos_keywords):
                return True  # Formal diagnosis overrides denial
            return False
        return any(kw in all_text for kw in pos_keywords)

    # Calculate CHA2DS2-VASc components
    score_details = {}

    # C - Congestive Heart Failure (1 point)
    chf_keywords = ["congestive heart failure", "chf", "heart failure", "lv dysfunction", "left ventricular dysfunction", "reduced ejection fraction", "cardiomyopathy", "systolic dysfunction"]
    chf_denial_keywords = ["heart failure", "chf", "congestive heart failure", "lv dysfunction", "cardiomyopathy"]
    has_chf = check_condition(all_text, chf_keywords, chf_denial_keywords)
    c_score = 1 if has_chf else 0
    score_details["C_Congestive_Heart_Failure"] = {"present": has_chf, "points": c_score}

    # H - Hypertension (1 point)
    ht_keywords = ["hypertension", "hypertensive", "high blood pressure", "primary hypertension", "secondary hypertension", "essential hypertension", "essential (primary) hypertension"]
    has_ht = any(kw in all_text for kw in ht_keywords)
    h_score = 1 if has_ht else 0
    score_details["H_Hypertension"] = {"present": has_ht, "points": h_score}

    # A2 - Age >= 75 (2 points) - takes priority over Age 65-74
    age_75_plus = patient_age is not None and patient_age >= 75
    a2_score = 2 if age_75_plus else 0
    score_details["A2_Age_75_plus"] = {"present": age_75_plus, "points": a2_score, "age": patient_age}

    # D - Diabetes (1 point)
    dm_keywords = ["diabetes", "diabetic", "diabetes mellitus", "type 2 diabetes", "type 1 diabetes", "type 1 diabetes mellitus", "type 2 diabetes mellitus"]
    dm_denial_keywords = ["diabetes", "diabetic", "diabetes mellitus"]
    has_dm = check_condition(all_text, dm_keywords, dm_denial_keywords)
    d_score = 1 if has_dm else 0
    score_details["D_Diabetes"] = {"present": has_dm, "points": d_score}

    # S2 - Prior Stroke/TIA/Thromboembolism (2 points)
    stroke_keywords = ["ischemic stroke", "cerebral infarction", "transient ischemic attack", "transient ischemic", "thromboembolism", "cerebral thrombosis", "cerebral embolism", "cerebrovascular accident", "cva", "prior stroke", "history of stroke", "stroke history"]
    stroke_denial_keywords = ["stroke", "tia", "transient ischemic", "thromboembolism", "cerebrovascular", "prior stroke", "stroke/tia"]
    has_stroke = check_condition(all_text, stroke_keywords, stroke_denial_keywords)
    s2_score = 2 if has_stroke else 0
    score_details["S2_Stroke_TIA_Thromboembolism"] = {"present": has_stroke, "points": s2_score}

    # V - Vascular Disease (1 point)
    vd_keywords = ["myocardial infarction", "prior mi", "peripheral arterial disease", "peripheral vascular disease", "aortic plaque", "coronary artery disease", "aortic aneurysm", "carotid stenosis", "carotid occlusive"]
    vd_denial_keywords = ["vascular disease", "peripheral vascular", "coronary artery", "myocardial infarction", "carotid occlusive", "aortic plaque"]
    has_vd = check_condition(all_text, vd_keywords, vd_denial_keywords)
    v_score = 1 if has_vd else 0
    score_details["V_Vascular_Disease"] = {"present": has_vd, "points": v_score}

    # A - Age 65-74 (1 point) - only if NOT age >= 75
    age_65_74 = patient_age is not None and 65 <= patient_age < 75
    a_score = 1 if age_65_74 else 0
    score_details["A_Age_65_74"] = {"present": age_65_74, "points": a_score, "age": patient_age}

    # Sc - Sex Category Female (1 point)
    is_female = patient_gender is not None and patient_gender in ["female", "f"]
    sc_score = 1 if is_female else 0
    score_details["Sc_Sex_Category_Female"] = {"present": is_female, "points": sc_score, "gender": patient_gender}

    # Total score
    total_score = c_score + h_score + a2_score + d_score + s2_score + v_score + a_score + sc_score

    # Risk category and annual stroke risk based on validated estimates
    stroke_risk_table = {
        0: "0%",
        1: "1.3%",
        2: "2.2%",
        3: "3.2%",
        4: "4.0%",
        5: "6.7%",
        6: "9.8%",
        7: "9.6%",
        8: "6.7%",
        9: "15.2%"
    }
    annual_stroke_risk = stroke_risk_table.get(total_score, "~15.2%")

    # Determine risk category and anticoagulation recommendation
    if is_female:
        if total_score == 0:
            risk_category = "Low"
            anticoag_rec = "No anticoagulation recommended (female sex alone is not a risk factor requiring treatment)"
        elif total_score == 1:
            risk_category = "Low"
            anticoag_rec = "No anticoagulation recommended (sex point alone does not warrant anticoagulation)"
        elif total_score == 2:
            risk_category = "Moderate"
            anticoag_rec = "Consider oral anticoagulation (shared decision-making); NOAC preferred"
        else:
            risk_category = "High"
            anticoag_rec = "Oral anticoagulation recommended; NOAC preferred over warfarin"
    else:
        # Male
        if total_score == 0:
            risk_category = "Low"
            anticoag_rec = "No anticoagulation recommended"
        elif total_score == 1:
            risk_category = "Low-Moderate"
            anticoag_rec = "Consider oral anticoagulation or no therapy (shared decision-making); NOAC may be considered"
        else:
            risk_category = "Moderate-High"
            anticoag_rec = "Oral anticoagulation recommended; NOAC preferred over warfarin"

    result = {
        "patient_id": patient_id,
        "calculator": "CHA2DS2-VASc Score for Atrial Fibrillation Stroke Risk",
        "patient_demographics": {
            "age": patient_age,
            "gender": patient_gender.title() if patient_gender else "Unknown"
        },
        "components": score_details,
        "total_score": total_score,
        "risk_category": risk_category,
        "annual_stroke_risk": annual_stroke_risk,
        "anticoagulation_recommendation": anticoag_rec,
        "interpretation": f"CHA2DS2-VASc Score = {total_score} ({risk_category} risk). Annual stroke risk {annual_stroke_risk}. {anticoag_rec}."
    }

    print(json.dumps(result, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())