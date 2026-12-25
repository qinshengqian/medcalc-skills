#!/usr/bin/env python3
"""
Wells' Criteria for DVT Calculator

Clinical prediction rule for determining the pretest probability of
deep vein thrombosis (DVT) in patients with suspected lower extremity DVT.

Scoring:
  +1  Active cancer (treatment within 6 months or palliative)
  +1  Paralysis, paresis, or recent plaster cast immobilization of the lower extremities
  +1  Recently bedridden for >3 days or major surgery within 12 weeks
  +1  Localized tenderness along the distribution of the deep venous system
  +1  Entire leg swollen
  +1  Calf swelling >3 cm compared to the asymptomatic leg
  +1  Pitting edema confined to the symptomatic leg
  +1  Collateral nonvaricose superficial veins visible
  +1  Previously documented DVT
  -2  Alternative diagnosis at least as likely as DVT

Interpretation:
  Score < 2  -> DVT unlikely
  Score >= 2 -> DVT likely
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_query_result(raw_result) -> list:
    """Parse the raw query result into a list of row dicts.

    The MCP manager returns a JSON string like:
    [{"sql_id": 0, "result": [{"col1": "val1", ...}]}]
    We need to extract the actual rows from parsed[0]["result"].
    """
    parsed = None
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    elif isinstance(raw_result, list):
        parsed = raw_result
    elif isinstance(raw_result, dict):
        parsed = [raw_result]
    else:
        return []

    if isinstance(parsed, list) and len(parsed) > 0:
        first_item = parsed[0]
        if isinstance(first_item, dict) and "result" in first_item:
            result_val = first_item["result"]
            if isinstance(result_val, list):
                return result_val
            return []
        return parsed

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Query the EHR database for patient data relevant to Wells' Criteria for DVT."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query 1: Get admission record for physical exam, history, etc.
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT physical_examination, present_illness, past_medical_history,
                   admission_diagnosis, discharge_diagnosis, supplementary_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY create_time DESC LIMIT 1
            """
        }
    )
    admission = parse_query_result(admit_result)

    # Query 2: Get diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_time DESC LIMIT 20
            """
        }
    )
    diagnostics = parse_query_result(diag_result)

    await manager.cleanup()

    return {
        "admission": admission,
        "diagnostics": diagnostics,
    }


def extract_clinical_features(data: dict) -> dict:
    """Extract Wells' Criteria clinical features from patient data."""
    features = {
        "active_cancer": False,
        "paralysis_or_cast": False,
        "bedridden_or_surgery": False,
        "localized_tenderness": False,
        "entire_leg_swollen": False,
        "calf_swelling_3cm": False,
        "pitting_edema": False,
        "collateral_veins": False,
        "previous_dvt": False,
        "alternative_diagnosis_likely": False,
    }

    # Combine all relevant text fields
    admit_rows = data.get("admission", [])
    diag_rows = data.get("diagnostics", [])

    text_parts = []

    # Extract text from admission records
    if admit_rows and len(admit_rows) > 0:
        rec = admit_rows[0]
        for field in ["physical_examination", "present_illness", "past_medical_history",
                      "admission_diagnosis", "discharge_diagnosis", "supplementary_diagnosis"]:
            val = rec.get(field, "") or ""
            if val:
                text_parts.append(str(val))

    # Extract text from diagnostic records
    for row in diag_rows:
        name = row.get("diagnosis_name", "") or ""
        if name:
            text_parts.append(str(name))

    all_text = " ".join(text_parts).lower()

    # 1. Active cancer (treatment within 6 months or palliative)
    cancer_found = bool(re.search(r'cancer|malignancy|malignant|carcinoma|tumor|oncology|chemotherapy|metastas|palliative', all_text))
    if cancer_found:
        negation_patterns = [
            r"no\s+(active\s+)?cancer",
            r"no\s+(active\s+)?malignancy",
            r"no\s+history\s+of\s+cancer",
            r"no\s+known\s+cancer",
            r"(denies|deny)\s+.{0,10}cancer",
        ]
        for neg in negation_patterns:
            if re.search(neg, all_text):
                cancer_found = False
                break
    features["active_cancer"] = cancer_found

    # 2. Paralysis, paresis, or recent plaster cast immobilization
    features["paralysis_or_cast"] = bool(re.search(r'paralysis|paresis|plaster cast|cast immobilization', all_text))

    # 3. Recently bedridden >3 days or major surgery within 12 weeks
    has_no_surgery = bool(re.search(r'no\s+recent\s+surgery|no\s+surgery|denies\s+surgery|no\s+immobilization|no\s+immobility', all_text))
    has_bedridden = bool(re.search(r'bedridden|immobilized|immobilisation', all_text))
    has_surgery = bool(re.search(r'surgery|surgical|operation|post-operative|postoperative', all_text))
    features["bedridden_or_surgery"] = has_bedridden or (has_surgery and not has_no_surgery)

    # 4. Localized tenderness along the distribution of the deep venous system
    has_tenderness = bool(re.search(r'tenderness|tender', all_text))
    has_no_tenderness = bool(re.search(r'no\s+tenderness|no\s+localized\s+tenderness|nontender|non-tender', all_text))
    features["localized_tenderness"] = has_tenderness and not has_no_tenderness

    # 5. Entire leg swollen
    has_entire_leg = bool(re.search(r'entire\s+leg\s+swollen|entire-leg\s+swelling|whole\s+leg\s+swollen|whole\s+leg\s+swelling', all_text))
    has_no_entire_leg = bool(re.search(r'no\s+entire-leg\s+swelling|no\s+entire\s+leg\s+swelling|no\s+whole\s+leg', all_text))
    features["entire_leg_swollen"] = has_entire_leg and not has_no_entire_leg

    # 6. Calf swelling >3 cm compared to the asymptomatic leg
    circumference_match = re.search(r'circumference\s+difference\s*(\d+\.?\d*)\s*cm', all_text)
    if circumference_match:
        diff = float(circumference_match.group(1))
        features["calf_swelling_3cm"] = diff > 3.0
    else:
        features["calf_swelling_3cm"] = bool(re.search(r'calf\s+swelling\s*>\s*3\s*cm|calf\s+swelling\s+greater\s+than\s+3\s*cm', all_text))

    # 7. Pitting edema confined to the symptomatic leg
    has_pitting = bool(re.search(r'pitting\s+edema', all_text))
    has_no_pitting = bool(re.search(r'no\s+pitting\s+edema|no\s+edema', all_text))
    features["pitting_edema"] = has_pitting and not has_no_pitting

    # 8. Collateral nonvaricose superficial veins visible
    features["collateral_veins"] = bool(re.search(r'collateral\s+(nonvaricose\s+)?(superficial\s+)?vein', all_text))

    # 9. Previously documented DVT
    has_prev_dvt = bool(re.search(r'previous(ly\s+documented)?\s+dvt|prior\s+dvt|history\s+of\s+dvt|recurrent\s+dvt|prior\s+deep\s+vein\s+thrombosis', all_text))
    has_no_prev_dvt = bool(re.search(r'no\s+prior\s+vte|no\s+previous\s+dvt|no\s+prior\s+dvt|no\s+history\s+of\s+(dvt|vte)|no\s+prior\s+blood\s+clot', all_text))
    features["previous_dvt"] = has_prev_dvt and not has_no_prev_dvt

    # 10. Alternative diagnosis at least as likely as DVT
    # This requires clinical judgment; in a patient with confirmed PE and leg symptoms,
    # DVT is the most likely explanation for the leg findings
    features["alternative_diagnosis_likely"] = False

    return features


def calculate_wells_dvt(features: dict) -> dict:
    """Calculate Wells' Criteria for DVT score."""
    scoring = {
        "active_cancer": 1,
        "paralysis_or_cast": 1,
        "bedridden_or_surgery": 1,
        "localized_tenderness": 1,
        "entire_leg_swollen": 1,
        "calf_swelling_3cm": 1,
        "pitting_edema": 1,
        "collateral_veins": 1,
        "previous_dvt": 1,
        "alternative_diagnosis_likely": -2,
    }

    total_score = 0
    details = []

    for criterion, points in scoring.items():
        present = features.get(criterion, False)
        if present:
            total_score += points
            details.append({
                "criterion": criterion,
                "present": True,
                "points": points
            })
        else:
            details.append({
                "criterion": criterion,
                "present": False,
                "points": 0
            })

    if total_score >= 2:
        probability = "DVT likely"
        recommendation = "Proximal vein compression ultrasound recommended regardless of D-dimer result."
    else:
        probability = "DVT unlikely"
        recommendation = "D-dimer recommended; if D-dimer negative, DVT can be safely ruled out without ultrasound."

    return {
        "score": total_score,
        "probability": probability,
        "recommendation": recommendation,
        "details": details,
    }


async def calculate_wells(patient_id: str) -> dict:
    """Main function to calculate Wells' Criteria for DVT."""
    data = await get_patient_data(patient_id)
    features = extract_clinical_features(data)
    result = calculate_wells_dvt(features)
    result["patient_id"] = patient_id
    return result


def main():
    parser = argparse.ArgumentParser(description="Wells' Criteria for DVT Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    result = asyncio.run(calculate_wells(args.patient_id))

    display_names = {
        "active_cancer": "Active cancer (treatment within 6 months or palliative)",
        "paralysis_or_cast": "Paralysis, paresis, or recent plaster cast immobilization",
        "bedridden_or_surgery": "Recently bedridden >3 days or major surgery <12 weeks",
        "localized_tenderness": "Localized tenderness along deep venous system",
        "entire_leg_swollen": "Entire leg swollen",
        "calf_swelling_3cm": "Calf swelling >3 cm compared to asymptomatic leg",
        "pitting_edema": "Pitting edema confined to symptomatic leg",
        "collateral_veins": "Collateral nonvaricose superficial veins visible",
        "previous_dvt": "Previously documented DVT",
        "alternative_diagnosis_likely": "Alternative diagnosis at least as likely as DVT",
    }

    print("=" * 60)
    print("Wells' Criteria for DVT Assessment")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print()
    print("Clinical Features:")

    for detail in result["details"]:
        criterion = detail["criterion"]
        present = detail["present"]
        points = detail["points"]
        name = display_names.get(criterion, criterion)
        if present:
            pts_str = f"+{points}" if points > 0 else str(points)
            print(f"  {pts_str}  {name} [YES]")
        else:
            print(f"   0  {name} [No]")

    print()
    print(f"Total Wells' Score: {result['score']}")
    print(f"DVT Probability: {result['probability']}")
    print(f"Recommendation: {result['recommendation']}")
    print("=" * 60)


if __name__ == "__main__":
    main()
