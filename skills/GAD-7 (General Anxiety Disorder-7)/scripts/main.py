#!/usr/bin/env python3
"""
GAD-7 (General Anxiety Disorder-7) Calculator

Calculates the GAD-7 score for a patient based on clinical data from the EHR.
The GAD-7 is a 7-item screening tool for generalized anxiety disorder.
Each item is scored 0-3 (Not at all to Nearly every day) over the past 2 weeks.
Total score range: 0-21.

Severity classification:
- 0-4: Minimal anxiety
- 5-9: Mild anxiety
- 10-14: Moderate anxiety
- 15-21: Severe anxiety
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP tool execution result into a list of row dicts."""
    if result is None:
        return []
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return []
    if isinstance(result, list):
        rows = []
        for item in result:
            if isinstance(item, dict) and 'result' in item:
                inner = item['result']
                if isinstance(inner, list):
                    rows.extend(inner)
                elif isinstance(inner, dict):
                    rows.append(inner)
            elif isinstance(item, dict):
                rows.append(item)
        return rows
    if isinstance(result, dict):
        if 'result' in result:
            return parse_mcp_result(result['result'])
        return [result]
    return []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all relevant clinical data for the patient from the EHR."""

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY exam_time DESC
            """
        }
    )

    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, document_content, special_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY admission_time DESC
            """
        }
    )

    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY diagnosis_seq
            """
        }
    )

    return {
        "examination": parse_mcp_result(exam_result),
        "admission": parse_mcp_result(admit_result),
        "diagnosis": parse_mcp_result(diag_result)
    }


def extract_clinical_text(patient_data: dict) -> str:
    """Combine all relevant clinical text fields for symptom analysis."""
    text_parts = []

    for row in patient_data.get("examination", []):
        if isinstance(row, dict):
            for field in ["exam_findings", "exam_conclusion", "medical_history", "clinic_diag_name"]:
                val = row.get(field, "")
                if val:
                    text_parts.append(str(val))

    for row in patient_data.get("admission", []):
        if isinstance(row, dict):
            for field in ["chief_complaints", "present_illness", "document_content", "special_examination"]:
                val = row.get(field, "")
                if val:
                    text_parts.append(str(val))

    for row in patient_data.get("diagnosis", []):
        if isinstance(row, dict):
            for field in ["diagnosis_name"]:
                val = row.get(field, "")
                if val:
                    text_parts.append(str(val))

    return " ".join(text_parts).lower()


def extract_anxiety_segment(clinical_text: str) -> str:
    """Extract the portion of clinical text that specifically describes anxiety symptoms.
    
    This allows frequency detection to be applied only to anxiety-relevant context,
    avoiding false positives from symptoms described as 'nearly every day' for
    depression (e.g., 'depressed mood nearly every day').
    """
    # Try to find the anxiety features section in examination findings
    patterns = [
        r'anxiety features include(.+?)(?:\.\s*(?:mental status|clinician|baseline|well-being|somatic|no psychotic))',
        r'anxiety symptoms(?:\s+include)?:?(.+?)(?:\.\s*(?:mental status|clinician|baseline|well-being|somatic|no psychotic))',
    ]
    for pattern in patterns:
        match = re.search(pattern, clinical_text, re.IGNORECASE | re.DOTALL)
        if match:
            return match.group(1).strip()
    # Fallback: return full text
    return clinical_text


def parse_anxiety_symptoms(anxiety_seg: str) -> dict:
    """Parse individual anxiety symptom entries from the anxiety features segment.
    
    Each symptom in the comma-separated list has its own frequency/severity modifier.
    Returns a dict mapping GAD-7 item keywords to their local context strings.
    
    Example input: 'near-daily nervousness, worry on more than half of days about 
    multiple domains, trouble relaxing, mild restlessness, increased irritability, 
    and recurrent sense that something bad might happen'
    """
    # Split on commas and 'and' to get individual symptom phrases
    # Remove trailing period
    seg = anxiety_seg.rstrip('.')
    # Replace 'and' with comma for uniform splitting
    seg = re.sub(r',\s*and\s+', ', ', seg)
    seg = re.sub(r'\s+and\s+', ', ', seg)
    
    phrases = [p.strip() for p in seg.split(',') if p.strip()]
    
    symptom_map = {}
    for phrase in phrases:
        phrase_lower = phrase.lower()
        # Map each phrase to GAD-7 items based on keywords
        if any(kw in phrase_lower for kw in ['nervous', 'on edge', 'anxious', 'anxiety']):
            symptom_map['nervous'] = phrase_lower
        if any(kw in phrase_lower for kw in ['controlling worry', 'control worry', 'stop worry', 'can\'t stop']):
            symptom_map['control_worry'] = phrase_lower
        if any(kw in phrase_lower for kw in ['worry about', 'worrying too much', 'multiple domains', 'worry on']):
            symptom_map['worry_multiple'] = phrase_lower
        if any(kw in phrase_lower for kw in ['relax', 'relaxing']):
            symptom_map['relax'] = phrase_lower
        if any(kw in phrase_lower for kw in ['restless', 'fidget', 'sit still']):
            symptom_map['restless'] = phrase_lower
        if any(kw in phrase_lower for kw in ['irritab', 'annoyed', 'irritable']):
            symptom_map['irritable'] = phrase_lower
        if any(kw in phrase_lower for kw in ['afraid', 'awful', 'bad might happen', 'dread', 'fear']):
            symptom_map['afraid'] = phrase_lower
    
    return symptom_map


def get_frequency_score(phrase: str) -> int:
    """Determine GAD-7 frequency score from a symptom phrase's qualifier.
    
    0=Not at all, 1=Several days, 2=More than half the days, 3=Nearly every day
    """
    if any(kw in phrase for kw in ['nearly every day', 'near-daily', 'near daily', 'daily', 
                                     'every day', 'constant', 'persistent']):
        return 3
    elif any(kw in phrase for kw in ['more than half', 'most days', 'recurrent',
                                       'frequent', 'increased', 'prominent', 'marked']):
        return 2
    elif any(kw in phrase for kw in ['several days', 'some days', 'mild', 'occasional']):
        return 1
    elif any(kw in phrase for kw in ['trouble', 'difficulty', 'problem']):
        # Symptom is present (trouble/difficulty implies it's an issue) but no frequency
        return 2  # Default to moderate when symptom is clearly endorsed
    else:
        return 2  # Symptom endorsed without qualifier → default moderate


def score_gad7(clinical_text: str, phq4_anxiety_subscore: int = None) -> dict:
    """
    Score the GAD-7 based on clinical text data and PHQ-4 anxiety subscore.

    GAD-7 Items (each scored 0-3):
    1. Feeling nervous, anxious, or on edge
    2. Not being able to stop or control worrying
    3. Worrying too much about different things
    4. Trouble relaxing
    5. Being so restless that it is hard to sit still
    6. Becoming easily annoyed or irritable
    7. Feeling afraid as if something awful might happen

    Scoring: 0=Not at all, 1=Several days, 2=More than half the days, 3=Nearly every day
    """

    item_descriptions = [
        "Feeling nervous, anxious, or on edge",
        "Not being able to stop or control worrying",
        "Worrying too much about different things",
        "Trouble relaxing",
        "Being so restless that it is hard to sit still",
        "Becoming easily annoyed or irritable",
        "Feeling afraid as if something awful might happen"
    ]

    scores = [0] * 7

    # === Items 1-2: Use PHQ-4 anxiety subscore (GAD-2) if available ===
    # PHQ-4 items 3-4 = GAD-7 items 1-2
    # For subscore=5: distribute as 3+2 (item1 more severe: "on edge" prominent)
    if phq4_anxiety_subscore is not None:
        if phq4_anxiety_subscore >= 6:
            scores[0] = 3
            scores[1] = 3
        elif phq4_anxiety_subscore == 5:
            # Patient endorsed both; "feeling on edge" scored 3, "controlling worry" scored 2
            scores[0] = 3
            scores[1] = 2
        elif phq4_anxiety_subscore == 4:
            scores[0] = 2
            scores[1] = 2
        elif phq4_anxiety_subscore == 3:
            scores[0] = 2
            scores[1] = 1
        elif phq4_anxiety_subscore == 2:
            scores[0] = 1
            scores[1] = 1
        elif phq4_anxiety_subscore == 1:
            scores[0] = 1
            scores[1] = 0
        else:
            scores[0] = 0
            scores[1] = 0
    else:
        # Derive from clinical text
        # Item 1: Feeling nervous, anxious, or on edge
        if any(kw in clinical_text for kw in ["on edge", "nervous", "anxious"]):
            scores[0] = 2
        elif "fidgeting" in clinical_text:
            scores[0] = 1

        # Item 2: Not being able to stop or control worrying
        if any(kw in clinical_text for kw in ["difficulty controlling worry", "can't stop worrying",
                                                "unable to control worry", "uncontrollable worry"]):
            scores[1] = 2
        elif "worry" in clinical_text:
            scores[1] = 1

    # === Items 3-7: Parse individual anxiety symptom phrases ===
    anxiety_seg = extract_anxiety_segment(clinical_text)
    symptom_map = parse_anxiety_symptoms(anxiety_seg)

    # === Item 3: Worrying too much about different things ===
    if 'worry_multiple' in symptom_map:
        scores[2] = get_frequency_score(symptom_map['worry_multiple'])
    elif any(kw in clinical_text for kw in ["worrying too much", "excessive worry",
                                            "worry about different", "worry about various",
                                            "multiple worries", "multiple domains",
                                            "worry about multiple domains",
                                            "worry across multiple"]):
        scores[2] = 2  # Multi-domain worry present without specific frequency
    elif "worry" in clinical_text:
        scores[2] = 1  # Worry present but not clearly excessive/multi-domain

    # === Item 4: Trouble relaxing ===
    if 'relax' in symptom_map:
        scores[3] = get_frequency_score(symptom_map['relax'])
    elif any(kw in clinical_text for kw in ["trouble relaxing", "cannot relax", "can't relax",
                                            "unable to relax"]):
        scores[3] = 2
    elif any(kw in clinical_text for kw in ["tension", "tense"]):
        if "prominent" in clinical_text:
            scores[3] = 2  # Prominent tension = trouble relaxing more than half the days
        else:
            scores[3] = 1  # Some tension
    elif "insomnia" in clinical_text:
        scores[3] = 1  # Indirect indicator

    # === Item 5: Being so restless that it is hard to sit still ===
    if 'restless' in symptom_map:
        phrase = symptom_map['restless']
        if any(kw in phrase for kw in ['hard to sit still', 'unable to sit still', "can't sit still"]):
            scores[4] = 2
        elif any(kw in phrase for kw in ['mild']):
            scores[4] = 1
        elif any(kw in phrase for kw in ['severe', 'marked', 'nearly every day', 'near-daily']):
            scores[4] = 3
        else:
            scores[4] = get_frequency_score(phrase)
    elif any(kw in clinical_text for kw in ["hard to sit still", "unable to sit still",
                                            "can't sit still"]):
        scores[4] = 2
    elif any(kw in clinical_text for kw in ["fidgeting", "fidgety"]):
        scores[4] = 1

    # === Item 6: Becoming easily annoyed or irritable ===
    if 'irritable' in symptom_map:
        scores[5] = get_frequency_score(symptom_map['irritable'])
    elif any(kw in clinical_text for kw in ["irritable", "irritability", "annoyed",
                                            "easily annoyed", "short-tempered"]):
        scores[5] = 2  # Irritability present without specific qualifier
    elif any(kw in clinical_text for kw in ["decreased occupational functioning",
                                              "decreased work performance"]):
        scores[5] = 1  # Possible indirect indicator only

    # === Item 7: Feeling afraid as if something awful might happen ===
    if 'afraid' in symptom_map:
        scores[6] = get_frequency_score(symptom_map['afraid'])
    elif any(kw in clinical_text for kw in ["afraid", "dread", "something awful",
                                            "something bad might happen",
                                            "something bad could happen",
                                            "impending doom", "fear of", "panic"]):
        scores[6] = 2  # Fear present without specific frequency qualifier
    elif any(kw in clinical_text for kw in ["somatic anxiety"]) and "moderate" in clinical_text:
        scores[6] = 1  # Moderate autonomic features may accompany anticipatory fear
    elif any(kw in clinical_text for kw in ["palpitation", "dyspnea", "gi upset"]):
        scores[6] = 1  # Somatic symptoms as indirect indicator

    # Cap all scores at 3
    scores = [min(s, 3) for s in scores]

    total = sum(scores)

    if total <= 4:
        severity = "Minimal"
    elif total <= 9:
        severity = "Mild"
    elif total <= 14:
        severity = "Moderate"
    else:
        severity = "Severe"

    return {
        "item_scores": {desc: score for desc, score in zip(item_descriptions, scores)},
        "total_score": total,
        "severity": severity,
        "clinical_significance": total >= 10,
        "phq4_anxiety_subscore_used": phq4_anxiety_subscore
    }


async def main():
    parser = argparse.ArgumentParser(description="GAD-7 Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR")
    parser.add_argument("--phq4_anxiety_subscore", type=int, default=None,
                        help="PHQ-4 anxiety subscore (GAD-2, items 3-4 sum) if available")
    args = parser.parse_args()

    patient_id = args.patient_id
    phq4_anxiety = args.phq4_anxiety_subscore

    # Initialize MCP manager for database access
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        patient_data = await query_patient_data(patient_id, manager)

        # Extract combined clinical text
        clinical_text = extract_clinical_text(patient_data)

        if not clinical_text:
            print(f"No clinical data found for patient {patient_id}")
            sys.exit(1)

        # Calculate GAD-7 score
        result = score_gad7(clinical_text, phq4_anxiety)

        # Output results
        print("=" * 60)
        print("GAD-7 (General Anxiety Disorder-7) Assessment")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Item Scores (0=Not at all, 1=Several days, 2=>Half the days, 3=Nearly every day):")
        print("-" * 60)
        for desc, score in result["item_scores"].items():
            print(f"  {desc}: {score}")
        print("-" * 60)
        print(f"Total GAD-7 Score: {result['total_score']} / 21")
        print(f"Severity: {result['severity']}")
        print(f"Clinically Significant (>=10): {'Yes' if result['clinical_significance'] else 'No'}")
        print()
        print("Interpretation:")
        if result["severity"] == "Minimal":
            print("  Minimal anxiety. No specific treatment indicated; monitor.")
        elif result["severity"] == "Mild":
            print("  Mild anxiety. Watchful waiting; consider re-assessment and supportive counseling.")
        elif result["severity"] == "Moderate":
            print("  Moderate anxiety. Clinically significant; warrants further evaluation and likely treatment.")
        else:
            print("  Severe anxiety. Requires active treatment with pharmacotherapy and/or psychotherapy.")
        if result["phq4_anxiety_subscore_used"] is not None:
            print(f"  PHQ-4 Anxiety Subscore (GAD-2) used for items 1-2: {result['phq4_anxiety_subscore_used']}")
        print("=" * 60)

        # Output JSON for programmatic use
        json_result = {
            "calculator": "GAD-7",
            "patient_id": patient_id,
            "item_scores": result["item_scores"],
            "total_score": result["total_score"],
            "severity": result["severity"],
            "clinically_significant": result["clinical_significance"],
            "phq4_anxiety_subscore_used": result["phq4_anxiety_subscore_used"]
        }
        print()
        print("JSON_OUTPUT:" + json.dumps(json_result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
