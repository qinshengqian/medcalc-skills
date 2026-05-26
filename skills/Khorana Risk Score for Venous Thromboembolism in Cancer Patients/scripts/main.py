#!/usr/bin/env python3
"""
Khorana Risk Score for Venous Thromboembolism in Cancer Patients

Predicts risk of VTE for cancer patients depending on type of cancer and other factors.
"""

import os
import sys
import json
import argparse
import asyncio
import re
from mymcp.manager import MCPManager


def extract_rows_from_mcp_result(mcp_result) -> list:
    """Extract rows from MCP query result, handling various response formats."""
    data = mcp_result

    # If it's a string, try to parse as JSON
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []

    # If it's a dict, look for result key
    if isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            data = inner

    # Now data should be a list of rows
    if isinstance(data, list):
        # Check if it's the format [{"sql_id": 0, "result": [...]}]
        if len(data) > 0 and isinstance(data[0], dict):
            if "result" in data[0]:
                return data[0]["result"]
            else:
                return data
        return data

    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all required patient data from EHR database via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query laboratory results for hemoglobin, platelet count, leukocyte count
    # Order by report_time ASC to get earliest (pre-chemotherapy) values first
    lab_query = f"""
    SELECT test_item_name, test_result, unit, normal_low, normal_high, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
      AND (test_item_name ILIKE '%hemoglobin%'
        OR test_item_name ILIKE '%platelet%'
        OR test_item_name ILIKE '%leukocyte%'
        OR test_item_name ILIKE '%white blood%'
        OR test_item_name ILIKE '%WBC%')
    ORDER BY report_time ASC;
    """

    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query}
    )

    # Query vital signs for height and weight (BMI calculation)
    vitals_query = f"""
    SELECT height, weight
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND height IS NOT NULL AND weight IS NOT NULL
    ORDER BY measure_time DESC
    LIMIT 1;
    """

    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vitals_query}
    )

    # Query diagnostic records for cancer type - check ALL diagnoses
    diag_query = f"""
    SELECT diagnosis_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY diagnosis_time DESC;
    """

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diag_query}
    )

    # Fallback: query admission_record for BMI in text fields
    admit_query = f"""
    SELECT physical_examination, past_medical_history, personal_history, present_illness, supplementary_diagnosis, document_content
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY create_time DESC
    LIMIT 1;
    """

    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_query}
    )

    await manager.cleanup()

    return {
        "labs": lab_result,
        "vitals": vitals_result,
        "diagnosis": diag_result,
        "admission": admit_result
    }


def parse_lab_results(lab_data) -> list:
    """Parse laboratory results into a list of (name, value) tuples to preserve duplicates."""
    rows = extract_rows_from_mcp_result(lab_data)
    labs = []
    for item in rows:
        if isinstance(item, dict):
            name = item.get("test_item_name", "")
            value = item.get("test_result", "")
            if name and value:
                labs.append((name, value))
    return labs


def parse_vitals(vitals_data) -> dict:
    """Parse vital signs into structured values."""
    rows = extract_rows_from_mcp_result(vitals_data)
    if rows and isinstance(rows[0], dict):
        return {
            "height": rows[0].get("height"),
            "weight": rows[0].get("weight")
        }
    return {"height": None, "weight": None}


def extract_bmi_from_text(admit_data) -> float:
    """Extract BMI value from admission_record text fields.
    Searches physical_examination, past_medical_history, personal_history,
    and present_illness fields for BMI information.
    """
    rows = extract_rows_from_mcp_result(admit_data)
    if rows and isinstance(rows[0], dict):
        # Search multiple text fields for BMI
        search_fields = ["physical_examination", "past_medical_history",
                         "personal_history", "present_illness",
                         "supplementary_diagnosis", "document_content"]
        for field in search_fields:
            text = rows[0].get(field, "") or ""
            # Match patterns like "BMI 31.2 kg/m2" or "BMI 31.2" or "BMI: 31.2"
            match = re.search(r'BMI[:\s]+(\d+\.?\d*)', text, re.IGNORECASE)
            if match:
                return float(match.group(1))
    return None


def parse_diagnosis(diag_data) -> str:
    """Parse all diagnoses and determine cancer type for Khorana scoring.
    
    Prioritizes primary cancer diagnosis over extranodal involvement descriptions
    to avoid misclassifying sites of extranodal disease as primary cancers.
    For hematologic malignancies (lymphoma, leukemia, myeloma), always uses
    the High Risk classification regardless of extranodal sites.
    """
    rows = extract_rows_from_mcp_result(diag_data)
    
    # First pass: check for primary hematologic malignancies
    # These should never be reclassified based on extranodal sites
    hematologic_keywords = ["lymphoma", "dlbcl", "b-cell", "hodgkin", "leukemia",
                            "leukaemia", "myeloma", "cll", "aml", "all", "cml",
                            "follicular", "mantle cell", "burkitt", "malt"]
    for row in rows:
        if isinstance(row, dict):
            diag_name = row.get("diagnosis_name", "").lower()
            for kw in hematologic_keywords:
                if kw in diag_name:
                    return "High Risk"  # Lymphoma and hematologic malignancies = High Risk (1 pt)
    
    # Second pass: look for solid tumor classifications, excluding
    # extranodal/metastatic involvement descriptions
    best_cancer_type = "Other"
    priority = {"Other": 0, "High Risk": 1, "Very High Risk": 2}
    for row in rows:
        if isinstance(row, dict):
            diag_name = row.get("diagnosis_name", "")
            diag_lower = diag_name.lower()
            # Skip descriptions of extranodal/metastatic involvement
            # Also skip secondary malignant neoplasms (metastases, not primary cancers)
            if any(kw in diag_lower for kw in ["extranodal", "involvement", "metasta", "secondary malignant"]):
                continue
            cancer_type = classify_cancer_type(diag_name)
            if priority.get(cancer_type, 0) > priority.get(best_cancer_type, 0):
                best_cancer_type = cancer_type
    return best_cancer_type


def classify_cancer_type(diagnosis_name: str) -> str:
    """Classify cancer type according to Khorana categories.
    
    Khorana cancer type categories:
    - Very high risk (2 points): Stomach, Pancreas
    - High risk (1 point): Lung, Lymphoma, Gynecologic, Bladder, Testicular
    - Other (0 points): All other cancer types
    """
    diag_lower = diagnosis_name.lower()

    very_high_risk = ["stomach", "gastric", "pancrea"]
    high_risk = ["lung", "lymphoma", "dlbcl", "b-cell", "gynecologic", "ovarian", "cervical", "endometrial", "bladder", "testicular"]

    for keyword in very_high_risk:
        if keyword in diag_lower:
            return "Very High Risk"

    for keyword in high_risk:
        if keyword in diag_lower:
            return "High Risk"

    return "Other"


def calculate_khorana_score(cancer_type: str, platelet_count: float,
                             hemoglobin: float, leukocyte_count: float,
                             bmi: float) -> dict:
    """Calculate the Khorana Risk Score.
    
    Parameters:
    - cancer_type: classified cancer type (Very High Risk, High Risk, Other)
    - platelet_count: pre-chemotherapy platelet count in x10^9/L
    - hemoglobin: pre-chemotherapy hemoglobin in g/dL
    - leukocyte_count: pre-chemotherapy leukocyte count in x10^9/L
    - bmi: body mass index in kg/m^2
    
    Returns:
    - dict with score, risk category, VTE rate, and individual component points
    """
    score = 0
    components = {}

    # Cancer type
    if cancer_type == "Very High Risk":
        cancer_points = 2
    elif cancer_type == "High Risk":
        cancer_points = 1
    else:
        cancer_points = 0
    score += cancer_points
    components["cancer_type"] = {"value": cancer_type, "points": cancer_points}

    # Platelet count >= 350 x10^9/L
    platelet_points = 1 if platelet_count >= 350 else 0
    score += platelet_points
    components["platelet_count"] = {
        "value": f"{platelet_count} x10^9/L",
        "points": platelet_points,
        "threshold": ">=350 x10^9/L"
    }

    # Hemoglobin < 10 g/dL
    hemoglobin_points = 1 if hemoglobin < 10 else 0
    score += hemoglobin_points
    components["hemoglobin"] = {
        "value": f"{hemoglobin} g/dL",
        "points": hemoglobin_points,
        "threshold": "<10 g/dL"
    }

    # Leukocyte count > 11 x10^9/L
    leukocyte_points = 1 if leukocyte_count > 11 else 0
    score += leukocyte_points
    components["leukocyte_count"] = {
        "value": f"{leukocyte_count} x10^9/L",
        "points": leukocyte_points,
        "threshold": ">11 x10^9/L"
    }

    # BMI >= 35 kg/m^2
    bmi_points = 1 if bmi >= 35 else 0
    score += bmi_points
    components["bmi"] = {
        "value": f"{bmi:.1f} kg/m^2",
        "points": bmi_points,
        "threshold": ">=35 kg/m^2"
    }

    # Determine risk category and VTE rate
    if score == 0:
        risk_category = "Low"
        vte_rate = "0.3–0.8%"
    elif score <= 2:
        risk_category = "Intermediate"
        vte_rate = "1.8–2.0%"
    else:
        risk_category = "High"
        vte_rate = "6.7–7.1%"

    return {
        "khorana_score": score,
        "risk_category": risk_category,
        "vte_rate": vte_rate,
        "components": components
    }


def extract_lab_values(labs: list, key_patterns: list) -> list:
    """Extract all numeric lab values matching key patterns from parsed lab results.
    labs is a list of (name, value) tuples in chronological order (earliest first).
    Returns list of float values in chronological order.
    """
    values = []
    for name, value in labs:
        for pattern in key_patterns:
            if pattern.lower() in name.lower():
                try:
                    values.append(float(value))
                except (ValueError, TypeError):
                    continue
    return values


def extract_lab_value(labs: list, key_patterns: list) -> float:
    """Extract a numeric lab value from parsed lab results (earliest/pre-chemo value)."""
    values = extract_lab_values(labs, key_patterns)
    if values:
        return values[0]  # Return earliest value (pre-chemo baseline)
    return None


def extract_platelet_baseline(labs: list) -> float:
    """Extract pre-chemotherapy platelet count (highest value as baseline).
    Platelets typically drop with chemotherapy, so the highest recorded value
    best represents the pre-chemotherapy baseline.
    """
    values = extract_lab_values(labs, ["platelet count", "platelet"])
    if values:
        return max(values)  # Highest platelet = pre-chemo baseline
    return None


async def main():
    parser = argparse.ArgumentParser(
        description="Khorana Risk Score for VTE in Cancer Patients"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    # Fetch patient data from EHR
    data = await fetch_patient_data(patient_id)

    # Parse lab results
    labs = parse_lab_results(data.get("labs"))
    hemoglobin = extract_lab_value(labs, ["hemoglobin"])
    platelet_count = extract_platelet_baseline(labs)
    leukocyte_count = extract_lab_value(labs, ["leukocyte count", "leukocyte", "white blood", "WBC"])

    # Parse vital signs and calculate BMI
    vitals = parse_vitals(data.get("vitals"))
    height_cm = float(vitals.get("height", 0)) if vitals.get("height") else None
    weight_kg = float(vitals.get("weight", 0)) if vitals.get("weight") else None

    if height_cm and weight_kg:
        height_m = height_cm / 100
        bmi = weight_kg / (height_m ** 2)
    else:
        # Fallback: extract BMI directly from admission record text
        bmi = extract_bmi_from_text(data.get("admission"))

    # Parse diagnosis for cancer type
    cancer_type = parse_diagnosis(data.get("diagnosis"))

    # Validate required data
    missing = []
    if hemoglobin is None:
        missing.append("Hemoglobin")
    if platelet_count is None:
        missing.append("Platelet count")
    if leukocyte_count is None:
        missing.append("Leukocyte count")
    if bmi is None:
        missing.append("BMI (height/weight)")

    if missing:
        print(f"ERROR: Missing required data: {', '.join(missing)}")
        sys.exit(1)

    # Calculate Khorana Risk Score
    result = calculate_khorana_score(
        cancer_type=cancer_type,
        platelet_count=platelet_count,
        hemoglobin=hemoglobin,
        leukocyte_count=leukocyte_count,
        bmi=bmi
    )

    # Print results
    print("=" * 60)
    print("Khorana Risk Score for VTE in Cancer Patients")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Component Scores:")
    for component, details in result["components"].items():
        threshold_info = f" (threshold: {details['threshold']})" if 'threshold' in details else ""
        print(f"  {component}: {details['value']} -> {details['points']} point(s){threshold_info}")
    print()
    print(f"Total Khorana Score: {result['khorana_score']}")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Estimated 2.5-month VTE Rate: {result['vte_rate']}")
    print()
    if result['risk_category'] == 'High':
        print("Recommendation: Consider primary pharmacologic thromboprophylaxis")
        print("  (e.g., apixaban, rivaroxaban, or low-molecular-weight heparin)")
    elif result['risk_category'] == 'Intermediate':
        print("Recommendation: Monitor closely; thromboprophylaxis may be considered")
        print("  based on individual risk-benefit assessment")
    else:
        print("Recommendation: Routine VTE prophylaxis not indicated;")
        print("  standard ambulatory precautions apply")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())