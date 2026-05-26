#!/usr/bin/env python3
"""
DSM-5 Criteria for Bipolar Disorder - Manic Episode Assessment

Systematically evaluates DSM-5 diagnostic criteria for a manic episode
using patient data from the EHR database.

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


# ─── Constants ────────────────────────────────────────────────────────────────

CRITERION_B_SYMPTOMS = [
    "inflated_self_esteem_grandiosity",
    "decreased_need_for_sleep",
    "pressured_speech",
    "flight_of_ideas_racing_thoughts",
    "distractibility",
    "increased_goal_directed_activity_or_agitation",
    "excessive_risky_activities",
]

CRITERION_B_LABELS = {
    "inflated_self_esteem_grandiosity": "Inflated self-esteem or grandiosity",
    "decreased_need_for_sleep": "Decreased need for sleep",
    "pressured_speech": "More talkative or pressured speech",
    "flight_of_ideas_racing_thoughts": "Flight of ideas or racing thoughts",
    "distractibility": "Distractibility",
    "increased_goal_directed_activity_or_agitation": "Increase in goal-directed activity or agitation",
    "excessive_risky_activities": "Excessive involvement in risky activities",
}

# Keywords for symptom detection in clinical text
SYMPTOM_KEYWORDS = {
    "inflated_self_esteem_grandiosity": [
        "grandiose", "grandiosity", "inflated self-esteem", "delusions of grandeur",
        "superior", "special abilities", "exaggerated abilities", "omnipotent",
        "megalomania", "messiah", "chosen one", "mission", "on a mission",
        "excessive self-confidence", "narcissistic", "invincible",
    ],
    "decreased_need_for_sleep": [
        "decreased need for sleep", "little sleep", "without fatigue", "not tired",
        "sleep 1", "sleep 2", "hours per night", "hours of sleep", "insomnia",
        "no fatigue", "without feeling tired", "rarely sleeps", "barely sleeping",
        "haven't needed sleep", "not needing sleep", "decreased sleep",
        "markedly decreased sleep", "1–2 hours", "1-2 hours",
    ],
    "pressured_speech": [
        "pressured speech", "rapid speech", "difficult to interrupt", "talkative",
        "talking nonstop", "non-stop speech", "nonstop talking", "talking rapidly",
        "loud speech", "excessive speech", "pressured", "rapid, pressured",
    ],
    "flight_of_ideas_racing_thoughts": [
        "flight of ideas", "racing thoughts", "racing mind", "thoughts racing",
        "rapid thought", "loose associations", "tangential", "clanging",
        "speeding thoughts", "thought process: flight",
    ],
    "distractibility": [
        "distractib", "attention impaired", "unable to concentrate", "poor concentration",
        "cannot focus", "difficulty focusing", "easily distracted", "distractibility",
        "impaired attention", "poor attention",
    ],
    "increased_goal_directed_activity_or_agitation": [
        "goal-directed activity", "increased activity", "psychomotor activation",
        "agitation", "pacing", "restless", "increased energy", "hyperactive",
        "constantly moving", "cannot sit still", "continuously active",
        "markedly increased", "overtly active", "psychomotor agitation",
    ],
    "excessive_risky_activities": [
        "risky", "impulsive spending", "buying sprees", "sexual indiscretion",
        "risky plans", "impulsive", "reckless", "poor judgment", "risky schemes",
        "dangerous", "poor impulse control", "excessive involvement",
        "risky investments", "impulsivity", "financially reckless",
    ],
}

# Mood keywords
ELEVATED_MOOD_KEYWORDS = [
    "elevated", "euphori", "expansive", "elated", "high", "elevated mood",
    "abnormally elevated", "persistently elevated", "grandiose mood",
]

IRRITABLE_MOOD_KEYWORDS = [
    "irritab", "irritable", "anger", "angry", "hostile", "agitated mood",
    "irritability", "labile", "irritable mood",
]

# Psychotic feature keywords
PSYCHOTIC_KEYWORDS = [
    "hallucination", "delusion", "psychotic", "auditory hallucination",
    "visual hallucination", "paranoid", "suspiciousness", "mood-congruent",
    "mood-incongruent", "bizarre", "thought broadcasting",
]

# Impairment keywords
IMPAIRMENT_KEYWORDS = [
    "impairment", "impair", "unable to function", "dysfunction",
    "occupational", "social functioning", "hospitalization", "hospitalized",
    "admitted", "marked impairment", "significant impairment", "brought by family",
    "cannot work", "unable to work", "daily life", "affecting his life",
    "functional impairment",
]

# Substance exclusion keywords
SUBSTANCE_KEYWORDS = [
    "drug-induced", "substance-induced", "medication-induced", "cocaine",
    "amphetamines", "methamphetamine", "intoxication", "withdrawal",
    "alcohol-induced", "substance use", "substance abuse",
]

MEDICAL_CONDITION_KEYWORDS = [
    "thyroid", "hyperthyroid", "Cushing", "encephalitis", "brain tumor",
    "seizure", "multiple sclerosis", "systemic lupus erythematosus", "lupus",
    "medical condition causing", "delirium", "organic cause",
    "due to medical condition", "secondary to medical",
]


# ─── Helper Functions ─────────────────────────────────────────────────────────

def contains_any(text: str, keywords: list) -> bool:
    """Check if any keyword appears in text (case-insensitive)."""
    text_lower = text.lower()
    for kw in keywords:
        if kw.lower() in text_lower:
            return True
    return False


def find_keyword_evidence(text: str, keywords: list) -> list:
    """Find specific keyword matches in text for evidence."""
    text_lower = text.lower()
    matches = []
    for kw in keywords:
        if kw.lower() in text_lower:
            matches.append(kw)
    return matches


def extract_duration_days(text: str) -> int | None:
    """Attempt to extract duration in days from clinical text."""
    # Look for patterns like "5-day", "five days", "5 days", etc.
    # Numeric patterns
    num_patterns = [
        r'(\d+)\s*-\s*day',
        r'(\d+)\s+days?',
    ]
    for pattern in num_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return int(match.group(1))
            except (IndexError, ValueError):
                continue

    # Handle word-form numbers
    word_map = {"five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                "fourteen": 14, "twenty": 20, "thirty": 30}
    for word, num in word_map.items():
        if f"{word} day" in text.lower():
            return num

    return None


def extract_sleep_hours(text: str) -> str | None:
    """Extract sleep duration information from clinical text."""
    patterns = [
        r'(\d+)\s*[-–]?\s*(\d+)\s*hours?.*?(?:night|sleep|per)',
        r'(?:sleep|sleeping).{0,30}(\d+)\s*[-–]?\s*(\d+)\s*hours?',
        r'(\d+)\s*[-–]?\s*(\d+)\s*hours.{0,20}(?:night|sleep)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return f"{match.group(1)}–{match.group(2)} hours"
    return None


# ─── Database Queries ─────────────────────────────────────────────────────────

async def query_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Query all relevant patient data from EHR database."""

    # Query admission record
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT patient_id, patient_name, gender, chief_complaints, present_illness,
                       past_medical_history, personal_history, family_history,
                       admission_diagnosis, initial_diagnosis, supplementary_diagnosis
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY admission_time DESC LIMIT 5
            """
        }
    )

    # Query psychiatric examination
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT patient_id, exam_type, exam_item_name, exam_findings,
                       exam_conclusion, clinic_diag_name, medical_history
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY exam_time DESC LIMIT 5
            """
        }
    )

    # Query toxicology results
    tox_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT test_item_name, test_result, abnormal_flag
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                AND (test_item_name ILIKE '%%screen%%' OR test_item_name ILIKE '%%tox%%'
                     OR test_item_name ILIKE '%%amphetamine%%' OR test_item_name ILIKE '%%cocaine%%'
                     OR test_item_name ILIKE '%%opiate%%' OR test_item_name ILIKE '%%cannabinoid%%'
                     OR test_item_name ILIKE '%%benzodiaz%%' OR test_item_name ILIKE '%%barbit%%'
                     OR test_item_name ILIKE '%%PCP%%' OR test_item_name ILIKE '%%methadone%%'
                     OR test_item_name ILIKE '%%oxycodone%%' OR test_item_name ILIKE '%%fentanyl%%'
                     OR test_item_name ILIKE '%%ethanol%%' OR test_item_name ILIKE '%%alcohol%%')
                ORDER BY report_time DESC
            """
        }
    )

    # Query vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT pulse, heart_rate, systolic_pressure, diastolic_pressure, temperature
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY measure_time DESC LIMIT 5
            """
        }
    )

    # Parse results
    def parse_sql_result(result):
        try:
            data = json.loads(result)
            if isinstance(data, list) and len(data) > 0:
                if "result" in data[0]:
                    inner = data[0]["result"]
                    if isinstance(inner, list):
                        return inner
                    else:
                        return []
            return []
        except (json.JSONDecodeError, KeyError, IndexError):
            return []

    admission_records = parse_sql_result(admission_result)
    exam_records = parse_sql_result(exam_result)
    tox_records = parse_sql_result(tox_result)
    vitals_records = parse_sql_result(vitals_result)

    return {
        "admission": admission_records,
        "examination": exam_records,
        "toxicology": tox_records,
        "vitals": vitals_records,
    }


# ─── DSM-5 Criteria Evaluation ────────────────────────────────────────────────

def evaluate_criterion_a(clinical_text: str, has_admission_record: bool = False) -> dict:
    """Evaluate Criterion A: Distinct period of elevated/irritable mood AND increased energy."""

    # Determine mood type
    elevated = contains_any(clinical_text, ELEVATED_MOOD_KEYWORDS)
    irritable = contains_any(clinical_text, IRRITABLE_MOOD_KEYWORDS)

    if elevated and irritable:
        mood_type = "Elevated/expansive AND irritable"
    elif elevated:
        mood_type = "Elevated/expansive"
    elif irritable:
        mood_type = "Irritable"
    else:
        mood_type = "Not clearly documented"

    # Check for increased energy/activity
    energy_keywords = [
        "increased energy", "increased activity", "goal-directed activity",
        "hyperactive", "psychomotor activation", "markedly increased",
        "continuously active", "overtly active",
    ]
    increased_energy = contains_any(clinical_text, energy_keywords)

    # Extract duration
    duration_days = extract_duration_days(clinical_text)

    # Check hospitalization (includes ED observation, admission, brought by family for evaluation)
    # Also check if patient has an admission record in the database (ED observation counts)
    hospitalized_keywords = contains_any(clinical_text, [
        "hospitalization", "hospitalized", "admitted", "admission",
        "observation unit", "ed observation", "emergency department",
        "brought by family for safety", "brought by family for evaluation",
        "brought by family",
    ])
    hospitalized = hospitalized_keywords or has_admission_record

    # Duration criterion: ≥7 days OR any duration if hospitalized
    duration_met = False
    if duration_days is not None:
        if duration_days >= 7:
            duration_met = True
        elif hospitalized:
            duration_met = True  # Any duration if hospitalized
    elif hospitalized:
        duration_met = True  # If hospitalized but exact duration unclear, assume met

    # Overall Criterion A
    mood_met = elevated or irritable
    criterion_a_met = mood_met and increased_energy and duration_met

    return {
        "met": criterion_a_met,
        "mood_type": mood_type,
        "elevated_mood_present": elevated,
        "irritable_mood_present": irritable,
        "increased_energy_activity": increased_energy,
        "duration_days": duration_days,
        "duration_criterion_met": duration_met,
        "hospitalized": hospitalized,
        "evidence": f"Mood: {mood_type}; Energy/activity: {'Yes' if increased_energy else 'Not documented'}; Duration: {duration_days} days {'(≥7 days met)' if duration_days and duration_days >= 7 else '(hospitalized, any duration qualifies)' if hospitalized else '(insufficient)'}",
    }


def evaluate_criterion_b(clinical_text: str, mood_type: str) -> dict:
    """Evaluate Criterion B: Associated symptoms (≥3 if elevated; ≥4 if only irritable)."""

    symptoms_present = {}
    symptom_evidence = {}

    for symptom_key in CRITERION_B_SYMPTOMS:
        keywords = SYMPTOM_KEYWORDS[symptom_key]
        is_present = contains_any(clinical_text, keywords)
        evidence = find_keyword_evidence(clinical_text, keywords)
        symptoms_present[symptom_key] = is_present
        symptom_evidence[symptom_key] = evidence

    count = sum(1 for v in symptoms_present.values() if v)

    # Determine threshold based on mood type
    only_irritable = "irritable" in mood_type.lower() and "elevated" not in mood_type.lower()
    required_count = 4 if only_irritable else 3
    threshold_met = count >= required_count

    # Build symptom detail
    symptom_details = []
    for symptom_key in CRITERION_B_SYMPTOMS:
        label = CRITERION_B_LABELS[symptom_key]
        present = symptoms_present[symptom_key]
        evidence = symptom_evidence[symptom_key]
        symptom_details.append({
            "symptom": label,
            "key": symptom_key,
            "present": present,
            "evidence_keywords": evidence,
        })

    return {
        "symptoms": symptom_details,
        "count": count,
        "required_count": required_count,
        "threshold_met": threshold_met,
        "mood_type_for_threshold": "Only irritable (requires ≥4)" if only_irritable else "Elevated/expansive present (requires ≥3)",
    }


def evaluate_criterion_c(clinical_text: str) -> dict:
    """Evaluate Criterion C: Marked impairment, hospitalization, or psychotic features."""

    impairment = contains_any(clinical_text, IMPAIRMENT_KEYWORDS)
    psychotic = contains_any(clinical_text, PSYCHOTIC_KEYWORDS)
    hospitalized = contains_any(clinical_text, ["hospitalization", "hospitalized", "admitted", "admission", "brought by family", "observation unit", "ed observation"])

    evidence_list = []
    if impairment:
        evidence_list.append("Marked functional impairment documented")
    if hospitalized:
        evidence_list.append("Hospitalization necessitated")
    if psychotic:
        evidence_list.append("Psychotic features present")

    psychotic_evidence = find_keyword_evidence(clinical_text, PSYCHOTIC_KEYWORDS)
    impairment_evidence = find_keyword_evidence(clinical_text, IMPAIRMENT_KEYWORDS)

    criterion_c_met = impairment or hospitalized or psychotic

    return {
        "met": criterion_c_met,
        "marked_impairment": impairment,
        "hospitalization": hospitalized,
        "psychotic_features": psychotic,
        "evidence": "; ".join(evidence_list) if evidence_list else "Not documented",
        "psychotic_evidence_keywords": psychotic_evidence,
        "impairment_evidence_keywords": impairment_evidence,
    }


def evaluate_criterion_d(clinical_text: str, tox_results: list) -> dict:
    """Evaluate Criterion D: Not attributable to substances or medical condition."""

    # Check toxicology results
    tox_negative = True
    tox_details = []
    for test in tox_results:
        test_name = test.get("test_item_name", "")
        test_result = test.get("test_result", "")
        abnormal = test.get("abnormal_flag", "N")
        tox_details.append(f"{test_name}: {test_result}")
        if abnormal != "N" or "positive" in test_result.lower():
            tox_negative = False

    # Check for substance attribution in clinical text (excluding negated mentions)
    text_lower = clinical_text.lower()
    substance_attributed = False
    substance_evidence = []
    negation_words = ["denies", "denied", "no ", "not ", "negative ", "without ", "absence of "]
    for kw in SUBSTANCE_KEYWORDS:
        kw_lower = kw.lower()
        idx = text_lower.find(kw_lower)
        while idx != -1:
            # Check for negation within 30 characters before the keyword
            prefix_start = max(0, idx - 30)
            prefix = text_lower[prefix_start:idx]
            negated = any(neg in prefix for neg in negation_words)
            if not negated:
                substance_attributed = True
                substance_evidence.append(kw)
            idx = text_lower.find(kw_lower, idx + 1)

    # Check for medical condition attribution (excluding negated mentions)
    medical_attributed = False
    medical_evidence = []
    for kw in MEDICAL_CONDITION_KEYWORDS:
        kw_lower = kw.lower()
        idx = text_lower.find(kw_lower)
        while idx != -1:
            prefix_start = max(0, idx - 40)
            prefix = text_lower[prefix_start:idx]
            negated = any(neg in prefix for neg in negation_words + ["unlikely", "ruled out", "rule out", "not due to", "no known"])
            if not negated:
                medical_attributed = True
                medical_evidence.append(kw)
            idx = text_lower.find(kw_lower, idx + 1)

    # If clinical text explicitly states medical causes are unlikely/ruled out, override
    medical_ruled_out = contains_any(clinical_text, [
        "medical causes are unlikely", "medical condition ruled out",
        "no known medical conditions", "not due to medical",
        "medical etiology unlikely", "no medical cause",
    ])
    if medical_ruled_out:
        medical_attributed = False

    # Check for denial of substance use / clean tox screen
    denies_substance = contains_any(clinical_text, ["denies", "no illicit", "no drug", "clean tox", "clean", "negative toxicology", "negative tox", "no substance", "tox screen"])

    # If tox screen is clean/negative and patient denies use, override substance attribution
    if denies_substance and tox_negative:
        substance_attributed = False

    criterion_d_met = tox_negative and not substance_attributed and not medical_attributed

    return {
        "met": criterion_d_met,
        "toxicology_negative": tox_negative,
        "toxicology_details": tox_details,
        "substance_attribution": substance_attributed,
        "substance_attribution_evidence": substance_evidence if substance_evidence else ["None"],
        "medical_condition_attribution": medical_attributed,
        "denies_substance_use": denies_substance,
        "evidence": f"Toxicology: {'All negative' if tox_negative else 'Positive findings'}; Substance attribution in text: {'Yes - ' + ', '.join(substance_evidence) if substance_evidence else 'No'}; Denies substance/clean tox: {'Yes' if denies_substance else 'No'}; Medical condition attribution: {'Yes' if medical_attributed else 'No'}",
    }


def determine_episode_specifier(clinical_text: str, criterion_c: dict) -> dict:
    """Determine episode specifier (severity and features)."""

    # Psychotic features
    has_psychotic = criterion_c.get("psychotic_features", False)
    mood_congruent = contains_any(clinical_text, ["mood-congruent"])
    mood_incongruent = contains_any(clinical_text, ["mood-incongruent"])

    psychotic_specifier = None
    if has_psychotic:
        if mood_congruent:
            psychotic_specifier = "With mood-congruent psychotic features"
        elif mood_incongruent:
            psychotic_specifier = "With mood-incongruent psychotic features"
        else:
            psychotic_specifier = "With psychotic features (congruence unspecified)"

    # Severity based on impairment indicators
    severity_indicators = 0
    if criterion_c.get("marked_impairment"):
        severity_indicators += 1
    if criterion_c.get("hospitalization"):
        severity_indicators += 1
    if criterion_c.get("psychotic_features"):
        severity_indicators += 1

    if severity_indicators >= 2:
        severity = "Severe"
    elif severity_indicators == 1:
        severity = "Moderate"
    else:
        severity = "Mild"

    return {
        "severity": severity,
        "psychotic_features_specifier": psychotic_specifier,
        "has_psychotic_features": has_psychotic,
        "mood_congruent_psychotic": mood_congruent,
    }


# ─── Main Assessment Function ─────────────────────────────────────────────────

async def assess_dsm5_bipolar(patient_id: str) -> dict:
    """Perform DSM-5 criteria assessment for Bipolar Disorder (Manic Episode)."""

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(manager, patient_id)

        # Combine all clinical text for analysis
        clinical_texts = []

        for record in data.get("admission", []):
            for field in ["chief_complaints", "present_illness", "past_medical_history",
                          "personal_history", "family_history", "admission_diagnosis",
                          "initial_diagnosis", "supplementary_diagnosis"]:
                val = record.get(field)
                if val:
                    clinical_texts.append(str(val))

        for record in data.get("examination", []):
            for field in ["exam_findings", "exam_conclusion", "clinic_diag_name", "medical_history"]:
                val = record.get(field)
                if val:
                    clinical_texts.append(str(val))

        clinical_text = " ".join(clinical_texts)

        if not clinical_text.strip():
            return {
                "error": "No clinical data found for this patient",
                "patient_id": patient_id,
            }

        # Patient demographics
        patient_name = ""
        gender = ""
        if data.get("admission"):
            patient_name = data["admission"][0].get("patient_name", "")
            gender = data["admission"][0].get("gender", "")

        # Evaluate each criterion
        # Determine if patient has an admission record (ED observation counts as hospitalization)
        has_admission_record = len(data.get("admission", [])) > 0

        criterion_a = evaluate_criterion_a(clinical_text, has_admission_record=has_admission_record)
        criterion_b = evaluate_criterion_b(clinical_text, criterion_a["mood_type"])
        criterion_c = evaluate_criterion_c(clinical_text)
        criterion_d = evaluate_criterion_d(clinical_text, data.get("toxicology", []))

        # Episode specifier
        specifier = determine_episode_specifier(clinical_text, criterion_c)

        # Overall assessment
        all_criteria_met = (
            criterion_a["met"]
            and criterion_b["threshold_met"]
            and criterion_c["met"]
            and criterion_d["met"]
        )

        # Build diagnosis
        if all_criteria_met:
            diagnosis_parts = ["Bipolar I Disorder, current episode manic"]
            if specifier["severity"]:
                diagnosis_parts.append(specifier["severity"].lower())
            if specifier["psychotic_features_specifier"]:
                diagnosis_parts.append(specifier["psychotic_features_specifier"].lower())
            diagnosis = ", ".join(diagnosis_parts)
        else:
            unmet = []
            if not criterion_a["met"]:
                unmet.append("Criterion A")
            if not criterion_b["threshold_met"]:
                unmet.append(f"Criterion B ({criterion_b['count']}/{criterion_b['required_count']} symptoms)")
            if not criterion_c["met"]:
                unmet.append("Criterion C")
            if not criterion_d["met"]:
                unmet.append("Criterion D")
            diagnosis = f"Does not meet full DSM-5 criteria for manic episode. Unmet: {'; '.join(unmet)}"

        result = {
            "patient_id": patient_id,
            "patient_name": patient_name,
            "gender": gender,
            "assessment_type": "DSM-5 Criteria for Bipolar Disorder - Manic Episode",
            "criterion_A": criterion_a,
            "criterion_B": criterion_b,
            "criterion_C": criterion_c,
            "criterion_D": criterion_d,
            "episode_specifier": specifier,
            "all_criteria_met": all_criteria_met,
            "diagnosis": diagnosis,
        }

        return result

    finally:
        await manager.cleanup()


# ─── Entry Point ──────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="DSM-5 Criteria for Bipolar Disorder - Manic Episode Assessment"
    )
    parser.add_argument(
        "--patient_id", type=str, required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()

    result = asyncio.run(assess_dsm5_bipolar(args.patient_id))

    print("=" * 70)
    print("DSM-5 CRITERIA FOR BIPOLAR DISORDER - MANIC EPISODE ASSESSMENT")
    print("=" * 70)
    print()
    print(f"Patient ID:   {result.get('patient_id', 'N/A')}")
    print(f"Patient Name: {result.get('patient_name', 'N/A')}")
    print(f"Gender:       {result.get('gender', 'N/A')}")
    print()

    # Criterion A
    ca = result.get("criterion_A", {})
    print("─" * 70)
    print("CRITERION A: Distinct period of elevated/irritable mood AND increased energy/activity")
    print("─" * 70)
    print(f"  Met:                  {'✓ YES' if ca.get('met') else '✗ NO'}")
    print(f"  Mood type:            {ca.get('mood_type', 'N/A')}")
    print(f"  Elevated mood:        {'Yes' if ca.get('elevated_mood_present') else 'No'}")
    print(f"  Irritable mood:       {'Yes' if ca.get('irritable_mood_present') else 'No'}")
    print(f"  Increased energy:     {'Yes' if ca.get('increased_energy_activity') else 'No'}")
    print(f"  Duration:             {ca.get('duration_days', 'Unknown')} days")
    print(f"  Duration criterion:   {'Met' if ca.get('duration_criterion_met') else 'Not met'} (≥7 days or any if hospitalized)")
    print(f"  Hospitalized:         {'Yes' if ca.get('hospitalized') else 'No'}")
    print(f"  Evidence:             {ca.get('evidence', 'N/A')}")
    print()

    # Criterion B
    cb = result.get("criterion_B", {})
    print("─" * 70)
    print("CRITERION B: Associated symptoms (≥3 if elevated mood; ≥4 if only irritable)")
    print("─" * 70)
    print(f"  Mood type threshold:  {cb.get('mood_type_for_threshold', 'N/A')}")
    print(f"  Symptom count:        {cb.get('count', 0)} / {cb.get('required_count', 3)} required")
    print(f"  Threshold met:        {'✓ YES' if cb.get('threshold_met') else '✗ NO'}")
    print()
    print("  Symptom breakdown:")
    for symptom in cb.get("symptoms", []):
        status = "✓" if symptom["present"] else "✗"
        evidence_str = ", ".join(symptom["evidence_keywords"]) if symptom["evidence_keywords"] else "-"
        print(f"    {status} {symptom['symptom']}")
        if symptom["present"] and symptom["evidence_keywords"]:
            print(f"      Evidence keywords: {evidence_str}")
    print()

    # Criterion C
    cc = result.get("criterion_C", {})
    print("─" * 70)
    print("CRITERION C: Marked impairment, hospitalization, or psychotic features")
    print("─" * 70)
    print(f"  Met:                  {'✓ YES' if cc.get('met') else '✗ NO'}")
    print(f"  Marked impairment:    {'Yes' if cc.get('marked_impairment') else 'No'}")
    print(f"  Hospitalization:      {'Yes' if cc.get('hospitalization') else 'No'}")
    print(f"  Psychotic features:   {'Yes' if cc.get('psychotic_features') else 'No'}")
    print(f"  Evidence:             {cc.get('evidence', 'N/A')}")
    if cc.get("psychotic_evidence_keywords"):
        print(f"  Psychotic keywords:   {', '.join(cc['psychotic_evidence_keywords'])}")
    if cc.get("impairment_evidence_keywords"):
        print(f"  Impairment keywords:  {', '.join(cc['impairment_evidence_keywords'])}")
    print()

    # Criterion D
    cd = result.get("criterion_D", {})
    print("─" * 70)
    print("CRITERION D: Not attributable to substances or medical condition")
    print("─" * 70)
    print(f"  Met:                      {'✓ YES' if cd.get('met') else '✗ NO'}")
    print(f"  Toxicology all negative:  {'Yes' if cd.get('toxicology_negative') else 'No'}")
    print(f"  Substance attribution:    {'Yes' if cd.get('substance_attribution') else 'No'}")
    print(f"  Medical attribution:      {'Yes' if cd.get('medical_condition_attribution') else 'No'}")
    print(f"  Denies substance use:     {'Yes' if cd.get('denies_substance_use') else 'No'}")
    print(f"  Evidence:                 {cd.get('evidence', 'N/A')}")
    if cd.get("toxicology_details"):
        print("  Toxicology results:")
        for td in cd["toxicology_details"]:
            print(f"    - {td}")
    print()

    # Episode Specifier
    spec = result.get("episode_specifier", {})
    print("─" * 70)
    print("EPISODE SPECIFIER")
    print("─" * 70)
    print(f"  Severity:            {spec.get('severity', 'N/A')}")
    print(f"  Psychotic features:  {spec.get('psychotic_features_specifier', 'None')}")
    print()

    # Overall
    print("=" * 70)
    print("OVERALL ASSESSMENT")
    print("=" * 70)
    all_met = result.get("all_criteria_met", False)
    print(f"  All DSM-5 criteria met:  {'✓ YES' if all_met else '✗ NO'}")
    print(f"  Diagnosis:               {result.get('diagnosis', 'N/A')}")
    print()
    print("=" * 70)

    # Also output JSON for programmatic use
    print()
    print("JSON_OUTPUT:")
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
