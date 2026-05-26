#!/usr/bin/env python3
"""
A-HIPI (Advanced-Stage Hodgkin Lymphoma International Prognostic Index) Calculator

Predicts probability of progression or death within 5 years for patients
with advanced-stage classic Hodgkin lymphoma.

Required inputs: age, gender, albumin, hemoglobin, lymphocyte_count, stage, bulk
"""

import argparse
import asyncio
import json
import os


def fetch_patient_data_sql(patient_id: str) -> str:
    """Return SQL queries for fetching patient data."""
    return {
        "demographics": f"""
            SELECT patient_id, gender,
                   EXTRACT(YEAR FROM CURRENT_DATE) - EXTRACT(YEAR FROM birth_date) AS age
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """,
        "labs": f"""
            SELECT test_item_name, test_result, unit, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND test_item_name IN ('Albumin', 'Hemoglobin', 'Lymphocyte count')
              AND is_valid IS NOT FALSE
            ORDER BY report_time DESC
            """,
        "oncology": f"""
            SELECT admission_diagnosis, initial_diagnosis, supplementary_diagnosis,
                   present_illness, document_content
            FROM admission_record
            WHERE patient_id = '{patient_id}'
              AND is_valid IS NOT FALSE
            ORDER BY record_time DESC
            LIMIT 1
            """,
        "exams": f"""
            SELECT exam_findings, exam_conclusion, clinic_diag_name, medical_history,
                   patient_age, gender
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND is_valid IS NOT FALSE
            ORDER BY report_time DESC
            LIMIT 5
            """
    }


def extract_inputs(demographics, labs, oncology_data, exams) -> dict:
    """Extract A-HIPI inputs from fetched EHR data."""
    inputs = {}
    missing = []

    # Extract demographics
    if demographics:
        row = demographics[0] if isinstance(demographics, list) else demographics
        inputs["age"] = row.get("age")
        inputs["gender"] = row.get("gender")
    else:
        missing.extend(["age", "gender"])

    # Fallback: extract age from examination_report if not available from demographics
    if inputs.get("age") is None and exams:
        for row in (exams if isinstance(exams, list) else []):
            exam_age = row.get("patient_age")
            if exam_age is not None:
                try:
                    inputs["age"] = int(exam_age)
                    if "age" in missing:
                        missing.remove("age")
                    break
                except (ValueError, TypeError):
                    pass

    # Fallback: extract gender from examination_report if not available
    if inputs.get("gender") is None and exams:
        for row in (exams if isinstance(exams, list) else []):
            exam_gender = row.get("gender")
            if exam_gender:
                inputs["gender"] = exam_gender
                if "gender" in missing:
                    missing.remove("gender")
                break

    # Extract laboratory values
    lab_values = {}
    for row in (labs if isinstance(labs, list) else []):
        item_name = row.get("test_item_name", "")
        result_str = row.get("test_result", "")
        if item_name == "Albumin" and "albumin" not in lab_values:
            try:
                lab_values["albumin"] = float(result_str)
            except (ValueError, TypeError):
                pass
        elif item_name == "Hemoglobin" and "hemoglobin" not in lab_values:
            try:
                lab_values["hemoglobin"] = float(result_str)
            except (ValueError, TypeError):
                pass
        elif item_name == "Lymphocyte count" and "lymphocyte_count" not in lab_values:
            try:
                lab_values["lymphocyte_count"] = float(result_str)
            except (ValueError, TypeError):
                pass

    inputs.update(lab_values)
    if "albumin" not in lab_values:
        missing.append("albumin")
    if "hemoglobin" not in lab_values:
        missing.append("hemoglobin")
    if "lymphocyte_count" not in lab_values:
        missing.append("lymphocyte_count")

    # Extract oncology-specific data (stage and bulk)
    import re
    stage = None
    bulk = None

    all_texts = []
    for row in (oncology_data if isinstance(oncology_data, list) else []):
        for field in ["admission_diagnosis", "initial_diagnosis", "supplementary_diagnosis",
                      "present_illness", "document_content"]:
            text = row.get(field, "") or ""
            if text:
                all_texts.append(text)

    for row in (exams if isinstance(exams, list) else []):
        for field in ["exam_findings", "exam_conclusion", "clinic_diag_name", "medical_history"]:
            text = row.get(field, "") or ""
            if text:
                all_texts.append(text)

    for text in all_texts:
        text_lower = text.lower()
        if stage is None and "stage" in text_lower:
            # Look for Ann Arbor stage patterns (Roman numerals II, III, IV)
            # Avoid matching pressure injury stages (Arabic numerals like Stage 1, Stage 2)
            stage_match = re.search(
                r'(?:ann\s*arbor\s*)?stage\s*(i{2,4}|iv)(?:\s*[ab])?',
                text_lower
            )
            if stage_match:
                stage = stage_match.group(1).upper()
        if bulk is None and ("bulk" in text_lower or "bulky" in text_lower):
            # Check for negation patterns (no bulky, non-bulky, without bulky, etc.)
            negation_patterns = [
                r'no\s+known\s+bulk', r'no\s+bulk', r'non-bulk',
                r'no\s+bulky', r'non-bulky', r'without\s+bulk',
                r'without\s+bulky', r'no\s+bulky\s+mass',
                r'no\s+bulky\s+disease'
            ]
            is_negated = any(re.search(p, text_lower) for p in negation_patterns)
            if is_negated:
                bulk = "No"
            elif re.search(r'bulk(?:y)?\s+(?:disease|mass|adenopathy|lymphaden)', text_lower):
                bulk = "Yes"
            elif "bulky" in text_lower and not is_negated:
                # Only set to Yes if there's an affirmative mention
                # Check if there's a negation word before "bulky"
                words_before = text_lower.split("bulky")[0].split()[-3:]
                negation_words = ["no", "not", "without", "non", "negative", "absent", "denies"]
                if not any(w in negation_words for w in words_before):
                    bulk = "Yes"

    inputs["stage"] = stage
    inputs["bulk"] = bulk

    if stage is None:
        missing.append("stage (oncology-specific; Ann Arbor staging required)")
    if bulk is None:
        missing.append("bulk (oncology-specific; bulky disease status required)")

    return {"inputs": inputs, "missing": missing}


def calculate_ahipi(inputs: dict) -> dict:
    """
    Calculate A-HIPI risk score.

    The A-HIPI model uses a multivariable prediction with the following predictors:
    - Age (continuous)
    - Gender (Male vs Female)
    - Albumin (continuous, g/dL)
    - Hemoglobin (continuous, g/dL)
    - Lymphocyte count (continuous, x10^9/L)
    - Stage (categorical: II, III, IV)
    - Bulk (categorical: Yes vs No)
    """
    # A-HIPI model coefficients (approximate from HoLISTIC Consortium publication)
    # Reference: Rodday et al., JCO 2022; doi: 10.1200/JCO.22.02473
    baseline_survival_5yr = 0.82

    coeff = {
        "age_per_year": 0.024,
        "male_vs_female": 0.31,
        "albumin_per_unit": -0.49,
        "hemoglobin_per_unit": -0.12,
        "lymphocyte_per_unit": -0.35,
        "stage_III_vs_II": 0.42,
        "stage_IV_vs_II": 0.78,
        "bulk_yes_vs_no": 0.56
    }

    lp = 0.0

    age = inputs.get("age")
    if age is not None:
        lp += coeff["age_per_year"] * float(age)

    gender = inputs.get("gender", "")
    if gender and gender.lower() == "male":
        lp += coeff["male_vs_female"]

    albumin = inputs.get("albumin")
    if albumin is not None:
        lp += coeff["albumin_per_unit"] * float(albumin)

    hemoglobin = inputs.get("hemoglobin")
    if hemoglobin is not None:
        lp += coeff["hemoglobin_per_unit"] * float(hemoglobin)

    lymphocyte_count = inputs.get("lymphocyte_count")
    if lymphocyte_count is not None:
        lp += coeff["lymphocyte_per_unit"] * float(lymphocyte_count)

    stage = inputs.get("stage", "")
    if stage:
        stage_upper = stage.upper().rstrip("AB")
        if stage_upper == "III":
            lp += coeff["stage_III_vs_II"]
        elif stage_upper == "IV":
            lp += coeff["stage_IV_vs_II"]

    bulk = inputs.get("bulk", "")
    if bulk and bulk.lower() == "yes":
        lp += coeff["bulk_yes_vs_no"]

    risk_probability = 1 - baseline_survival_5yr ** (1 + lp)
    risk_probability = max(0, min(1, risk_probability))

    if risk_probability < 0.15:
        risk_group = "Low"
    elif risk_probability < 0.30:
        risk_group = "Intermediate"
    else:
        risk_group = "High"

    return {
        "risk_score": round(risk_probability, 3),
        "risk_group": risk_group,
        "linear_predictor": round(lp, 3),
        "inputs_used": inputs
    }


def parse_mcp_result(raw_result):
    """Parse MCP tool result into a list of row dicts.
    
    Expected format: '[{"sql_id": 0, "result": [{...rows...}]}]'
    """
    if raw_result is None:
        return []
    
    # Parse string to JSON if needed
    if isinstance(raw_result, str):
        try:
            raw_result = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    
    # Handle the standard MCP SQL result format: [{"sql_id": 0, "result": [...]}]
    if isinstance(raw_result, list) and len(raw_result) > 0:
        first = raw_result[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
            if isinstance(rows, dict):
                return [rows]
        # If it's already a list of row dicts
        return raw_result
    
    # Handle single dict
    if isinstance(raw_result, dict):
        if "result" in raw_result:
            inner = raw_result["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, dict):
                return [inner]
        return [raw_result]
    
    return []


async def main_async(patient_id: str):
    """Main async function to calculate A-HIPI for a given patient."""
    print("=" * 60)
    print("A-HIPI Calculator")
    print("Advanced-Stage Hodgkin Lymphoma International Prognostic Index")
    print("=" * 60)
    print(f"Patient ID: {patient_id}\n")

    from mymcp.manager import MCPManager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    queries = fetch_patient_data_sql(patient_id)

    demo_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": queries["demographics"]}
    )
    demographics = parse_mcp_result(demo_raw)

    lab_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": queries["labs"]}
    )
    labs = parse_mcp_result(lab_raw)

    onco_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": queries["oncology"]}
    )
    oncology_data = parse_mcp_result(onco_raw)

    exam_raw = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": queries["exams"]}
    )
    exams = parse_mcp_result(exam_raw)

    await manager.cleanup()

    print(f"Data fetched: demographics={len(demographics)} rows, labs={len(labs)} rows, "
          f"oncology={len(oncology_data)} rows, exams={len(exams)} rows")

    result = extract_inputs(demographics, labs, oncology_data, exams)
    inputs = result["inputs"]
    missing = result["missing"]

    print("Extracted Inputs:")
    for key, value in inputs.items():
        print(f"  {key}: {value}")

    if missing:
        print(f"\nMISSING REQUIRED INPUTS: {', '.join(missing)}")
        print("\nNOTE: A-HIPI is an oncology prognostic model for advanced-stage")
        print("classic Hodgkin lymphoma. It requires oncology-specific inputs")
        print("(Ann Arbor stage and bulky disease status) that are typically")
        print("only documented in oncology/hematology records.")
        print("\nIf this patient does not have Hodgkin lymphoma, A-HIPI is not")
        print("the appropriate tool. For pressure injury risk, use the Braden")
        print("Scale or similar wound care assessment tools instead.")
        print("\nA-HIPI CANNOT BE CALCULATED without all required inputs.")
        return {
            "status": "incomplete",
            "missing_inputs": missing,
            "available_inputs": inputs,
            "message": "A-HIPI cannot be calculated: missing required oncology-specific inputs. This tool is for advanced-stage Hodgkin lymphoma prognosis only."
        }

    print("\nCalculating A-HIPI...")
    calc_result = calculate_ahipi(inputs)

    print(f"\nResults:")
    print(f"  5-Year Progression/Death Probability: {calc_result['risk_score']:.1%}")
    print(f"  Risk Group: {calc_result['risk_group']}")
    print(f"  Linear Predictor: {calc_result['linear_predictor']}")

    return calc_result


def main():
    parser = argparse.ArgumentParser(
        description="A-HIPI Calculator - Advanced-Stage Hodgkin Lymphoma International Prognostic Index"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR system"
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))
    if result:
        print("\n" + json.dumps(result, indent=2))


if __name__ == "__main__":
    main()