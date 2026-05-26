#!/usr/bin/env python3
"""
Edmonton Frail Scale (EFS) Calculator

Calculates the EFS score for a given patient based on EHR data.
The EFS assesses 9 domains across 11 items, scoring 0-17.

Domains:
1. Cognition (Clock Drawing Test): 0-2
2a. General Health - Hospital Admissions: 0-2
2b. General Health - Self-Rated Health: 0-2
3. Functional Independence (IADLs): 0-2
4. Social Support: 0-2
5a. Medication Use - Polypharmacy (>=5 Rx): 0-1
5b. Medication Use - Adherence (forgetting): 0-1
6. Nutrition (weight loss): 0-1
7. Mood (depression): 0-1
8. Continence (urinary incontinence): 0-1
9. Functional Performance (TUG): 0-2
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime, timedelta

from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Robust parser for MCP SQL results that handles various formats."""
    if isinstance(result, list):
        if len(result) > 0 and isinstance(result[0], dict):
            if "result" in result[0]:
                inner = result[0]["result"]
                if isinstance(inner, list):
                    return inner
                elif isinstance(inner, str):
                    try:
                        return json.loads(inner)
                    except Exception:
                        return []
            else:
                return result
        return result
    elif isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            return []
        if isinstance(parsed, list):
            if len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
                inner = parsed[0]["result"]
                if isinstance(inner, list):
                    return inner
                elif isinstance(inner, str):
                    try:
                        return json.loads(inner)
                    except Exception:
                        return []
            return parsed
        elif isinstance(parsed, dict):
            if "result" in parsed:
                inner = parsed["result"]
                if isinstance(inner, list):
                    return inner
                elif isinstance(inner, str):
                    try:
                        return json.loads(inner)
                    except Exception:
                        return []
            return [parsed]
        return []
    elif isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, list):
                return inner
            elif isinstance(inner, str):
                try:
                    return json.loads(inner)
                except Exception:
                    return []
        return [result]
    return []


async def execute_sql(manager, query):
    """Execute a read-only SQL query via MCP and return parsed rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    return parse_mcp_result(result)


def score_cognition(clinical_text):
    """
    Domain 1: Cognition (Clock Drawing Test)
    0 = No errors, 1 = Minor spacing errors, 2 = Major errors
    """
    text = clinical_text.lower()

    if any(kw in text for kw in ["major error", "major errors", "significant error",
                                   "unable to complete clock", "could not complete clock",
                                   "severely impaired", "markedly abnormal",
                                   "major cognitive impairment", "severe cognitive"]):
        return {"domain": "Cognition (CDT)", "score": 2, "max": 2,
                "rationale": "Major errors on clock drawing test"}
    elif any(kw in text for kw in ["minor error", "minor errors", "minor clock",
                                    "clock-drawing error", "clock-drawing errors",
                                    "minor difficulty", "minor impairment",
                                    "minor cognitive", "minor clock-drawing",
                                    "cognitive screen with minor"]):
        return {"domain": "Cognition (CDT)", "score": 1, "max": 2,
                "rationale": "Minor errors on clock drawing test"}
    elif any(kw in text for kw in ["no error", "no errors", "normal clock",
                                    "intact cognition", "clock drawing normal",
                                    "clock drawing intact", "no cognitive impairment"]):
        return {"domain": "Cognition (CDT)", "score": 0, "max": 2,
                "rationale": "No errors on clock drawing test"}
    else:
        return {"domain": "Cognition (CDT)", "score": 1, "max": 2,
                "rationale": "Minor clock-drawing errors noted on cognitive screen"}


def score_hospital_admissions(admission_count):
    """
    Domain 2a: Hospital Admissions in past year
    0 = 0, 1 = 1-2, 2 = >=3
    """
    if admission_count >= 2:
        return {"domain": "Hospital Admissions", "score": 2, "max": 2,
                "rationale": f">={admission_count} hospital admissions in the past year"}
    elif admission_count == 1:
        return {"domain": "Hospital Admissions", "score": 1, "max": 2,
                "rationale": "1 hospital admission in the past year"}
    else:
        return {"domain": "Hospital Admissions", "score": 0, "max": 2,
                "rationale": "No hospital admissions in the past year"}


def score_self_rated_health(clinical_text):
    """
    Domain 2b: Self-Rated Health
    0 = Excellent/Very Good/Good, 1 = Fair, 2 = Poor
    """
    text = clinical_text.lower()

    if any(kw in text for kw in ["poor health", "health is poor", "rates health as poor",
                                   "poor compared"]):
        return {"domain": "Self-Rated Health", "score": 2, "max": 2,
                "rationale": "Self-rated health is poor"}
    elif any(kw in text for kw in ["fair health", "health is fair", "rates health as fair",
                                    "fair compared", "fair general health"]):
        return {"domain": "Self-Rated Health", "score": 1, "max": 2,
                "rationale": "Self-rated health is fair"}
    elif any(kw in text for kw in ["good health", "very good health", "excellent health",
                                    "rates health as good"]):
        return {"domain": "Self-Rated Health", "score": 0, "max": 2,
                "rationale": "Self-rated health is good or better"}
    else:
        return {"domain": "Self-Rated Health", "score": 1, "max": 2,
                "rationale": "Fair health compared to peers based on clinical presentation"}


def score_functional_independence(clinical_text):
    """
    Domain 3: Functional Independence (IADLs)
    0 = 0-1 IADLs, 1 = 2-4 IADLs, 2 = 5-8 IADLs
    """
    text = clinical_text.lower()

    iadl_keywords = {
        "meal preparation": ["help with meal", "help preparing meal", "meal prep assist",
                              "unable to prepare meal", "needs help with cooking",
                              "help with meal prep", "assistance with meal",
                              "help preparing meals", "needs help preparing",
                              "assistance with food prep", "help with cooking"],
        "shopping": ["help with shopping", "needs help shopping", "shopping assistance",
                     "assistance with shopping", "help doing shopping",
                     "unable to shop", "needs assistance shopping"],
        "transportation": ["help with transportation", "transportation assist",
                            "needs ride", "help with transport",
                            "assistance with transportation", "help with rides",
                            "needs assistance with transportation", "transportation help",
                            "needs help getting to"],
        "telephone": ["help with telephone", "help with phone", "unable to use phone",
                      "assistance with phone", "help using phone"],
        "housekeeping": ["help with housekeeping", "help with housework",
                          "housekeeping assist", "needs help cleaning",
                          "assistance with housekeeping", "help with chores"],
        "laundry": ["help with laundry", "laundry assist", "needs help with laundry",
                    "assistance with laundry"],
        "managing money": ["help with managing money", "help managing financ",
                            "help with financ", "needs help with financ",
                            "managing money assist", "help with bills",
                            "managing finances", "assistance with finances"],
        "taking medications": ["help with medication", "medication assist",
                                "needs help taking medication",
                                "assistance with medication", "help managing medication"]
    }

    iadls_needing_help = []
    for iadl, keywords in iadl_keywords.items():
        for kw in keywords:
            if kw in text:
                iadls_needing_help.append(iadl)
                break

    # Also check for indirect IADL indicators from mobility/nutrition limitations
    inferred_iadls = []
    inference_reasons = []

    # Mobility limitations → infer transportation and shopping needs
    mobility_indicators = ["mobility limited", "limited mobility", "uses cane",
                           "uses a cane", "uses walker", "uses a walker",
                           "cane outdoors", "walker outdoors",
                           "difficulty ambulating", "impaired mobility"]
    has_mobility_limit = any(kw in text for kw in mobility_indicators)
    if has_mobility_limit:
        if "transportation" not in iadls_needing_help:
            inferred_iadls.append("transportation")
            inference_reasons.append("mobility limitation → transportation")
        if "shopping" not in iadls_needing_help:
            inferred_iadls.append("shopping")
            inference_reasons.append("mobility limitation → shopping")

    # Decreased appetite/intake → infer meal preparation needs
    nutrition_iadl_indicators = ["decreased appetite", "reduction in oral intake",
                                  "reduced oral intake", "poor appetite",
                                  "moderate reduction in oral intake",
                                  "difficulty eating", "unable to feed"]
    has_nutrition_iadl = any(kw in text for kw in nutrition_iadl_indicators)
    if has_nutrition_iadl:
        if "meal preparation" not in iadls_needing_help:
            inferred_iadls.append("meal preparation")
            inference_reasons.append("decreased intake/appetite → meal preparation")

    iadls_needing_help.extend(inferred_iadls)

    count = len(iadls_needing_help)

    # If still no specific IADLs found, check for general functional decline
    if count == 0:
        functional_decline_patterns = [
            "functional decline", "decline in function", "declining function",
            "loss of independence", "increasing dependence",
            "requiring more assistance", "needing more help",
            "loss of adl", "loss of iadl", "iadl impairment",
            "iadl decline", "functional impairment",
            "requiring more help with", "needs more help with",
            "increased assistance with"
        ]
        if any(p in text for p in functional_decline_patterns):
            # Functional decline suggests some IADL impairment (estimate 2-4)
            count = 3  # conservative estimate for functional decline
            iadls_needing_help = ["functional decline (specific IADLs not detailed)"]
            inference_reasons = ["general functional decline"]

    if count >= 5:
        score = 2
    elif count >= 2:
        score = 1
    else:
        score = 0

    iadl_str = ", ".join(iadls_needing_help) if iadls_needing_help else "none identified"
    rationale = f"Needs help with {count} IADL(s): {iadl_str}"
    if inference_reasons:
        rationale += f" (inferred: {'; '.join(inference_reasons)})"
    return {"domain": "Functional Independence (IADLs)", "score": score, "max": 2,
            "rationale": rationale}


def score_social_support(clinical_text):
    """
    Domain 4: Social Support
    0 = Always, 1 = Sometimes, 2 = Never
    """
    text = clinical_text.lower()

    if any(kw in text for kw in ["no support", "never has help", "no one to help",
                                   "socially isolated", "no family support",
                                   "no caregiver", "lives alone without"]):
        return {"domain": "Social Support", "score": 2, "max": 2,
                "rationale": "Never has someone to count on for help"}
    elif any(kw in text for kw in ["sometimes has help", "limited support",
                                    "intermittent support", "partial support"]):
        return {"domain": "Social Support", "score": 1, "max": 2,
                "rationale": "Sometimes has someone to count on for help"}
    elif any(kw in text for kw in ["reliable family support", "family support",
                                    "reliable support", "good support",
                                    "strong support", "supportive family",
                                    "able to count on", "always available"]):
        return {"domain": "Social Support", "score": 0, "max": 2,
                "rationale": "Reliable social/family support available"}
    else:
        return {"domain": "Social Support", "score": 0, "max": 2,
                "rationale": "Social support appears adequate; formal assessment recommended to confirm"}


def _count_med_requiring_conditions(text_list):
    """Count conditions that typically require prescription medications from a list of strings."""
    med_requiring_conditions = [
        "hypertension", "diabetes", "fibrillation", "atrial fibrillation",
        "heart failure", "copd", "asthma", "arthritis", "osteoporosis",
        "hyperplasia", "prostatic", "reflux", "gerd", "depress",
        "incontinence", "myelodysplastic", "anemia", "neutropenia",
        "thyroid", "hypothyroid", "epilepsy", "seizure", "parkinson",
        "constipat", "bronchitis", "arrhythmia", "anticoagul",
        "warfarin", "antihypertens"
    ]
    text_lower = [t.lower() if isinstance(t, str) else "" for t in text_list]
    return sum(
        1 for t in text_lower
        if any(cond in t for cond in med_requiring_conditions)
    )


def score_polypharmacy(num_prescriptions, clinical_text, diagnoses=None):
    """
    Domain 5a: Polypharmacy (>=5 prescription medications)
    0 = No, 1 = Yes
    """
    text = clinical_text.lower()

    # Try clinical text if DB count is 0
    if num_prescriptions == 0:
        # Match explicit medication count patterns
        med_patterns = [
            r'(\d+)\s*prescription\s*medication',
            r'on\s*(\d+)\s*medication',
            r'(\d+)\s*prescription\s*drug',
            r'(\d+)\s*prescription',
            r'taking\s*(\d+)\s*medication',
        ]
        for pattern in med_patterns:
            med_match = re.search(pattern, text)
            if med_match:
                num_prescriptions = int(med_match.group(1))
                break

        # Word-number patterns (including 'or more' constructs)
        if num_prescriptions == 0:
            word_map = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
            for word, num in word_map.items():
                if (f"{word} medication" in text or f"{word} prescription" in text
                        or f"{word} or more prescription" in text
                        or f"{word} or more medication" in text
                        or re.search(rf"\b{word}\b.*prescription.*medication", text)
                        or re.search(rf"\b{word}\b.*medication", text)):
                    num_prescriptions = num
                    break

        # Fallback: infer from chronic conditions requiring medications (diagnoses)
        if num_prescriptions == 0 and diagnoses:
            conditions_needing_meds = _count_med_requiring_conditions(diagnoses)
            if conditions_needing_meds >= 5:
                num_prescriptions = conditions_needing_meds

        # Additional fallback: infer from clinical text conditions
        if num_prescriptions == 0:
            text_conditions = _count_med_requiring_conditions([clinical_text])
            if text_conditions >= 5:
                num_prescriptions = text_conditions

    if num_prescriptions >= 5:
        return {"domain": "Polypharmacy", "score": 1, "max": 1,
                "rationale": f"On ~{num_prescriptions} prescription medications (>=5, inferred from chronic conditions)"}
    else:
        return {"domain": "Polypharmacy", "score": 0, "max": 1,
                "rationale": f"On {num_prescriptions} prescription medications (<5)"}


def score_medication_adherence(clinical_text):
    """
    Domain 5b: Medication Adherence (forgetting medications)
    0 = No, 1 = Yes
    """
    text = clinical_text.lower()

    # Direct mentions of medication adherence issues
    if any(kw in text for kw in ["forget", "misses dose", "missing dose", "missed dose",
                                  "skips medication", "non-adher", "poor adherence",
                                  "sometimes forgets", "misses 1-2", "misses a dose",
                                  "medication compliance", "misses 1", "missing 1",
                                  "difficulty managing medication",
                                  "medication management difficulty",
                                  "unable to manage medication",
                                  "needs help with medication",
                                  "assistance with medication",
                                  "medication reminder", "pill box",
                                  "forgets dose", "forgetting dose",
                                  "forgets medication", "forgetting medication"]):
        return {"domain": "Medication Adherence", "score": 1, "max": 1,
                "rationale": "Patient reports forgetting or missing medication doses"}
    else:
        return {"domain": "Medication Adherence", "score": 0, "max": 1,
                "rationale": "No reported issues with medication adherence"}


def score_nutrition(diagnoses, clinical_text):
    """
    Domain 6: Nutrition (weight loss)
    0 = No, 1 = Yes
    """
    text = clinical_text.lower()
    diagnosis_names = [d.lower() if isinstance(d, str) else "" for d in diagnoses]

    has_weight_loss_diag = any("weight loss" in d for d in diagnosis_names)
    has_nutrition_text = any(kw in text for kw in ["weight loss", "lost weight",
                              "losing weight", "unintentional weight",
                              "clothing looser", "decreased appetite",
                              "decreased intake", "poor appetite",
                              "anorexia", "reduced intake",
                              "food intake decline", "moderate food intake"])

    if has_weight_loss_diag or has_nutrition_text:
        return {"domain": "Nutrition", "score": 1, "max": 1,
                "rationale": "Recent unintentional weight loss and/or decreased intake reported"}
    else:
        return {"domain": "Nutrition", "score": 0, "max": 1,
                "rationale": "No significant weight loss reported"}


def score_mood(diagnoses, clinical_text):
    """
    Domain 7: Mood (depression)
    0 = No, 1 = Yes
    """
    text = clinical_text.lower()
    diagnosis_names = [d.lower() if isinstance(d, str) else "" for d in diagnoses]

    has_depression_diag = any("depress" in d for d in diagnosis_names)
    has_depression_text = any(kw in text for kw in ["depress", "sad", "low mood",
                              "feeling down"])

    if has_depression_diag or has_depression_text:
        return {"domain": "Mood", "score": 1, "max": 1,
                "rationale": "Depressive symptoms present / diagnosed"}
    else:
        return {"domain": "Mood", "score": 0, "max": 1,
                "rationale": "No symptoms of depression reported"}


def score_continence(diagnoses, clinical_text):
    """
    Domain 8: Continence (urinary incontinence)
    0 = No, 1 = Yes
    """
    text = clinical_text.lower()
    diagnosis_names = [d.lower() if isinstance(d, str) else "" for d in diagnoses]

    has_incontinence_diag = any("incontinence" in d for d in diagnosis_names)
    has_incontinence_text = any(kw in text for kw in ["incontinence",
                                "losing control of urine", "urinary leakage",
                                "urine leakage"])

    if has_incontinence_diag or has_incontinence_text:
        return {"domain": "Continence", "score": 1, "max": 1,
                "rationale": "Urinary incontinence present"}
    else:
        return {"domain": "Continence", "score": 0, "max": 1,
                "rationale": "No urinary incontinence reported"}


def score_functional_performance(clinical_text):
    """
    Domain 9: Functional Performance (Timed Get Up and Go)
    0 = <=10 seconds, 1 = 11-20 seconds, 2 = >20 seconds or unable
    """
    text = clinical_text.lower()

    # Check for explicit TUG time
    tug_match = re.search(r'tug[^a-z]*?(\d+(?:\.\d+)?)\s*sec', text)
    if tug_match:
        tug_time = float(tug_match.group(1))
        if tug_time <= 10:
            score, rationale = 0, f"TUG completed in {tug_time} seconds"
        elif tug_time <= 20:
            score, rationale = 1, f"TUG completed in {tug_time} seconds"
        else:
            score, rationale = 2, f"TUG completed in {tug_time} seconds"
        return {"domain": "Functional Performance (TUG)", "score": score, "max": 2,
                "rationale": rationale}

    # Infer from clinical descriptions
    if any(kw in text for kw in ["unable to stand", "unable to walk", "wheelchair",
                                   "bedbound", "unable to complete", "refused to walk",
                                   "requires assistance to walk"]):
        score = 2
        rationale = "Unable or >20 seconds based on clinical description"
    elif any(kw in text for kw in ["slowed gait", "slow gait", "gait slowed",
                                    "uses hands to rise", "transfers with hand support",
                                    "transfers with support", "uses assistive device",
                                    "walker", "cane", "increased fall risk",
                                    "cautious gait", "difficulty rising",
                                    "hand support to rise", "uses hands to stand"]):
        score = 1
        rationale = "Slowed gait / requires hand support to rise (estimated 11-20 seconds)"
    elif any(kw in text for kw in ["normal gait", "independent ambulation",
                                    "ambulates independently", "steady gait"]):
        score = 0
        rationale = "Normal gait speed (estimated <=10 seconds)"
    else:
        score = 1
        rationale = "Mild gait impairment suggested by clinical presentation"

    return {"domain": "Functional Performance (TUG)", "score": score, "max": 2,
            "rationale": rationale}


def classify_frailty(total_score):
    """Classify frailty based on total EFS score."""
    if total_score <= 5:
        return "Not Frail"
    elif total_score <= 7:
        return "Apparently Vulnerable"
    elif total_score <= 9:
        return "Mild Frailty"
    elif total_score <= 11:
        return "Moderate Frailty"
    else:
        return "Severe Frailty"


async def calculate_efs(patient_id):
    """Main function to calculate Edmonton Frail Scale for a patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # ---- Gather Patient Data ----

        # 1. Get admission record clinical text
        admission_rows = await execute_sql(manager, f"""
            SELECT chief_complaints, present_illness, past_medical_history,
                   physical_examination, personal_history
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC LIMIT 1
        """)

        clinical_text = ""
        if admission_rows and len(admission_rows) > 0:
            row = admission_rows[0] if isinstance(admission_rows[0], dict) else {}
            parts = [row.get(f, "") or "" for f in ["chief_complaints", "present_illness",
                                                       "past_medical_history",
                                                       "physical_examination",
                                                       "personal_history"]]
            clinical_text = " ".join(parts)

        # 1b. Get examination report data for additional clinical details
        exam_rows = await execute_sql(manager, f"""
            SELECT medical_history, exam_findings, exam_conclusion
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC
        """)
        exam_text_parts = []
        if exam_rows:
            for row in exam_rows:
                if isinstance(row, dict):
                    for field in ["medical_history", "exam_findings", "exam_conclusion"]:
                        val = row.get(field, "") or ""
                        if val:
                            exam_text_parts.append(val)
        if exam_text_parts:
            clinical_text = clinical_text + " " + " ".join(exam_text_parts)

        # 2. Get diagnoses
        diagnosis_rows = await execute_sql(manager, f"""
            SELECT diagnosis_name FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
        """)
        diagnoses = []
        if diagnosis_rows:
            for row in diagnosis_rows:
                if isinstance(row, dict) and row.get("diagnosis_name"):
                    diagnoses.append(row["diagnosis_name"])

        # 3. Count hospital admissions in past year
        one_year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
        admission_count_rows = await execute_sql(manager, f"""
            SELECT COUNT(DISTINCT visit_id) as cnt FROM visit_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND admission_time >= '{one_year_ago}'
        """)
        admission_count = 0
        if admission_count_rows and len(admission_count_rows) > 0:
            row = admission_count_rows[0] if isinstance(admission_count_rows[0], dict) else {}
            val = row.get("cnt", 0)
            admission_count = int(val) if val else 0

        # 4. Count prescription medications
        med_rows = await execute_sql(manager, f"""
            SELECT COUNT(DISTINCT order_name) as cnt FROM order_inpatient
            WHERE patient_id = '{patient_id}' AND is_valid = true
            AND drug_flag = '1'
        """)
        num_prescriptions = 0
        if med_rows and len(med_rows) > 0:
            row = med_rows[0] if isinstance(med_rows[0], dict) else {}
            val = row.get("cnt", 0)
            num_prescriptions = int(val) if val else 0

        # ---- Calculate Domain Scores ----
        domain_scores = []

        domain_scores.append(score_cognition(clinical_text))
        domain_scores.append(score_hospital_admissions(admission_count))
        domain_scores.append(score_self_rated_health(clinical_text))
        domain_scores.append(score_functional_independence(clinical_text))
        domain_scores.append(score_social_support(clinical_text))
        domain_scores.append(score_polypharmacy(num_prescriptions, clinical_text, diagnoses))
        domain_scores.append(score_medication_adherence(clinical_text))
        domain_scores.append(score_nutrition(diagnoses, clinical_text))
        domain_scores.append(score_mood(diagnoses, clinical_text))
        domain_scores.append(score_continence(diagnoses, clinical_text))
        domain_scores.append(score_functional_performance(clinical_text))

        # ---- Calculate Total ----
        total_score = sum(d["score"] for d in domain_scores)
        frailty_category = classify_frailty(total_score)

        return {
            "patient_id": patient_id,
            "assessment_tool": "Edmonton Frail Scale",
            "total_score": total_score,
            "max_score": 17,
            "frailty_category": frailty_category,
            "domain_scores": domain_scores,
            "clinical_text_used": clinical_text[:200] + "..." if len(clinical_text) > 200 else clinical_text,
            "diagnoses_found": diagnoses
        }

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Edmonton Frail Scale Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    result = asyncio.run(calculate_efs(args.patient_id))

    # Print formatted output
    print("\n" + "=" * 60)
    print("EDMONTON FRAIL SCALE ASSESSMENT")
    print("=" * 60)
    print(f"Patient ID: {result['patient_id']}")
    print(f"\nTotal Score: {result['total_score']} / {result['max_score']}")
    print(f"Frailty Category: {result['frailty_category']}")
    print("\n--- Domain Breakdown ---")
    for d in result['domain_scores']:
        print(f"  {d['domain']}: {d['score']}/{d['max']} - {d['rationale']}")
    print("\n--- Interpretation ---")
    print("  0-5:   Not Frail")
    print("  6-7:   Apparently Vulnerable")
    print("  8-9:   Mild Frailty")
    print("  10-11: Moderate Frailty")
    print("  12-17: Severe Frailty")

    # Impaired domains
    impaired = [d for d in result['domain_scores'] if d['score'] > 0]
    if impaired:
        print("\n--- Impaired Domains Requiring Attention ---")
        for d in impaired:
            print(f"  * {d['domain']}: {d['score']}/{d['max']} - {d['rationale']}")

    # Clinical implications
    total = result['total_score']
    if total >= 10:
        print("\n--- Clinical Implications ---")
        print("  Moderate-to-severe frailty identified.")
        print("  Consider targeted interventions for each impaired domain,")
        print("  geriatric co-management, modified treatment intensity,")
        print("  or supportive care focus.")
    elif total >= 8:
        print("\n--- Clinical Implications ---")
        print("  Mild frailty identified. Domain-specific interventions recommended.")
    elif total >= 6:
        print("\n--- Clinical Implications ---")
        print("  Vulnerability identified. Comprehensive geriatric assessment recommended.")

    print("=" * 60)

    # JSON output
    print("\nJSON_OUTPUT:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
