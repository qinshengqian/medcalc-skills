#!/usr/bin/env python3
"""
AUDIT (Alcohol Use Disorders Identification Test) Calculator

Screens for active alcohol abuse or dependence using the WHO-developed
10-item questionnaire. Maps clinical documentation from the EHR
to AUDIT item scores using statement-level parsing.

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


AUDIT_ITEMS = [
    {
        "id": 1, "question": "How often do you have a drink containing alcohol?",
        "domain": "Consumption", "type": "frequency",
        "options": {"Never": 0, "Less than monthly": 1, "Monthly": 2, "Weekly": 3, "Daily or almost daily": 4},
    },
    {
        "id": 2, "question": "How many standard drinks containing alcohol do you have on a typical day when drinking?",
        "domain": "Consumption", "type": "quantity",
        "options": {"1 or 2": 0, "3 or 4": 1, "5 or 6": 2, "7 to 9": 3, "10 or more": 4},
    },
    {
        "id": 3, "question": "How often do you have six or more drinks on one occasion?",
        "domain": "Consumption", "type": "frequency",
        "options": {"Never": 0, "Less than monthly": 1, "Monthly": 2, "Weekly": 3, "Daily or almost daily": 4},
    },
    {
        "id": 4, "question": "During the past year, how often have you found that you were not able to stop drinking once you had started?",
        "domain": "Dependence", "type": "frequency",
        "options": {"Never": 0, "Less than monthly": 1, "Monthly": 2, "Weekly": 3, "Daily or almost daily": 4},
    },
    {
        "id": 5, "question": "During the past year, how often have you failed to do what was normally expected of you because of drinking?",
        "domain": "Dependence", "type": "frequency",
        "options": {"Never": 0, "Less than monthly": 1, "Monthly": 2, "Weekly": 3, "Daily or almost daily": 4},
    },
    {
        "id": 6, "question": "During the past year, how often have you needed a drink in the morning to get yourself going after a heavy drinking session?",
        "domain": "Dependence", "type": "frequency",
        "options": {"Never": 0, "Less than monthly": 1, "Monthly": 2, "Weekly": 3, "Daily or almost daily": 4},
    },
    {
        "id": 7, "question": "During the past year, how often have you had a feeling of guilt or remorse after drinking?",
        "domain": "Problems", "type": "frequency",
        "options": {"Never": 0, "Less than monthly": 1, "Monthly": 2, "Weekly": 3, "Daily or almost daily": 4},
    },
    {
        "id": 8, "question": "During the past year, how often have you been unable to remember what happened the night before because you had been drinking?",
        "domain": "Problems", "type": "frequency",
        "options": {"Never": 0, "Less than monthly": 1, "Monthly": 2, "Weekly": 3, "Daily or almost daily": 4},
    },
    {
        "id": 9, "question": "Have you or someone else been injured as a result of your drinking?",
        "domain": "Problems", "type": "yesno",
        "options": {"No": 0, "Yes, but not in the past year": 2, "Yes, during the past year": 4},
    },
    {
        "id": 10, "question": "Has a relative or friend, doctor or other health worker been concerned about your drinking or suggested you cut down?",
        "domain": "Problems", "type": "yesno",
        "options": {"No": 0, "Yes, but not in the past year": 2, "Yes, during the past year": 4},
    },
]


def parse_mcp_result(raw_result):
    """Parse MCP SQL result string into list of row dicts."""
    if not raw_result:
        return []
    data = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
    return []


def parse_statements(text):
    """Split text into individual statements on semicolons to isolate behavior-frequency pairs."""
    if not text:
        return []
    raw = re.split(r';', text.lower())
    return [s.strip() for s in raw if s.strip()]


def find_statement(statements, keywords):
    """Find the first statement containing ALL specified keywords."""
    for stmt in statements:
        if all(kw in stmt for kw in keywords):
            return stmt
    return ""


def extract_frequency(stmt):
    """Extract frequency qualifier from a statement."""
    if "daily or almost daily" in stmt or "daily or near-daily" in stmt:
        return "daily"
    if "near-daily" in stmt or "almost daily" in stmt:
        return "daily"
    if "daily" in stmt:
        return "daily"
    if "weekly" in stmt:
        return "weekly"
    if "monthly" in stmt:
        return "monthly"
    if "less than monthly" in stmt:
        return "less_than_monthly"
    if "never" in stmt:
        return "never"
    return "unknown"


def freq_to_score(freq):
    """Convert frequency string to AUDIT score (0-4)."""
    mapping = {"never": 0, "less_than_monthly": 1, "monthly": 2, "weekly": 3, "daily": 4, "unknown": None}
    return mapping.get(freq, None)


def score_quantity(drinks_per_day):
    """Score AUDIT item 2 based on number of drinks per typical day."""
    if drinks_per_day <= 2: return 0
    elif drinks_per_day <= 4: return 1
    elif drinks_per_day <= 6: return 2
    elif drinks_per_day <= 9: return 3
    else: return 4


def map_personal_history_to_audit(personal_history, diagnosis_names):
    """Map clinical documentation to AUDIT item scores using statement-level parsing."""
    text = personal_history.lower() if personal_history else ""
    diag_text = " ".join(d.lower() for d in diagnosis_names) if diagnosis_names else ""

    # Split into semicolon-separated statements to prevent keyword bleed
    statements = parse_statements(text)
    combined = text + " " + diag_text

    scores = {}

    # Q1: Frequency of drinking - look for the frequency statement
    q1_stmt = find_statement(statements, ["drinks"]) or find_statement(statements, ["drink"])
    if q1_stmt and ("4 or more days per week" in q1_stmt or "4+ days" in q1_stmt):
        scores[1] = {"score": 4, "evidence": "Drinks 4+ days per week", "confidence": "high"}
    elif q1_stmt and "daily" in q1_stmt:
        scores[1] = {"score": 4, "evidence": "Daily drinking documented", "confidence": "high"}
    elif q1_stmt and "2-3 times" in q1_stmt:
        scores[1] = {"score": 3, "evidence": "Drinks 2-3 times per week", "confidence": "high"}
    elif q1_stmt and "weekly" in q1_stmt:
        scores[1] = {"score": 3, "evidence": "Weekly drinking documented", "confidence": "medium"}
    elif "heavy alcohol use" in combined:
        scores[1] = {"score": 4, "evidence": "Heavy alcohol use (implies frequent)", "confidence": "medium"}
    else:
        scores[1] = {"score": None, "evidence": "No frequency data found", "confidence": "none"}

    # Q2: Number of drinks on typical day
    q2_stmt = find_statement(statements, ["drinks"]) or find_statement(statements, ["drink"])
    drinks_match = re.search(r'(\d+)\s*(?:or more\s*)?drinks?/day', q2_stmt or combined)
    if not drinks_match:
        drinks_match = re.search(r'(\d+)\s*(?:or more\s*)?drinks?\s*(?:a|per)\s*(?:drinking\s+)?day', combined)
    if not drinks_match:
        drinks_match = re.search(r'(\d+)\s*(?:or more\s*)?drinks?\s+per\s+drinking\s+day', combined)
    if drinks_match:
        num = int(drinks_match.group(1))
        scores[2] = {"score": score_quantity(num), "evidence": f"{num} drinks/day documented", "confidence": "high"}
    else:
        scores[2] = {"score": None, "evidence": "No typical quantity data found", "confidence": "none"}

    # Q3: Frequency of 6+ drinks on one occasion - find the specific statement
    q3_stmt = find_statement(statements, ["6 or more drinks"]) or find_statement(statements, ["6+ drinks"])
    # Also match 'binge' keyword patterns (e.g., 'near-daily binges')
    if not q3_stmt:
        q3_stmt = find_statement(statements, ["binge"])
    if q3_stmt:
        freq = extract_frequency(q3_stmt)
        # If the statement contains 'near-daily' or 'binge' with high quantity, treat as daily
        if freq == "unknown" and ("near-daily" in q3_stmt or "near daily" in q3_stmt):
            freq = "daily"
        q3_score = freq_to_score(freq)
        if q3_score is None and "binge" in q3_stmt:
            # Binge mentioned but frequency unclear; infer from Q1 or context
            if scores.get(1, {}).get("score", 0) >= 4:
                q3_score = 4
                freq = "daily (inferred from drinking frequency)"
            else:
                q3_score = 2
                freq = "unknown (defaulting to monthly)"
        scores[3] = {"score": q3_score, "evidence": f"6+ drinks/binge frequency: {freq} (from: {q3_stmt[:80]})", "confidence": "high" if q3_score else "medium"}
    elif "6 or more drinks" in combined or "6+ drinks" in combined or "binge" in combined:
        # Fallback: try to extract from combined
        if "near-daily" in combined or "daily" in combined:
            scores[3] = {"score": 4, "evidence": "Near-daily/daily binge episodes inferred", "confidence": "medium"}
        elif "weekly" in combined:
            scores[3] = {"score": 3, "evidence": "Weekly binge episodes inferred", "confidence": "medium"}
        else:
            scores[3] = {"score": None, "evidence": "Binge/6+ drinks mentioned, frequency unclear", "confidence": "low"}
    else:
        scores[3] = {"score": None, "evidence": "No binge frequency data found", "confidence": "none"}

    # Q4: Unable to stop - find the specific statement
    q4_stmt = find_statement(statements, ["inability to stop"]) or find_statement(statements, ["unable to stop"]) or find_statement(statements, ["cannot stop"]) or find_statement(statements, ["loss of control"])
    if q4_stmt:
        freq = extract_frequency(q4_stmt)
        q4_score = freq_to_score(freq)
        scores[4] = {"score": q4_score, "evidence": f"Inability to stop frequency: {freq} (from: {q4_stmt[:80]})", "confidence": "high" if q4_score else "medium"}
    elif "inability to stop" in combined or "unable to stop" in combined or "loss of control" in combined:
        scores[4] = {"score": 2, "evidence": "Inability to stop / loss of control documented, frequency unclear", "confidence": "medium"}
    else:
        scores[4] = {"score": None, "evidence": "No data on inability to stop", "confidence": "none"}

    # Q5: Failed obligations - find the specific statement
    q5_stmt = find_statement(statements, ["missed obligations"]) or find_statement(statements, ["fail"]) or find_statement(statements, ["obligation"])
    if q5_stmt:
        freq = extract_frequency(q5_stmt)
        q5_score = freq_to_score(freq)
        scores[5] = {"score": q5_score, "evidence": f"Missed obligations frequency: {freq} (from: {q5_stmt[:80]})", "confidence": "high" if q5_score else "medium"}
    elif "missed obligations" in combined or "failed obligations" in combined:
        scores[5] = {"score": 2, "evidence": "Missed obligations documented, frequency unclear", "confidence": "medium"}
    else:
        scores[5] = {"score": None, "evidence": "No data on failed obligations", "confidence": "none"}

    # Q6: Morning drink - find the specific statement
    q6_stmt = find_statement(statements, ["morning drink"]) or find_statement(statements, ["morning drinking"]) or find_statement(statements, ["eye-opener"])
    if q6_stmt:
        freq = extract_frequency(q6_stmt)
        q6_score = freq_to_score(freq)
        scores[6] = {"score": q6_score, "evidence": f"Morning drinking frequency: {freq} (from: {q6_stmt[:80]})", "confidence": "high" if q6_score else "medium"}
    elif "morning drink" in combined:
        scores[6] = {"score": 2, "evidence": "Morning drinking documented, frequency unclear", "confidence": "medium"}
    else:
        scores[6] = {"score": None, "evidence": "No data on morning drinking", "confidence": "none"}

    # Q7: Guilt/remorse - find the specific statement
    q7_stmt = find_statement(statements, ["guilt"]) or find_statement(statements, ["remorse"])
    if q7_stmt:
        freq = extract_frequency(q7_stmt)
        q7_score = freq_to_score(freq)
        scores[7] = {"score": q7_score, "evidence": f"Guilt frequency: {freq} (from: {q7_stmt[:80]})", "confidence": "high" if q7_score else "medium"}
    elif "guilt" in combined or "remorse" in combined:
        scores[7] = {"score": 2, "evidence": "Guilt/remorse documented, frequency unclear", "confidence": "medium"}
    else:
        scores[7] = {"score": None, "evidence": "No data on guilt/remorse", "confidence": "none"}

    # Q8: Blackouts - find the specific statement
    q8_stmt = find_statement(statements, ["blackout"]) or find_statement(statements, ["unable to remember"]) or find_statement(statements, ["memory loss"])
    if q8_stmt:
        freq = extract_frequency(q8_stmt)
        q8_score = freq_to_score(freq)
        scores[8] = {"score": q8_score, "evidence": f"Blackout frequency: {freq} (from: {q8_stmt[:80]})", "confidence": "high" if q8_score else "medium"}
    else:
        scores[8] = {"score": None, "evidence": "No data on blackouts", "confidence": "none"}

    # Q9: Alcohol-related injury (0/2/4 scoring)
    q9_stmt = find_statement(statements, ["injury"])
    if q9_stmt and ("alcohol" in q9_stmt or "drink" in q9_stmt):
        if "past year" in q9_stmt or "last year" in q9_stmt or "within the last year" in q9_stmt or "within the past year" in q9_stmt:
            scores[9] = {"score": 4, "evidence": "Alcohol-related injury in the past year", "confidence": "high"}
        else:
            scores[9] = {"score": 2, "evidence": "Alcohol-related injury, timing unclear", "confidence": "medium"}
    elif "injury" in combined and ("alcohol" in combined or "drink" in combined):
        if "past year" in combined or "last year" in combined or "within the last year" in combined or "within the past year" in combined:
            scores[9] = {"score": 4, "evidence": "Alcohol-related injury in the past year", "confidence": "high"}
        else:
            scores[9] = {"score": 2, "evidence": "Alcohol-related injury, timing unclear", "confidence": "medium"}
    else:
        scores[9] = {"score": None, "evidence": "No data on alcohol-related injury", "confidence": "none"}

    # Q10: Others' concern about drinking (0/2/4 scoring)
    q10_stmt = find_statement(statements, ["concern"])
    if q10_stmt and ("family" in q10_stmt or "clinician" in q10_stmt or "friend" in q10_stmt or "doctor" in q10_stmt):
        if "past year" in q10_stmt or "last year" in q10_stmt or "within the past year" in q10_stmt or "within the last year" in q10_stmt:
            scores[10] = {"score": 4, "evidence": "Family/clinician concern within the past year", "confidence": "high"}
        else:
            scores[10] = {"score": 2, "evidence": "Family/clinician concern, timing unclear", "confidence": "medium"}
    elif ("family" in combined or "clinician" in combined) and "concern" in combined:
        if "past year" in combined or "last year" in combined or "within the last year" in combined or "within the past year" in combined:
            scores[10] = {"score": 4, "evidence": "Family/clinician concern within the past year", "confidence": "high"}
        else:
            scores[10] = {"score": 2, "evidence": "Family/clinician concern, timing unclear", "confidence": "medium"}
    else:
        scores[10] = {"score": None, "evidence": "No data on others' concern", "confidence": "none"}

    return scores


def get_risk_category(total_score):
    """Determine risk category based on total AUDIT score."""
    if total_score <= 7:
        return {"category": "Zone I - Low risk", "action": "Alcohol education and feedback."}
    elif total_score <= 15:
        return {"category": "Zone II - Hazardous drinking", "action": "Simple advice focused on reducing hazardous drinking; brief intervention."}
    elif total_score <= 19:
        return {"category": "Zone III - Harmful drinking", "action": "Brief counseling and continued monitoring; consider referral to specialist."}
    else:
        return {"category": "Zone IV - Possible alcohol dependence", "action": "Further diagnostic evaluation for alcohol dependence; referral to addiction specialist; intensive treatment, withdrawal management, and relapse prevention."}


async def calculate_audit(patient_id):
    """Main calculation function for AUDIT score."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT personal_history, present_illness, admission_diagnosis FROM admission_record WHERE patient_id = '{patient_id}' AND is_valid = true ORDER BY create_time DESC LIMIT 1"
            },
        )

        diag_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT diagnosis_name FROM diagnostic_record WHERE patient_id = '{patient_id}' AND is_valid = true"
            },
        )

        personal_history = None
        diagnosis_names = []

        admission_rows = parse_mcp_result(admission_result)
        if admission_rows and len(admission_rows) > 0:
            personal_history = admission_rows[0].get("personal_history", "")

        diag_rows = parse_mcp_result(diag_result)
        for row in diag_rows:
            if isinstance(row, dict) and row.get("diagnosis_name"):
                diagnosis_names.append(row["diagnosis_name"])

        item_scores = map_personal_history_to_audit(personal_history, diagnosis_names)

        documented_scores = {k: v for k, v in item_scores.items() if v["score"] is not None}
        total_documented = sum(v["score"] for v in documented_scores.values())
        missing_items = [k for k, v in item_scores.items() if v["score"] is None]

        # Missing items default to 0
        total_score = total_documented

        audit_c = sum(v["score"] for k, v in item_scores.items() if k in [1, 2, 3] and v["score"] is not None)

        result = {
            "patient_id": patient_id,
            "tool": "AUDIT (Alcohol Use Disorders Identification Test)",
            "personal_history_extracted": personal_history,
            "diagnoses": diagnosis_names,
            "item_scores": {},
            "total_score": total_score,
            "audit_c": audit_c,
            "items_documented": len(documented_scores),
            "items_missing": len(missing_items),
            "missing_item_ids": missing_items,
            "risk_category": None,
            "recommended_action": None,
            "note": None,
        }

        for item_def in AUDIT_ITEMS:
            item_id = item_def["id"]
            if item_id in item_scores:
                result["item_scores"][str(item_id)] = {
                    "question": item_def["question"],
                    "domain": item_def["domain"],
                    "score": item_scores[item_id]["score"],
                    "evidence": item_scores[item_id]["evidence"],
                    "confidence": item_scores[item_id]["confidence"],
                }

        if missing_items:
            result["note"] = (
                f"AUDIT requires self-reported patient responses to all 10 items. "
                f"Only {len(documented_scores)}/10 items could be estimated from clinical documentation. "
                f"Items {missing_items} have no documented evidence (scored as 0). "
                f"The calculated score is {total_score}. "
                f"A formal AUDIT should be administered for complete scoring."
            )

        risk = get_risk_category(total_score)
        result["risk_category"] = risk["category"]
        result["recommended_action"] = risk["action"]

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Calculate AUDIT score for a patient based on EHR data")
    parser.add_argument("--patient_id", type=str, required=True, help="The patient ID to calculate AUDIT for")
    args = parser.parse_args()

    result = asyncio.run(calculate_audit(args.patient_id))

    print("=" * 70)
    print("ALCOHOL USE DISORDERS IDENTIFICATION TEST (AUDIT)")
    print("=" * 70)
    print(f"\nPatient ID: {result['patient_id']}")
    print(f"\nSource Data - Personal History: {result['personal_history_extracted']}")
    print(f"Source Data - Diagnoses: {', '.join(result['diagnoses'])}")
    print("\n--- Item Scores ---")

    for item_id_str in sorted(result["item_scores"].keys(), key=int):
        item = result["item_scores"][item_id_str]
        score_display = str(item["score"]) if item["score"] is not None else "N/A (0)"
        print(f"\n  Q{item_id_str}: {item['question']}")
        print(f"       Domain: {item['domain']}")
        print(f"       Score: {score_display}")
        print(f"       Evidence: {item['evidence']}")
        print(f"       Confidence: {item['confidence']}")

    print(f"\n--- Summary ---")
    print(f"AUDIT-C Score (Items 1-3): {result['audit_c']}")
    print(f"Total AUDIT Score: {result['total_score']}")
    print(f"Items with documented evidence: {result['items_documented']}/10")
    print(f"Items missing (scored as 0): {result['items_missing']}/10 (IDs: {result['missing_item_ids']})")
    print(f"Risk Category: {result['risk_category']}")
    print(f"Recommended Action: {result['recommended_action']}")

    if result["note"]:
        print(f"\n*** IMPORTANT NOTE ***")
        print(result["note"])

    print("\n" + "=" * 70)
    print("\nJSON_OUTPUT:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()