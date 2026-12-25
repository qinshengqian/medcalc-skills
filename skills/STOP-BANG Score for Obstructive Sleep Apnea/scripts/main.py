import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_sql_result(result) -> list:
    """Parse the result from MCP SQL execution into a list of row dicts."""
    try:
        if isinstance(result, str):
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
                return parsed[0]["result"]
            elif isinstance(parsed, list):
                return parsed
            elif isinstance(parsed, dict) and "result" in parsed:
                return parsed["result"]
            return parsed if isinstance(parsed, list) else []
        elif isinstance(result, list):
            if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
                return result[0]["result"]
            return result
        elif isinstance(result, dict) and "result" in result:
            return result["result"]
    except (json.JSONDecodeError, TypeError, KeyError):
        pass
    return result if isinstance(result, list) else []


async def get_patient_data(patient_id: str) -> dict:
    """Query the EHR database for all STOP-BANG parameters."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {"patient_id": patient_id}

    # 1. Get gender and age from patient_information / visit_inpatient
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT pi.gender, vi.patient_age
                FROM patient_information pi
                LEFT JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
                WHERE pi.patient_id = '{patient_id}'
                LIMIT 1;
                """
            }
        )
        rows = parse_sql_result(result)
        if rows:
            data["gender"] = rows[0].get("gender", "")
            data["age"] = rows[0].get("patient_age")
    except Exception as e:
        print(f"Warning: Could not fetch gender/age: {e}")

    # 2. Get height and weight from vital_signs (most recent)
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT height, weight
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND height IS NOT NULL AND weight IS NOT NULL
                ORDER BY measure_time DESC
                LIMIT 1;
                """
            }
        )
        rows = parse_sql_result(result)
        if rows:
            try:
                data["height_cm"] = float(rows[0]["height"])
                data["weight_kg"] = float(rows[0]["weight"])
            except (ValueError, TypeError):
                data["height_cm"] = None
                data["weight_kg"] = None
    except Exception as e:
        print(f"Warning: Could not fetch height/weight: {e}")

    # 3. Get hypertension diagnosis from diagnostic_record
    hypertension_dx = False
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}'
                  AND (diagnosis_name ILIKE '%高血压%' OR diagnosis_name ILIKE '%hypertension%')
                  AND is_valid = true
                ORDER BY diagnosis_time DESC
                LIMIT 1;
                """
            }
        )
        rows = parse_sql_result(result)
        hypertension_dx = len(rows) > 0
    except Exception as e:
        print(f"Warning: Could not fetch hypertension diagnosis: {e}")

    # 4. Check blood pressure from vital_signs for hypertension (SBP >= 140 or DBP >= 90)
    hypertension_bp = False
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT systolic_pressure, diastolic_pressure
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY measure_time DESC
                LIMIT 3;
                """
            }
        )
        rows = parse_sql_result(result)
        for row in rows:
            try:
                sbp = int(row.get("systolic_pressure", 0) or 0)
                dbp_str = row.get("diastolic_pressure", "") or ""
                dbp = int(dbp_str) if dbp_str.strip().isdigit() else 0
                if sbp >= 140 or dbp >= 90:
                    hypertension_bp = True
                    break
            except (ValueError, TypeError):
                continue
    except Exception as e:
        print(f"Warning: Could not fetch blood pressure: {e}")

    data["hypertension"] = hypertension_dx or hypertension_bp

    # 5. Get clinical narrative from admission_record
    clinical_text = ""
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT chief_complaints, present_illness, physical_examination
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY create_time DESC
                LIMIT 1;
                """
            }
        )
        rows = parse_sql_result(result)
        if rows:
            for field in ["chief_complaints", "present_illness", "physical_examination"]:
                val = rows[0].get(field, "") or ""
                clinical_text += val + " "
    except Exception as e:
        print(f"Warning: Could not fetch admission record: {e}")

    # 6. Get examination report for additional clinical data
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_findings, intact_exam_report
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY report_time DESC
                LIMIT 1;
                """
            }
        )
        rows = parse_sql_result(result)
        if rows:
            for field in ["exam_findings", "intact_exam_report"]:
                val = rows[0].get(field, "") or ""
                clinical_text += val + " "
    except Exception as e:
        print(f"Warning: Could not fetch examination report: {e}")

    # 7. Get anesthesia preoperative assessment for OSA/sleep/airway data
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT drug_before_anesthesia, preoperative_diagnosis
                FROM anethesia_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY create_time DESC
                LIMIT 1;
                """
            }
        )
        rows = parse_sql_result(result)
        if rows:
            for field in ["drug_before_anesthesia", "preoperative_diagnosis"]:
                val = rows[0].get(field, "") or ""
                clinical_text += val + " "
    except Exception as e:
        print(f"Warning: Could not fetch anesthesia record: {e}")

    # 8. Get diagnostic records for OSA-related diagnoses
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT diagnosis_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (diagnosis_name ILIKE '%sleep%' OR diagnosis_name ILIKE '%apnea%'
                       OR diagnosis_name ILIKE '%apnoea%' OR diagnosis_name ILIKE '%snor%'
                       OR diagnosis_name ILIKE '%OSA%' OR diagnosis_name ILIKE '%obstructive%sleep%')
                ORDER BY diagnosis_time DESC
                LIMIT 5;
                """
            }
        )
        rows = parse_sql_result(result)
        has_osa_diagnosis = len(rows) > 0
        if has_osa_diagnosis:
            clinical_text += " obstructive sleep apnea "
            for row in rows:
                val = row.get("diagnosis_name", "") or ""
                clinical_text += val + " "
    except Exception as e:
        print(f"Warning: Could not fetch OSA diagnoses: {e}")

    # 9. Get order data for CPAP/sleep study (using correct column names)
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT order_name, order_advice
                FROM order_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (order_name ILIKE '%cpap%' OR order_name ILIKE '%sleep%'
                       OR order_name ILIKE '%apnea%' OR order_name ILIKE '%apnoea%'
                       OR order_advice ILIKE '%cpap%' OR order_advice ILIKE '%sleep%'
                       OR order_advice ILIKE '%apnea%' OR order_advice ILIKE '%apnoea%')
                ORDER BY create_time DESC
                LIMIT 5;
                """
            }
        )
        rows = parse_sql_result(result)
        if rows:
            clinical_text += " obstructive sleep apnea "
            for row in rows:
                for field in ["order_name", "order_advice"]:
                    val = row.get(field, "") or ""
                    clinical_text += val + " "
    except Exception as e:
        print(f"Warning: Could not fetch orders: {e}")

    # 10. Get lab results for any sleep-related notes
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT result_name, result_value, result_unit, reference_range
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                  AND (result_name ILIKE '%neck%' OR result_name ILIKE '%circumference%')
                ORDER BY report_time DESC
                LIMIT 3;
                """
            }
        )
        rows = parse_sql_result(result)
        if rows:
            for row in rows:
                for key, val in row.items():
                    if val:
                        clinical_text += str(val) + " "
    except Exception as e:
        print(f"Warning: Could not fetch lab results: {e}")

    clinical_text_lower = clinical_text.lower()

    # Snoring detection - expanded patterns
    data["snoring"] = bool(
        re.search(r'(snor|loud.*breath.*night|loud.*night.*breath)', clinical_text_lower)
    )

    # Tired/sleepiness detection - expanded patterns
    data["tired"] = bool(
        re.search(r'(tired|fatigue|sleepy|sleepiness|daytime.*sleep|dozing|drowsiness|excessive.*daytime.*sleep|eds|somnolen)', clinical_text_lower)
    )

    # Observed apneas detection - expanded patterns
    data["observed_apnea"] = bool(
        re.search(r'(witnessed.*(apnea|apnoea|stop.*breath|pause)|observed.*(apnea|apnoea|stop.*breath|pause)|apnea.*witness|apnoea.*witness|choking|gasping|stop.*breath.*sleep|breath.*pause.*sleep)', clinical_text_lower)
    )

    # Neck circumference extraction - expanded patterns
    neck_match = re.search(r'neck.?circumference[^0-9]*(\d+(?:\.\d+)?)\s*cm', clinical_text_lower)
    if not neck_match:
        neck_match = re.search(r'neck[^0-9]*(\d+(?:\.\d+)?)\s*cm', clinical_text_lower)
    if neck_match:
        data["neck_circumference_cm"] = float(neck_match.group(1))
    else:
        data["neck_circumference_cm"] = None

    # Store clinical text for debugging
    data["_clinical_text"] = clinical_text

    await manager.cleanup()
    return data


def calculate_stop_bang(data: dict) -> dict:
    """Calculate the STOP-BANG score from patient data."""
    # S - Snoring
    s_score = 1 if data.get("snoring", False) else 0

    # T - Tired
    t_score = 1 if data.get("tired", False) else 0

    # O - Observed apneas
    o_score = 1 if data.get("observed_apnea", False) else 0

    # P - Pressure (hypertension)
    p_score = 1 if data.get("hypertension", False) else 0

    # B - BMI > 35
    bmi = None
    if data.get("height_cm") and data.get("weight_kg"):
        height_m = data["height_cm"] / 100.0
        bmi = data["weight_kg"] / (height_m ** 2)
    b_score = 1 if (bmi is not None and bmi > 35) else 0

    # A - Age > 50
    age = data.get("age")
    a_score = 1 if (age is not None and age > 50) else 0

    # N - Neck circumference > 40 cm
    neck = data.get("neck_circumference_cm")
    n_score = 1 if (neck is not None and neck > 40) else 0

    # G - Gender Male
    gender = data.get("gender", "")
    g_score = 1 if str(gender).lower() == "male" else 0

    total = s_score + t_score + o_score + p_score + b_score + a_score + n_score + g_score

    if total <= 2:
        risk = "Low risk for OSA"
    elif total <= 4:
        risk = "Intermediate risk for OSA"
    else:
        risk = "High risk for OSA"

    result = {
        "patient_id": data["patient_id"],
        "components": {
            "S - Snoring (loud)": s_score,
            "T - Tired/sleepy": t_score,
            "O - Observed apneas": o_score,
            "P - Pressure (hypertension)": p_score,
            "B - BMI > 35 kg/m2": b_score,
            "A - Age > 50": a_score,
            "N - Neck circumference > 40 cm": n_score,
            "G - Gender Male": g_score,
        },
        "BMI": round(bmi, 1) if bmi else None,
        "Age": age,
        "Neck_circumference_cm": neck,
        "stop_bang_score": total,
        "risk_category": risk,
    }
    return result


async def main():
    parser = argparse.ArgumentParser(description="STOP-BANG Score Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    data = await get_patient_data(args.patient_id)
    result = calculate_stop_bang(data)

    print("=" * 60)
    print("STOP-BANG Score for Obstructive Sleep Apnea")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    if result['Age'] is not None:
        print(f"Age: {result['Age']} years")
    if result['BMI'] is not None:
        print(f"BMI: {result['BMI']} kg/m2")
    if result['Neck_circumference_cm'] is not None:
        print(f"Neck circumference: {result['Neck_circumference_cm']} cm")
    print("-" * 60)
    print("Component Scores:")
    for component, score in result["components"].items():
        print(f"  {component}: {score}")
    print("-" * 60)
    print(f"STOP-BANG Total Score: {result['stop_bang_score']} / 8")
    print(f"Risk Category: {result['risk_category']}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())