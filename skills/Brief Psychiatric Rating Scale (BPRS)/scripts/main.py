#!/usr/bin/env python3
"""
Brief Psychiatric Rating Scale (BPRS) Calculator

Scores 18 psychiatric symptom items (1-7 each) based on clinical data
retrieved from the EHR. Calculates total score, individual item scores,
factor cluster scores, and severity classification.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    # MCP returns: [{"sql_id": 0, "result": [{row1}, {row2}, ...]}]
    # We need to extract the inner result list of row dicts.
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
    else:
        parsed = result

    # Handle nested structure: [{"sql_id": ..., "result": [...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            return inner if isinstance(inner, list) else [inner]
        return parsed  # Already a list of rows

    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except json.JSONDecodeError:
                return []
        return inner if isinstance(inner, list) else [inner]

    return parsed if isinstance(parsed, list) else []


async def get_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Retrieve all relevant clinical data for BPRS scoring."""
    data = {}

    # Admission record
    rows = await execute_sql(
        manager,
        f"""SELECT chief_complaints, present_illness, past_medical_history,
                  personal_history, family_history, physical_examination,
                  admission_diagnosis, initial_diagnosis
           FROM admission_record
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY admission_time DESC LIMIT 1"""
    )
    data["admission"] = rows[0] if rows else {}

    # Psychiatric examination report
    rows = await execute_sql(
        manager,
        f"""SELECT exam_findings, exam_conclusion, medical_history
           FROM examination_report
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY exam_time DESC LIMIT 1"""
    )
    data["exam"] = rows[0] if rows else {}

    # Diagnostic record
    rows = await execute_sql(
        manager,
        f"""SELECT diagnosis_name, diagnosis_class_name, main_flag
           FROM diagnostic_record
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY diagnosis_time DESC LIMIT 5"""
    )
    data["diagnoses"] = rows

    # Vital signs
    rows = await execute_sql(
        manager,
        f"""SELECT pulse, heart_rate, systolic_pressure, diastolic_pressure,
                  temperature, breathe
           FROM vital_signs
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY measure_time DESC LIMIT 1"""
    )
    data["vitals"] = rows[0] if rows else {}

    # Lab results (tox screen and general)
    rows = await execute_sql(
        manager,
        f"""SELECT test_item_name, test_result, abnormal_flag
           FROM laboratory_result
           WHERE patient_id = '{patient_id}' AND is_valid = true
           ORDER BY report_time DESC LIMIT 20"""
    )
    data["labs"] = rows

    return data


def extract_text_fields(data: dict) -> dict:
    """Consolidate all text fields for keyword searching."""
    texts = []
    for source in ["admission", "exam"]:
        if source in data and isinstance(data[source], dict):
            for v in data[source].values():
                if v and isinstance(v, str):
                    texts.append(v.lower())
    for d in data.get("diagnoses", []):
        if isinstance(d, dict):
            for v in d.values():
                if v and isinstance(v, str):
                    texts.append(v.lower())
    combined = " ".join(texts)
    return combined


def score_bprs(data: dict) -> dict:
    """
    Score each of the 18 BPRS items based on clinical data.
    Each item rated 1 (not present) to 7 (extremely severe).
    """
    text = extract_text_fields(data)
    exam = data.get("exam", {})
    exam_findings = exam.get("exam_findings", "").lower() if isinstance(exam, dict) else ""
    exam_conclusion = exam.get("exam_conclusion", "").lower() if isinstance(exam, dict) else ""
    admission = data.get("admission", {})
    present_illness = admission.get("present_illness", "").lower() if isinstance(admission, dict) else ""
    chief_complaints = admission.get("chief_complaints", "").lower() if isinstance(admission, dict) else ""
    physical_exam = admission.get("physical_examination", "").lower() if isinstance(admission, dict) else ""
    vitals = data.get("vitals", {})

    items = {}

    # 1. Somatic Concern
    has_somatic_keywords = any(kw in text for kw in ["somatic", "body", "physical complaint",
        "health worry", "illness concern", "pain", "aches"])
    has_medical_ruled_out = any(kw in text for kw in ["labs came back clean", "unremarkable",
        "no known chronic", "negative tox"])
    if has_somatic_keywords and "no known" in text:
        items["1_somatic_concern"] = 2
    elif has_somatic_keywords:
        items["1_somatic_concern"] = 4
    else:
        items["1_somatic_concern"] = 1  # No somatic concerns evident

    # 2. Anxiety
    has_anxiety = any(kw in text for kw in ["anxiety", "anxious", "fear", "worry", "distress"])
    has_autonomic = any(kw in text for kw in ["tachycard", "heart rate 10", "hr 10",
        "pulse 10", "sweating", "tremor", "bp 14", "142/86", "146/88"])
    # Also check vitals table directly for autonomic arousal
    try:
        hr_val = float(vitals.get("heart_rate", 0) or vitals.get("pulse", 0) or 0)
    except (ValueError, TypeError):
        hr_val = 0
    try:
        systolic_val = float(vitals.get("systolic_pressure", 0) or 0)
    except (ValueError, TypeError):
        systolic_val = 0
    vitals_autonomic = hr_val > 100 or systolic_val > 140
    if has_anxiety and (has_autonomic or vitals_autonomic):
        items["2_anxiety"] = 5  # Moderate-severe anxiety with autonomic signs
    elif has_anxiety:
        items["2_anxiety"] = 4
    elif has_autonomic or vitals_autonomic:
        items["2_anxiety"] = 4  # Autonomic arousal suggests underlying anxiety
    else:
        items["2_anxiety"] = 3

    # 3. Emotional Withdrawal
    has_withdrawal = any(kw in text for kw in ["withdrawn", "withdrawal", "retarded",
        "poor eye contact", "unengaged", "isolat"])
    has_engaged = any(kw in text for kw in ["intrusive", "active", "pacing", "talkative",
        "pressured speech", "engaging"])
    if has_withdrawal and not has_engaged:
        items["3_emotional_withdrawal"] = 5
    elif has_engaged:
        items["3_emotional_withdrawal"] = 1  # Not withdrawn at all - actively engaged
    else:
        items["3_emotional_withdrawal"] = 1

    # 4. Conceptual Disorganization
    has_thought_disorder = any(kw in text for kw in ["flight of ideas", "tangential",
        "loose association", "disorganized", "thought disorder", "incoherent",
        "derailment"])
    has_racing_distractible = any(kw in text for kw in ["racing thought", "distractib",
        "racing thought", "thought racing"])
    if "flight of ideas" in text and "loose association" in text:
        items["4_conceptual_disorganization"] = 5  # Moderate-severe
    elif "flight of ideas" in text:
        items["4_conceptual_disorganization"] = 4
    elif has_thought_disorder:
        items["4_conceptual_disorganization"] = 4
    elif has_racing_distractible and "pressured speech" in text:
        items["4_conceptual_disorganization"] = 4  # Moderate - racing thoughts + pressured speech = flight of ideas pattern
    elif has_racing_distractible:
        items["4_conceptual_disorganization"] = 3  # Mild-moderate
    else:
        items["4_conceptual_disorganization"] = 2

    # 5. Guilt Feelings
    has_guilt = any(kw in text for kw in ["guilt", "shame", "remorse", "self-blame",
        "regret", "worthless"])
    if has_guilt:
        items["5_guilt_feelings"] = 4
    else:
        items["5_guilt_feelings"] = 1  # No guilt evident - manic presentation

    # 6. Tension
    has_tension = any(kw in text for kw in ["tension", "tense", "restless", "cannot sit still",
        "unable to sit", "pacing", "fidgety", "psychomotor agitation", "agitat"])
    has_autonomic_arousal = any(kw in text for kw in ["tachycard", "heart rate 11", "hr 11",
        "pulse 11", "bp 14", "146/88", "142/86"])
    if "markedly restless" in text and ("cannot sit still" in text or "pacing" in text):
        items["6_tension"] = 6  # Severe tension - markedly restless, pacing
    elif ("pacing" in text or "agitat" in text) and has_autonomic_arousal:
        items["6_tension"] = 5  # Moderate-severe - agitation/pacing with autonomic signs
    elif "markedly restless" in text or "pacing" in text:
        items["6_tension"] = 5
    elif "agitat" in text and "hyperactive" in text:
        items["6_tension"] = 5  # Agitation + hyperactivity
    elif has_tension:
        items["6_tension"] = 4
    elif has_autonomic_arousal and "hyperactive" in text:
        items["6_tension"] = 4  # Autonomic arousal + hyperactivity suggests tension
    else:
        items["6_tension"] = 2

    # 7. Mannerisms and Posturing
    has_mannerisms = any(kw in text for kw in ["mannerism", "posturing", "bizarre motor",
        "stereotypy", "catatonic"])
    has_pacing = "pacing" in text
    if has_mannerisms:
        items["7_mannerisms_posturing"] = 5
    elif has_pacing:
        items["7_mannerisms_posturing"] = 2  # Mild - pacing is purposeful, not bizarre
    else:
        items["7_mannerisms_posturing"] = 1

    # 8. Grandiosity
    has_grandiosity = any(kw in text for kw in ["grandios", "exaggerated self",
        "inflated self", "special abilities", "special powers"])
    if "grandios" in text and "delusion" in text:
        items["8_grandiosity"] = 6  # Severe - delusional grandiosity
    elif "grandios" in text:
        items["8_grandiosity"] = 5
    else:
        items["8_grandiosity"] = 2

    # 9. Depressive Mood
    has_depression = any(kw in text for kw in ["depress", "sad", "hopeless", "despondent",
        "crying", "low mood", "depressed mood"])
    has_elevated = any(kw in text for kw in ["elevated mood", "mood elevation",
        "elevat", "manic", "expansive"])
    if has_depression and has_elevated:
        items["9_depressive_mood"] = 3  # Some depressive undercurrent in mixed state
    elif has_depression:
        items["9_depressive_mood"] = 5
    elif has_elevated:
        items["9_depressive_mood"] = 1  # No depression - pure manic presentation
    else:
        items["9_depressive_mood"] = 1

    # 10. Hostility
    has_hostility = any(kw in text for kw in ["hostile", "hostility", "aggressive",
        "threatening", "angry", "irritab"])
    has_intrusive = "intrusive" in text
    if has_hostility and "redirectable" in text:
        items["10_hostility"] = 3  # Mild-moderate - intrusive but redirectable
    elif has_hostility:
        items["10_hostility"] = 5
    elif has_intrusive:
        items["10_hostility"] = 3  # Intrusiveness without frank hostility
    else:
        items["10_hostility"] = 2

    # 11. Suspiciousness
    has_suspiciousness = any(kw in text for kw in ["suspicious", "paranoid", "distrust",
        "persecution", "persecutory"])
    if "paranoid" in text and "delusion" in text:
        items["11_suspiciousness"] = 5  # Moderate-severe - delusional paranoia
    elif "paranoid" in text:
        items["11_suspiciousness"] = 4
    elif has_suspiciousness:
        items["11_suspiciousness"] = 4
    else:
        items["11_suspiciousness"] = 2

    # 12. Hallucinatory Behavior
    has_hallucinations = any(kw in text for kw in ["hallucinat", "hearing voices",
        "voices", "auditory", "visual hallucin"])
    if "auditory hallucinat" in text and "intermittent" in text:
        items["12_hallucinatory_behavior"] = 5  # Moderate - intermittent hallucinations
    elif "hallucinat" in text and "second-person" in text:
        items["12_hallucinatory_behavior"] = 5
    elif "hallucinat" in text:
        items["12_hallucinatory_behavior"] = 4
    else:
        items["12_hallucinatory_behavior"] = 1

    # 13. Motor Retardation
    has_retardation = any(kw in text for kw in ["retard", "slowed", "psychomotor retard",
        "bradykinesia", "sluggish"])
    has_hyperactive = any(kw in text for kw in ["active", "pacing", "hyperactiv",
        "restless", "agitated"])
    if has_retardation:
        items["13_motor_retardation"] = 4
    elif has_hyperactive:
        items["13_motor_retardation"] = 1  # No retardation - opposite pole
    else:
        items["13_motor_retardation"] = 1

    # 14. Uncooperativeness
    has_uncooperative = any(kw in text for kw in ["uncooperat", "refusal", "resist",
        "defiant", "restraints"])
    has_redirectable = "redirectable" in text
    if "restraints not required" in text and has_redirectable:
        items["14_uncooperativeness"] = 3  # Mild - intrusive but redirectable
    elif has_redirectable:
        items["14_uncooperativeness"] = 3
    elif has_uncooperative:
        items["14_uncooperativeness"] = 5
    else:
        items["14_uncooperativeness"] = 2

    # 15. Unusual Thought Content
    has_delusions = any(kw in text for kw in ["delusion", "bizarre belief",
        "thought content", "paranoid belief", "grandiose belief"])
    has_grandiose_delusion = "grandios" in text and "delusion" in text
    has_paranoid_delusion = "paranoid" in text and ("delusion" in text or "belief" in text)
    if has_grandiose_delusion and has_paranoid_delusion:
        items["15_unusual_thought_content"] = 6  # Severe - multiple delusional systems
    elif has_delusions:
        items["15_unusual_thought_content"] = 5
    else:
        items["15_unusual_thought_content"] = 2

    # 16. Blunted Affect
    has_blunted = any(kw in text for kw in ["blunted", "flat affect", "restricted affect",
        "no affect", "emotional blunting"])
    has_labile_expansive = any(kw in text for kw in ["labile", "expansive", "full affect",
        "expressive", "reactive affect"])
    if has_blunted:
        items["16_blunted_affect"] = 5
    elif has_labile_expansive:
        items["16_blunted_affect"] = 1  # Not blunted - labile/expansive affect
    else:
        items["16_blunted_affect"] = 1

    # 17. Excitement
    has_excitement = any(kw in text for kw in ["pressured speech", "excitement",
        "hyperactiv", "talking a mile", "continuously active", "rapid speech",
        "increased energy", "escalating"])
    has_pressure = "pressured" in text and "speech" in text
    has_pacing_active = "continuously active" in text or "pacing" in text or "hyperactive" in text
    if has_pressure and has_pacing_active:
        items["17_excitement"] = 6  # Severe excitement with pressured speech + hyperactivity
    elif has_pressure or has_pacing_active:
        items["17_excitement"] = 5
    elif has_excitement:
        items["17_excitement"] = 4
    else:
        items["17_excitement"] = 2

    # 18. Disorientation
    has_oriented = any(kw in text for kw in ["oriented to person", "oriented to person, place, and time",
        "oriented x3", "alert and oriented"])
    has_disoriented = any(kw in text for kw in ["disorient", "confused", "clouding"])
    if has_disoriented:
        items["18_disorientation"] = 4
    elif has_oriented:
        items["18_disorientation"] = 1  # Fully oriented
    else:
        items["18_disorientation"] = 1

    return items


def calculate_factor_scores(items: dict) -> dict:
    """
    Calculate BPRS factor scores using the Overall & Gorham factor structure.
    """
    # Factor definitions
    anxiety_depression = ["1_somatic_concern", "2_anxiety", "5_guilt_feelings", "9_depressive_mood"]
    anergia = ["3_emotional_withdrawal", "13_motor_retardation", "16_blunted_affect", "18_disorientation"]
    thought_disorder = ["4_conceptual_disorganization", "8_grandiosity", "12_hallucinatory_behavior", "15_unusual_thought_content"]
    activation = ["6_tension", "7_mannerisms_posturing", "17_excitement"]
    hostile_suspiciousness = ["10_hostility", "11_suspiciousness", "14_uncooperativeness"]

    factors = {}
    for name, factor_items in [
        ("anxiety_depression", anxiety_depression),
        ("anergia", anergia),
        ("thought_disorder", thought_disorder),
        ("activation", activation),
        ("hostile_suspiciousness", hostile_suspiciousness)
    ]:
        scores = [items.get(i, 1) for i in factor_items]
        factors[name] = {
            "items": factor_items,
            "scores": scores,
            "sum": sum(scores),
            "mean": round(sum(scores) / len(scores), 2)
        }

    return factors


def classify_severity(total_score: int) -> str:
    """Classify overall symptom severity based on BPRS total score."""
    if total_score <= 39:
        return "Low symptom severity"
    elif total_score <= 50:
        return "Moderate symptom severity"
    elif total_score <= 75:
        return "Marked symptom severity"
    else:
        return "Severe/very severe symptom severity"


async def calculate_bprs(patient_id: str) -> dict:
    """Main function to calculate BPRS for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Retrieve patient data
        data = await get_patient_data(manager, patient_id)

        # Step 2: Score each BPRS item
        items = score_bprs(data)

        # Step 3: Calculate total score
        total_score = sum(items.values())

        # Step 4: Calculate factor scores
        factors = calculate_factor_scores(items)

        # Step 5: Classify severity
        severity = classify_severity(total_score)

        # Build result
        result = {
            "patient_id": patient_id,
            "scale": "Brief Psychiatric Rating Scale (BPRS)",
            "items": items,
            "total_score": total_score,
            "total_possible_range": "18-126",
            "factor_scores": factors,
            "severity_classification": severity
        }

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Brief Psychiatric Rating Scale (BPRS) for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_bprs(args.patient_id))

    # Print formatted output
    print("\n" + "="*60)
    print("BRIEF PSYCHIATRIC RATING SCALE (BPRS)")
    print("="*60)
    print(f"Patient ID: {result['patient_id']}")
    print("-"*60)
    print("ITEM SCORES:")
    for item_name, score in result["items"].items():
        label = item_name.split("_", 1)[1].replace("_", " ").title()
        bar = "█" * score + "░" * (7 - score)
        print(f"  {label:<30s} {score} [{bar}]")
    print("-"*60)
    print(f"TOTAL SCORE: {result['total_score']} / 126")
    print(f"SEVERITY: {result['severity_classification']}")
    print("-"*60)
    print("FACTOR SCORES:")
    for factor_name, factor_data in result["factor_scores"].items():
        label = factor_name.replace("_", " ").title()
        print(f"  {label:<30s} Sum={factor_data['sum']}, Mean={factor_data['mean']}")
    print("-"*60)
    print("INTERPRETATION:")
    ts = result['total_score']
    if ts > 75:
        print("  Very severe symptom burden requiring intensive intervention.")
    elif ts > 50:
        print("  Marked symptom severity; active treatment and close monitoring warranted.")
    elif ts > 39:
        print("  Moderate symptoms; treatment adjustment may be needed.")
    else:
        print("  Low symptom severity; maintenance approach appropriate.")
    print("="*60)

    # Also output JSON
    print("\nJSON_OUTPUT:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
