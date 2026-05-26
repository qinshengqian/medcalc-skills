#!/usr/bin/env python3
"""
Patient Health Questionnaire-4 (PHQ-4) Calculator
Ultra-Brief Screening for Anxiety and Depression

This script retrieves patient clinical data from the EHR database,
extracts symptom information from clinical notes to estimate PHQ-4 item scores,
and calculates depression (PHQ-2) and anxiety (GAD-2) subscale scores,
total PHQ-4 score, and distress severity classification.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# Likert scale mapping
LIKERT_SCALE = {
    "not at all": 0,
    "several days": 1,
    "more than half the days": 2,
    "nearly every day": 3,
}


def estimate_likert_from_frequency(description: str) -> int:
    """Estimate Likert score (0-3) from symptom frequency descriptions in clinical notes."""
    description_lower = description.lower()

    if any(kw in description_lower for kw in ["nearly every day", "nearly daily", "daily", "every day", "most days"]):
        return 3
    elif any(kw in description_lower for kw in ["more than half the days", "more than half", "frequent"]):
        return 2
    elif any(kw in description_lower for kw in ["several days", "some days", "intermittent", "occasional"]):
        return 1
    elif any(kw in description_lower for kw in ["not at all", "denies", "no ", "absent"]):
        return 0

    # Default to moderate frequency if symptoms are mentioned without specific frequency
    if any(kw in description_lower for kw in ["reports", "endorses", "describes", "complains of"]):
        return 2

    return 0


def extract_phq4_scores_from_clinical_data(clinical_data: dict) -> dict:
    """
    Extract PHQ-4 item scores from clinical data retrieved from the EHR.
    
    PHQ-4 Items:
    GAD-2 (Anxiety):
      Q1: Feeling nervous, anxious, or on edge
      Q2: Not being able to stop or control worrying
    PHQ-2 (Depression):
      Q3: Little interest or pleasure in doing things
      Q4: Feeling down, depressed, or hopeless
    """
    scores = {
        "q1_anxious_on_edge": 0,
        "q2_uncontrollable_worry": 0,
        "q3_little_interest": 0,
        "q4_depressed_hopeless": 0,
    }

    # Gather all relevant text fields for symptom extraction
    text_fields = []

    # From examination reports
    exam_reports = clinical_data.get("examination_reports", []) or []
    for report in exam_reports:
        for field in ["exam_findings", "intact_exam_report", "medical_history", "exam_conclusion", "summary_note"]:
            val = report.get(field, "")
            if val:
                text_fields.append(str(val))

    # From admission records
    admission_records = clinical_data.get("admission_records", []) or []
    for record in admission_records:
        for field in ["present_illness", "chief_complaints", "document_content"]:
            val = record.get(field, "")
            if val:
                text_fields.append(str(val))

    # From diagnostic records
    diag_records = clinical_data.get("diagnostic_records", []) or []
    for record in diag_records:
        val = record.get("diagnosis_name", "")
        if val:
            text_fields.append(str(val))

    combined_text = " ".join(text_fields).lower()

    def find_context_sentences(text, keywords):
        """Find sentences containing any of the keywords (matching word stems, not just exact words)."""
        sentences = re.split(r'[.!?]', text)
        matches = []
        for sentence in sentences:
            for kw in keywords:
                # Use flexible matching: keyword appears as substring or word stem
                pattern = rf'\b{re.escape(kw)}'
                if re.search(pattern, sentence):
                    matches.append(sentence.strip())
                    break
        return matches

    # Score Q1: Feeling nervous, anxious, or on edge
    anxiety_keywords = ["nervous", "anxious", "on edge", "restless", "tense", "anxiety"]
    anxiety_matches = find_context_sentences(combined_text, anxiety_keywords)
    if anxiety_matches:
        scores["q1_anxious_on_edge"] = estimate_likert_from_frequency(" ".join(anxiety_matches))

    # Score Q2: Not being able to stop or control worrying
    worry_keywords = ["control worry", "controlling worry", "stop worrying", "worry", "worrying", "unable to stop"]
    worry_matches = find_context_sentences(combined_text, worry_keywords)
    if worry_matches:
        scores["q2_uncontrollable_worry"] = estimate_likert_from_frequency(" ".join(worry_matches))

    # Score Q3: Little interest or pleasure in doing things
    anhedonia_keywords = ["little interest", "reduced interest", "diminished interest", "anhedonia", "no interest", "loss of interest", "pleasure", "interest in doing"]
    anhedonia_matches = find_context_sentences(combined_text, anhedonia_keywords)
    if anhedonia_matches:
        scores["q3_little_interest"] = estimate_likert_from_frequency(" ".join(anhedonia_matches))

    # Score Q4: Feeling down, depressed, or hopeless
    depression_keywords = ["depressed", "depression", "down", "hopeless", "low mood", "worthlessness", "self-critical"]
    depression_matches = find_context_sentences(combined_text, depression_keywords)
    if depression_matches:
        scores["q4_depressed_hopeless"] = estimate_likert_from_frequency(" ".join(depression_matches))

    return scores


def calculate_phq4(item_scores: dict) -> dict:
    """Calculate PHQ-4 subscale and total scores with interpretation."""
    phq2_score = item_scores["q3_little_interest"] + item_scores["q4_depressed_hopeless"]
    gad2_score = item_scores["q1_anxious_on_edge"] + item_scores["q2_uncontrollable_worry"]
    phq4_total = phq2_score + gad2_score

    # Positive screen thresholds
    phq2_positive = phq2_score >= 3
    gad2_positive = gad2_score >= 3

    # Distress severity classification based on total PHQ-4 score
    if phq4_total <= 2:
        severity = "None"
    elif phq4_total <= 5:
        severity = "Mild"
    elif phq4_total <= 8:
        severity = "Moderate"
    else:
        severity = "Severe"

    # Recommendations based on screening results
    recommendations = []
    if phq2_positive:
        recommendations.append("Positive depression screen (PHQ-2 ≥ 3): Administer full PHQ-9 or refer for mental health evaluation")
    else:
        recommendations.append("Negative depression screen (PHQ-2 < 3): Low likelihood of depression, but clinical judgment applies")

    if gad2_positive:
        recommendations.append("Positive anxiety screen (GAD-2 ≥ 3): Administer full GAD-7 or refer for mental health evaluation")
    else:
        recommendations.append("Negative anxiety screen (GAD-2 < 3): Low likelihood of anxiety, but clinical judgment applies")

    if phq2_positive and gad2_positive:
        recommendations.append("Both screens positive: Consider comorbid depression and anxiety; comprehensive psychiatric assessment recommended")

    return {
        "item_scores": item_scores,
        "phq2_depression_score": phq2_score,
        "gad2_anxiety_score": gad2_score,
        "phq4_total_score": phq4_total,
        "phq2_positive": phq2_positive,
        "gad2_positive": gad2_positive,
        "distress_severity": severity,
        "recommendations": recommendations,
    }


async def main(patient_id: str):
    """Main function to run PHQ-4 calculation for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient information
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT patient_id, patient_name, gender, birth_date, marriage_status
                       FROM patient_information
                       WHERE patient_id = '{patient_id}' AND is_valid = true"""
        },
    )
    patient_data = json.loads(patient_result) if isinstance(patient_result, str) else patient_result
    patient_info = patient_data[0]["result"][0] if patient_data else {}

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT diagnosis_name, diagnosis_code, diagnosis_class_name, main_flag
                       FROM diagnostic_record
                       WHERE patient_id = '{patient_id}' AND is_valid = true
                       ORDER BY diagnosis_time DESC"""
        },
    )
    diag_data = json.loads(diag_result) if isinstance(diag_result, str) else diag_result
    diagnostic_records = diag_data[0]["result"] if diag_data else []

    # Query examination reports
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT exam_findings, intact_exam_report, medical_history,
                              exam_conclusion, summary_note, exam_type, report_name
                       FROM examination_report
                       WHERE patient_id = '{patient_id}' AND is_valid = true
                       ORDER BY report_time DESC"""
        },
    )
    exam_data = json.loads(exam_result) if isinstance(exam_result, str) else exam_result
    examination_reports = exam_data[0]["result"] if exam_data else []

    # Query admission records
    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT chief_complaints, present_illness, document_content,
                              admission_diagnosis
                       FROM admission_record
                       WHERE patient_id = '{patient_id}' AND is_valid = true
                       ORDER BY admission_time DESC"""
        },
    )
    admit_data = json.loads(admit_result) if isinstance(admit_result, str) else admit_result
    admission_records = admit_data[0]["result"] if admit_data else []

    # Compile clinical data
    clinical_data = {
        "patient_info": patient_info,
        "diagnostic_records": diagnostic_records,
        "examination_reports": examination_reports,
        "admission_records": admission_records,
    }

    # Extract PHQ-4 item scores from clinical data
    item_scores = extract_phq4_scores_from_clinical_data(clinical_data)

    # Calculate PHQ-4 results
    results = calculate_phq4(item_scores)

    # Add patient context
    results["patient_id"] = patient_id
    results["patient_info"] = patient_info
    results["diagnoses"] = [d.get("diagnosis_name", "") for d in diagnostic_records]

    # Format and print results
    print("=" * 60)
    print("PHQ-4: Patient Health Questionnaire-4")
    print("Ultra-Brief Screening for Anxiety and Depression")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Patient Name: {patient_info.get('patient_name', 'N/A')}")
    print(f"Gender: {patient_info.get('gender', 'N/A')}")
    print(f"Marital Status: {patient_info.get('marriage_status', 'N/A')}")
    print("-" * 60)
    print("ITEM SCORES (estimated from clinical documentation):")
    print(f"  Q1 (Nervous/anxious/on edge):          {item_scores['q1_anxious_on_edge']}/3")
    print(f"  Q2 (Cannot stop/control worrying):      {item_scores['q2_uncontrollable_worry']}/3")
    print(f"  Q3 (Little interest/pleasure):          {item_scores['q3_little_interest']}/3")
    print(f"  Q4 (Down/depressed/hopeless):           {item_scores['q4_depressed_hopeless']}/3")
    print("-" * 60)
    print("SUBSCALE SCORES:")
    print(f"  GAD-2 Anxiety Score:    {results['gad2_anxiety_score']}/6  {'[POSITIVE]' if results['gad2_positive'] else '[Negative]'}")
    print(f"  PHQ-2 Depression Score: {results['phq2_depression_score']}/6  {'[POSITIVE]' if results['phq2_positive'] else '[Negative]'}")
    print("-" * 60)
    print(f"PHQ-4 TOTAL SCORE: {results['phq4_total_score']}/12")
    print(f"DISTRESS SEVERITY: {results['distress_severity']}")
    print("-" * 60)
    print("RECOMMENDATIONS:")
    for i, rec in enumerate(results["recommendations"], 1):
        print(f"  {i}. {rec}")
    print("-" * 60)
    print("EXISTING DIAGNOSES:")
    for diag in results["diagnoses"]:
        print(f"  - {diag}")
    print("=" * 60)
    print("\nNote: PHQ-4 item scores are estimated from clinical documentation.")
    print("For accurate screening, administer the PHQ-4 as a patient self-report tool.")

    await manager.cleanup()

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PHQ-4 Calculator: Ultra-Brief Screening for Anxiety and Depression")
    parser.add_argument("--patient_id", type=str, required=True, help="The unique patient identifier in the EHR system")
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))
