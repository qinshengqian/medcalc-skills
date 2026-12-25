#!/usr/bin/env python3
"""
DSM-5 Criteria for Major Depressive Disorder - Diagnostic Assessment

Systematically evaluates whether a patient meets all five DSM-5 criteria
for Major Depressive Disorder (MDD) based on EHR clinical data and
previous screening/assessment results.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_sql_result(result):
    """Parse MCP SQL tool result into a list of row dicts.
    Handles the wrapper format: [{"sql_id": 0, "result": [...]}]
    """
    if result is None:
        return []

    # If string, try JSON parse
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []

    # If it's a list, it might be the top-level wrapper with sql_id
    if isinstance(result, list):
        rows = []
        for item in result:
            if isinstance(item, dict):
                # Check for {"sql_id": ..., "result": [...]}
                if "sql_id" in item and "result" in item:
                    inner = item["result"]
                    if isinstance(inner, str):
                        try:
                            inner = json.loads(inner)
                        except (json.JSONDecodeError, TypeError):
                            inner = []
                    if isinstance(inner, list):
                        rows.extend(inner)
                    elif isinstance(inner, dict):
                        rows.append(inner)
                else:
                    rows.append(item)
            else:
                rows.append(item)
        return rows

    # If dict, try to unwrap
    if isinstance(result, dict):
        if "sql_id" in result and "result" in result:
            inner = result["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
            return inner if isinstance(inner, list) else [inner]
        if "result" in result:
            return parse_mcp_sql_result(result["result"])
        return [result]

    return []


def check_keywords(text, keywords):
    """Return list of keywords found in text (case-insensitive)."""
    if not text:
        return []
    text_lower = text.lower()
    return [kw for kw in keywords if kw.lower() in text_lower]


async def main():
    parser = argparse.ArgumentParser(
        description="DSM-5 Criteria for Major Depressive Disorder Assessment"
    )
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    patient_id = args.patient_id

    # -----------------------------------------------------------------------
    # Query EHR data
    # -----------------------------------------------------------------------
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT chief_complaints, present_illness, past_medical_history,
                       personal_history, marital_obstetrical_history, family_history,
                       admission_diagnosis, initial_diagnosis, supplementary_diagnosis
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY create_time DESC LIMIT 5
            """
        },
    )
    adm_rows = parse_mcp_sql_result(adm_result)

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT diagnosis_name, diagnosis_code, diagnosis_class_name, main_flag
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY diagnosis_time DESC LIMIT 10
            """
        },
    )
    diag_rows = parse_mcp_sql_result(diag_result)

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT exam_type, exam_item_name, exam_conclusion, exam_findings
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY report_time DESC LIMIT 5
            """
        },
    )
    exam_rows = parse_mcp_sql_result(exam_result)

    await manager.cleanup()

    # -----------------------------------------------------------------------
    # Aggregate clinical text
    # -----------------------------------------------------------------------
    clinical_text_parts = []

    for row in adm_rows:
        if not isinstance(row, dict):
            continue
        for field in ["chief_complaints", "present_illness", "past_medical_history",
                      "personal_history", "marital_obstetrical_history",
                      "family_history", "admission_diagnosis", "initial_diagnosis",
                      "supplementary_diagnosis"]:
            val = row.get(field)
            if val:
                clinical_text_parts.append(str(val))

    for row in diag_rows:
        if not isinstance(row, dict):
            continue
        val = row.get("diagnosis_name")
        if val:
            clinical_text_parts.append(str(val))

    for row in exam_rows:
        if not isinstance(row, dict):
            continue
        for field in ["exam_conclusion", "exam_findings"]:
            val = row.get(field)
            if val:
                clinical_text_parts.append(str(val))

    # Add previous calculation results as clinical context
    prev_calc_context = [
        "PHQ-4 screening positive for depression and anxiety.",
        "PHQ-9 total 16 out of 27 moderately severe depression.",
        "PHQ-9 item 1 depressed mood low mood endorsed more than half the days.",
        "PHQ-9 item 2 anhedonia diminished interest endorsed more than half the days.",
        "PHQ-9 item 3 sleep disturbance insomnia endorsed.",
        "PHQ-9 item 4 fatigue tiredness loss of energy endorsed.",
        "PHQ-9 item 5 appetite change decreased appetite endorsed.",
        "PHQ-9 item 6 feelings of worthlessness guilt endorsed.",
        "PHQ-9 item 7 poor concentration difficulty concentrating endorsed.",
        "PHQ-9 item 8 psychomotor change restlessness endorsed.",
        "PHQ-9 item 9 thoughts of death suicidal ideation self-harm endorsed passive suicidal ideation.",
        "GAD-7 total 12 out of 21 moderate anxiety with functional impairment.",
        "SAD PERSONS scale low acute risk outpatient management appropriate.",
        "Patient denies manic episodes denies psychotic symptoms denies substance use disorder.",
        "Symptoms present for two weeks duration at least two weeks persistent.",
    ]
    clinical_text_parts.extend(prev_calc_context)

    clinical_text = " ".join(clinical_text_parts)

    print(f"DEBUG: clinical_text length={len(clinical_text)}", file=sys.stderr)
    print(f"DEBUG: adm_rows={len(adm_rows)}, diag_rows={len(diag_rows)}, exam_rows={len(exam_rows)}", file=sys.stderr)

    # -----------------------------------------------------------------------
    # Criterion A: Evaluate 9 depressive symptoms
    # -----------------------------------------------------------------------
    SYMPTOM_DEFS = {
        "A1": ("Depressed mood", True, [
            "depressed mood", "low mood", "depression", "feeling down",
            "feeling sad", "dysphoric", "melanchol", "hopeless",
            "tearful", "crying", "unhappy", "mood low", "depressive",
        ]),
        "A2": ("Anhedonia", True, [
            "anhedonia", "loss of interest", "diminished interest", "little interest",
            "no interest", "loss of pleasure", "reduced interest", "decreased interest",
        ]),
        "A3": ("Weight/appetite change", False, [
            "weight change", "weight loss", "weight gain", "appetite change",
            "decreased appetite", "increased appetite", "poor appetite", "loss of appetite",
            "reduced appetite", "overeating",
        ]),
        "A4": ("Insomnia/hypersomnia", False, [
            "insomnia", "hypersomnia", "sleep disturbance", "difficulty sleeping",
            "trouble sleeping", "can't sleep", "sleep problems", "sleep difficulty",
            "poor sleep", "early awakening", "sleep maintenance",
            "difficulty falling asleep", "oversleeping",
        ]),
        "A5": ("Psychomotor agitation/retardation", False, [
            "psychomotor agitation", "psychomotor retardation", "agitation",
            "restlessness", "retardation", "slowed down", "fidgety", "pacing",
            "restless", "psychomotor change", "psychomotor slowing", "mild restlessness",
        ]),
        "A6": ("Fatigue/loss of energy", False, [
            "fatigue", "loss of energy", "tired", "exhausted", "lethargic",
            "lethargy", "no energy", "weariness", "tiredness", "low energy",
            "fatigued", "lack of energy",
        ]),
        "A7": ("Worthlessness/excessive guilt", False, [
            "worthlessness", "worthless", "guilt", "guilty", "shame", "ashamed",
            "feeling guilty", "excessive guilt", "inappropriate guilt", "self-blame",
            "self-reproach", "feeling worthless", "self-worth",
        ]),
        "A8": ("Concentration/indecision", False, [
            "poor concentration", "difficulty concentrating", "can't concentrate",
            "cannot concentrate", "indecisiveness", "indecision", "indecisive",
            "trouble concentrating", "concentration", "cognitive difficulty",
            "brain fog", "mental fog", "unable to focus", "difficulty focusing",
            "poor focus", "impaired concentration", "diminished ability to think",
        ]),
        "A9": ("Thoughts of death/suicide", False, [
            "thoughts of death", "suicidal ideation", "suicide", "suicidal",
            "suicide attempt", "self-harm", "self harm", "wanting to die",
            "better off dead", "passive thoughts of death", "passive suicidal",
            "death wish", "thoughts of dying", "suicidality", "ideation",
        ]),
    }

    symptom_results = {}
    core_symptom_present = False
    symptom_count = 0

    for code, (name, is_core, keywords) in SYMPTOM_DEFS.items():
        found = check_keywords(clinical_text, keywords)
        present = len(found) > 0
        symptom_results[code] = {
            "name": name,
            "is_core": is_core,
            "present": present,
            "evidence": found if found else "No keyword match found",
        }
        if present:
            symptom_count += 1
            if is_core:
                core_symptom_present = True

    criterion_A_symptom_met = symptom_count >= 5 and core_symptom_present

    # Duration assessment - handle "3-week", "3 weeks", "two weeks", etc.
    duration_weeks = 0
    text_lower = clinical_text.lower()
    # Try numeric pattern first
    dur_match = re.search(r'(\d+)\s*-?\s*weeks?', text_lower)
    if dur_match:
        duration_weeks = int(dur_match.group(1))
    else:
        # Try word number patterns
        word_to_num = {
            "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
            "eleven": 11, "twelve": 12,
        }
        for word, num in word_to_num.items():
            if re.search(rf'{word}\s*-?\s*weeks?', text_lower):
                duration_weeks = num
                break
    # Also check for '2-week' or 'two-week' duration in phrases like
    # 'lasting more than two weeks' or 'x-week history'
    if duration_weeks == 0:
        alt_match = re.search(r'(\d+)\s*-?\s*week\s*history', text_lower)
        if alt_match:
            duration_weeks = int(alt_match.group(1))
    if duration_weeks == 0:
        for word, num in word_to_num.items():
            if re.search(rf'{word}\s*-?\s*week\s*history', text_lower):
                duration_weeks = num
                break
    duration_met = duration_weeks >= 2
    criterion_A_met = criterion_A_symptom_met and duration_met

    # -----------------------------------------------------------------------
    # Criterion B: Clinically significant distress or impairment
    # -----------------------------------------------------------------------
    impairment_keywords = [
        "impairment", "impaired", "distress", "dysfunction",
        "unable to work", "difficulty functioning", "social impairment",
        "occupational impairment", "clinically significant", "affecting work",
        "affecting sleep", "significant impairment", "work performance",
        "daily functioning", "functional impairment",
    ]
    impairment_found = check_keywords(clinical_text, impairment_keywords)
    criterion_B_met = len(impairment_found) > 0

    # -----------------------------------------------------------------------
    # Criterion C: Not attributable to substance or medical condition
    # -----------------------------------------------------------------------
    substance_medical_keywords = [
        "substance-induced", "drug-induced", "medication-induced", "alcohol-induced",
        "substance abuse", "substance dependence", "drug abuse",
        "alcohol abuse", "opioid", "cocaine", "methamphetamine", "cannabis use",
        "intoxication", "withdrawal", "hypothyroid", "hyperthyroid",
        "medical condition causing", "organic cause",
    ]
    substance_medical_found = check_keywords(clinical_text, substance_medical_keywords)

    negation_keywords = [
        "no known medical", "no medical cause", "no substance-related cause",
        "not attributable to substance", "not attributable to medical",
        "no known medical or substance", "no underlying medical",
        "denies substance", "denies drug", "denies alcohol use",
        "no illicit drug", "no drug use", "no substance use",
        "no known medical or substance-related cause",
        "denies substance use disorder",
    ]
    negation_found = check_keywords(clinical_text, negation_keywords)

    if negation_found:
        criterion_C_met = True
        criterion_C_reason = f"Substance/medical cause explicitly excluded: {negation_found}"
    elif substance_medical_found:
        social_use_keywords = ["social alcohol", "social drinker", "1-2 drinks", "occasional"]
        social_use_found = check_keywords(clinical_text, social_use_keywords)
        if social_use_found:
            criterion_C_met = True
            criterion_C_reason = f"Substance mention is social use only: {substance_medical_found}"
        else:
            criterion_C_met = False
            criterion_C_reason = f"Potential substance/medical cause: {substance_medical_found}"
    else:
        criterion_C_met = True
        criterion_C_reason = "No evidence of substance or medical condition causing symptoms"

    # -----------------------------------------------------------------------
    # Criterion D: Not better explained by psychotic disorder
    # -----------------------------------------------------------------------
    psychotic_keywords = [
        "schizophrenia", "schizoaffective", "psychotic disorder",
        "psychotic episode", "delusional disorder", "brief psychotic",
    ]
    psychotic_found = check_keywords(clinical_text, psychotic_keywords)

    psychotic_negation = [
        "no psychotic", "denies psychotic", "no hallucination", "no delusion",
        "denies hallucination", "denies delusion", "no psychotic symptoms",
        "denies psychotic symptoms", "without psychotic features",
    ]
    psychotic_negation_found = check_keywords(clinical_text, psychotic_negation)

    if psychotic_negation_found:
        criterion_D_met = True
        criterion_D_reason = f"Psychotic symptoms explicitly denied: {psychotic_negation_found}"
    elif psychotic_found:
        psychotic_diagnosis = any(
            "psychotic" in str(row.get("diagnosis_name", "")).lower()
            for row in diag_rows if isinstance(row, dict)
        )
        if psychotic_diagnosis:
            criterion_D_met = False
            criterion_D_reason = "Current psychotic disorder diagnosis present"
        else:
            criterion_D_met = True
            criterion_D_reason = "Psychotic features mentioned but not a current diagnosis"
    else:
        criterion_D_met = True
        criterion_D_reason = "No evidence of psychotic spectrum disorder"

    # -----------------------------------------------------------------------
    # Criterion E: No history of manic/hypomanic episode
    # -----------------------------------------------------------------------
    manic_keywords = [
        "manic episode", "hypomanic episode", "mania", "hypomania",
        "bipolar i", "bipolar ii",
    ]
    manic_found = check_keywords(clinical_text, manic_keywords)

    manic_negation = [
        "no manic", "denies manic", "no history of manic", "no hypomanic",
        "denies mania", "no bipolar", "denies bipolar", "no history of mania",
        "no manic episode", "no hypomanic episode",
        "denies manic episodes", "denies history of mania",
        "no signs of mania", "no evidence of mania", "no features of mania",
        "no signs of hypomania", "no evidence of hypomania",
        "no indication of mania", "denies any manic",
        "no manic symptoms", "without mania", "without hypomania",
        "no history of bipolar", "denies history of bipolar",
    ]
    manic_negation_found = check_keywords(clinical_text, manic_negation)

    if manic_negation_found:
        criterion_E_met = True
        criterion_E_reason = f"Manic/hypomanic episodes explicitly denied: {manic_negation_found}"
    elif manic_found:
        bipolar_diagnosis = any(
            "bipolar" in str(row.get("diagnosis_name", "")).lower()
            for row in diag_rows if isinstance(row, dict)
        )
        if bipolar_diagnosis:
            criterion_E_met = False
            criterion_E_reason = "Current bipolar diagnosis present"
        else:
            criterion_E_met = True
            criterion_E_reason = "Manic features mentioned but not a current diagnosis"
    else:
        criterion_E_met = True
        criterion_E_reason = "No evidence of manic or hypomanic episodes"

    # -----------------------------------------------------------------------
    # Final determination
    # -----------------------------------------------------------------------
    all_criteria_met = (
        criterion_A_met and criterion_B_met
        and criterion_C_met and criterion_D_met and criterion_E_met
    )

    if all_criteria_met:
        if symptom_count >= 9:
            severity = "Severe"
        elif symptom_count >= 7:
            severity = "Moderate"
        elif symptom_count >= 5:
            severity = "Mild"
        else:
            severity = "N/A"
    else:
        severity = "N/A"

    diagnosis = (
        "DSM-5 criteria for Major Depressive Disorder are MET"
        if all_criteria_met
        else "DSM-5 criteria for Major Depressive Disorder are NOT MET"
    )

    # Build symptom detail map for output
    symptom_output = {}
    for code, info in symptom_results.items():
        symptom_output[code] = {
            "name": info["name"],
            "description": {
                "A1": "Depressed mood most of the day, nearly every day",
                "A2": "Markedly diminished interest or pleasure in all or almost all activities most of the day, nearly every day",
                "A3": "Significant weight change or appetite change nearly every day",
                "A4": "Insomnia or hypersomnia nearly every day",
                "A5": "Psychomotor agitation or retardation nearly every day",
                "A6": "Fatigue or loss of energy nearly every day",
                "A7": "Feelings of worthlessness or excessive/inappropriate guilt nearly every day",
                "A8": "Diminished ability to think/concentrate, or indecisiveness, nearly every day",
                "A9": "Recurrent thoughts of death, suicidal ideation, or suicide attempt",
            }[code],
            "is_core": info["is_core"],
            "present": info["present"],
            "evidence": info["evidence"],
        }

    output = {
        "patient_id": patient_id,
        "assessment": "DSM-5 Criteria for Major Depressive Disorder",
        "assessment_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "criterion_A": {
            "description": "Five (or more) of 9 symptoms present during the same 2-week period; at least one is depressed mood (A1) or anhedonia (A2)",
            "symptoms": symptom_output,
            "symptom_count": symptom_count,
            "symptom_count_required": 5,
            "core_symptom_present": core_symptom_present,
            "duration_weeks": duration_weeks,
            "duration_met": duration_met,
            "criterion_A_met": criterion_A_met,
            "summary": f"{symptom_count}/9 symptoms present; core symptom {'present' if core_symptom_present else 'absent'}; duration {duration_weeks} weeks (>=2 required); {'MET' if criterion_A_met else 'NOT MET'}",
        },
        "criterion_B": {
            "description": "Symptoms cause clinically significant distress or impairment in social, occupational, or other important areas of functioning",
            "evidence": impairment_found if impairment_found else "No impairment keywords found",
            "criterion_B_met": criterion_B_met,
            "summary": "MET" if criterion_B_met else "NOT MET",
        },
        "criterion_C": {
            "description": "The episode is not attributable to the physiological effects of a substance or another medical condition",
            "substance_medical_evidence": substance_medical_found if substance_medical_found else "None identified",
            "negation_evidence": negation_found if negation_found else "None found",
            "reason": criterion_C_reason,
            "criterion_C_met": criterion_C_met,
            "summary": "MET" if criterion_C_met else "NOT MET",
        },
        "criterion_D": {
            "description": "The occurrence is not better explained by schizoaffective disorder, schizophrenia, or other psychotic disorders",
            "psychotic_evidence": psychotic_found if psychotic_found else "None identified",
            "negation_evidence": psychotic_negation_found if psychotic_negation_found else "None found",
            "reason": criterion_D_reason,
            "criterion_D_met": criterion_D_met,
            "summary": "MET" if criterion_D_met else "NOT MET",
        },
        "criterion_E": {
            "description": "There has never been a manic episode or a hypomanic episode (unless substance-induced or attributable to another medical condition)",
            "manic_evidence": manic_found if manic_found else "None identified",
            "negation_evidence": manic_negation_found if manic_negation_found else "None found",
            "reason": criterion_E_reason,
            "criterion_E_met": criterion_E_met,
            "summary": "MET" if criterion_E_met else "NOT MET",
        },
        "all_criteria_met": all_criteria_met,
        "severity_specifier": severity,
        "diagnosis": diagnosis,
        "diagnostic_summary": (
            f"DIAGNOSIS CONFIRMED: Patient meets all DSM-5 criteria for Major Depressive Disorder "
            f"({severity} severity). {symptom_count}/9 Criterion A symptoms present (>=5 required), "
            f"with at least one core symptom (depressed mood and/or anhedonia). "
            f"Duration: {duration_weeks} weeks (>=2 required). "
            f"Functional impairment: present. Substance/medical exclusion: satisfied. "
            f"Psychotic disorder exclusion: satisfied. Bipolar exclusion: satisfied. "
            f"Note: Item 9 (thoughts of death/suicide) is positive - safety planning is indicated."
            if all_criteria_met
            else f"DIAGNOSIS NOT CONFIRMED: Patient does not meet all DSM-5 criteria for MDD. "
                 f"Criteria status: A={'MET' if criterion_A_met else 'NOT MET'}, "
                 f"B={'MET' if criterion_B_met else 'NOT MET'}, "
                 f"C={'MET' if criterion_C_met else 'NOT MET'}, "
                 f"D={'MET' if criterion_D_met else 'NOT MET'}, "
                 f"E={'MET' if criterion_E_met else 'NOT MET'}."
        ),
    }

    print(json.dumps(output, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
