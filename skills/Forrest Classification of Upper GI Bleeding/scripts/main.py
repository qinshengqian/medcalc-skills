import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_endoscopy_findings(patient_id: str) -> dict:
    """Query the EHR for the most recent endoscopy report for the patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    query = f"""
    SELECT exam_findings, exam_conclusion, exam_item_name, exam_time
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_type ILIKE '%endo%' OR exam_item_name ILIKE '%endo%'
           OR exam_item_name ILIKE '%gastro%' OR exam_item_name ILIKE '%duoden%'
           OR exam_type ILIKE '%GI%')
    ORDER BY exam_time DESC
    LIMIT 1;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()

    # Handle nested SQL result format: [{"sql_id": 0, "result": [...]}]
    records = []

    def extract_records(data):
        """Recursively extract report records from nested SQL results."""
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                return []
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    if "result" in item and isinstance(item["result"], list):
                        return item["result"]
                    elif "exam_findings" in item:
                        return data
            # Maybe it's a list of lists
            if len(data) > 0 and isinstance(data[0], list):
                return data
        elif isinstance(data, dict):
            if "result" in data and isinstance(data["result"], list):
                return data["result"]
            elif "exam_findings" in data:
                return [data]
        return []

    records = extract_records(result)

    if records and len(records) > 0:
        row = records[0]
        if isinstance(row, dict):
            return row
        elif isinstance(row, list):
            return {"exam_findings": row[0], "exam_conclusion": row[1], "exam_item_name": row[2], "report_time": row[3]}

    return result


def classify_forrest(exam_findings: str, exam_conclusion: str) -> dict:
    """
    Parse endoscopy findings text and classify according to the Forrest system.

    Priority order (highest risk first):
    - Forrest Ia: Spurting hemorrhage (arterial)
    - Forrest Ib: Oozing hemorrhage
    - Forrest IIa: Non-bleeding visible vessel
    - Forrest IIb: Adherent clot
    - Forrest IIc: Flat pigmented spot / hematin
    - Forrest III: Clean base ulcer (no stigmata)
    """
    combined_text = (exam_findings or "") + " " + (exam_conclusion or "")
    combined_lower = combined_text.lower()

    # Forrest Classification definitions
    forrest_classes = {
        "Ia": {
            "finding": "Spurting hemorrhage (arterial)",
            "rebleeding_risk": "High",
            "rebleeding_rate": "~90%",
            "endoscopic_treatment": "Required"
        },
        "Ib": {
            "finding": "Oozing hemorrhage",
            "rebleeding_risk": "High",
            "rebleeding_rate": "~55%",
            "endoscopic_treatment": "Required"
        },
        "IIa": {
            "finding": "Non-bleeding visible vessel",
            "rebleeding_risk": "High",
            "rebleeding_rate": "~50%",
            "endoscopic_treatment": "Recommended"
        },
        "IIb": {
            "finding": "Adherent clot",
            "rebleeding_risk": "Moderate",
            "rebleeding_rate": "~33%",
            "endoscopic_treatment": "Consider (often with injection underneath)"
        },
        "IIc": {
            "finding": "Flat pigmented spot (hematin)",
            "rebleeding_risk": "Low",
            "rebleeding_rate": "~7%",
            "endoscopic_treatment": "Not required"
        },
        "III": {
            "finding": "Clean base ulcer without stigmata",
            "rebleeding_risk": "Low",
            "rebleeding_rate": "~3%",
            "endoscopic_treatment": "Not required"
        }
    }

    # Classification logic - check in order of highest risk to lowest
    # Helper: check if a keyword is negated in context
    def is_negated(text, keyword):
        """Check if a keyword appears in a negated context (preceded by 'no', 'without', 'not', 'absent').
        Allows up to 3 words between the negation word and the keyword."""
        pattern = r'(?:no|without|not|absent|negative\s+for)(?:\s+\w+){0,3}\s+' + keyword
        return bool(re.search(pattern, text))

    # Forrest Ia: Spurting/sputring hemorrhage
    # Must be active spurting, NOT negated (e.g., 'no active spurting' should not match)
    has_spurting = bool(re.search(r'spurt', combined_lower))
    if has_spurting and not is_negated(combined_lower, r'spurt'):
        return {"forrest_class": "Ia", **forrest_classes["Ia"]}

    # Forrest Ib: Oozing hemorrhage (active bleeding without spurting)
    # Must be active oozing, not negated
    has_oozing = bool(re.search(r'ooz', combined_lower))
    active_bleed = bool(re.search(r'active\s+bleed', combined_lower)) and not is_negated(combined_lower, r'active\s+bleed')
    if (has_oozing and not is_negated(combined_lower, r'ooz')) or active_bleed:
        return {"forrest_class": "Ib", **forrest_classes["Ib"]}

    # Forrest IIa: Non-bleeding visible vessel
    if re.search(r'visible\s+vessel', combined_lower) or re.search(r'sentinel\s+clot', combined_lower) or re.search(r'protruding\s+vessel', combined_lower):
        # Non-bleeding visible vessel - either explicitly stated as non-bleeding or no active bleeding described
        if re.search(r'non.?bleed', combined_lower) or (not re.search(r'active', combined_lower) and re.search(r'visible\s+vessel', combined_lower)):
            return {"forrest_class": "IIa", **forrest_classes["IIa"]}

    # Forrest IIb: Adherent clot
    if re.search(r'adherent\s+clot', combined_lower) or re.search(r'clot\s+adher', combined_lower):
        return {"forrest_class": "IIb", **forrest_classes["IIb"]}

    # Forrest IIc: Flat pigmented spot / hematin
    if re.search(r'pigment', combined_lower) or re.search(r'hematin', combined_lower) or re.search(r'flat\s+spot', combined_lower) or re.search(r'dark\s+spot', combined_lower):
        return {"forrest_class": "IIc", **forrest_classes["IIc"]}

    # Forrest III: Clean base - only if clean base is mentioned and no higher-risk findings
    if re.search(r'clean\s+base', combined_lower) and not re.search(r'visible\s+vessel', combined_lower) and not re.search(r'adherent\s+clot', combined_lower):
        return {"forrest_class": "III", **forrest_classes["III"]}

    # Default: if we can't classify, return unknown
    return {
        "forrest_class": "Unclassified",
        "finding": "Unable to determine from endoscopy report",
        "rebleeding_risk": "Unknown",
        "rebleeding_rate": "Unknown",
        "endoscopic_treatment": "Clinical judgment required"
    }


async def main():
    parser = argparse.ArgumentParser(description="Forrest Classification of Upper GI Bleeding")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID to query")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Step 1: Get endoscopy findings from EHR
    report = await get_endoscopy_findings(patient_id)

    if not report:
        print(json.dumps({"error": f"No endoscopy report found for patient {patient_id}"}, indent=2))
        sys.exit(1)

    exam_findings = report.get("exam_findings", "") or ""
    exam_conclusion = report.get("exam_conclusion", "") or ""
    exam_item_name = report.get("exam_item_name", "") or ""

    # Step 2: Classify according to Forrest system
    classification = classify_forrest(exam_findings, exam_conclusion)

    # Step 3: Output results
    result = {
        "patient_id": patient_id,
        "endoscopy_type": exam_item_name,
        "exam_findings": exam_findings.strip(),
        "exam_conclusion": exam_conclusion.strip(),
        "forrest_class": classification["forrest_class"],
        "finding_description": classification["finding"],
        "rebleeding_risk": classification["rebleeding_risk"],
        "rebleeding_rate": classification["rebleeding_rate"],
        "endoscopic_treatment": classification["endoscopic_treatment"]
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())