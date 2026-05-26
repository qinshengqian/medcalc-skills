#!/usr/bin/env python3
"""
Eastern Cooperative Oncology Group (ECOG) Performance Status Calculator

Assesses a patient's functional status on a scale of 0-5 based on
clinical data retrieved from the EHR database.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# ECOG Performance Status scale definitions
ECOG_SCALE = {
    0: "Fully active, able to carry on all pre-disease performance without restriction",
    1: "Restricted in physically strenuous activity but ambulatory and able to carry out work of a light or sedentary nature (e.g., light housework, office work)",
    2: "Ambulatory and capable of all self-care but unable to carry out any work activities; up and about more than 50% of waking hours",
    3: "Capable of only limited self-care; confined to bed or chair more than 50% of waking hours",
    4: "Completely disabled; cannot carry on any self-care; totally confined to bed or chair",
    5: "Dead",
}


def parse_mcp_result(result):
    """Parse MCP execution result into a list of row dicts."""
    if result is None:
        return []

    # If string, try to parse as JSON
    if isinstance(result, str):
        # Check for error
        if result.startswith("SQL Execution Error"):
            print(f"SQL Error: {result}", file=sys.stderr)
            return []
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []

    # Now result should be a dict or list
    # Navigate through nested structures to find the rows
    rows = None

    if isinstance(result, list):
        rows = result
    elif isinstance(result, dict):
        # Try common key patterns
        for key in ["result", "rows", "data"]:
            if key in result:
                inner = result[key]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except json.JSONDecodeError:
                        continue
                if isinstance(inner, list):
                    rows = inner
                    break
                elif isinstance(inner, dict):
                    # Try one more level
                    for inner_key in ["result", "rows", "data"]:
                        if inner_key in inner:
                            inner2 = inner[inner_key]
                            if isinstance(inner2, str):
                                try:
                                    inner2 = json.loads(inner2)
                                except json.JSONDecodeError:
                                    continue
                            if isinstance(inner2, list):
                                rows = inner2
                                break
                    if rows:
                        break

    if rows is None:
        # Last resort: check if result itself looks like a row dict
        if isinstance(result, dict) and any(k in result for k in ["chief_complaints", "patient_id"]):
            rows = [result]
        else:
            rows = []

    return rows


def assess_ecog(chief_complaints: str, present_illness: str, physical_examination: str, admission_diagnosis: str) -> dict:
    """
    Determine ECOG Performance Status based on clinical text.

    Scoring logic (applied from worst to best):
    - ECOG 5: Dead
    - ECOG 4: Completely disabled, bedridden
    - ECOG 3: Limited self-care, in bed/chair >50% of waking hours
    - ECOG 2: Ambulatory, capable of self-care, unable to work, up >50% of waking hours
    - ECOG 1: Restricted in strenuous activity, but can do light/sedentary work
    - ECOG 0: Fully active, no restrictions
    """
    combined_text = f"{chief_complaints} {present_illness} {physical_examination} {admission_diagnosis}".lower()

    # Negation-aware text: strip out negated phrases to avoid false positive keyword matches
    # This prevents e.g. 'without functional limitation' matching 'functional limitation'
    negated_text = combined_text
    negation_patterns = [
        r'without\s+functional\s+limitation',
        r'no\s+functional\s+limitation',
        r'no\s+limitation',
        r'no\s+restrictions',
        r'without\s+limitation',
        r'without\s+restriction',
        r'no\s+functional\s+decline',
        r'no\s+functional\s+impairment',
        r'without\s+functional\s+impairment',
        r'no\s+significant\s+functional\s+limitation'
    ]
    for pattern in negation_patterns:
        negated_text = re.sub(pattern, ' ', negated_text, flags=re.IGNORECASE)
    # Use negated_text for keyword matching instead of combined_text
    keyword_text = negated_text

    # Check for explicit ECOG mention in clinical text
    ecog_match = re.search(r"ecog\s*(performance\s*status)?\s*(\d)", combined_text)
    if ecog_match:
        explicit_ecog = int(ecog_match.group(2))
        return {
            "ecog_score": explicit_ecog,
            "ecog_description": ECOG_SCALE.get(explicit_ecog, "Unknown"),
            "reasoning": [f"ECOG Performance Status of {explicit_ecog} explicitly documented in clinical notes."]
        }

    # ECOG 5: Dead
    if any(kw in combined_text for kw in ["dead", "deceased", "expired", "pronounced dead"]):
        return {
            "ecog_score": 5,
            "ecog_description": ECOG_SCALE[5],
            "reasoning": ["Patient is deceased."]
        }

    # ECOG 4: Completely disabled, bedridden
    ecog4_keywords = [
        "completely disabled", "totally confined to bed", "bedridden",
        "cannot carry on any self-care", "unable to perform any self-care",
        "totally confined to chair", "fully dependent", "completely dependent",
        "total assistance with all adl", "immobile"
    ]
    if any(kw in keyword_text for kw in ecog4_keywords):
        return {
            "ecog_score": 4,
            "ecog_description": ECOG_SCALE[4],
            "reasoning": ["Patient is completely disabled and unable to perform self-care."]
        }

    # ECOG 3: Limited self-care, confined to bed/chair >50% of waking hours
    ecog3_keywords = [
        "confined to bed", "confined to chair", "bed more than 50%",
        "chair more than 50%", "bedbound", "limited self-care",
        "in bed most of the day", "unable to leave bed", "unable to leave chair",
        "requires significant assistance with adl", "mostly bedridden",
        "minimal ambulation", "requires assistance with adl",
        "more than half his day in bed", "more than half her day in bed",
        "more than half the day in bed", "more than half of waking hours in bed",
        "spending more than half the day in bed", "spending more than half of the day in bed",
        "in bed more than half the day", "in bed more than half of the day",
        "considerable assistance", "requires considerable assistance",
        "needing considerable assistance", "needs considerable assistance",
        "substantial assistance", "extensive assistance",
        "significant assistance with self-care", "limited ability to perform self-care",
        "unable to perform self-care independently", "unable to perform adl independently",
        "dependent for most care", "largely dependent", "mostly dependent",
        "requires help with most adl", "needs help with most adl",
        "requires help with most activities", "needs help with most activities",
        "severely limited mobility", "severely limited ambulation",
        "unable to ambulate independently", "cannot ambulate independently",
        "functional decline", "progressive functional decline",
        "declining functional status", "progressive decline in function",
        "worsening functional status", "significant functional decline",
        "marked functional decline"
    ]
    if any(kw in keyword_text for kw in ecog3_keywords):
        return {
            "ecog_score": 3,
            "ecog_description": ECOG_SCALE[3],
            "reasoning": ["Patient has limited self-care and is confined to bed/chair more than 50% of waking hours."]
        }

    # ECOG 2: Ambulatory, capable of self-care, unable to work, up >50% of waking hours
    # Note: 'social activity decreased' is non-specific and can occur at ECOG 1; removed from ECOG 2
    ecog2_keywords = [
        "unable to carry out any work", "unable to work", "cannot work",
        "symptomatic but still ambulatory", "symptomatic but ambulatory",
        "up and about more than 50%", "capable of all self-care but unable",
        "slowed gait", "slowed but steady gait", "slow gait",
        "gait slow", "gait is slow", "slow but steady gait",
        "cautious gait", "unsteady gait", "antalgic gait",
        "limited mobility", "mobility limited", "limited walking tolerance",
        "walking tolerance limited",
        "limited ambulation", "walking limited to",
        "limited to a city block", "limited to one block",
        "walking ability within one block", "walking limited to one block",
        "walking limited to about a block", "walk about a block",
        "walk only a block", "walks one block", "walks about one block",
        "within one block limited", "walking is limited to about a block",
        "limited to about a block", "cannot walk more than a block",
        "cannot walk more than one block", "walk no more than a block",
        "limited walking endurance", "reduced walking endurance",
        "decreased walking endurance", "walking endurance limited",
        "walking endurance reduced", "endurance limited to one block",
        "endurance limited to a block",
        "needs help managing medications", "needs assistance with medications",
        "help with medications", "help managing medications",
        "assistance with medications", "requires assistance with iadl",
        "needs help with iadl", "unable to perform sedentary work",
        "cannot perform sedentary work", "unable to do sedentary",
        "unable to carry out work activities",
        "requires help with medications", "iadl impairment",
        "iadl dependence", "dependent in iadl",
        "help with medication management", "medication management assistance",
        "unable to manage medications", "cannot manage medications",
        "functional limitation", "functionally limited",
        "homebound", "rarely leaves home", "confined to home",
        "unable to leave home", "spends most of the day resting",
        "decreased activity level", "reduced activity level",
        "limited activity level", "activity level decreased",
        "walk short distances", "walking short distances",
        "can walk short distances",
        "reduced endurance", "decreased endurance",
        "limited endurance", "endurance reduced",
        "endurance decreased", "endurance limited"
    ]
    # Check for ECOG 1 indicators that should override ECOG 2 classification
    # If patient is specifically limited in strenuous/vigorous activity (implying they CAN do light work),
    # that is ECOG 1, not ECOG 2
    # ECOG 1 override keywords that indicate the patient can still do light/sedentary work
    # These are strong indicators that the patient's restriction is limited to strenuous activity
    ecog1_strong_override_keywords = [
        "limited in vigorous activity", "limited vigorous activity",
        "restricted in strenuous activity", "restricted in physically strenuous",
        "unable to do strenuous", "cannot do strenuous",
        "limited physical activity but ambulatory",
        "able to carry out work of a light nature",
        "can do light housework", "can do office work",
        "able to perform light work", "can perform sedentary work"
    ]
    # Decreased social activity alone is NOT sufficient to override ECOG 2 classification.
    # It is a non-specific symptom that can occur at any ECOG level.
    # It should only contribute to an override when paired with strong ECOG 1 indicators
    # (i.e., explicit evidence that the patient can still do light/sedentary work).
    ecog1_social_activity_keywords = [
        "decreased social activity", "reduced social activity",
        "limited social activity", "social activity decreased",
        "social activity reduced", "social activity limited",
        "pulled back on social", "pulled back from social",
        "cut back on social", "cut back from social"
    ]
    has_strong_override = any(kw in keyword_text for kw in ecog1_strong_override_keywords)
    has_social_override = any(kw in keyword_text for kw in ecog1_social_activity_keywords)
    # Override to ECOG 1 only if strong indicators present (patient can do light/sedentary work)
    # Social activity reduction alone does NOT override ECOG 2
    has_ecog1_override = has_strong_override or (has_social_override and has_strong_override)
    ecog2_found = [kw for kw in ecog2_keywords if kw in keyword_text]
    if ecog2_found and has_ecog1_override:
        # ECOG 1 override: patient has some ECOG 2 indicators but also has
        # strong indicators of milder restriction (i.e., can still do light/sedentary work),
        # suggesting ECOG 1 rather than ECOG 2
        override_indicators = []
        if has_strong_override:
            override_indicators = [kw for kw in ecog1_strong_override_keywords if kw in keyword_text]
        if has_social_override:
            override_indicators += [kw for kw in ecog1_social_activity_keywords if kw in keyword_text]
        return {
            "ecog_score": 1,
            "ecog_description": ECOG_SCALE[1],
            "reasoning": [f"Patient has indicators of significant functional limitation ({', '.join(ecog2_found)}), but also has strong indicators that they can still perform light/sedentary work ({', '.join(override_indicators)}), consistent with restriction in strenuous activity but able to perform light/sedentary activities (ECOG 1)."]
        }
    if ecog2_found and not has_ecog1_override:
        return {
            "ecog_score": 2,
            "ecog_description": ECOG_SCALE[2],
            "reasoning": [f"Patient is ambulatory and capable of self-care but unable to carry out work activities; up and about more than 50% of waking hours. Indicators found: {', '.join(ecog2_found)}."]
        }

    # ECOG 1: Restricted in strenuous activity but can do light/sedentary work
    ecog1_keywords = [
        "restricted in strenuous activity", "restricted in physically strenuous",
        "light work", "sedentary work", "able to carry out work of a light nature",
        "can do light housework", "can do office work", "limited physical activity",
        "exertional fatigue", "exertional dyspnea", "exertional shortness of breath",
        "dyspnea on exertion", "shortness of breath on exertion",
        "reduced exercise tolerance", "decreased exercise tolerance",
        "activity intolerance", "mild limitation", "mildly limited",
        "mild fatigue", "fatigue on exertion", "fatigue with exertion",
        "limited stamina", "decreased stamina", "reduced stamina",
        "limited in vigorous activity", "unable to do strenuous",
        "cannot do strenuous", "able to perform light work",
        "can perform sedentary work",
        "limited walking distance", "walking distance limited",
        "unable to walk more than", "cannot walk more than",
        "endurance limited", "limited endurance",
        "needs to stop due to fatigue", "needs to stop due to",
        "stops walking due to", "fatigue with walking",
        "fatigue when walking", "walking causes fatigue",
        "decreased walking distance", "reduced walking distance",
        "ambulatory but limited", "limited but ambulatory",
        "decreased social activity", "reduced social activity",
        "limited social activity", "social activity decreased",
        "social activity reduced", "social activity limited",
        "pulled back on social", "pulled back from social",
        "cut back on social", "cut back from social",
        "fall in the past", "falls in the past", "one fall",
        "history of falls", "recent fall", "recurrent falls"
    ]
    ecog1_found = [kw for kw in ecog1_keywords if kw in keyword_text]
    if ecog1_found:
        return {
            "ecog_score": 1,
            "ecog_description": ECOG_SCALE[1],
            "reasoning": [f"Patient shows signs of restriction in physically strenuous activity but is ambulatory and able to carry out light/sedentary work. Indicators found: {', '.join(ecog1_found)}."]
        }

    # Additional ECOG 1 check: patient has mild symptoms but is alert and ambulatory
    has_mild_symptoms = any(kw in keyword_text for kw in [
        "mild fatigue", "mild weakness", "mild discomfort",
        "slightly decreased activity", "able to work", "continues to work"
    ])
    is_alert_ambulatory = any(kw in combined_text for kw in [
        "no acute distress", "alert and oriented", "ambulatory",
        "well-appearing", "in no acute distress"
    ])

    # For ECOG 0 check, use combined_text since "no functional limitation" is a positive ECOG 0 indicator

    if has_mild_symptoms and is_alert_ambulatory:
        return {
            "ecog_score": 1,
            "ecog_description": ECOG_SCALE[1],
            "reasoning": ["Patient has mild symptoms but is alert and ambulatory, consistent with restriction in strenuous activity but able to perform light/sedentary activities."]
        }

    # ECOG 0: Fully active, no restrictions
    ecog0_keywords = [
        "fully active", "no restriction", "normal activity",
        "asymptomatic", "no limitations", "no functional limitation",
        "active and independent"
    ]
    if any(kw in combined_text for kw in ecog0_keywords):
        return {
            "ecog_score": 0,
            "ecog_description": ECOG_SCALE[0],
            "reasoning": ["Patient is fully active with no restrictions."]
        }

    # Default assessment based on available clinical information
    # If patient is alert with no acute distress but has some symptoms, ECOG 1
    # Include oncologic B-symptoms and other systemic symptoms that indicate functional impact
    has_any_symptoms = any(kw in combined_text for kw in [
        "fatigue", "weakness", "dyspnea", "shortness of breath",
        "malaise", "tiredness", "discomfort", "pain",
        "weight loss", "decreased appetite", "loss of appetite",
        "anorexia", "poor appetite", "night sweats", "fever",
        "decreased oral intake", "poor oral intake", "reduced appetite",
        "unintentional weight loss", "significant weight loss",
        "nausea", "vomiting", "symptomatic"
    ])

    # Also check for B-symptoms specifically (weight loss, night sweats, fever) which
    # in the context of lymphoma indicate significant disease burden
    has_b_symptoms = any(kw in combined_text for kw in [
        "weight loss", "night sweats", "fever",
        "decreased appetite", "loss of appetite", "anorexia"
    ])

    if is_alert_ambulatory and has_b_symptoms:
        # B-symptoms (weight loss, night sweats, fever, decreased appetite) alone do not
        # automatically mean the patient cannot perform light/sedentary work. The critical
        # ECOG 1 vs 2 distinction is functional capacity: can the patient still do light
        # activities (housework, errands, office work)? If alert and ambulatory with
        # B-symptoms but no specific indicators of inability to perform any work,
        # default to ECOG 1 (restricted in strenuous activity, but can do light work).
        # ECOG 2 requires explicit evidence of inability to carry out ANY work activities.
        return {
            "ecog_score": 1,
            "ecog_description": ECOG_SCALE[1],
            "reasoning": ["Patient is alert, ambulatory, and has systemic symptoms (e.g., weight loss, decreased appetite, fatigue), but B-symptoms alone do not indicate inability to perform light/sedentary work. Consistent with restriction in strenuous activity but able to carry out light/sedentary activities (ECOG 1). If unable to perform any work activities, ECOG 2 should be considered."]
        }

    if is_alert_ambulatory and has_any_symptoms:
        return {
            "ecog_score": 1,
            "ecog_description": ECOG_SCALE[1],
            "reasoning": ["Patient is alert and not in acute distress but reports symptoms, consistent with restriction in strenuous activity but able to perform light/sedentary activities."]
        }

    if is_alert_ambulatory and not has_any_symptoms:
        # Before defaulting to ECOG 0, check contextual indicators
        # (advanced cancer, comorbidities, etc.) that suggest functional limitation
        context_ecog_check = 0
        context_reasons = []
        advanced_cancer_kw = [
            "stage iv", "stage 4", "stage four", "advanced cancer", "advanced lymphoma",
            "advanced carcinoma", "advanced disease", "extensive disease",
            "metastatic", "widespread", "multifocal", "multiorgan involvement",
            "extranodal involvement", "bone marrow involvement",
            "disseminated", "far-advanced"
        ]
        if any(kw in combined_text for kw in advanced_cancer_kw):
            context_ecog_check = max(context_ecog_check, 1)
            context_reasons.append("Advanced/metastatic cancer present, suggesting mild functional impact. Many stage IV patients remain ECOG 1; manual assessment recommended.")
        if context_ecog_check > 0:
            return {
                "ecog_score": context_ecog_check,
                "ecog_description": ECOG_SCALE.get(context_ecog_check, "Unknown"),
                "reasoning": ["Patient appears alert and ambulatory with no explicit symptom keywords, but clinical context suggests functional limitation:"] + context_reasons + ["Manual clinical assessment recommended to confirm ECOG score."]
            }
        return {
            "ecog_score": 0,
            "ecog_description": ECOG_SCALE[0],
            "reasoning": ["Patient is alert with no acute distress and no reported symptoms; consistent with fully active status."]
        }

    if has_any_symptoms:
        return {
            "ecog_score": 1,
            "ecog_description": ECOG_SCALE[1],
            "reasoning": ["Patient reports symptoms suggesting some activity restriction; defaulting to ECOG 1 pending clinical assessment."]
        }

    # Contextual assessment when no explicit functional status keywords found
    # Consider clinical context: admission type, disease stage, comorbidities, age
    reasoning_notes = []
    context_ecog = 0  # Start from 0, adjust upward based on context

    # Check for advanced/Stage IV cancer → suggests significant disease burden and likely symptoms
    advanced_cancer_keywords = [
        "stage iv", "stage 4", "stage four", "advanced cancer", "advanced lymphoma",
        "advanced carcinoma", "advanced disease", "extensive disease",
        "metastatic", "widespread", "multifocal", "multiorgan involvement",
        "extranodal involvement", "bone marrow involvement",
        "disseminated", "far-advanced"
    ]
    has_advanced_cancer = any(kw in combined_text for kw in advanced_cancer_keywords)
    if has_advanced_cancer:
        context_ecog = max(context_ecog, 1)
        reasoning_notes.append("Advanced/metastatic cancer (Stage IV/extensive disease) present, suggesting mild functional impact. Many stage IV patients remain ECOG 1; manual assessment recommended.")

    # Check for multiple comorbidities or specific high-impact comorbidities
    # First, strip out negated phrases to avoid false positives
    # Handle negation patterns including comma-separated lists (e.g., "no prior MI, CHF, COPD, or liver disease")
    negated_text = combined_text
    # Pattern: negation word followed by a list of items (handles commas and 'or')
    negation_patterns = [
        r'no\s+prior\s+[\w\s,]+?(?=\.|;|:|$)',
        r'no\s+history\s+of\s+[\w\s,]+?(?=\.|;|:|$)',
        r'denies\s+[\w\s,]+?(?=\.|;|:|$)',
        r'without\s+[\w\s,]+?(?=\.|;|:|$)',
        r'no\s+evidence\s+of\s+[\w\s,]+?(?=\.|;|:|$)',
        r'negative\s+for\s+[\w\s,]+?(?=\.|;|:|$)'
    ]
    for pattern in negation_patterns:
        negated_text = re.sub(pattern, '', negated_text, flags=re.IGNORECASE)

    comorbidity_keywords = [
        "diabetes mellitus", "type 2 diabetes", "type 1 diabetes",
        "chronic kidney disease", "ckd", "renal insufficiency",
        "impaired renal function", "renal impairment",
        "copd", "heart failure", "chf", "coronary artery disease",
        "cirrhosis", "hypertension"
    ]
    comorbidities_found = [kw for kw in comorbidity_keywords if kw in negated_text]
    # Deduplicate: 'diabetes mellitus' and 'type 2 diabetes' are the same condition
    deduplicated = []
    diabetes_seen = False
    for c in comorbidities_found:
        if c in ("diabetes mellitus", "type 2 diabetes", "type 1 diabetes"):
            if not diabetes_seen:
                deduplicated.append(c)
                diabetes_seen = True
        else:
            deduplicated.append(c)
    comorbidities_found = deduplicated

    if len(comorbidities_found) >= 2:
        context_ecog = max(context_ecog, 1)
        reasoning_notes.append(f"Multiple comorbidities present ({', '.join(comorbidities_found)}), may contribute to mild functional limitation.")
    elif len(comorbidities_found) == 1:
        context_ecog = max(context_ecog, 1)
        reasoning_notes.append(f"Comorbidity present ({comorbidities_found[0]}), may contribute to mild functional limitation.")

    # Check for febrile neutropenia or acute systemic illness as presenting problem
    acute_illness_keywords = [
        "febrile neutropenia", "sepsis", "septic", "fever of unknown",
        "neutropenic fever", "neutropenia with fever"
    ]
    has_acute_illness = any(kw in combined_text for kw in acute_illness_keywords)
    if has_acute_illness:
        reasoning_notes.append("Acute systemic illness (febrile neutropenia) present at admission; note that ECOG should reflect baseline status before acute event.")

    # Check for elevated LDH or other high disease burden markers
    high_burden_keywords = [
        "elevated ldh", "high ldh", "ldh elevated", "markedly elevated",
        "significantly elevated", "high tumor burden", "high disease burden",
        "bulky disease", "rapidly progressive"
    ]
    has_high_burden = any(kw in combined_text for kw in high_burden_keywords)
    if has_high_burden:
        context_ecog = max(context_ecog, 1)
        reasoning_notes.append("Elevated tumor markers/high disease burden indicators may suggest disease impact on function.")

    # Check for outpatient admission → suggests at least ambulatory
    is_outpatient = "outpatient" in combined_text
    if is_outpatient and context_ecog > 0:
        reasoning_notes.append("Outpatient presentation suggests patient is ambulatory at baseline.")
    elif is_outpatient and context_ecog == 0:
        reasoning_notes.append("Outpatient presentation without significant documented disease burden suggests good baseline function.")

    # If contextual indicators suggest a specific ECOG level
    if context_ecog > 0 and reasoning_notes:
        return {
            "ecog_score": context_ecog,
            "ecog_description": ECOG_SCALE.get(context_ecog, "Unknown"),
            "reasoning": ["No explicit functional status keywords found; assessment based on clinical context:"] + reasoning_notes + ["Manual clinical assessment recommended to confirm ECOG score."]
        }

    # Truly no indicators found
    return {
        "ecog_score": 0,
        "ecog_description": ECOG_SCALE[0],
        "reasoning": ["Insufficient clinical indicators found; defaulting to ECOG 0. Manual review recommended."]
    }


async def calculate_ecog(patient_id: str) -> dict:
    """
    Main function to calculate ECOG Performance Status for a given patient.

    Args:
        patient_id: The patient's unique identifier

    Returns:
        Dictionary containing ECOG score, description, and reasoning
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        chief_complaints = ""
        present_illness = ""
        physical_examination = ""
        admission_diagnosis = ""
        data_sources = []

        # 1. Try admission_record first
        sql_admission = (
            "SELECT chief_complaints, present_illness, physical_examination, admission_diagnosis "
            "FROM admission_record "
            f"WHERE patient_id = '{patient_id}' AND is_valid = true "
            "ORDER BY admission_time DESC LIMIT 1"
        )
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_admission}
        )
        rows = parse_mcp_result(result)
        if rows:
            record = rows[0]
            if isinstance(record, dict):
                if "result" in record and isinstance(record["result"], list):
                    row = record["result"][0] if record["result"] else {}
                else:
                    row = record
            else:
                row = record
            chief_complaints = str(row.get("chief_complaints", "") or "")
            present_illness = str(row.get("present_illness", "") or "")
            physical_examination = str(row.get("physical_examination", "") or "")
            admission_diagnosis = str(row.get("admission_diagnosis", "") or "")
            data_sources.append("admission_record")

        # 2. Fallback: query visit_inpatient for major_diagnosis and admission info
        sql_visit = (
            "SELECT major_diagnosis, admission_way, admission_dept_name "
            "FROM visit_inpatient "
            f"WHERE patient_id = '{patient_id}' AND is_valid = true "
            "ORDER BY admission_time DESC LIMIT 1"
        )
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_visit}
        )
        rows = parse_mcp_result(result)
        if rows:
            record = rows[0]
            if isinstance(record, dict):
                if "result" in record and isinstance(record["result"], list):
                    row = record["result"][0] if record["result"] else {}
                else:
                    row = record
            else:
                row = record
            major_diag = str(row.get("major_diagnosis", "") or "")
            admission_way = str(row.get("admission_way", "") or "")
            admission_dept = str(row.get("admission_dept_name", "") or "")
            if major_diag:
                admission_diagnosis = (admission_diagnosis + " " + major_diag).strip()
            if not chief_complaints and admission_way:
                chief_complaints = (chief_complaints + " Admission via " + admission_way).strip()
            data_sources.append("visit_inpatient")

        # 3. Fallback: query examination_report for medical_history, exam_findings, exam_conclusion
        sql_exam = (
            "SELECT medical_history, exam_findings, exam_conclusion, intact_exam_report, clinic_diag_name "
            "FROM examination_report "
            f"WHERE patient_id = '{patient_id}' AND is_valid = true "
            "ORDER BY report_time DESC LIMIT 5"
        )
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_exam}
        )
        rows = parse_mcp_result(result)
        if rows:
            exam_history_parts = []
            exam_findings_parts = []
            exam_conclusion_parts = []
            for record in rows:
                if isinstance(record, dict):
                    if "result" in record and isinstance(record["result"], list):
                        for r in record["result"]:
                            mh = str(r.get("medical_history", "") or "")
                            ef = str(r.get("exam_findings", "") or "")
                            ec = str(r.get("exam_conclusion", "") or "")
                            if mh: exam_history_parts.append(mh)
                            if ef: exam_findings_parts.append(ef)
                            if ec: exam_conclusion_parts.append(ec)
                    else:
                        mh = str(record.get("medical_history", "") or "")
                        ef = str(record.get("exam_findings", "") or "")
                        ec = str(record.get("exam_conclusion", "") or "")
                        if mh: exam_history_parts.append(mh)
                        if ef: exam_findings_parts.append(ef)
                        if ec: exam_conclusion_parts.append(ec)
            if exam_history_parts:
                present_illness = (present_illness + " " + " ".join(exam_history_parts)).strip()
            if exam_findings_parts:
                physical_examination = (physical_examination + " " + " ".join(exam_findings_parts)).strip()
            if exam_conclusion_parts:
                admission_diagnosis = (admission_diagnosis + " " + " ".join(exam_conclusion_parts)).strip()
            data_sources.append("examination_report")

        # 4. Fallback: query diagnostic_record for diagnosis names
        sql_diag = (
            "SELECT diagnosis_name, diagnosis_class_name "
            "FROM diagnostic_record "
            f"WHERE patient_id = '{patient_id}' AND is_valid = true "
            "ORDER BY diagnosis_seq"
        )
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_diag}
        )
        rows = parse_mcp_result(result)
        if rows:
            diag_names = []
            for record in rows:
                if isinstance(record, dict):
                    if "result" in record and isinstance(record["result"], list):
                        for r in record["result"]:
                            dn = str(r.get("diagnosis_name", "") or "")
                            if dn: diag_names.append(dn)
                    else:
                        dn = str(record.get("diagnosis_name", "") or "")
                        if dn: diag_names.append(dn)
            if diag_names:
                admission_diagnosis = (admission_diagnosis + " " + " ".join(diag_names)).strip()
            data_sources.append("diagnostic_record")

        # Assess ECOG based on combined clinical text
        ecog_result = assess_ecog(chief_complaints, present_illness, physical_examination, admission_diagnosis)

        # Add patient context
        ecog_result["patient_id"] = patient_id
        ecog_result["data_sources"] = data_sources
        ecog_result["clinical_summary"] = {
            "chief_complaints": chief_complaints[:200],
            "present_illness": present_illness[:500],
            "physical_examination": physical_examination[:500],
            "admission_diagnosis": admission_diagnosis[:500],
        }

        return ecog_result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Calculate ECOG Performance Status")
    parser.add_argument("--patient_id", required=True, help="Patient ID to assess")
    args = parser.parse_args()

    result = asyncio.run(calculate_ecog(args.patient_id))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
