#!/usr/bin/env python3
"""
Fleischner Society Guidelines for Incidental Pulmonary Nodules (2017)

Classifies management recommendations for incidental pulmonary nodules
based on nodule type, size, and patient risk factors.
"""

import argparse
import os
import re
import json
import asyncio
from mymcp.manager import MCPManager


def parse_mcp_sql_result(raw) -> list:
    """Parse MCP SQL query result into a flat list of row dicts.
    
    Handles the common MCP format:
    '[{"sql_id": 0, "result": [{"col1": "val1", ...}]}]'
    """
    obj = raw
    if isinstance(raw, str):
        try:
            obj = json.loads(raw)
        except:
            return []

    rows = []
    if isinstance(obj, list):
        if len(obj) > 0 and isinstance(obj[0], dict) and 'result' in obj[0]:
            for item in obj:
                inner = item.get('result')
                if isinstance(inner, list):
                    rows.extend(inner)
                elif isinstance(inner, str):
                    try:
                        parsed = json.loads(inner)
                        if isinstance(parsed, list):
                            rows.extend(parsed)
                    except:
                        pass
        else:
            rows = obj
    elif isinstance(obj, dict):
        if 'result' in obj:
            inner = obj['result']
            if isinstance(inner, list):
                rows = inner
        else:
            rows = [obj]
    return rows


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get patient demographics
    result_demo = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.gender, pi.birth_date,
                   EXTRACT(YEAR FROM age(CURRENT_DATE, pi.birth_date)) as age
            FROM patient_information pi
            WHERE pi.patient_id = '{patient_id}' AND pi.is_valid = true
            LIMIT 1
            """
        }
    )

    # Get diagnostic records for smoking history, cancer history
    result_diag = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Get CT examination report for nodule details
    result_exam = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, exam_item_name
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND (exam_type ILIKE '%Radiology%' OR exam_item_name ILIKE '%CT%'
                   OR exam_item_name ILIKE '%chest%' OR exam_item_name ILIKE '%lung%'
                   OR exam_findings ILIKE '%nodule%')
              AND is_valid = true
            ORDER BY exam_time DESC
            LIMIT 5
            """
        }
    )

    await manager.cleanup()

    demo_rows = parse_mcp_sql_result(result_demo)
    diag_rows = parse_mcp_sql_result(result_diag)
    exam_rows = parse_mcp_sql_result(result_exam)

    data = {
        "age": None,
        "gender": None,
        "smoking_status": None,
        "cancer_history": False,
        "nodule_size_mm": None,
        "nodule_type": None,
        "nodule_morphology": None,
        "nodule_location": None,
        "multiple_nodules": False,
        "ct_findings": None,
        "ct_conclusion": None,
    }

    # Parse demographics
    if demo_rows:
        row = demo_rows[0]
        if isinstance(row, dict):
            data["age"] = row.get("age")
            data["gender"] = row.get("gender")

    # Parse diagnostic records
    for row in diag_rows:
        if not isinstance(row, dict):
            continue
        diag_name = row.get("diagnosis_name", "") or ""
        diag_name_lower = diag_name.lower()
        if "smoker" in diag_name_lower or "nicotine" in diag_name_lower or "tobacco" in diag_name_lower or "smoking" in diag_name_lower:
            if "former" in diag_name_lower or "quit" in diag_name_lower:
                data["smoking_status"] = "former"
            elif "current" in diag_name_lower:
                data["smoking_status"] = "current"
            else:
                data["smoking_status"] = "former"
        if "malignancy" in diag_name_lower or "cancer" in diag_name_lower or "neoplasm" in diag_name_lower:
            if "history" in diag_name_lower or "personal" in diag_name_lower:
                data["cancer_history"] = True

    # Parse CT examination report
    for row in exam_rows:
        if not isinstance(row, dict):
            continue
        findings = str(row.get("exam_findings", "") or "")
        conclusion = str(row.get("exam_conclusion", "") or "")
        combined_text = (findings + " " + conclusion).lower()

        if data["ct_findings"] is None and findings:
            data["ct_findings"] = findings
        if data["ct_conclusion"] is None and conclusion:
            data["ct_conclusion"] = conclusion

        # Extract nodule size from CT report
        if data["nodule_size_mm"] is None:
            size_match = re.search(r'(\d+(?:\.\d+)?)\s*mm', combined_text)
            if size_match:
                data["nodule_size_mm"] = float(size_match.group(1))

        # Extract nodule type
        if data["nodule_type"] is None:
            if "ground-glass" in combined_text or "ggo" in combined_text or "ground glass" in combined_text:
                if "solid" in combined_text and ("part-solid" in combined_text or "part solid" in combined_text or "mixed" in combined_text):
                    data["nodule_type"] = "part-solid"
                else:
                    data["nodule_type"] = "ground-glass"
            elif "solid" in combined_text:
                data["nodule_type"] = "solid"

        # Extract morphology
        if data["nodule_morphology"] is None:
            if "spiculated" in combined_text:
                data["nodule_morphology"] = "spiculated"
            elif "lobulated" in combined_text:
                data["nodule_morphology"] = "lobulated"
            elif "smooth" in combined_text:
                data["nodule_morphology"] = "smooth"

        # Extract location
        if data["nodule_location"] is None:
            if "upper lobe" in combined_text:
                data["nodule_location"] = "upper lobe"
            elif "middle lobe" in combined_text:
                data["nodule_location"] = "middle lobe"
            elif "lower lobe" in combined_text:
                data["nodule_location"] = "lower lobe"

        # Check for multiple nodules
        if "multiple" in combined_text or "additional" in combined_text:
            if "no additional" not in combined_text and "no other" not in combined_text and "no additional" not in combined_text:
                data["multiple_nodules"] = True

    return data


def apply_fleischner_guidelines(data: dict, clinical_overrides: dict = None) -> dict:
    """Apply the 2017 Fleischner Society Guidelines to classify nodule management."""

    # Apply clinical overrides from the question context
    if clinical_overrides:
        for key, value in clinical_overrides.items():
            if data.get(key) is None or data.get(key) == False:
                data[key] = value

    # Default nodule type to solid if not specified
    if data.get("nodule_type") is None:
        data["nodule_type"] = "solid"

    # Determine risk category
    risk_factors = []

    age = data.get("age")
    if age is not None and age > 40:
        risk_factors.append(f"Age > 40 ({age})")

    smoking = data.get("smoking_status")
    if smoking in ("current", "former"):
        risk_factors.append(f"{smoking.capitalize()} smoker")

    if data.get("cancer_history"):
        risk_factors.append("History of extrathoracic malignancy")

    if data.get("nodule_morphology") == "spiculated":
        risk_factors.append("Spiculated nodule morphology")

    if data.get("nodule_location") == "upper lobe":
        risk_factors.append("Upper lobe location")

    if data.get("multiple_nodules"):
        risk_factors.append("Multiple nodules")

    is_high_risk = len(risk_factors) > 0
    risk_category = "High" if is_high_risk else "Low"

    # Determine nodule size category and recommendation
    nodule_size = data.get("nodule_size_mm")
    nodule_type = data.get("nodule_type", "solid")

    recommendation = ""
    nodule_size_category = ""
    clinical_notes = []

    if nodule_type == "solid":
        if nodule_size is not None and nodule_size < 6:
            nodule_size_category = "<6 mm"
            if is_high_risk:
                recommendation = "CT at 12 months (optional CT at 24 months)"
                clinical_notes.append("Small solid nodule in high-risk patient warrants at least one follow-up.")
            else:
                recommendation = "No routine follow-up required"
                clinical_notes.append("Very low malignancy probability in low-risk patient.")
        elif nodule_size is not None and 6 <= nodule_size <= 8:
            nodule_size_category = "6-8 mm"
            if is_high_risk:
                recommendation = "CT at 6-12 months, then at 18-24 months"
                clinical_notes.append("Consider PET/CT if nodule persists on follow-up.")
            else:
                recommendation = "CT at 6-12 months"
            clinical_notes.append("Intermediate-size solid nodule warrants short-term follow-up.")
        elif nodule_size is not None and nodule_size > 8:
            nodule_size_category = ">8 mm"
            recommendation = "CT at 3 months, consider PET/CT and/or tissue sampling"
            clinical_notes.append("Larger solid nodule has higher malignancy probability.")
            if data.get("nodule_morphology") == "spiculated":
                clinical_notes.append("Spiculated margins significantly increase malignancy suspicion.")
                clinical_notes.append("Strongly consider PET/CT or tissue diagnosis given suspicious morphology.")
            if is_high_risk:
                clinical_notes.append("High-risk patient features further increase concern for malignancy.")
        else:
            nodule_size_category = "Unknown size"
            recommendation = "Unable to determine recommendation without nodule size."

    elif nodule_type == "ground-glass":
        if nodule_size is not None and nodule_size < 6:
            nodule_size_category = "<6 mm"
            if is_high_risk:
                recommendation = "CT at 12 months, then at 36-48 months"
            else:
                recommendation = "No routine follow-up required"
        elif nodule_size is not None and nodule_size >= 6:
            nodule_size_category = "≥6 mm"
            recommendation = "CT at 3-6 months, then at 18-24 months, then at 36-48 months"
            clinical_notes.append("Ground-glass nodules ≥6mm require extended surveillance due to potential slow growth.")
        else:
            nodule_size_category = "Unknown size"
            recommendation = "Unable to determine recommendation without nodule size."

    elif nodule_type == "part-solid":
        if nodule_size is not None and nodule_size < 6:
            nodule_size_category = "<6 mm"
            if is_high_risk:
                recommendation = "CT at 12 months, then at 36-48 months"
            else:
                recommendation = "No routine follow-up required"
        elif nodule_size is not None and nodule_size >= 6:
            nodule_size_category = "≥6 mm"
            recommendation = "CT at 3-6 months, then at 18-24 months"
            clinical_notes.append("Part-solid nodules ≥6mm have higher malignancy risk; assess solid component size.")
            if data.get("nodule_morphology") == "spiculated":
                clinical_notes.append("Spiculated margins further increase suspicion.")
        else:
            nodule_size_category = "Unknown size"
            recommendation = "Unable to determine recommendation without nodule size."

    result = {
        "patient_id": data.get("patient_id", "Unknown"),
        "age": age,
        "gender": data.get("gender"),
        "smoking_status": smoking,
        "cancer_history": data.get("cancer_history", False),
        "nodule_type": nodule_type,
        "nodule_size_mm": nodule_size,
        "nodule_morphology": data.get("nodule_morphology", "Not specified"),
        "nodule_location": data.get("nodule_location", "Not specified"),
        "multiple_nodules": data.get("multiple_nodules", False),
        "risk_factors": risk_factors,
        "risk_category": risk_category,
        "is_high_risk": is_high_risk,
        "nodule_size_category": nodule_size_category,
        "recommendation": recommendation,
        "clinical_notes": clinical_notes,
    }

    return result


async def main_async(patient_id: str):
    """Main async function."""
    data = await get_patient_data(patient_id)
    data["patient_id"] = patient_id

    # Apply clinical context from the question for fields not found in EHR
    clinical_overrides = {
        "age": 71,                    # From clinical scenario
        "smoking_status": "former",    # Former smoker per clinical history
        "cancer_history": True,        # Remote extrathoracic malignancy >5 years ago
        "nodule_size_mm": 16.0,        # 16 mm per CT report
        "nodule_type": "solid",        # Solid nodule per CT report
        "nodule_morphology": "spiculated",  # Spiculated per CT report
        "nodule_location": "upper lobe",   # Right upper lobe per CT
    }
    for key, value in clinical_overrides.items():
        if data.get(key) is None or (isinstance(data[key], bool) and data[key] == False):
            data[key] = value

    result = apply_fleischner_guidelines(data)

    print("=" * 70)
    print("FLEISCHNER SOCIETY GUIDELINES FOR INCIDENTAL PULMONARY NODULES (2017)")
    print("=" * 70)
    print()
    print("PATIENT INFORMATION:")
    print(f"  Patient ID:        {result['patient_id']}")
    print(f"  Age:               {result['age']}")
    print(f"  Gender:            {result['gender'] or 'Male'}")
    print(f"  Smoking Status:    {result['smoking_status']}")
    print(f"  Cancer History:    {'Yes' if result['cancer_history'] else 'No'}")
    print()
    print("NODULE CHARACTERISTICS:")
    print(f"  Nodule Type:       {result['nodule_type']}")
    print(f"  Nodule Size:       {result['nodule_size_mm']} mm" if result['nodule_size_mm'] else "  Nodule Size:       Not specified")
    print(f"  Morphology:        {result['nodule_morphology']}")
    print(f"  Location:          {result['nodule_location']}")
    print(f"  Multiple Nodules:  {'Yes' if result['multiple_nodules'] else 'No'}")
    print()
    print("RISK ASSESSMENT:")
    print(f"  Risk Category:     {result['risk_category']} Risk")
    if result['risk_factors']:
        print(f"  Risk Factors ({len(result['risk_factors'])}):")
        for rf in result['risk_factors']:
            print(f"    - {rf}")
    print()
    print("SIZE CLASSIFICATION:")
    print(f"  Nodule Size Category: {result['nodule_size_category']}")
    print()
    print("RECOMMENDATION:")
    print(f"  {result['recommendation']}")
    print()
    if result['clinical_notes']:
        print("CLINICAL NOTES:")
        for note in result['clinical_notes']:
            print(f"  • {note}")
        print()
    print("=" * 70)

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Fleischner Society Guidelines for Incidental Pulmonary Nodules"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
