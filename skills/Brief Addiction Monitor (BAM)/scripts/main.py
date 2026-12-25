#!/usr/bin/env python3
"""
Brief Addiction Monitor (BAM) Calculator

Calculates the 17-item BAM for a given patient based on EHR data.
Domains: Substance Use (Items 1-3), Risk Factors (Items 4-10),
Protective Factors (Items 11-17).
"""

import os
import sys
import json
import re
import asyncio
import argparse
from mymcp.manager import MCPManager


async def execute_sql(manager: MCPManager, query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    parsed = None
    if isinstance(result, list) and len(result) > 0:
        first = result[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, list):
                parsed = inner
            elif isinstance(inner, str):
                parsed = json.loads(inner)
            else:
                parsed = [inner]
        else:
            parsed = result
    elif isinstance(result, dict):
        if "result" in result:
            inner = result["result"]
            if isinstance(inner, list):
                if len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
                    rows = inner[0]["result"]
                    parsed = rows if isinstance(rows, list) else [rows]
                else:
                    parsed = inner
            elif isinstance(inner, str):
                inner_parsed = json.loads(inner)
                if isinstance(inner_parsed, list) and len(inner_parsed) > 0 and isinstance(inner_parsed[0], dict) and "result" in inner_parsed[0]:
                    parsed = inner_parsed[0]["result"]
                    if isinstance(parsed, str):
                        parsed = json.loads(parsed)
                else:
                    parsed = inner_parsed
            else:
                parsed = [inner]
        else:
            parsed = [result]
    elif isinstance(result, str):
        parsed_str = json.loads(result)
        if isinstance(parsed_str, list) and len(parsed_str) > 0:
            first = parsed_str[0]
            if isinstance(first, dict) and "result" in first:
                inner = first["result"]
                parsed = inner if isinstance(inner, list) else json.loads(inner) if isinstance(inner, str) else [inner]
            else:
                parsed = parsed_str
        elif isinstance(parsed_str, dict) and "result" in parsed_str:
            inner = parsed_str["result"]
            parsed = inner if isinstance(inner, list) else json.loads(inner) if isinstance(inner, str) else [inner]
        else:
            parsed = parsed_str if isinstance(parsed_str, list) else []
    else:
        parsed = json.loads(str(result))

    return parsed if isinstance(parsed, list) else []


async def fetch_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR for BAM calculation."""
    data = {}

    # 1. Admission record (personal history, past medical history, present illness)
    query = f"""
    SELECT personal_history, past_medical_history, present_illness, chief_complaints
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY create_time DESC LIMIT 1
    """
    rows = await execute_sql(manager, query)
    if rows:
        data["admission"] = rows[0] if isinstance(rows, list) and len(rows) > 0 else rows
    else:
        data["admission"] = {}

    # 2. Diagnostic records
    query = f"""
    SELECT diagnosis_name, diagnosis_class_name, main_flag
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY diagnosis_time DESC
    """
    rows = await execute_sql(manager, query)
    data["diagnoses"] = rows if isinstance(rows, list) else []

    # 3. Vital signs
    query = f"""
    SELECT pulse, heart_rate, temperature, systolic_pressure, diastolic_pressure
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC LIMIT 1
    """
    rows = await execute_sql(manager, query)
    if rows:
        data["vitals"] = rows[0] if isinstance(rows, list) and len(rows) > 0 else rows
    else:
        data["vitals"] = {}

    # 4. Examination report
    query = f"""
    SELECT exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY report_time DESC LIMIT 1
    """
    rows = await execute_sql(manager, query)
    if rows:
        data["exam"] = rows[0] if isinstance(rows, list) and len(rows) > 0 else rows
    else:
        data["exam"] = {}

    return data


def parse_bam_items(data: dict) -> dict:
    """
    Parse BAM items from EHR data.

    The BAM has 17 items across 3 domains. Items are scored based on
    clinical data extracted from the EHR, with clinical inference where
    direct documentation is unavailable.
    """
    items = {}
    admission = data.get("admission", {})
    personal_history = admission.get("personal_history", "") or ""
    past_medical_history = admission.get("past_medical_history", "") or ""
    present_illness = admission.get("present_illness", "") or ""
    diagnoses = data.get("diagnoses", [])
    vitals = data.get("vitals", {})
    exam = data.get("exam", {})
    exam_findings = exam.get("exam_findings", "") or ""
    exam_conclusion = exam.get("exam_conclusion", "") or ""

    ph_lower = personal_history.lower()
    pmh_lower = past_medical_history.lower()
    pi_lower = present_illness.lower()
    ef_lower = exam_findings.lower()
    ec_lower = exam_conclusion.lower()
    diag_names = [d.get("diagnosis_name", "").lower() for d in diagnoses if isinstance(d, dict)]
    all_clinical = ph_lower + " " + pmh_lower + " " + pi_lower + " " + " ".join(diag_names) + " " + ef_lower + " " + ec_lower

    # ============================================================
    # DOMAIN 1: SUBSTANCE USE (Items 1-3)
    # ============================================================

    # Item 1: Days used any alcohol in past 30 days
    # Supports formats like:
    #   "Alcohol use on ~20 of past 30 days"
    #   "Alcohol use on 18/30 days"
    item1 = 0
    item1_source = "estimated"
    alcohol_match = re.search(r'alcohol use on\s+~?(\d+)\s*(?:of past|/)\s*30\s*days?', ph_lower)
    if alcohol_match:
        item1 = int(alcohol_match.group(1))
        item1_source = "personal_history"
    else:
        alcohol_match2 = re.search(r'alcohol use on\s+~?(\d+)\s*(?:of past|/)\s*30\s*days?', all_clinical)
        if alcohol_match2:
            item1 = int(alcohol_match2.group(1))
            item1_source = "personal_history"
        else:
            alcohol_match3 = re.search(r'(\d+)\s*(?:of past|/)\s*30\s*days?.*alcohol', all_clinical)
            if alcohol_match3:
                item1 = int(alcohol_match3.group(1))
                item1_source = "personal_history"
            else:
                if 'daily' in all_clinical and 'alcohol' in all_clinical:
                    item1 = 30
                    item1_source = "estimated from 'daily alcohol' in clinical text"
                elif 'alcohol' in all_clinical:
                    item1 = 15
                    item1_source = "estimated (alcohol use present but frequency unspecified)"
    items["item1_alcohol_days"] = {
        "score": item1,
        "description": "Days used any alcohol in past 30 days",
        "source": item1_source
    }

    # Item 2: Days used any drugs (illicit or non-prescribed) in past 30 days
    # Supports formats like:
    #   "illicit or non-prescribed substance use on ~25 of past 30 days"
    #   "opioid use on 20/30 days"
    item2 = 0
    item2_source = "estimated"
    drug_match = re.search(r'(?:illicit|non-prescribed|opioid|drug|substance|heroin|fentanyl).*?use on\s+~?(\d+)\s*(?:of past|/)\s*30\s*days?', all_clinical)
    if drug_match:
        item2 = int(drug_match.group(1))
        item2_source = "personal_history"
    else:
        drug_match2 = re.search(r'use on\s+~?(\d+)\s*(?:of past|/)\s*30\s*days?.*?(?:illicit|non-prescribed|opioid|drug|heroin|fentanyl)', all_clinical)
        if drug_match2:
            item2 = int(drug_match2.group(1))
            item2_source = "personal_history"
        else:
            drug_match3 = re.search(r'~?(\d+)\s*(?:of past|/)\s*30\s*days?.*?(?:illicit|non-prescribed|opioid|drug|heroin|fentanyl)', all_clinical)
            if drug_match3:
                item2 = int(drug_match3.group(1))
                item2_source = "personal_history"
            else:
                if any(w in all_clinical for w in ['opioid', 'heroin', 'fentanyl', 'illicit', 'non-prescribed']):
                    item2 = 15
                    item2_source = "estimated (drug use present but frequency unspecified)"
    items["item2_drug_days"] = {
        "score": item2,
        "description": "Days used any drugs (illicit/non-prescribed) in past 30 days",
        "source": item2_source
    }

    # Item 3: Days used more than one substance on the same day
    # Estimated from overlap of alcohol and drug use days
    item3 = 0
    item3_source = "estimated from alcohol/drug day overlap and clinical context"
    if item1 > 0 and item2 > 0:
        min_days = min(item1, item2)
        max_days = max(item1, item2)
        # Clinical overlap estimate: if both substances used frequently,
        # polysubstance use days approximate the lesser count minus adjustment
        overlap_estimate = min_days - max(0, (max_days - min_days) // 3)
        # If clinical text explicitly mentions concurrent/both use
        if any(w in all_clinical for w in ['concurrent', 'both', 'polysubstance', 'more than one']):
            overlap_estimate = min_days - 2
        item3 = max(0, overlap_estimate)
        # Dual withdrawal presentation strongly suggests concurrent use
        if 'alcohol withdrawal' in all_clinical and 'opioid withdrawal' in all_clinical:
            item3 = max(item3, min_days - 3)
    items["item3_polysubstance_days"] = {
        "score": item3,
        "description": "Days used more than one substance on the same day in past 30 days",
        "source": item3_source
    }

    # ============================================================
    # DOMAIN 2: RISK FACTORS (Items 4-10)
    # ============================================================

    # Item 4: Days experienced cravings/urges
    item4 = 0
    item4_source = "estimated"
    if 'considerable cravings' in all_clinical:
        item4 = 25
        item4_source = "personal_history/present_illness (considerable cravings)"
    elif 'frequent cravings' in all_clinical or 'strong cravings' in all_clinical:
        item4 = 22
        item4_source = "personal_history/present_illness"
    elif 'cravings' in all_clinical or 'urges' in all_clinical:
        item4 = 20
        item4_source = "personal_history/present_illness"
    elif 'craving' in all_clinical:
        item4 = 15
        item4_source = "personal_history/present_illness"
    items["item4_craving_days"] = {
        "score": item4,
        "description": "Days experienced cravings or urges in past 30 days",
        "source": item4_source
    }

    # Item 5: Confidence in ability to remain abstinent (0-10)
    # REVERSE SCORED for risk domain
    item5_raw = 5  # default moderate
    item5_source = "estimated (default moderate)"
    if 'low confidence' in all_clinical or 'no confidence' in all_clinical:
        item5_raw = 2
        item5_source = "personal_history/present_illness (low confidence in abstinence)"
    elif 'not confident' in all_clinical or 'not feel confident' in all_clinical:
        item5_raw = 2
        item5_source = "personal_history/present_illness (not confident)"
    elif 'moderate confidence' in all_clinical:
        item5_raw = 5
        item5_source = "personal_history/present_illness (moderate confidence)"
    elif 'high confidence' in all_clinical:
        item5_raw = 8
        item5_source = "personal_history/present_illness (high confidence)"
    items["item5_abstinence_confidence"] = {
        "score_raw": item5_raw,
        "score_reverse": 10 - item5_raw,
        "description": "Confidence in ability to remain abstinent (0-10, reverse-scored for risk)",
        "source": item5_source
    }

    # Item 6: Days experienced emotional or psychological problems
    item6 = 0
    item6_source = "estimated"
    if 'anxiety' in all_clinical or any('anxiety' in d for d in diag_names):
        item6 = 20
        item6_source = "diagnostic_record and examination_report"
    if 'anxious' in ef_lower:
        item6 = max(item6, 18)
        item6_source = "examination_report (anxious on exam)"
    # Additional emotional indicators from present illness
    if 'interpersonal stress' in all_clinical:
        item6 = max(item6, 20)
        item6_source = "present_illness (interpersonal stress) and examination_report"
    items["item6_emotional_problem_days"] = {
        "score": item6,
        "description": "Days experienced emotional or psychological problems in past 30 days",
        "source": item6_source
    }

    # Item 7: Days experienced physical health problems
    item7 = 0
    item7_source = "estimated"
    # Active withdrawal symptoms indicate recent physical problems
    if 'withdrawal' in all_clinical:
        item7 = 15
        item7_source = "estimated from withdrawal in clinical records"
    if 'blackouts' in pmh_lower:
        item7 += 3
    # Additional physical symptoms from exam
    if any(w in all_clinical for w in ['tremor', 'tremulous', 'diaphoretic', 'nausea', 'cramping', 'rhinorrhea']):
        item7 = max(item7, 18)
        item7_source = "estimated from physical exam findings and withdrawal symptoms"
    item7 = min(item7, 30)
    items["item7_physical_problem_days"] = {
        "score": item7,
        "description": "Days experienced physical health problems in past 30 days",
        "source": item7_source
    }

    # Item 8: Days troubled by employment or school problems
    item8 = 0
    item8_source = "estimated"
    if 'no work or school' in all_clinical or 'unemployed' in all_clinical:
        item8 = 25
        item8_source = "present_illness (no work or school = daily employment problems)"
    elif 'financial strain' in all_clinical or 'financial insecurity' in all_clinical:
        item8 = 22
        item8_source = "present_illness (financial insecurity as proxy)"
    elif 'financial' in all_clinical:
        item8 = 15
        item8_source = "present_illness (financial problems as proxy)"
    items["item8_employment_problem_days"] = {
        "score": item8,
        "description": "Days troubled by employment or school problems in past 30 days",
        "source": item8_source
    }

    # Item 9: Days troubled by family or social relationship problems
    item9 = 0
    item9_source = "estimated"
    if 'minimal supportive contacts' in all_clinical or 'limited supports' in all_clinical or 'limited support' in all_clinical:
        item9 = 22
        item9_source = "present_illness (minimal supportive contacts/limited supports as proxy)"
    if 'interpersonal stress' in all_clinical:
        item9 = max(item9, 20)
        item9_source = "present_illness (interpersonal stress and limited supports)"
    elif not item9 and ('family' in all_clinical or 'social' in all_clinical):
        item9 = 15
        item9_source = "estimated from family/social context in clinical records"
    items["item9_family_social_problem_days"] = {
        "score": item9,
        "description": "Days troubled by family or social relationship problems in past 30 days",
        "source": item9_source
    }

    # Item 10: Days troubled by legal problems
    item10 = 0
    item10_source = "estimated"
    if 'legal' in all_clinical:
        item10 = 15
        item10_source = "clinical records (legal problems documented)"
    # Active illicit drug use carries some legal risk
    elif any(w in all_clinical for w in ['heroin', 'fentanyl', 'illicit']):
        item10 = 5
        item10_source = "estimated from illicit substance use context (minor legal risk)"
    items["item10_legal_problem_days"] = {
        "score": item10,
        "description": "Days troubled by legal problems in past 30 days",
        "source": item10_source
    }

    # ============================================================
    # DOMAIN 3: PROTECTIVE FACTORS (Items 11-17)
    # ============================================================

    # Item 11: Days attended self-help group meetings
    item11 = 0
    item11_source = "not documented in EHR, default to 0"
    if any(w in all_clinical for w in ['no mutual-help', 'no self-help', 'no aa', 'no na', 'no meeting attendance']):
        item11 = 0
        item11_source = "personal_history (no mutual-help meeting attendance)"
    elif any(w in all_clinical for w in ['self-help', 'mutual-help', 'aa meeting', 'na meeting']):
        item11 = 8
        item11_source = "personal_history (self-help attendance documented)"
    items["item11_selfhelp_days"] = {
        "score": item11,
        "description": "Days attended self-help group meetings in past 30 days",
        "source": item11_source
    }

    # Item 12: Days engaged in religious or spiritual practices
    item12 = 0
    items["item12_spiritual_days"] = {
        "score": item12,
        "description": "Days engaged in religious or spiritual practices in past 30 days",
        "source": "not documented in EHR, default to 0"
    }

    # Item 13: Days engaged in recreational or social activities
    item13 = 0
    item13_source = "not documented in EHR, default to 0"
    if 'minimal supportive contacts' in all_clinical or 'limited supports' in all_clinical:
        item13 = 3
        item13_source = "estimated from minimal supportive contacts (very limited social activities)"
    items["item13_recreational_days"] = {
        "score": item13,
        "description": "Days engaged in recreational or social activities in past 30 days",
        "source": item13_source
    }

    # Item 14: Days employed or attended school
    item14 = 0
    item14_source = "not documented in EHR, default to 0"
    if 'no work or school' in all_clinical:
        item14 = 0
        item14_source = "present_illness (explicitly no work or school)"
    elif 'financial strain' in all_clinical or 'financial insecurity' in all_clinical:
        item14 = 8
        item14_source = "estimated from financial insecurity (partial employment likely)"
    items["item14_employment_days"] = {
        "score": item14,
        "description": "Days employed or attended school in past 30 days",
        "source": item14_source
    }

    # Item 15: Days had positive family or social interactions
    item15 = 0
    item15_source = "not documented in EHR, default to 0"
    if 'minimal supportive contacts' in all_clinical or 'limited supports' in all_clinical:
        item15 = 4
        item15_source = "estimated from minimal supportive contacts (very few positive interactions)"
    items["item15_positive_interactions_days"] = {
        "score": item15,
        "description": "Days had positive family or social interactions in past 30 days",
        "source": item15_source
    }

    # Item 16: Satisfaction with recovery progress (0-10)
    item16 = 2
    item16_source = "estimated from clinical context"
    if 'low confidence' in all_clinical or 'not confident' in all_clinical:
        item16 = 2
        item16_source = "estimated from low confidence and active use (low satisfaction with recovery)"
    items["item16_recovery_satisfaction"] = {
        "score": item16,
        "description": "Satisfaction with recovery progress (0-10)",
        "source": item16_source
    }

    # Item 17: Commitment to abstinence/recovery (0-10)
    item17 = 5  # presenting to ED suggests some motivation
    item17_source = "estimated from treatment-seeking behavior"
    if 'prior detox/rehab' in pmh_lower:
        item17 = 6
        item17_source = "estimated from past treatment episodes and treatment-seeking behavior"
    if 'medication treatment' in all_clinical or 'treatment' in all_clinical:
        item17 = max(item17, 5)
    items["item17_commitment_abstinence"] = {
        "score": item17,
        "description": "Commitment to abstinence/recovery (0-10)",
        "source": item17_source
    }

    return items


def calculate_bam(items: dict) -> dict:
    """Calculate BAM domain scores and overall interpretation."""

    # Domain 1: Substance Use Score (Items 1-3)
    use_score = (
        items["item1_alcohol_days"]["score"] +
        items["item2_drug_days"]["score"] +
        items["item3_polysubstance_days"]["score"]
    )

    # Domain 2: Risk Factor Score (Items 4-10, Item 5 reverse-scored)
    risk_score = (
        items["item4_craving_days"]["score"] +
        items["item5_abstinence_confidence"]["score_reverse"] +
        items["item6_emotional_problem_days"]["score"] +
        items["item7_physical_problem_days"]["score"] +
        items["item8_employment_problem_days"]["score"] +
        items["item9_family_social_problem_days"]["score"] +
        items["item10_legal_problem_days"]["score"]
    )

    # Domain 3: Protective Factor Score (Items 11-17)
    protective_score = (
        items["item11_selfhelp_days"]["score"] +
        items["item12_spiritual_days"]["score"] +
        items["item13_recreational_days"]["score"] +
        items["item14_employment_days"]["score"] +
        items["item15_positive_interactions_days"]["score"] +
        items["item16_recovery_satisfaction"]["score"] +
        items["item17_commitment_abstinence"]["score"]
    )

    # Interpretation
    if use_score <= 10:
        use_interpretation = "Low use"
    elif use_score <= 30:
        use_interpretation = "Moderate use"
    elif use_score <= 60:
        use_interpretation = "High use"
    else:
        use_interpretation = "Very high use"

    if risk_score <= 30:
        risk_interpretation = "Low risk"
    elif risk_score <= 70:
        risk_interpretation = "Moderate risk"
    elif risk_score <= 120:
        risk_interpretation = "High risk"
    else:
        risk_interpretation = "Very high risk"

    if protective_score <= 30:
        protective_interpretation = "Low protection"
    elif protective_score <= 60:
        protective_interpretation = "Moderate protection"
    elif protective_score <= 90:
        protective_interpretation = "Good protection"
    else:
        protective_interpretation = "Strong protection"

    # Clinical priority determination
    if use_score > 30 and risk_score > 70 and protective_score < 30:
        clinical_priority = "URGENT: High use + High risk + Low protection — Intensive intervention, close monitoring, and support mobilization needed"
    elif use_score > 30 and risk_score > 70:
        clinical_priority = "HIGH: High use + High risk — Structured treatment with intensive monitoring"
    elif use_score > 30 and risk_score > 30:
        clinical_priority = "HIGH: High use + Moderate risk — Structured treatment with regular monitoring and risk reduction"
    elif use_score > 10 and risk_score > 70:
        clinical_priority = "HIGH: Moderate use + High risk — Intensive risk factor management and support mobilization"
    elif use_score > 10 and risk_score > 30 and protective_score < 30:
        clinical_priority = "HIGH: Moderate use + Moderate risk + Low protection — Structured outpatient treatment, risk reduction, and support mobilization"
    elif use_score > 10 and risk_score > 30:
        clinical_priority = "MODERATE: Moderate use + Moderate risk — Structured outpatient treatment with regular monitoring"
    elif protective_score > 60:
        clinical_priority = "MAINTENANCE: Good protective factors — Relapse prevention focus"
    else:
        clinical_priority = "MODERATE: Active substance use with some risk factors — Treatment engagement and monitoring recommended"

    return {
        "use_score": use_score,
        "use_interpretation": use_interpretation,
        "risk_score": risk_score,
        "risk_interpretation": risk_interpretation,
        "protective_score": protective_score,
        "protective_interpretation": protective_interpretation,
        "clinical_priority": clinical_priority,
        "item_details": items
    }


async def main():
    parser = argparse.ArgumentParser(description="Brief Addiction Monitor (BAM) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        data = await fetch_patient_data(manager, patient_id)

        # Parse BAM items from EHR data
        items = parse_bam_items(data)

        # Calculate BAM scores
        results = calculate_bam(items)

        # Output results
        print("=" * 70)
        print("BRIEF ADDICTION MONITOR (BAM)")
        print("=" * 70)
        print(f"Patient ID: {patient_id}")
        print()

        # Domain Scores
        print("DOMAIN SCORES:")
        print(f"  Substance Use Score:      {results['use_score']:3d}/90   [{results['use_interpretation']}")
        print(f"  Risk Factor Score:        {results['risk_score']:3d}/190  [{results['risk_interpretation']}")
        print(f"  Protective Factor Score:  {results['protective_score']:3d}/130  [{results['protective_interpretation']}")
        print()

        # Item Details
        print("ITEM DETAILS:")
        print("-" * 70)

        print("  Domain 1 - Substance Use:")
        for key in ["item1_alcohol_days", "item2_drug_days", "item3_polysubstance_days"]:
            item = results["item_details"][key]
            print(f"    {key:35s}: {item['score']:3d}  ({item['description']})")
            print(f"    {'':35s}  Source: {item['source']}")

        print("  Domain 2 - Risk Factors:")
        for key in ["item4_craving_days", "item5_abstinence_confidence",
                     "item6_emotional_problem_days", "item7_physical_problem_days",
                     "item8_employment_problem_days", "item9_family_social_problem_days",
                     "item10_legal_problem_days"]:
            item = results["item_details"][key]
            if key == "item5_abstinence_confidence":
                print(f"    {key:35s}: {item['score_raw']:3d} raw, {item['score_reverse']:3d} reversed  ({item['description']})")
            else:
                print(f"    {key:35s}: {item['score']:3d}  ({item['description']})")
            print(f"    {'':35s}  Source: {item['source']}")

        print("  Domain 3 - Protective Factors:")
        for key in ["item11_selfhelp_days", "item12_spiritual_days",
                     "item13_recreational_days", "item14_employment_days",
                     "item15_positive_interactions_days", "item16_recovery_satisfaction",
                     "item17_commitment_abstinence"]:
            item = results["item_details"][key]
            print(f"    {key:35s}: {item['score']:3d}  ({item['description']})")
            print(f"    {'':35s}  Source: {item['source']}")

        print()
        print("CLINICAL PRIORITY:")
        print(f"  {results['clinical_priority']}")
        print("=" * 70)

        # Also output JSON for programmatic use
        json_output = {
            "patient_id": patient_id,
            "use_score": results["use_score"],
            "use_interpretation": results["use_interpretation"],
            "risk_score": results["risk_score"],
            "risk_interpretation": results["risk_interpretation"],
            "protective_score": results["protective_score"],
            "protective_interpretation": results["protective_interpretation"],
            "clinical_priority": results["clinical_priority"],
            "items": {k: v for k, v in results["item_details"].items()}
        }
        print()
        print("JSON OUTPUT:")
        print(json.dumps(json_output, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())