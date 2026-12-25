#!/usr/bin/env python3
"""
Solitary Pulmonary Nodule (SPN) Malignancy Risk Score - Mayo Clinic Model

Estimates the probability of malignancy in a solitary pulmonary nodule
based on clinical and radiographic features using the Mayo Clinic logistic
regression model (Swensen et al., 1997).
"""

import argparse
import asyncio
import json
import math
import os
import re

from mymcp.manager import MCPManager


def parse_sql_result(result_str):
    """Parse the nested SQL result from MCP executor."""
    data = json.loads(result_str)
    # Result format: [{"sql_id": 0, "result": [...]}]
    if isinstance(data, list) and len(data) > 0:
        inner = data[0].get("result", [])
        return inner
    return []


async def get_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Retrieve patient data from the EHR database."""

    # Get patient age from examination_report
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT DISTINCT patient_age FROM examination_report WHERE patient_id = '{patient_id}' AND patient_age IS NOT NULL LIMIT 1"
        }
    )
    age_rows = parse_sql_result(age_result)
    age = age_rows[0]["patient_age"] if age_rows else None

    # Get medical history for smoking and cancer history
    history_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT DISTINCT medical_history FROM examination_report WHERE patient_id = '{patient_id}' AND medical_history IS NOT NULL AND medical_history != ''"
        }
    )
    history_rows = parse_sql_result(history_result)
    medical_history = " ".join([h["medical_history"] for h in history_rows]).lower() if history_rows else ""

    # Determine smoking status
    smoking = 0
    if "smoker" in medical_history or "smoking" in medical_history or "nicotine" in medical_history:
        smoking = 1

    # Determine extrathoracic cancer history (>5 years ago)
    cancer_history = 0
    if "extrathoracic" in medical_history or "malignancy" in medical_history:
        # Check if it mentions >5 years or remote
        if "5 year" in medical_history or "remote" in medical_history:
            cancer_history = 1

    # Get CT findings for nodule characteristics
    ct_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT exam_findings, exam_conclusion FROM examination_report WHERE patient_id = '{patient_id}' AND (exam_item_name ILIKE '%CT%' OR exam_item_name ILIKE '%chest%') AND (exam_findings ILIKE '%nodule%' OR exam_conclusion ILIKE '%nodule%')"
        }
    )
    ct_rows = parse_sql_result(ct_result)

    nodule_diameter_mm = None
    spiculation = 0
    upper_lobe = 0

    if ct_rows:
        findings = " ".join([
            ct_rows[0].get("exam_findings", "") + " " + ct_rows[0].get("exam_conclusion", "")
        ]).lower()

        # Extract nodule diameter
        diameter_match = re.search(r'(\d+(?:\.\d+)?)\s*mm', findings)
        if diameter_match:
            nodule_diameter_mm = float(diameter_match.group(1))

        # Check for spiculation
        if "spicul" in findings:
            spiculation = 1

        # Check for upper lobe location
        if "upper lobe" in findings:
            upper_lobe = 1

    # Also check diagnostic records for additional history
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT diagnosis_name FROM diagnostic_record WHERE patient_id = '{patient_id}'"
        }
    )
    diag_rows = parse_sql_result(diag_result)
    diag_names = " ".join([d["diagnosis_name"].lower() for d in diag_rows])

    # Refine smoking from diagnostic records if not found
    if smoking == 0 and ("smoker" in diag_names or "nicotine" in diag_names or "smoking" in diag_names):
        smoking = 1

    return {
        "age": age,
        "smoking": smoking,
        "extrathoracic_cancer_history": cancer_history,
        "nodule_diameter_mm": nodule_diameter_mm,
        "spiculation": spiculation,
        "upper_lobe": upper_lobe,
    }


def calculate_spn_malignancy_risk(age, smoking, cancer_history, nodule_diameter_mm, spiculation, upper_lobe):
    """
    Calculate the SPN Malignancy Risk using the Mayo Clinic Model.

    Formula:
    x = -6.8272 + (0.0391 * age) + (0.7917 * smoking) + (1.3388 * cancer_history)
        + (0.1274 * nodule_diameter_mm) + (1.0407 * spiculation) + (0.7838 * upper_lobe)

    Probability = e^x / (1 + e^x)
    """
    x = (-6.8272
         + (0.0391 * age)
         + (0.7917 * smoking)
         + (1.3388 * cancer_history)
         + (0.1274 * nodule_diameter_mm)
         + (1.0407 * spiculation)
         + (0.7838 * upper_lobe))

    probability = math.exp(x) / (1 + math.exp(x))

    if probability < 0.05:
        risk_category = "Low"
    elif probability <= 0.65:
        risk_category = "Intermediate"
    else:
        risk_category = "High"

    return {
        "linear_predictor": round(x, 4),
        "probability_malignancy": round(probability, 4),
        "probability_percent": round(probability * 100, 1),
        "risk_category": risk_category,
        "inputs": {
            "age": age,
            "smoking": bool(smoking),
            "extrathoracic_cancer_history": bool(cancer_history),
            "nodule_diameter_mm": nodule_diameter_mm,
            "spiculation": bool(spiculation),
            "upper_lobe": bool(upper_lobe),
        },
        "contributions": {
            "intercept": -6.8272,
            "age": round(0.0391 * age, 4),
            "smoking": round(0.7917 * smoking, 4),
            "cancer_history": round(1.3388 * cancer_history, 4),
            "nodule_diameter": round(0.1274 * nodule_diameter_mm, 4),
            "spiculation": round(1.0407 * spiculation, 4),
            "upper_lobe": round(0.7838 * upper_lobe, 4),
        }
    }


async def main():
    parser = argparse.ArgumentParser(description="SPN Malignancy Risk Score (Mayo Clinic Model)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        patient_data = await get_patient_data(args.patient_id, manager)

        # Validate required data
        if patient_data["age"] is None:
            print("ERROR: Could not determine patient age")
            return
        if patient_data["nodule_diameter_mm"] is None:
            print("ERROR: Could not determine nodule diameter from CT report")
            return

        # Calculate risk
        result = calculate_spn_malignancy_risk(
            age=patient_data["age"],
            smoking=patient_data["smoking"],
            cancer_history=patient_data["extrathoracic_cancer_history"],
            nodule_diameter_mm=patient_data["nodule_diameter_mm"],
            spiculation=patient_data["spiculation"],
            upper_lobe=patient_data["upper_lobe"],
        )

        # Output results
        print("=" * 60)
        print("SPN Malignancy Risk Score (Mayo Clinic Model)")
        print("=" * 60)
        print()
        print("Patient Inputs:")
        for key, val in result["inputs"].items():
            print(f"  {key}: {val}")
        print()
        print("Individual Contributions to Linear Predictor:")
        for key, val in result["contributions"].items():
            print(f"  {key}: {val}")
        print()
        print(f"Linear Predictor: {result['linear_predictor']}")
        print(f"Probability of Malignancy: {result['probability_percent']}%")
        print(f"Risk Category: {result['risk_category']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
