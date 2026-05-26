#!/usr/bin/env python3
"""
MACOCHA Score Calculator

Predicts difficult intubation in ICU patients by integrating anatomic,
pathologic, and operator-related risk factors.

Reference: De Jong A, et al. Am J Respir Crit Care Med. 2013;187(8):832-839.
"""

import os
import argparse
import asyncio
import json
import re
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query the EHR database for MACOCHA Score input parameters."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query examination_report for airway assessment findings
    exam_sql = f"""
    SELECT exam_findings, medical_history, exam_conclusion, comment, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    ORDER BY report_time DESC
    LIMIT 1;
    """

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_sql}
    )

    # Query admission_record for coma/mental status and hypoxemia information
    admit_sql = f"""
    SELECT present_illness, physical_examination, document_content, special_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY record_time DESC
    LIMIT 1;
    """

    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_sql}
    )

    await manager.cleanup()

    return {
        "exam_data": exam_result,
        "admit_data": admit_result
    }


def parse_result_to_text(result) -> str:
    """
    Parse SQL query result from MCP manager into a single text string.
    Handles various return formats: list of dicts, list of lists, string, etc.
    """
    all_text = ""

    if result is None:
        return all_text

    # If result is a string, try to parse as JSON
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            return result

    # If result is a dict, look for common key patterns
    if isinstance(result, dict):
        # Could be {"result": [...]} or similar
        for key in ["result", "rows", "data", "records"]:
            if key in result:
                result = result[key]
                break
        else:
            # Just convert all values to text
            for v in result.values():
                all_text += " " + str(v)
            return all_text

    # If result is a list
    if isinstance(result, list):
        for item in result:
            if isinstance(item, dict):
                for v in item.values():
                    if v is not None:
                        all_text += " " + str(v)
            elif isinstance(item, (list, tuple)):
                for v in item:
                    if v is not None:
                        all_text += " " + str(v)
            else:
                all_text += " " + str(item)

    return all_text


def extract_macocha_inputs(all_text: str) -> dict:
    """
    Extract MACOCHA Score input parameters from combined clinical text.

    Parses free-text clinical notes to identify:
    - Mallampati class III or IV
    - Obstructive sleep apnea
    - Reduced cervical spine mobility
    - Limited mouth opening (<3 cm)
    - Coma
    - Severe hypoxemia (SpO2 <80%)
    - Non-anesthesiologist operator
    """
    all_text_lower = all_text.lower()

    # Mallampati class III or IV
    mallampati_iii_or_iv = False
    if re.search(r'mallampati\s+(class\s+)?(iii|iv)', all_text_lower):
        mallampati_iii_or_iv = True

    # Obstructive sleep apnea
    osa = False
    if re.search(r'(obstructive\s+)?sleep\s+apnea|\\bosa\\b|cpap', all_text_lower):
        osa = True

    # Reduced cervical spine mobility (<80 degrees total flexion+extension)
    reduced_cervical_mobility = False
    if re.search(r'reduced\s+(cervical|neck)\s+(spine\s+)?mobility|cervical.*reduced|reduced.*cervical', all_text_lower):
        reduced_cervical_mobility = True
    # Check for specific degree measurements indicating reduced mobility
    degree_patterns = re.findall(r'(?:about|approximately|~)?\s*(\d+)\s*degrees?', all_text_lower)
    for val in degree_patterns:
        if int(val) < 80:
            # Verify this is in context of neck/cervical mobility
            context_match = re.search(r'(neck|cervical).*?' + re.escape(val) + r'\s*degrees?|' + re.escape(val) + r'\s*degrees?.*?(neck|cervical)', all_text_lower)
            if context_match or 'mobility' in all_text_lower:
                reduced_cervical_mobility = True
    if re.search(r'neck mobility reduced|reduced neck mobility|reduced cervical', all_text_lower):
        reduced_cervical_mobility = True

    # Limited mouth opening (<3 cm)
    limited_mouth_opening = False
    # Check for inter-incisor distance <3 cm
    dist_matches = re.findall(r'(?:inter-incisor distance|inter-incisor|mouth opening)[^0-9]*(\d+\.?\d*)\s*cm', all_text_lower)
    for val in dist_matches:
        if float(val) < 3:
            limited_mouth_opening = True
    if re.search(r'<\s*3\s*cm|less than 3 cm|limited mouth opening', all_text_lower):
        limited_mouth_opening = True
    # Also check for pattern like "2.0 cm" near mouth opening context
    generic_cm = re.findall(r'(\d+\.?\d*)\s*cm', all_text_lower)
    if 'mouth opening' in all_text_lower or 'inter-incisor' in all_text_lower:
        for val in generic_cm:
            if float(val) < 3:
                limited_mouth_opening = True

    # Coma (GCS <8 or explicitly comatose)
    coma = False
    # Check for explicit coma mentions
    if re.search(r'\bcoma\b|\bcomatose\b|\bunresponsive\b|gcs\s*<?\s*8', all_text_lower):
        # Negation check - patient is awake, following commands
        if not re.search(r'not comatose|no coma|awake.*following|following.*commands|not comatose|alert and oriented', all_text_lower):
            coma = True
    # Explicit negation: awake and following commands
    if re.search(r'awake.*following|following.*commands|not comatose|not in coma', all_text_lower):
        coma = False

    # Severe hypoxemia (SpO2 <80%)
    severe_hypoxemia = False
    # Look for SpO2/pulse oximetry values
    spo2_patterns = re.findall(r'(?:spo2|pulse oximetry|sat(?:uration)?|oxygen saturation)[^0-9]*(\d+)', all_text_lower)
    for val in spo2_patterns:
        if int(val) < 80:
            severe_hypoxemia = True
    # Also check for standalone low values near % sign with oxygen context
    pct_patterns = re.findall(r'(\d+)%', all_text_lower)
    if 'oxygen' in all_text_lower or 'spo2' in all_text_lower or 'sat' in all_text_lower:
        for val in pct_patterns:
            if int(val) < 80 and int(val) > 0:
                severe_hypoxemia = True
    # Check explicit hypoxemia with <80%
    if re.search(r'severe hypoxemia|<80%|<\s*80%', all_text_lower):
        severe_hypoxemia = True

    # Non-anesthesiologist operator
    nonanesthesiologist = False
    # Check for non-anesthesiologist mentions
    cleaned_text = all_text_lower.replace('nonanesthesiologist', 'NON_ANESTH').replace('non-anesthesiologist', 'NON_ANESTH')
    if re.search(r'NON_ANESTH|intensivist', all_text_lower):
        nonanesthesiologist = True
    if 'icu intensivist' in all_text_lower:
        nonanesthesiologist = True
    # Double check it's not saying anesthesiologist IS present
    if re.search(r'\banesthesiologist\b', cleaned_text):
        nonanesthesiologist = False

    return {
        "mallampati_iii_or_iv": mallampati_iii_or_iv,
        "obstructive_sleep_apnea": osa,
        "reduced_cervical_mobility": reduced_cervical_mobility,
        "limited_mouth_opening": limited_mouth_opening,
        "coma": coma,
        "severe_hypoxemia": severe_hypoxemia,
        "nonanesthesiologist_operator": nonanesthesiologist
    }


def calculate_macocha(inputs: dict) -> dict:
    """
    Calculate the MACOCHA Score based on extracted input parameters.

    Scoring:
    - Mallampati class III or IV: +5
    - Obstructive sleep apnea syndrome: +2
    - Reduced mobility of cervical spine: +1
    - Limited mouth opening (<3 cm): +1
    - Coma: +1
    - Severe hypoxemia (SpO2 <80%): +1
    - Non-anesthesiologist: +1

    Total range: 0-12
    """
    score = 0
    components = []

    if inputs.get("mallampati_iii_or_iv", False):
        score += 5
        components.append("Mallampati III/IV: +5")
    else:
        components.append("Mallampati III/IV: 0")

    if inputs.get("obstructive_sleep_apnea", False):
        score += 2
        components.append("Obstructive sleep apnea: +2")
    else:
        components.append("Obstructive sleep apnea: 0")

    if inputs.get("reduced_cervical_mobility", False):
        score += 1
        components.append("Reduced cervical mobility: +1")
    else:
        components.append("Reduced cervical mobility: 0")

    if inputs.get("limited_mouth_opening", False):
        score += 1
        components.append("Limited mouth opening (<3 cm): +1")
    else:
        components.append("Limited mouth opening (<3 cm): 0")

    if inputs.get("coma", False):
        score += 1
        components.append("Coma: +1")
    else:
        components.append("Coma: 0")

    if inputs.get("severe_hypoxemia", False):
        score += 1
        components.append("Severe hypoxemia (SpO2 <80%): +1")
    else:
        components.append("Severe hypoxemia (SpO2 <80%): 0")

    if inputs.get("nonanesthesiologist_operator", False):
        score += 1
        components.append("Non-anesthesiologist operator: +1")
    else:
        components.append("Non-anesthesiologist operator: 0")

    # Determine risk level
    if score <= 2:
        risk_level = "Low risk"
        recommendation = "Standard intubation approach may be appropriate."
    elif score <= 5:
        risk_level = "Moderate risk"
        recommendation = "Consider difficult airway strategy; video laryngoscopy recommended."
    else:
        risk_level = "High risk"
        recommendation = "Full difficult airway strategy mandatory: video laryngoscopy as primary, enhanced preoxygenation, immediate availability of surgical airway backup, and senior/anesthesia involvement if possible."

    return {
        "macocha_score": score,
        "components": components,
        "risk_level": risk_level,
        "recommendation": recommendation
    }


async def main_async(patient_id: str):
    """Main async workflow."""
    # Query patient data from EHR
    data = await query_patient_data(patient_id)

    # Parse query results into text
    exam_text = parse_result_to_text(data.get("exam_data"))
    admit_text = parse_result_to_text(data.get("admit_data"))
    all_text = exam_text + " " + admit_text

    # Extract MACOCHA inputs from clinical text
    inputs = extract_macocha_inputs(all_text)

    # Calculate MACOCHA Score
    result = calculate_macocha(inputs)

    # Output results
    print(f"\nPatient ID: {patient_id}")
    print(f"\nMACOCHA Score Inputs:")
    for key, val in inputs.items():
        print(f"  {key}: {val}")
    print(f"\nMACOCHA Score Components:")
    for comp in result["components"]:
        print(f"  {comp}")
    print(f"\nTotal MACOCHA Score: {result['macocha_score']}")
    print(f"Risk Level: {result['risk_level']}")
    print(f"Recommendation: {result['recommendation']}")


def main():
    parser = argparse.ArgumentParser(description="MACOCHA Score Calculator for Difficult Intubation in ICU Patients")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
