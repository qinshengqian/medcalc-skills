#!/usr/bin/env python3
"""
Ulcerative Colitis Endoscopic Index of Severity (UCEIS) Calculator

Calculates the UCEIS score based on endoscopic findings from the EHR database.
The UCEIS assesses endoscopic severity of UC using three descriptors:
  1. Vascular pattern (0-2)
  2. Bleeding (0-3)
  3. Erosions and ulcers (0-3)
Total score range: 0-8
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


async def get_patient_exams(patient_id: str) -> list:
    """Retrieve endoscopy examination reports for the patient from EHR."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT report_id, exam_type, exam_item_name, exam_site, exam_findings,
           exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_type ILIKE '%%endosc%%'
           OR exam_item_name ILIKE '%%endosc%%'
           OR exam_item_name ILIKE '%%sigmoid%%'
           OR exam_item_name ILIKE '%%colon%%')
    ORDER BY exam_time DESC
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    await manager.cleanup()

    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                if isinstance(parsed[0], dict) and "result" in parsed[0]:
                    return parsed[0]["result"]
                return parsed
            return parsed
        except json.JSONDecodeError:
            return []
    return result


def score_vascular_pattern(findings_text: str) -> dict:
    """Score vascular pattern based on endoscopic findings text.
    
    Scoring:
    - Normal (0): Normal vascular pattern
    - Patchy obliteration (1): Partial/patchy loss of vascular pattern
    - Obliterated (2): Complete loss of vascular pattern
    """
    text = findings_text.lower()
    
    if re.search(r'complete loss of vascular pattern|obliterated|absent vascular|loss of vascular pattern', text):
        return {"score": 2, "descriptor": "Obliterated"}
    elif re.search(r'patchy.*(obliteration|loss)|partial.*(loss|obliteration)|loss of vascular pattern', text):
        return {"score": 1, "descriptor": "Patchy obliteration"}
    elif re.search(r'normal vascular|vascular pattern.*(normal|intact|preserved)', text):
        return {"score": 0, "descriptor": "Normal"}
    else:
        # Default assessment based on context clues
        if re.search(r'erythema|inflam', text):
            return {"score": 1, "descriptor": "Patchy obliteration (inferred from erythema)"}
        return {"score": 0, "descriptor": "Normal (default)"}


def score_bleeding(findings_text: str) -> dict:
    """Score bleeding based on endoscopic findings text.
    
    Scoring:
    - None (0): No bleeding
    - Mucosal (1): Mucosal bleeding (contact or spontaneous mucosal oozing)
    - Luminal mild (2): Mild luminal bleeding
    - Luminal moderate or severe (3): Moderate to severe luminal bleeding
    """
    text = findings_text.lower()
    
    if re.search(r'moderate.*severe.*luminal|severe.*bleed|luminal.*moderate|luminal.*severe|moderate to severe', text):
        return {"score": 3, "descriptor": "Luminal moderate or severe"}
    elif re.search(r'luminal.*(mild|bleed)|mild.*luminal|luminal bleeding', text):
        return {"score": 2, "descriptor": "Luminal mild"}
    elif re.search(r'mucosal.*bleed|oozing|contact bleeding|friabil', text):
        return {"score": 1, "descriptor": "Mucosal"}
    elif re.search(r'no.*bleed|without.*bleed|absence.*bleed|bleed.*absent|bleeding.*none', text):
        return {"score": 0, "descriptor": "None"}
    else:
        # If friability is mentioned, infer mucosal bleeding
        if re.search(r'friabil', text):
            return {"score": 1, "descriptor": "Mucosal (inferred from friability)"}
        # If active bleeding is mentioned without severity qualifier
        if re.search(r'active.*bleed|bleed', text):
            return {"score": 2, "descriptor": "Luminal mild (inferred from active bleeding)"}
        return {"score": 0, "descriptor": "None (default)"}


def score_erosions_ulcers(findings_text: str) -> dict:
    """Score erosions and ulcers based on endoscopic findings text.
    
    Scoring:
    - None (0): No erosions or ulcers
    - Erosions (1): Erosions present, no ulcers
    - Superficial ulcer (2): Superficial ulcers present
    - Deep ulcer (3): Deep ulcers present
    """
    text = findings_text.lower()
    
    # Check for deep ulcer first (highest score)
    if re.search(r'deep.*ulcer|ulcer.*deep|deep ulcerat', text):
        return {"score": 3, "descriptor": "Deep ulcer"}
    # Check for superficial ulcer
    elif re.search(r'superficial.*ulcer|ulcer.*superficial|shallow.*ulcer', text):
        return {"score": 2, "descriptor": "Superficial ulcer"}
    # Check for ulcers (without depth qualifier, assume superficial)
    elif re.search(r'ulcer(?!ation.*deep)', text) and not re.search(r'deep', text):
        # If erosions also present with ulcers of unspecified depth
        if re.search(r'erosion', text):
            return {"score": 2, "descriptor": "Superficial ulcer (with erosions)"}
        return {"score": 2, "descriptor": "Superficial ulcer (depth unspecified)"}
    # Check for erosions only
    elif re.search(r'erosion', text):
        return {"score": 1, "descriptor": "Erosions"}
    # No erosions or ulcers
    elif re.search(r'no.*(erosion|ulcer)|without.*(erosion|ulcer)', text):
        return {"score": 0, "descriptor": "None"}
    else:
        return {"score": 0, "descriptor": "None (default)"}


def interpret_uceis(score: int) -> str:
    """Provide interpretation of the UCEIS score."""
    if score <= 0:
        return "Remission (normal mucosa)"
    elif score <= 3:
        return "Mild to moderate disease"
    elif score <= 5:
        return "Moderate to severe disease"
    else:
        return "Severe disease"


def calculate_uceis(exam_findings: str) -> dict:
    """Calculate the UCEIS score from endoscopic findings text."""
    vp = score_vascular_pattern(exam_findings)
    bl = score_bleeding(exam_findings)
    eu = score_erosions_ulcers(exam_findings)
    
    total_score = vp["score"] + bl["score"] + eu["score"]
    
    return {
        "vascular_pattern": vp,
        "bleeding": bl,
        "erosions_ulcers": eu,
        "total_uceis_score": total_score,
        "interpretation": interpret_uceis(total_score)
    }


async def main_async(patient_id: str):
    """Main async function to calculate UCEIS for a patient."""
    # Step 1: Retrieve endoscopy reports
    exams = await get_patient_exams(patient_id)
    
    if not exams:
        print(f"No endoscopy reports found for patient {patient_id}.")
        sys.exit(1)
    
    # Step 2: Find the most relevant endoscopy report (first sigmoidoscopy/colonoscopy)
    exam = exams[0]
    
    # Combine findings from all relevant text fields
    findings_parts = []
    for field in ["exam_findings", "intact_exam_report", "exam_conclusion"]:
        if field in exam and exam[field]:
            findings_parts.append(exam[field])
    combined_findings = " ".join(findings_parts)
    
    if not combined_findings.strip():
        print(f"No endoscopic findings text found for patient {patient_id}.")
        sys.exit(1)
    
    # Step 3: Calculate UCEIS
    result = calculate_uceis(combined_findings)
    
    # Step 4: Output results
    print("=" * 60)
    print("Ulcerative Colitis Endoscopic Index of Severity (UCEIS)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Report ID:  {exam.get('report_id', 'N/A')}")
    print(f"Exam Type:  {exam.get('exam_item_name', 'N/A')}")
    print("-" * 60)
    print(f"Vascular Pattern:  {result['vascular_pattern']['descriptor']} (Score: {result['vascular_pattern']['score']})")
    print(f"Bleeding:         {result['bleeding']['descriptor']} (Score: {result['bleeding']['score']})")
    print(f"Erosions/Ulcers:  {result['erosions_ulcers']['descriptor']} (Score: {result['erosions_ulcers']['score']})")
    print("-" * 60)
    print(f"Total UCEIS Score: {result['total_uceis_score']} / 8")
    print(f"Interpretation:    {result['interpretation']}")
    print("=" * 60)
    
    # Prognostic notes
    score = result['total_uceis_score']
    if score >= 7:
        print("⚠ UCEIS ≥7: Predictive of colectomy within median 5 months (Di Ruscio et al., 2021)")
    if score >= 6:
        print("⚠ UCEIS ≥6: Associated with high probability of mesalazine treatment failure (Chen et al., 2021)")
    if score >= 4:
        print("⚠ UCEIS ≥4: May indicate need for therapeutic escalation (Yan et al., 2023)")
    if score <= 3:
        print("✓ UCEIS ≤3: May define clinical remission (Yan et al., 2023)")
    
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Calculate the Ulcerative Colitis Endoscopic Index of Severity (UCEIS)"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for whom to calculate the UCEIS score"
    )
    args = parser.parse_args()
    
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()