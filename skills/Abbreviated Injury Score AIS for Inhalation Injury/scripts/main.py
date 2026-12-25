#!/usr/bin/env python3
"""
Abbreviated Injury Score (AIS) for Inhalation Injury Calculator

Classifies inhalation injury severity based on bronchoscopic findings
using the AIS grading scale (Grades 1-5).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


# AIS Grading Criteria (evaluated from most severe to least severe)
AIS_CRITERIA = [
    {
        "grade": 5,
        "description": "Mucosal sloughing, necrosis, or endoluminal obstruction present",
        "keywords": ["sloughing", "necrosis", "endoluminal obstruction"],
        "match_type": "any",  # any keyword match qualifies
    },
    {
        "grade": 4,
        "description": "Severe inflammation with friability, copious carbonaceous deposits, bronchorrhea, or obstruction present",
        "keywords": [["severe", "inflammation"], ["severe", "edema"], "friability", "friable",
                     ["copious", "carbonaceous"], ["copious", "deposits"],
                     ["severe", "bronchorrhea"], ["severe", "obstruction"]],
        "match_type": "any_group",  # any group match qualifies
    },
    {
        "grade": 3,
        "description": "Moderate erythema, carbonaceous deposits, bronchorrhea, or bronchial obstruction present",
        "keywords": [["moderate", "erythema"], ["moderate", "edema"],
                     ["moderate", "carbonaceous"], ["moderate", "bronchorrhea"],
                     ["moderate", "obstruction"]],
        "match_type": "any_group",
    },
    {
        "grade": 2,
        "description": "Minor or patchy areas of erythema, carbonaceous deposits, bronchorrhea, or bronchial obstruction present",
        "keywords": [["minor", "erythema"], ["patchy", "erythema"],
                     ["minor", "carbonaceous"], ["patchy", "carbonaceous"],
                     ["minor", "edema"], ["patchy", "edema"],
                     ["minor", "bronchorrhea"], ["patchy", "bronchorrhea"],
                     ["minor", "obstruction"], ["patchy", "obstruction"]],
        "match_type": "any_group",
    },
    {
        "grade": 1,
        "description": "No carbonaceous deposits, erythema, edema, bronchorrhea, or obstruction",
        "keywords": [["no carbonaceous", "no erythema"], "normal",
                     "no injury", "no abnormality"],
        "match_type": "any_group",
    },
]


CLINICAL_INTERPRETATIONS = {
    1: "No inhalation injury detected on bronchoscopy. No specific inhalation treatment needed. Continue to monitor for delayed symptoms.",
    2: "Mild inhalation injury. Close observation warranted; may be manageable on a monitored floor with supportive care. Monitor for progression over 24-48 hours.",
    3: "Moderate inhalation injury. ICU observation recommended. Anticipate potential airway compromise; have intubation equipment readily available. Aggressive pulmonary toilet.",
    4: "Severe inhalation injury. ICU care required. Secure definitive airway early. Aggressive pulmonary toilet and bronchial hygiene. Consider lung-protective ventilation if intubated. High risk for respiratory deterioration, ARDS, and pneumonia. Burn center referral indicated.",
    5: "Critical inhalation injury with mucosal necrosis/sloughing. ICU care mandatory. Definitive airway management is urgent. Consider high-frequency percussive ventilation (HFPV) or ECMO if refractory. Extremely high risk for airway obstruction from sloughed tissue/pseudomembranes. Frequent repeat bronchoscopy for debridement may be needed. Burn center referral indicated.",
}


def matches_keywords(text: str, keywords, match_type: str) -> bool:
    """
    Check if text matches the given keywords.
    
    For 'any': any single keyword string match qualifies.
    For 'any_group': any group (list of strings that must ALL be present, or single string) qualifies.
    """
    text_lower = text.lower()
    
    if match_type == "any":
        for kw in keywords:
            if isinstance(kw, str) and kw in text_lower:
                return True
        return False
    
    elif match_type == "any_group":
        for kw in keywords:
            if isinstance(kw, str):
                if kw in text_lower:
                    return True
            elif isinstance(kw, list):
                if all(k in text_lower for k in kw):
                    return True
        return False
    
    return False


def calculate_ais(exam_findings: str) -> dict:
    """
    Calculate the AIS grade based on bronchoscopic findings text.
    
    Evaluates from most severe (Grade 5) to least severe (Grade 1)
    and returns the first (highest) matching grade.
    """
    if not exam_findings or not exam_findings.strip():
        return {
            "ais_grade": None,
            "ais_description": "No bronchoscopic findings available to assess",
            "clinical_interpretation": "Cannot assess AIS grade without bronchoscopy findings. Consider performing bronchoscopy if inhalation injury is suspected.",
        }
    
    # Evaluate from most severe to least severe
    for criteria in AIS_CRITERIA:
        if matches_keywords(exam_findings, criteria["keywords"], criteria["match_type"]):
            return {
                "ais_grade": criteria["grade"],
                "ais_description": criteria["description"],
                "clinical_interpretation": CLINICAL_INTERPRETATIONS[criteria["grade"]],
            }
    
    # If no criteria match, attempt a fallback based on general severity terms
    text_lower = exam_findings.lower()
    if any(term in text_lower for term in ["severe", "friability", "friable", "copious"]):
        return {
            "ais_grade": 4,
            "ais_description": "Severe inflammation with friability, copious carbonaceous deposits, bronchorrhea, or obstruction present (matched by general severity terms)",
            "clinical_interpretation": CLINICAL_INTERPRETATIONS[4],
        }
    elif any(term in text_lower for term in ["moderate"]):
        return {
            "ais_grade": 3,
            "ais_description": "Moderate erythema, carbonaceous deposits, bronchorrhea, or bronchial obstruction present (matched by general severity terms)",
            "clinical_interpretation": CLINICAL_INTERPRETATIONS[3],
        }
    elif any(term in text_lower for term in ["mild", "minor", "patchy"]):
        return {
            "ais_grade": 2,
            "ais_description": "Minor or patchy areas of erythema, carbonaceous deposits, bronchorrhea, or bronchial obstruction present (matched by general severity terms)",
            "clinical_interpretation": CLINICAL_INTERPRETATIONS[2],
        }
    else:
        return {
            "ais_grade": None,
            "ais_description": "Findings do not clearly match standard AIS categories",
            "clinical_interpretation": "Unable to automatically classify. Recommend manual review of bronchoscopic findings using AIS criteria.",
        }


async def main(patient_id: str):
    """Main function to retrieve bronchoscopy data and calculate AIS grade."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    try:
        # Query bronchoscopy examination report from the EHR
        sql = f"""
        SELECT exam_findings, exam_conclusion, intact_exam_report, exam_item_name, report_name
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND (exam_item_name ILIKE '%bronchoscopy%'
               OR exam_method ILIKE '%bronchoscopy%'
               OR report_name ILIKE '%bronchoscopy%')
          AND is_valid IS DISTINCT FROM FALSE
        ORDER BY report_time DESC NULLS LAST
        LIMIT 1;
        """
        
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql}
        )
        
        # Parse the SQL result
        # MCP result format: [{"sql_id": 0, "result": [{...row data...}]}]
        parsed = json.loads(result) if isinstance(result, str) else result
        rows = []
        if isinstance(parsed, list) and len(parsed) > 0:
            first_item = parsed[0]
            if isinstance(first_item, dict) and "result" in first_item:
                rows = first_item["result"]
            else:
                rows = parsed
        elif isinstance(parsed, dict) and "result" in parsed:
            rows = parsed["result"]
        
        if not rows:
            print("=" * 70)
            print("ABBREVIATED INJURY SCORE (AIS) FOR INHALATION INJURY")
            print("=" * 70)
            print(f"Patient ID: {patient_id}")
            print()
            print("No bronchoscopy report found for this patient.")
            print("AIS grade cannot be calculated without bronchoscopic findings.")
            print()
            print("Recommendation: Perform flexible bronchoscopy if inhalation")
            print("injury is clinically suspected.")
            print("=" * 70)
            return
        
        row = rows[0]
        # Combine all available text fields for comprehensive keyword matching
        combined_findings = " ".join(filter(None, [
            row.get("exam_findings", ""),
            row.get("exam_conclusion", ""),
            row.get("intact_exam_report", ""),
        ]))
        
        # Calculate AIS grade
        ais_result = calculate_ais(combined_findings)
        
        # Output results
        print("=" * 70)
        print("ABBREVIATED INJURY SCORE (AIS) FOR INHALATION INJURY")
        print("=" * 70)
        print(f"Patient ID: {patient_id}")
        print()
        print("BRONCHOSCOPIC FINDINGS:")
        print(f"  {row.get('exam_findings', 'N/A')}")
        print()
        print("EXAM CONCLUSION:")
        print(f"  {row.get('exam_conclusion', 'N/A')}")
        print()
        print("-" * 70)
        print("AIS GRADING RESULT:")
        print(f"  AIS Grade:        {ais_result['ais_grade']}")
        print(f"  Grade Description: {ais_result['ais_description']}")
        print()
        print("CLINICAL INTERPRETATION:")
        print(f"  {ais_result['clinical_interpretation']}")
        print()
        print("REFERENCE TABLE:")
        print("  Grade 1: No injury (normal bronchoscopy)")
        print("  Grade 2: Mild (minor/patchy findings)")
        print("  Grade 3: Moderate (moderate findings)")
        print("  Grade 4: Severe (severe inflammation, friability, copious deposits)")
        print("  Grade 5: Critical (mucosal sloughing, necrosis, endoluminal obstruction)")
        print("=" * 70)
    
    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate AIS for Inhalation Injury based on bronchoscopic findings"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID to retrieve bronchoscopy data for"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
