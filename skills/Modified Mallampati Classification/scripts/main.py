#!/usr/bin/env python3
"""
Modified Mallampati Classification Calculator

Classifies oropharyngeal airway visualization to predict difficult intubation.
Queries patient data from EHR database and provides risk assessment.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# Mallampati classification definitions
MALLAMPATI_CLASSES = {
    1: {
        "visible_structures": "Soft palate, uvula, fauces, anterior and posterior tonsillar pillars",
        "difficulty": "Easy",
        "difficult_intubation_rate": "~2-5%",
        "risk_level": "Low",
    },
    2: {
        "visible_structures": "Soft palate, uvula, fauces (pillars obscured by base of tongue)",
        "difficulty": "Moderate",
        "difficult_intubation_rate": "~4-8%",
        "risk_level": "Mildly Increased",
    },
    3: {
        "visible_structures": "Soft palate and only base of uvula visible",
        "difficulty": "Difficult",
        "difficult_intubation_rate": "~8-15%",
        "risk_level": "Significantly Increased",
    },
    4: {
        "visible_structures": "Only hard palate visible (soft palate not visible at all)",
        "difficulty": "Very Difficult",
        "difficult_intubation_rate": "~11-26%",
        "risk_level": "High",
    },
}


def parse_mallampati_from_text(text: str) -> dict:
    """Parse airway assessment findings from examination report text."""
    result = {
        "mallampati_class": None,
        "mouth_opening_cm": None,
        "thyromental_distance_cm": None,
        "neck_mobility_degrees": None,
        "mandibular_protrusion": None,
        "obesity": None,
        "obstructive_sleep_apnea": None,
    }

    if not text:
        return result

    text_lower = text.lower()

    # Parse Mallampati class
    mp_match = re.search(
        r"mallampati\s+(?:class\s+)?(?:iv|4|iii|3|ii|2|i|1)", text_lower
    )
    if mp_match:
        mp_str = mp_match.group()
        if "iv" in mp_str or "4" in mp_str:
            result["mallampati_class"] = 4
        elif "iii" in mp_str or "3" in mp_str:
            result["mallampati_class"] = 3
        elif "ii" in mp_str or "2" in mp_str:
            result["mallampati_class"] = 2
        elif "i" in mp_str or "1" in mp_str:
            result["mallampati_class"] = 1

    # Fallback: infer from oropharyngeal description
    if result["mallampati_class"] is None:
        if "only hard palate" in text_lower or "hard palate only" in text_lower:
            result["mallampati_class"] = 4
        elif "base of uvula" in text_lower and "soft palate" in text_lower:
            result["mallampati_class"] = 3
        elif "uvula" in text_lower and "fauces" in text_lower and "pillars" not in text_lower:
            result["mallampati_class"] = 2
        elif "pillars" in text_lower and "uvula" in text_lower and "fauces" in text_lower:
            result["mallampati_class"] = 1

    # Parse mouth opening
    mo_match = re.search(r"(?:inter-incisor distance|mouth opening)\s*[:\s]*(\d+\.?\d*)\s*cm", text_lower)
    if mo_match:
        result["mouth_opening_cm"] = float(mo_match.group(1))

    # Parse thyromental distance
    tmd_match = re.search(r"thyromental distance\s*[:\s]*(\d+\.?\d*)\s*cm", text_lower)
    if tmd_match:
        result["thyromental_distance_cm"] = float(tmd_match.group(1))

    # Parse neck mobility
    nm_match = re.search(r"(?:flexion plus extension|cervical)\s*.*?(\d+)\s*degrees", text_lower)
    if nm_match:
        result["neck_mobility_degrees"] = float(nm_match.group(1))

    # Parse mandibular protrusion
    if "unable to advance" in text_lower or "no effective prognath" in text_lower:
        result["mandibular_protrusion"] = "no"
    elif "able to advance" in text_lower or "prognath" in text_lower and "no" not in text_lower:
        result["mandibular_protrusion"] = "yes"

    # Parse obesity
    if "obesity" in text_lower or "obese" in text_lower:
        result["obesity"] = True

    # Parse OSA
    if "obstructive sleep apnea" in text_lower or " osa" in text_lower or "cpap" in text_lower:
        result["obstructive_sleep_apnea"] = True

    return result


def assess_difficult_airway(params: dict) -> dict:
    """Compute Mallampati classification and difficult airway risk assessment."""
    mallampati_class = params.get("mallampati_class")

    # Get Mallampati class info
    if mallampati_class and mallampati_class in MALLAMPATI_CLASSES:
        class_info = MALLAMPATI_CLASSES[mallampati_class]
    else:
        class_info = {
            "visible_structures": "Unknown - insufficient data",
            "difficulty": "Unknown",
            "difficult_intubation_rate": "Unknown",
            "risk_level": "Cannot determine",
        }

    # Count additional risk factors
    additional_risk_factors = []

    if params.get("mouth_opening_cm") is not None:
        if params["mouth_opening_cm"] < 3.0:
            additional_risk_factors.append(
                f"Limited mouth opening ({params['mouth_opening_cm']} cm < 3 cm)"
            )
        elif params["mouth_opening_cm"] < 4.0:
            additional_risk_factors.append(
                f"Borderline mouth opening ({params['mouth_opening_cm']} cm, ideal >=4 cm)"
            )

    if params.get("thyromental_distance_cm") is not None:
        if params["thyromental_distance_cm"] < 6.0:
            additional_risk_factors.append(
                f"Short thyromental distance ({params['thyromental_distance_cm']} cm < 6 cm)"
            )
        elif params["thyromental_distance_cm"] < 6.5:
            additional_risk_factors.append(
                f"Borderline thyromental distance ({params['thyromental_distance_cm']} cm, normal >=6.5 cm)"
            )

    if params.get("neck_mobility_degrees") is not None:
        if params["neck_mobility_degrees"] < 80:
            additional_risk_factors.append(
                f"Reduced cervical mobility ({params['neck_mobility_degrees']} degrees < 80 degrees)"
            )

    if params.get("mandibular_protrusion") == "no":
        additional_risk_factors.append(
            "Unable to protrude mandible (Class B/C protrusion)"
        )

    if params.get("obesity"):
        additional_risk_factors.append("Obesity")

    if params.get("obstructive_sleep_apnea"):
        additional_risk_factors.append("Obstructive sleep apnea")

    # Generate clinical recommendation
    num_risk_factors = len(additional_risk_factors)

    if mallampati_class == 4:
        if num_risk_factors >= 3:
            recommendation = (
                "CRITICAL: Mallampati Class IV with multiple additional risk factors. "
                "Anticipated VERY DIFFICULT airway. Activate difficult airway protocol. "
                "Ensure senior anesthesiologist/intensivist present. Prepare video laryngoscope, "
                "supraglottic airway rescue, and emergency surgical airway readiness. "
                "Consider awake fiberoptic intubation if time permits. "
                "Limit intubation attempts to avoid 'cannot intubate, cannot oxygenate' scenario."
            )
        elif num_risk_factors >= 1:
            recommendation = (
                "HIGH RISK: Mallampati Class IV with additional risk factors. "
                "Anticipated difficult airway. Have difficult airway equipment immediately available "
                "(video laryngoscope, supraglottic airway, cricothyrotomy kit). "
                "Consider awake intubation approach. Limit attempts."
            )
        else:
            recommendation = (
                "INCREASED RISK: Mallampati Class IV. High likelihood of difficult intubation. "
                "Prepare alternative airway devices and have a backup plan. "
                "Consider video laryngoscopy as first-line approach."
            )
    elif mallampati_class == 3:
        recommendation = (
            "MODERATE-HIGH RISK: Mallampati Class III. Significantly increased risk of difficult intubation. "
            "Prepare alternative airway devices and have a backup plan. "
            "Consider video laryngoscopy."
        )
    elif mallampati_class == 2:
        recommendation = (
            "MILD RISK: Mallampati Class II. Mildly increased risk. Standard approach usually sufficient "
            "but have difficult airway equipment available."
        )
    elif mallampati_class == 1:
        recommendation = (
            "LOW RISK: Mallampati Class I. Low risk of difficult intubation. "
            "Standard airway management expected to be straightforward."
        )
    else:
        recommendation = "Unable to determine Mallampati class from available data."

    return {
        "mallampati_class": mallampati_class,
        "mallampati_description": class_info["visible_structures"],
        "intubation_difficulty": class_info["difficulty"],
        "difficult_intubation_rate": class_info["difficult_intubation_rate"],
        "risk_level": class_info["risk_level"],
        "additional_risk_factors": additional_risk_factors,
        "number_of_additional_risk_factors": num_risk_factors,
        "clinical_recommendation": recommendation,
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Modified Mallampati Classification Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID for assessment"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    # Initialize MCP Manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination report for airway assessment
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT exam_findings, medical_history, exam_conclusion
                       FROM examination_report
                       WHERE patient_id = '{patient_id}'
                       AND (exam_type ILIKE '%airway%' OR exam_item_name ILIKE '%airway%')
                       LIMIT 1"""
        },
    )

    # Parse examination report results
    exam_findings = ""
    medical_history = ""
    if exam_result:
        try:
            if isinstance(exam_result, str):
                exam_data = json.loads(exam_result)
            else:
                exam_data = exam_result
            # Handle format: [{"sql_id": 0, "result": [{...}]}]
            if isinstance(exam_data, list) and len(exam_data) > 0:
                first_item = exam_data[0]
                if isinstance(first_item, dict) and "result" in first_item:
                    rows = first_item["result"]
                elif isinstance(first_item, dict):
                    rows = [first_item]
                else:
                    rows = exam_data
            elif isinstance(exam_data, dict):
                rows = exam_data.get("result", [exam_data])
            else:
                rows = []
            if rows and len(rows) > 0:
                row = rows[0] if isinstance(rows[0], dict) else {}
                exam_findings = row.get("exam_findings", "") or ""
                medical_history = row.get("medical_history", "") or ""
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as e:
            print(f"DEBUG: Error parsing exam_result: {e}")

    # Query admission record for physical examination and past medical history
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT physical_examination, past_medical_history
                       FROM admission_record
                       WHERE patient_id = '{patient_id}'
                       LIMIT 1"""
        },
    )

    physical_exam = ""
    past_medical_history = ""
    if admit_result:
        try:
            if isinstance(admit_result, str):
                admit_data = json.loads(admit_result)
            else:
                admit_data = admit_result
            # Handle format: [{"sql_id": 0, "result": [{...}]}]
            if isinstance(admit_data, list) and len(admit_data) > 0:
                first_item = admit_data[0]
                if isinstance(first_item, dict) and "result" in first_item:
                    rows = first_item["result"]
                elif isinstance(first_item, dict):
                    rows = [first_item]
                else:
                    rows = admit_data
            elif isinstance(admit_data, dict):
                rows = admit_data.get("result", [admit_data])
            else:
                rows = []
            if rows and len(rows) > 0:
                row = rows[0] if isinstance(rows[0], dict) else {}
                physical_exam = row.get("physical_examination", "") or ""
                past_medical_history = row.get("past_medical_history", "") or ""
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as e:
            print(f"DEBUG: Error parsing admit_result: {e}")

    # Query vital signs for weight
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT weight, height
                       FROM vital_signs
                       WHERE patient_id = '{patient_id}'
                       ORDER BY measure_time DESC LIMIT 1"""
        },
    )

    weight = None
    height = None
    if vitals_result:
        try:
            if isinstance(vitals_result, str):
                vitals_data = json.loads(vitals_result)
            else:
                vitals_data = vitals_result
            # Handle format: [{"sql_id": 0, "result": [{...}]}]
            if isinstance(vitals_data, list) and len(vitals_data) > 0:
                first_item = vitals_data[0]
                if isinstance(first_item, dict) and "result" in first_item:
                    rows = first_item["result"]
                elif isinstance(first_item, dict):
                    rows = [first_item]
                else:
                    rows = vitals_data
            elif isinstance(vitals_data, dict):
                rows = vitals_data.get("result", [vitals_data])
            else:
                rows = []
            if rows and len(rows) > 0:
                row = rows[0] if isinstance(rows[0], dict) else {}
                weight = row.get("weight")
                height = row.get("height")
                if weight:
                    weight = float(weight)
                if height:
                    height = float(height)
        except (json.JSONDecodeError, KeyError, IndexError, ValueError, TypeError) as e:
            print(f"DEBUG: Error parsing vitals_result: {e}")

    # Combine all text for parsing
    combined_text = " ".join(
        [exam_findings, medical_history, physical_exam, past_medical_history]
    )

    # Parse airway assessment parameters
    params = parse_mallampati_from_text(combined_text)

    # Override obesity based on BMI if height is available
    if weight and height and height > 0:
        height_m = height / 100.0
        bmi = weight / (height_m ** 2)
        if bmi >= 30:
            params["obesity"] = True

    # If weight alone is very high without height, flag obesity
    if weight and weight >= 120 and params.get("obesity") is None:
        params["obesity"] = True

    # Perform the assessment
    assessment = assess_difficult_airway(params)

    # Output results
    print("=" * 70)
    print("MODIFIED MALLAMPATI CLASSIFICATION ASSESSMENT")
    print("=" * 70)
    print(f"Patient ID: {patient_id}")
    print()
    print("--- Mallampati Classification ---")
    print(f"Class: {assessment['mallampati_class']}")
    print(f"Description: {assessment['mallampati_description']}")
    print(f"Intubation Difficulty: {assessment['intubation_difficulty']}")
    print(f"Difficult Intubation Rate: {assessment['difficult_intubation_rate']}")
    print(f"Risk Level: {assessment['risk_level']}")
    print()
    print("--- Additional Risk Factors ---")
    if assessment['additional_risk_factors']:
        for i, factor in enumerate(assessment['additional_risk_factors'], 1):
            print(f"  {i}. {factor}")
        print(f"\nTotal additional risk factors: {assessment['number_of_additional_risk_factors']}")
    else:
        print("  None identified")
    print()
    print("--- Clinical Recommendation ---")
    print(assessment['clinical_recommendation'])
    print("=" * 70)

    # Also output as JSON for programmatic use
    result_json = json.dumps(assessment, indent=2)
    print("\nJSON Output:")
    print(result_json)

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())