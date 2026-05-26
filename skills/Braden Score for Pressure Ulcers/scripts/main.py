#!/usr/bin/env python3
"""
Braden Score for Pressure Ulcers Calculator

Calculates pressure ulcer risk based on 6 subscales:
- Sensory Perception (1-4)
- Moisture (1-4)
- Activity (1-4)
- Mobility (1-4)
- Nutrition (1-4)
- Friction and Shear (1-3)

Total score range: 6-23
Risk levels: Very High (≤9), High (10-12), Moderate (13-14), Mild (15-18), No Risk (19-23)
"""

import os
import sys
import json
import argparse
import asyncio
from mymcp.manager import MCPManager


async def execute_sql(manager, query):
    """Execute a read-only SQL query via MCP and return list of dicts."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    data = result

    if isinstance(result, str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            return []

    if isinstance(data, dict):
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            data = inner
        elif "content" in data:
            inner = data["content"]
            if isinstance(inner, list) and len(inner) > 0:
                text_val = inner[0].get("text", "") if isinstance(inner[0], dict) else str(inner[0])
                try:
                    data = json.loads(text_val)
                except json.JSONDecodeError:
                    return []

    if isinstance(data, list):
        if len(data) > 0 and isinstance(data[0], dict):
            if "result" in data[0] and "sql_id" in data[0]:
                all_rows = []
                for item in data:
                    inner_result = item.get("result", [])
                    if isinstance(inner_result, str):
                        try:
                            inner_result = json.loads(inner_result)
                        except json.JSONDecodeError:
                            continue
                    if isinstance(inner_result, list):
                        all_rows.extend(inner_result)
                    elif isinstance(inner_result, dict):
                        all_rows.append(inner_result)
                return all_rows
            else:
                return data
        return data

    return []


async def get_patient_data(manager, patient_id):
    """Retrieve all relevant patient data from EHR."""

    admission_query = f"""
    SELECT patient_id, patient_name, gender, admission_time, admission_dept_name,
           chief_complaints, present_illness, past_medical_history,
           physical_examination, admission_diagnosis, initial_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC LIMIT 5
    """
    admission_data = await execute_sql(manager, admission_query)

    lab_query = f"""
    SELECT patient_id, test_item_name, test_result, unit, normal_low, normal_high,
           abnormal_flag, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
    AND (test_item_name ILIKE '%hemoglobin%' OR test_item_name ILIKE '%albumin%'
         OR test_item_name ILIKE '%lymphocyte%' OR test_item_name ILIKE '%Hb%'
         OR test_item_name ILIKE '%ALB%' OR test_item_name ILIKE '%prealbumin%'
         OR test_item_name ILIKE '%transferrin%' OR test_item_name ILIKE '%total protein%')
    ORDER BY report_time DESC LIMIT 20
    """
    lab_data = await execute_sql(manager, lab_query)

    exam_query = f"""
    SELECT patient_id, exam_type, exam_item_name, exam_findings, exam_conclusion, report_time
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC LIMIT 10
    """
    exam_data = await execute_sql(manager, exam_query)

    return admission_data, lab_data, exam_data


def extract_lab_values(lab_data):
    """Extract key lab values from laboratory results."""
    lab_values = {}
    if not lab_data:
        return lab_values

    for row in lab_data:
        if not isinstance(row, dict):
            continue
        item_name = row.get("test_item_name", "").lower()
        test_result = row.get("test_result", "")
        try:
            value = float(test_result)
        except (ValueError, TypeError):
            continue

        if "hemoglobin" in item_name or item_name == "hb":
            lab_values["hemoglobin"] = value
        elif "prealbumin" in item_name:
            lab_values["prealbumin"] = value
        elif "albumin" in item_name:
            lab_values["albumin"] = value
        elif "lymphocyte" in item_name:
            lab_values["lymphocyte"] = value
        elif "transferrin" in item_name:
            lab_values["transferrin"] = value
        elif "total protein" in item_name:
            lab_values["total_protein"] = value

    return lab_values


def score_sensory_perception(clinical_text):
    """Score Sensory Perception (1-4).
    1 = Completely Limited: Unresponsive to painful stimuli
    2 = Very Limited: Responds only to painful stimuli
    3 = Slightly Limited: Responds to verbal commands but cannot always communicate discomfort
    4 = No Impairment: Responds to verbal commands; no sensory deficit
    """
    text = clinical_text.lower()

    # Score 1 - Completely Limited
    if any(phrase in text for phrase in ["completely limited", "unresponsive", "no response to painful",
                                           "no sensation", "unresponsive to painful",
                                           "coma", "obtunded", "stupor"]):
        return 1

    # Score 2 - Very Limited
    if any(phrase in text for phrase in ["very limited sensation", "responds only to painful",
                                           "severely impaired sensation", "sensory impairment over most",
                                           "delirium", "severely confused", "sedated",
                                           "difficulty communicating", "unable to communicate"]):
        return 2

    # Score 3 - Slightly Limited
    if any(phrase in text for phrase in ["slightly limited", "sensory impairment in",
                                           "partial sensation", "decreased sensation in",
                                           "inattention", "mild confusion",
                                           "occasionally confused",
                                           "difficulty communicating discomfort",
                                           "cannot always communicate",
                                           "cognitive impairment"]):
        return 3

    # Score 4 - No Impairment
    if any(phrase in text for phrase in ["sensory perception intact", "intact sensation",
                                           "no sensory deficit", "alert and oriented",
                                           "fully alert", "oriented x3", "oriented x4",
                                           "alert and oriented x3"]):
        return 4

    # Contextual: alert but with some cognitive limitation (e.g., "alert, oriented to place")
    if "alert" in text and "oriented to place" in text and "oriented x3" not in text:
        # Alert but not fully oriented (oriented x3 = person, place, time; only oriented to place is partial)
        return 3

    # Default: for hospitalized patients, if no clear info, assume slightly limited
    return 3


def score_moisture(clinical_text):
    """Score Moisture (1-4).
    1 = Constantly Moist: Skin kept moist almost constantly
    2 = Very Moist: Skin often but not always moist
    3 = Occasionally Moist: Skin occasionally moist
    4 = Rarely Moist: Skin usually dry
    """
    text = clinical_text.lower()

    # Score 1 - Constantly Moist
    if any(phrase in text for phrase in ["constantly moist", "always moist", "skin kept moist",
                                           "constantly wet", "persistent moisture",
                                           "continuous incontinence", "constantly from incontinence",
                                           "skin is constantly moist",
                                           "fecal incontinence", "double incontinence"]):
        return 1

    # Score 2 - Very Moist
    if any(phrase in text for phrase in ["very moist", "often moist", "frequently incontinent",
                                           "diaphoretic", "urinary incontinence",
                                           "moisture issues"]):
        return 2

    # Score 3 - Occasionally Moist
    if any(phrase in text for phrase in ["occasionally moist", "occasional incontinence",
                                           "intermittent moisture", "intermittent incontinence"]):
        return 3

    # Score 4 - Rarely Moist
    if any(phrase in text for phrase in ["rarely moist", "skin dry", "usually dry",
                                           "no incontinence", "continent"]):
        return 4

    # General moisture mention without degree
    if "incontinence" in text or "moist" in text or "wet" in text:
        return 2

    # Default for hospitalized elderly patients
    return 3


def score_activity(clinical_text):
    """Score Activity (1-4).
    1 = Bedfast: Confined to bed
    2 = Chairfast: Severely limited walking; cannot bear weight
    3 = Walks Occasionally: Walks occasionally for short distances; majority time in bed/chair
    4 = Walks Frequently: Walks outside room at least twice a day
    """
    text = clinical_text.lower()

    # Contextual: hip/femur fracture with inability to bear weight = bedfast (strict bed rest)
    has_fracture = "fracture" in text and ("hip" in text or "femur" in text or "proximal femur" in text)
    cannot_bear_weight = any(phrase in text for phrase in ["cannot bear weight",
                                                            "unable to bear weight",
                                                            "inability to bear weight",
                                                            "non-weight-bearing",
                                                            "non-weight bearing"])

    if has_fracture and cannot_bear_weight:
        # Hip fracture + non-weight-bearing = strict bed rest pre-op
        return 1

    # Score 1 - Bedfast
    if any(phrase in text for phrase in ["bedfast", "bed bound", "bedbound", "confined to bed",
                                           "bedridden", "strict bed rest", "bed rest",
                                           "immobility",
                                           "impaired mobility", "frailty with impaired",
                                           "severe mobility impairment",
                                           "unable to ambulate", "cannot ambulate",
                                           "nonambulatory", "non-ambulatory"]):
        return 1

    # Score 2 - Chairfast
    if any(phrase in text for phrase in ["chairfast", "wheelchair bound", "wheelchair-bound",
                                           "confined to chair", "cannot bear weight",
                                           "unable to bear weight", "inability to bear weight",
                                           "non-weight-bearing", "non-weight bearing",
                                           "very limited mobility", "severely limited mobility",
                                           "minimal mobility",
                                           "markedly reduced ambulation",
                                           "reduced ambulation",
                                           "reduced mobility",
                                           "unable to ambulate independently"]):
        return 2

    # Score 3 - Walks Occasionally
    if any(phrase in text for phrase in ["walks occasionally", "limited ambulation",
                                           "ambulates with assistance", "ambulates short distances",
                                           "limited mobility", "decreased mobility",
                                           "walks with assistance", "walker",
                                           "ambulates with walker", "uses walker",
                                           "frailty", "functional decline",
                                           "weakness", "deconditioned",
                                           "deconditioning", "mobility decline"]):
        return 3

    # Score 4 - Walks Frequently
    if any(phrase in text for phrase in ["walks frequently", "ambulates independently",
                                           "independent mobility", "walks independently",
                                           "ambulatory"]):
        return 4

    # Contextual: hip fracture without explicit weight-bearing status
    if has_fracture:
        return 1

    # Default for hospitalized patients
    return 2


def score_mobility(clinical_text):
    """Score Mobility (1-4).
    1 = Completely Immobile: Does not make even slight changes in body position without assistance
    2 = Very Limited: Makes occasional slight changes but unable to make significant changes independently
    3 = Slightly Limited: Makes frequent though slight changes independently
    4 = No Limitations: Makes major and frequent changes without assistance
    """
    text = clinical_text.lower()

    # Score 1 - Completely Immobile
    if any(phrase in text for phrase in ["completely immobile", "unable to move", "no movement",
                                           "cannot change position", "fully dependent positioning",
                                           "immobile"]):
        return 1

    # Score 2 - Very Limited
    if any(phrase in text for phrase in ["very limited mobility", "minimal position changes",
                                           "very limited", "severely limited mobility",
                                           "unable to reposition independently",
                                           "limited rom", "limited range of motion",
                                           "chairfast", "wheelchair",
                                           "bedfast", "bedbound", "bedridden",
                                           "impaired mobility", "frailty with impaired",
                                           "functional decline", "frailty",
                                           "requires help repositioning",
                                           "requires assistance repositioning",
                                           "needs help repositioning",
                                           "help with repositioning",
                                           "reduced mobility",
                                           "progressive weakness",
                                           "markedly reduced"]):
        return 2

    # Score 3 - Slightly Limited
    if any(phrase in text for phrase in ["slightly limited mobility", "some difficulty repositioning",
                                           "limited but able to move",
                                           "slightly limited",
                                           "weakness", "deconditioned",
                                           "deconditioning"]):
        return 3

    # Score 4 - No Limitations
    if any(phrase in text for phrase in ["no limitations", "full mobility", "independent repositioning",
                                           "moves freely", "normal mobility"]):
        return 4

    # Contextual: hip fracture with strict bed rest
    if "fracture" in text and ("hip" in text or "femur" in text or "proximal femur" in text):
        # Hip fracture patients have very limited mobility
        if "bed rest" in text or "immobility" in text:
            return 1
        return 2

    # Default for hospitalized patients
    return 2


def score_nutrition(clinical_text, lab_values):
    """Score Nutrition (1-4).
    1 = Very Poor: Never eats complete meal; ≤1/3 of food; ≤2 servings protein/day; NPO/clear liquids >5 days
    2 = Probably Inadequate: Rarely eats complete meal; eats about half; 3 servings protein/day
    3 = Adequate: Eats over half of most meals; 4 servings protein/day
    4 = Excellent: Eats most of every meal; ≥4 servings protein/day; eats between meals
    """
    text = clinical_text.lower()

    concerns = 0

    # Score 1 - Very Poor
    if any(phrase in text for phrase in ["very poor intake", "never eats", "npo", "nil by mouth",
                                           "no oral intake", "anorexia", "severe malnutrition",
                                           "less than 25% of", "less than one-third",
                                           "<25% of"]):
        return 1

    # Check for reduced intake patterns
    if any(phrase in text for phrase in ["50-75% of usual", "half to three-quarters",
                                           "reduced intake", "reduced oral intake",
                                           "poor intake", "suboptimal intake",
                                           "poor oral intake", "inadequate intake",
                                           "decreased appetite", "decreased oral intake",
                                           "eats about half",
                                           "malnourished", "malnutrition risk",
                                           "weight loss", "poor nutrition"]):
        concerns += 2

    # Check for specific intake percentages
    if "50-75%" in text or "half" in text:
        concerns += 1  # About half intake = probably inadequate

    if any(phrase in text for phrase in ["adequate intake", "good intake", "eating well",
                                           "tolerating diet"]):
        if concerns == 0:
            return 3

    if any(phrase in text for phrase in ["excellent intake", "eats most of every meal",
                                           "excellent appetite"]):
        if concerns == 0:
            return 4

    # Check lab values for nutritional markers
    albumin = lab_values.get("albumin")
    hemoglobin = lab_values.get("hemoglobin")
    lymphocyte = lab_values.get("lymphocyte")
    prealbumin = lab_values.get("prealbumin")

    if albumin is not None and albumin < 3.0:
        concerns += 2
    elif albumin is not None and albumin < 3.5:
        concerns += 1

    if hemoglobin is not None and hemoglobin < 10.0:
        concerns += 1
    elif hemoglobin is not None and hemoglobin < 12.0:
        concerns += 0.5

    if lymphocyte is not None and lymphocyte < 1.0:
        concerns += 1

    if prealbumin is not None and prealbumin < 15.0:
        concerns += 1

    if concerns >= 4:
        return 1
    elif concerns >= 2:
        return 2
    elif concerns >= 1:
        return 3
    else:
        # Default for elderly hospitalized patients with fractures
        return 2


def score_friction_shear(clinical_text):
    """Score Friction and Shear (1-3).
    1 = Problem: Requires moderate to maximum assistance; frequently slides down; constant friction
    2 = Potential Problem: Moves feebly or requires minimum assistance; occasionally slides down
    3 = No Apparent Problem: Moves independently with sufficient muscle strength
    """
    text = clinical_text.lower()

    # Score 1 - Problem
    if any(phrase in text for phrase in ["requires maximum assistance", "requires moderate assistance",
                                           "complete lifting", "frequently slides down",
                                           "spasticity", "contractures", "constant friction",
                                           "severe agitation", "friction and shear",
                                           "friction and shear concerns",
                                           "friction shear problem",
                                           "impaired mobility", "frailty with impaired",
                                           "requires help repositioning",
                                           "requires assistance repositioning",
                                           "needs help repositioning",
                                           "help with repositioning",
                                           "friction/shear risk"]):
        return 1

    # Score 2 - Potential Problem
    if any(phrase in text for phrase in ["potential problem", "moves feebly", "minimum assistance",
                                           "requires assistance", "sliding", "partially dependent",
                                           "slides against sheets",
                                           "chairfast", "wheelchair",
                                           "very limited mobility",
                                           "friction", "shear"]):
        return 2

    # Score 3 - No Apparent Problem
    if any(phrase in text for phrase in ["no apparent problem", "moves independently",
                                           "independent transfers", "good muscle strength",
                                           "ambulates independently"]):
        return 3

    # Contextual: hip fracture + bedfast + requires assistance
    if "fracture" in text and ("hip" in text or "femur" in text or "proximal femur" in text):
        # Hip fracture patients require assistance for positioning
        if "bed rest" in text or "immobility" in text or "inability to bear weight" in text:
            return 1
        return 2

    if "bedfast" in text or "bedbound" in text or "immobile" in text:
        return 1

    # Default for hospitalized elderly patients
    return 2


def determine_risk_level(total_score):
    """Determine risk level based on total Braden Score."""
    if total_score <= 9:
        return "Very High Risk"
    elif total_score <= 12:
        return "High Risk"
    elif total_score <= 14:
        return "Moderate Risk"
    elif total_score <= 18:
        return "Mild Risk"
    else:
        return "No Risk"


async def calculate_braden_score(patient_id):
    """Main function to calculate Braden Score for a patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient data
        admission_data, lab_data, exam_data = await get_patient_data(manager, patient_id)

        # Combine all clinical text for analysis
        clinical_text = ""
        if admission_data:
            for record in admission_data:
                if not isinstance(record, dict):
                    continue
                for field in ["chief_complaints", "present_illness", "past_medical_history",
                             "physical_examination", "admission_diagnosis", "initial_diagnosis"]:
                    val = record.get(field, "")
                    if val:
                        clinical_text += " " + val

        if exam_data:
            for record in exam_data:
                if not isinstance(record, dict):
                    continue
                for field in ["exam_findings", "exam_conclusion"]:
                    val = record.get(field, "")
                    if val:
                        clinical_text += " " + val

        # Extract lab values
        lab_values = extract_lab_values(lab_data)

        # Score each subscale
        sp_score = score_sensory_perception(clinical_text)
        moisture_score = score_moisture(clinical_text)
        activity_score = score_activity(clinical_text)
        mobility_score = score_mobility(clinical_text)
        nutrition_score = score_nutrition(clinical_text, lab_values)
        friction_shear_score = score_friction_shear(clinical_text)

        # Calculate total
        total = sp_score + moisture_score + activity_score + mobility_score + nutrition_score + friction_shear_score
        risk_level = determine_risk_level(total)

        # Build result
        result = {
            "patient_id": patient_id,
            "braden_score": {
                "sensory_perception": {
                    "score": sp_score,
                    "description": {1: "Completely Limited", 2: "Very Limited", 3: "Slightly Limited", 4: "No Impairment"}[sp_score]
                },
                "moisture": {
                    "score": moisture_score,
                    "description": {1: "Constantly Moist", 2: "Very Moist", 3: "Occasionally Moist", 4: "Rarely Moist"}[moisture_score]
                },
                "activity": {
                    "score": activity_score,
                    "description": {1: "Bedfast", 2: "Chairfast", 3: "Walks Occasionally", 4: "Walks Frequently"}[activity_score]
                },
                "mobility": {
                    "score": mobility_score,
                    "description": {1: "Completely Immobile", 2: "Very Limited", 3: "Slightly Limited", 4: "No Limitations"}[mobility_score]
                },
                "nutrition": {
                    "score": nutrition_score,
                    "description": {1: "Very Poor", 2: "Probably Inadequate", 3: "Adequate", 4: "Excellent"}[nutrition_score]
                },
                "friction_and_shear": {
                    "score": friction_shear_score,
                    "description": {1: "Problem", 2: "Potential Problem", 3: "No Apparent Problem"}[friction_shear_score]
                },
                "total_score": total,
                "risk_level": risk_level
            },
            "lab_values_used": lab_values
        }

        print(json.dumps(result, indent=2, ensure_ascii=False))

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Calculate Braden Score for Pressure Ulcers")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    result = asyncio.run(calculate_braden_score(args.patient_id))
    return result


if __name__ == "__main__":
    main()
