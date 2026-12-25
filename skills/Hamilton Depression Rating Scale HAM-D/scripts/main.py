#!/usr/bin/env python3
"""
Hamilton Depression Rating Scale (HAM-D) - 17 Item Version
Clinician-rated depression severity assessment based on EHR data.
"""

import argparse
import json
import os
import asyncio
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP SQL result, extracting actual row data from nested structure."""
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    elif isinstance(result, list):
        parsed = result
    else:
        return []
    # MCP returns [{"sql_id": 0, "result": [{...row data...}]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        for item in parsed:
            if isinstance(item, dict) and "result" in item:
                rows = item["result"]
                if isinstance(rows, list):
                    return rows
    return parsed if isinstance(parsed, list) else []


async def query_patient_data(patient_id: str) -> dict:
    """Query all relevant clinical data from EHR for HAM-D scoring."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT diagnosis_code, diagnosis_name, main_flag FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true"
        }
    )
    data["diagnoses"] = parse_mcp_result(diag_result)

    # Query examination report (psychiatric evaluation - most important for HAM-D)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT exam_findings, exam_conclusion, intact_exam_report, medical_history FROM examination_report WHERE patient_id = '{patient_id}' AND is_valid = true LIMIT 1"
        }
    )
    data["examination"] = parse_mcp_result(exam_result)

    # Query vital signs
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT weight, height, temperature, pulse, systolic_pressure, diastolic_pressure FROM vital_signs WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY create_time DESC LIMIT 1"
        }
    )
    data["vitals"] = parse_mcp_result(vs_result)

    # Query patient information
    pi_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT gender, birth_date, marriage_status FROM patient_information WHERE patient_id = '{patient_id}' AND is_valid = true"
        }
    )
    data["patient_info"] = parse_mcp_result(pi_result)

    await manager.cleanup()
    return data


def extract_clinical_features(data: dict) -> dict:
    """Extract clinical features relevant to HAM-D scoring from EHR data."""
    features = {
        "depressed_mood_severity": 0,
        "guilt_severity": 0,
        "suicide_severity": 0,
        "insomnia_early_severity": 0,
        "insomnia_middle_severity": 0,
        "insomnia_late_severity": 0,
        "work_impairment_severity": 0,
        "retardation_severity": 0,
        "agitation_severity": 0,
        "anxiety_psychic_severity": 0,
        "anxiety_somatic_severity": 0,
        "somatic_gi_severity": 0,
        "somatic_general_severity": 0,
        "genital_symptoms_severity": 0,
        "hypochondriasis_severity": 0,
        "weight_loss_severity": 0,
        "insight": 0,
    }

    # Parse examination findings
    exam_findings = ""
    exam_conclusion = ""
    intact_report = ""
    medical_history = ""

    if data.get("examination"):
        for row in data["examination"]:
            if isinstance(row, dict):
                exam_findings = (row.get("exam_findings") or "").lower()
                exam_conclusion = (row.get("exam_conclusion") or "").lower()
                intact_report = (row.get("intact_exam_report") or "").lower()
                medical_history = (row.get("medical_history") or "").lower()

    combined_text = f"{exam_findings} {exam_conclusion} {intact_report} {medical_history}"

    # --- Item 1: Depressed Mood (0-4) ---
    # 0=absent, 1=sad only on questioning, 2=sad spontaneously reported, 3=despondent/hopeless, 4=inability to feel
    if "unable to feel" in combined_text or "inability to feel" in combined_text:
        features["depressed_mood_severity"] = 4
    elif "hopeless" in combined_text or "despondent" in combined_text:
        features["depressed_mood_severity"] = 3
    elif "depressed mood" in combined_text or "feeling depressed" in combined_text:
        features["depressed_mood_severity"] = 3
    elif "low mood" in combined_text or "depressed" in combined_text or "sad" in combined_text:
        features["depressed_mood_severity"] = 2
    else:
        features["depressed_mood_severity"] = 0

    # --- Item 2: Guilt (0-4) ---
    # 0=absent, 1=self-reproach, 2=ideas of guilt, 3=punishment, 4=delusional guilt
    if "delusional guilt" in combined_text or "deserves punishment" in combined_text:
        features["guilt_severity"] = 4
    elif "punishment" in combined_text and "not punish" not in combined_text:
        features["guilt_severity"] = 3
    elif "worthlessness" in combined_text or "self-criticism" in combined_text or "guilt" in combined_text:
        features["guilt_severity"] = 2
    elif "self-reproach" in combined_text or "self-blame" in combined_text:
        features["guilt_severity"] = 1
    else:
        features["guilt_severity"] = 0

    # --- Item 3: Suicide (0-4) ---
    # 0=absent, 1=life not worth living, 2=wishes dead/passive SI, 3=suicidal ideas/gestures, 4=attempts
    # Handle negations carefully
    has_attempt = False
    for ctx in ["suicide attempt", "attempted suicide", "prior attempts"]:
        if ctx in combined_text:
            idx = combined_text.find(ctx)
            preceding = combined_text[max(0, idx - 40):idx]
            if not ("no " in preceding or "denies" in preceding or "without" in preceding or "not " in preceding):
                has_attempt = True
                break

    if has_attempt:
        features["suicide_severity"] = 4
    elif "suicidal ideation" in combined_text and ("plan" in combined_text or "intent" in combined_text):
        plan_denied = ("denies plan" in combined_text or "no plan" in combined_text or
                       "without plan" in combined_text or "denies intent" in combined_text or
                       "no intent" in combined_text or "without intent" in combined_text)
        if not plan_denied:
            features["suicide_severity"] = 3
        else:
            features["suicide_severity"] = 2
    elif "passive suicidal" in combined_text or "better off dead" in combined_text or "wishes dead" in combined_text:
        features["suicide_severity"] = 2
    elif "life not worth living" in combined_text:
        features["suicide_severity"] = 1
    else:
        features["suicide_severity"] = 0

    # --- Item 4: Insomnia Early (0-2) ---
    # 0=absent, 1=occasional, 2=frequent difficulty falling asleep
    if "difficulty falling asleep" in combined_text or "difficulty initiating" in combined_text or "early insomnia" in combined_text:
        # Check for high-frequency indicators first (specific to this symptom)
        if "nearly every day" in combined_text or "nearly daily" in combined_text or "frequent" in combined_text or "daily" in combined_text:
            features["insomnia_early_severity"] = 2
        elif "occasional" in combined_text:
            features["insomnia_early_severity"] = 1
        else:
            features["insomnia_early_severity"] = 2
    else:
        features["insomnia_early_severity"] = 0

    # --- Item 5: Insomnia Middle (0-2) ---
    # 0=absent, 1=occasional, 2=frequent middle insomnia
    if "frequent awakenings" in combined_text or "maintaining sleep" in combined_text or "difficulty maintaining" in combined_text or "middle insomnia" in combined_text:
        # "frequent awakenings" inherently implies frequent severity
        features["insomnia_middle_severity"] = 2
    else:
        features["insomnia_middle_severity"] = 0

    # --- Item 6: Insomnia Late (0-2) ---
    # 0=absent, 1=occasional, 2=frequent early morning awakening
    if "early morning awakening" in combined_text or "early morning" in combined_text or "late insomnia" in combined_text:
        if "occasional" in combined_text:
            features["insomnia_late_severity"] = 1
        elif "nearly every day" in combined_text or "daily" in combined_text:
            features["insomnia_late_severity"] = 2
        else:
            features["insomnia_late_severity"] = 1
    else:
        features["insomnia_late_severity"] = 0

    # --- Item 7: Work and Activities (0-4) ---
    # 0=normal, 1=thoughts of fatigue, 2=loss of interest, 3=decreased activity/impairment, 4=unable to work
    if "unable to work" in combined_text or "cannot function" in combined_text:
        features["work_impairment_severity"] = 4
    elif ("very difficult" in combined_text or "decreased productivity" in combined_text or "decreased activity" in combined_text) and ("work" in combined_text or "home" in combined_text or "functional" in combined_text):
        features["work_impairment_severity"] = 3
    elif "loss of interest" in combined_text or "little interest" in combined_text:
        features["work_impairment_severity"] = 2
    elif "fatigue" in combined_text or "weakness" in combined_text:
        features["work_impairment_severity"] = 1
    else:
        features["work_impairment_severity"] = 0

    # --- Item 8: Retardation (0-4) ---
    # 0=absent, 1=slight, 2=obvious, 3=difficulty interviewing, 4=stupor
    if "stupor" in combined_text:
        features["retardation_severity"] = 4
    elif "difficulty interviewing" in combined_text or "marked retardation" in combined_text:
        features["retardation_severity"] = 3
    elif "psychomotor retardation" in combined_text:
        # Check if negated
        if "no psychomotor retardation" in combined_text:
            features["retardation_severity"] = 0
        else:
            features["retardation_severity"] = 2
    elif "retardation" in combined_text and "no" not in combined_text.split("retardation")[0][-20:]:
        features["retardation_severity"] = 2
    else:
        features["retardation_severity"] = 0

    # --- Item 9: Agitation (0-4) ---
    # 0=absent, 1=fidgetiness, 2=playing with hands/hair, 3=moving about, 4=hand wringing/nail biting
    if "hand wringing" in combined_text or "nail biting" in combined_text:
        features["agitation_severity"] = 4
    elif "moving about" in combined_text or "pacing" in combined_text:
        features["agitation_severity"] = 3
    elif "mildly fidgety" in combined_text or "mild fidgeting" in combined_text or "mild restlessness" in combined_text:
        features["agitation_severity"] = 1
    elif "fidgety" in combined_text or "fidgeting" in combined_text or "restless" in combined_text or "agitation" in combined_text:
        features["agitation_severity"] = 2
    else:
        features["agitation_severity"] = 0

    # --- Item 10: Anxiety Psychic (0-4) ---
    # 0=absent, 1=tension/irritability, 2=worrying about minor matters, 3=apprehension/fears, 4=fears verbalized
    if "impending doom" in combined_text or ("fear" in combined_text and "something bad" in combined_text):
        features["anxiety_psychic_severity"] = 3
    elif "apprehension" in combined_text:
        features["anxiety_psychic_severity"] = 3
    elif "difficulty controlling worry" in combined_text:
        features["anxiety_psychic_severity"] = 3
    elif "worry" in combined_text or "nervous" in combined_text or "anxious" in combined_text:
        features["anxiety_psychic_severity"] = 2
    elif "tension" in combined_text or "irritability" in combined_text:
        features["anxiety_psychic_severity"] = 1
    else:
        features["anxiety_psychic_severity"] = 0

    # --- Item 11: Anxiety Somatic (0-4) ---
    # 0=absent, 1=mild, 2=moderate, 3=severe, 4=incapacitating
    somatic_anxiety_keywords = ["palpitation", "chest tightness", "sighing", "dry mouth", "sweating", "autonomic"]
    has_somatic = any(kw in combined_text for kw in somatic_anxiety_keywords)
    if has_somatic:
        if "incapacitating" in combined_text:
            features["anxiety_somatic_severity"] = 4
        elif "severe" in combined_text and "anxiet" in combined_text:
            features["anxiety_somatic_severity"] = 3
        elif "mild" in combined_text:
            features["anxiety_somatic_severity"] = 2
        else:
            features["anxiety_somatic_severity"] = 2
    else:
        features["anxiety_somatic_severity"] = 0

    # --- Item 12: Somatic Symptoms GI (0-2) ---
    # 0=absent, 1=loss of appetite/heavy feeling in abdomen, 2=requires laxatives
    if "gi upset" in combined_text or "gastrointestinal" in combined_text or "nausea" in combined_text:
        features["somatic_gi_severity"] = 1
    elif "decreased appetite" in combined_text or "loss of appetite" in combined_text:
        features["somatic_gi_severity"] = 1
    else:
        features["somatic_gi_severity"] = 0

    # --- Item 13: Somatic Symptoms General (0-2) ---
    # 0=absent, 1=mild diffuse, 2=definite loss of energy/fatigability
    if "low energy" in combined_text or "energy low" in combined_text or "definite loss of energy" in combined_text:
        features["somatic_general_severity"] = 2
    elif "fatigability" in combined_text or "fatigue" in combined_text:
        features["somatic_general_severity"] = 2
    elif "heaviness" in combined_text or "diffuse" in combined_text:
        features["somatic_general_severity"] = 1
    else:
        features["somatic_general_severity"] = 0

    # --- Item 14: Genital Symptoms (0-2) ---
    # 0=absent, 1=mild loss of libido, 2=severe loss of libido
    if "decreased libido" in combined_text or "loss of libido" in combined_text:
        features["genital_symptoms_severity"] = 1
    elif "sexual" in combined_text and ("dysfunction" in combined_text or "decreased" in combined_text):
        features["genital_symptoms_severity"] = 1
    else:
        features["genital_symptoms_severity"] = 0

    # --- Item 15: Hypochondriasis (0-4) ---
    # 0=absent, 1=self-absorbed, 2=preoccupied with health, 3=frequent complaints, 4=delusional
    if "delusional" in combined_text and "hypochondriacal" in combined_text:
        features["hypochondriasis_severity"] = 4
    elif "hypochondriacal" in combined_text or "hypochondriasis" in combined_text:
        features["hypochondriasis_severity"] = 2
    else:
        features["hypochondriasis_severity"] = 0

    # --- Item 16: Weight Loss (0-2) ---
    # 0=no weight loss, 1=probable, 2=definite
    if "weight stable" in combined_text or "no notable weight change" in combined_text or "no weight loss" in combined_text:
        features["weight_loss_severity"] = 0
    elif "weight loss" in combined_text or "lost weight" in combined_text:
        features["weight_loss_severity"] = 2
    else:
        features["weight_loss_severity"] = 0

    # --- Item 17: Insight (0-2) ---
    # 0=acknowledges illness, 1=acknowledges possible illness, 2=denies illness
    if "insight and judgment intact" in combined_text or "insight intact" in combined_text:
        features["insight"] = 0
    elif "partial insight" in combined_text:
        features["insight"] = 1
    elif "denies" in combined_text and ("ill" in combined_text or "depressed" in combined_text or "problem" in combined_text):
        features["insight"] = 2
    else:
        features["insight"] = 0

    return features


def calculate_ham_d(features: dict) -> dict:
    """Calculate the HAM-D total score and classify severity."""
    items = [
        {"id": 1, "name": "Depressed Mood", "score": features["depressed_mood_severity"], "max": 4},
        {"id": 2, "name": "Guilt", "score": features["guilt_severity"], "max": 4},
        {"id": 3, "name": "Suicide", "score": features["suicide_severity"], "max": 4},
        {"id": 4, "name": "Insomnia Early", "score": features["insomnia_early_severity"], "max": 2},
        {"id": 5, "name": "Insomnia Middle", "score": features["insomnia_middle_severity"], "max": 2},
        {"id": 6, "name": "Insomnia Late", "score": features["insomnia_late_severity"], "max": 2},
        {"id": 7, "name": "Work and Activities", "score": features["work_impairment_severity"], "max": 4},
        {"id": 8, "name": "Retardation", "score": features["retardation_severity"], "max": 4},
        {"id": 9, "name": "Agitation", "score": features["agitation_severity"], "max": 4},
        {"id": 10, "name": "Anxiety Psychic", "score": features["anxiety_psychic_severity"], "max": 4},
        {"id": 11, "name": "Anxiety Somatic", "score": features["anxiety_somatic_severity"], "max": 4},
        {"id": 12, "name": "Somatic Symptoms GI", "score": features["somatic_gi_severity"], "max": 2},
        {"id": 13, "name": "Somatic Symptoms General", "score": features["somatic_general_severity"], "max": 2},
        {"id": 14, "name": "Genital Symptoms", "score": features["genital_symptoms_severity"], "max": 2},
        {"id": 15, "name": "Hypochondriasis", "score": features["hypochondriasis_severity"], "max": 4},
        {"id": 16, "name": "Weight Loss", "score": features["weight_loss_severity"], "max": 2},
        {"id": 17, "name": "Insight", "score": features["insight"], "max": 2},
    ]

    total = sum(item["score"] for item in items if item["score"] is not None)

    if total <= 7:
        severity = "Normal / No depression"
    elif total <= 13:
        severity = "Mild depression"
    elif total <= 18:
        severity = "Moderate depression"
    elif total <= 22:
        severity = "Severe depression"
    else:
        severity = "Very severe depression"

    return {
        "total_score": total,
        "severity": severity,
        "items": items,
    }


async def main_async(patient_id: str):
    """Main async function."""
    # Query patient data
    data = await query_patient_data(patient_id)

    # Extract clinical features
    features = extract_clinical_features(data)

    # Calculate HAM-D
    result = calculate_ham_d(features)

    # Print results
    print("=" * 60)
    print("HAMILTON DEPRESSION RATING SCALE (HAM-D) - 17 ITEM")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Item Scores:")
    print("-" * 50)
    for item in result["items"]:
        score_str = str(item["score"]) if item["score"] is not None else "N/A"
        print(f"  {item['id']:2d}. {item['name']:<30s} {score_str}/{item['max']}")
    print("-" * 50)
    print(f"  Total Score: {result['total_score']}")
    print(f"  Severity:    {result['severity']}")
    print("=" * 60)
    print()
    print("Interpretation Guide:")
    print("  0-7:   Normal / No depression")
    print("  8-13:  Mild depression")
    print("  14-18: Moderate depression")
    print("  19-22: Severe depression")
    print("  >=23:  Very severe depression")

    # Also output JSON for programmatic use
    print()
    print("JSON_OUTPUT:")
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Hamilton Depression Rating Scale (HAM-D) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
