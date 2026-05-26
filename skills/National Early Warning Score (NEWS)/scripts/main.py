#!/usr/bin/env python3
"""
National Early Warning Score (NEWS) Calculator

Calculates the NEWS score based on patient vital signs and clinical data
retrieved from the EHR database.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def score_respiratory_rate(rr):
    """Score respiratory rate parameter."""
    if rr <= 8:
        return 3
    elif 9 <= rr <= 11:
        return 1
    elif 12 <= rr <= 20:
        return 0
    elif 21 <= rr <= 24:
        return 2
    else:  # >= 25
        return 3


def score_spo2(spo2):
    """Score SpO2 parameter."""
    if spo2 <= 91:
        return 3
    elif 92 <= spo2 <= 93:
        return 2
    elif 94 <= spo2 <= 95:
        return 1
    else:  # >= 96
        return 0


def score_supplemental_oxygen(on_oxygen):
    """Score supplemental oxygen parameter."""
    return 2 if on_oxygen else 0


def score_temperature(temp):
    """Score temperature parameter."""
    if temp <= 35.0:
        return 3
    elif 35.1 <= temp <= 36.0:
        return 1
    elif 36.1 <= temp <= 38.0:
        return 0
    elif 38.1 <= temp <= 39.0:
        return 1
    else:  # >= 39.1
        return 2


def score_systolic_bp(sbp):
    """Score systolic blood pressure parameter."""
    if sbp <= 90:
        return 3
    elif 91 <= sbp <= 100:
        return 2
    elif 101 <= sbp <= 110:
        return 1
    elif 111 <= sbp <= 219:
        return 0
    else:  # >= 220
        return 3


def score_heart_rate(hr):
    """Score heart rate parameter."""
    if hr <= 40:
        return 3
    elif 41 <= hr <= 50:
        return 1
    elif 51 <= hr <= 90:
        return 0
    elif 91 <= hr <= 110:
        return 1
    elif 111 <= hr <= 130:
        return 2
    else:  # >= 131
        return 3


def score_consciousness(avpu):
    """Score consciousness (AVPU) parameter."""
    avpu_lower = avpu.strip().lower()
    if avpu_lower == 'alert' or avpu_lower == 'a':
        return 0
    elif avpu_lower in ('voice', 'v', 'pain', 'p', 'unresponsive', 'u'):
        return 3
    else:
        return 3  # Default to highest score if unknown


def determine_risk_category(news_score):
    """Determine risk category based on total NEWS score."""
    if news_score == 0:
        return "Low Risk"
    elif 1 <= news_score <= 4:
        return "Low Risk"
    elif 5 <= news_score <= 6:
        return "Medium Risk"
    else:  # >= 7
        return "High Risk"


def parse_vital_sign_value(value_str, pattern=r'[\d.]+'):
    """Extract numeric value from a vital sign string like '104 beats/min'."""
    if not value_str:
        return None
    match = re.search(pattern, value_str)
    if match:
        return float(match.group())
    return None


def parse_spo2_from_text(text):
    """Extract SpO2 value from physical examination text."""
    if not text:
        return None
    # Match patterns like 'SpO2 94%', 'SpO2: 94%', 'oxygen saturation 94%'
    match = re.search(r'(?:SpO2|spo2|oxygen saturation)[\s:]*(\d+)%?', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return None


def parse_consciousness_from_text(text):
    """Extract consciousness level from physical examination text."""
    if not text:
        return None
    text_lower = text.lower()
    # Check for AVPU mentions - order matters, check more specific patterns first
    if 'unresponsive' in text_lower:
        return 'Unresponsive'
    elif 'responsive to pain' in text_lower or 'responds to pain' in text_lower:
        return 'Pain'
    # Check for voice-level consciousness before alert
    # 'alert to voice' means the patient responds to voice but is not spontaneously alert = Voice
    elif ('responsive to voice' in text_lower or 'responds to voice' in text_lower
          or 'alert to voice' in text_lower or 'arousable to voice' in text_lower
          or 'drowsy but' in text_lower or 'drowsy, but' in text_lower
          or 'drowsy but easily arousable' in text_lower
          or 'voice-responsive' in text_lower):
        return 'Voice'
    elif 'alert' in text_lower or 'oriented' in text_lower or 'awake' in text_lower or 'speaking full sentences' in text_lower:
        return 'Alert'
    return None


def parse_supplemental_oxygen_from_text(text):
    """Determine if patient is on supplemental oxygen from clinical text."""
    if not text:
        return False
    text_lower = text.lower()
    # If text mentions 'room air' or 'on air', patient is NOT on supplemental oxygen
    if 'room air' in text_lower or 'on air' in text_lower:
        return False
    # If text mentions oxygen delivery methods, patient IS on supplemental oxygen
    oxygen_keywords = ['nasal cannula', 'face mask', 'oxygen therapy', 'on o2', 'on oxygen',
                       'supplemental oxygen', 'nc ', 'fm ', 'high flow', 'non-rebreather',
                       'venturi', 'cpap', 'bipap', 'ventilator']
    for keyword in oxygen_keywords:
        if keyword in text_lower:
            return True
    return False


async def main(patient_id):
    """Main function to calculate NEWS score for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query vital signs
    vs_query = """
    SELECT breathe, pulse, heart_rate, temperature, systolic_pressure, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    AND is_valid = true
    ORDER BY measure_time DESC
    LIMIT 1
    """.format(patient_id=patient_id)

    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vs_query}
    )

    # Parse vital signs result
    # MCP returns a string that parses to: [{"sql_id": 0, "result": [{...}]}]
    vs_data = None
    if vs_result:
        try:
            if isinstance(vs_result, str):
                parsed = json.loads(vs_result)
            else:
                parsed = vs_result
            # parsed is a list of {"sql_id": ..., "result": [...]}
            if isinstance(parsed, list) and len(parsed) > 0:
                inner = parsed[0]
                if isinstance(inner, dict) and 'result' in inner:
                    records = inner['result']
                    if isinstance(records, list) and len(records) > 0:
                        vs_data = records[0]
                elif isinstance(inner, dict):
                    vs_data = inner
        except (json.JSONDecodeError, TypeError, KeyError, IndexError):
            pass

    if not vs_data:
        print(f"ERROR: No vital signs data found for patient {patient_id}")
        await manager.cleanup()
        sys.exit(1)

    # Extract vital sign values
    respiratory_rate = parse_vital_sign_value(vs_data.get('breathe'))
    heart_rate = parse_vital_sign_value(vs_data.get('heart_rate') or vs_data.get('pulse'))
    temperature = parse_vital_sign_value(vs_data.get('temperature'))
    systolic_bp = parse_vital_sign_value(vs_data.get('systolic_pressure'))

    # Query admission record for SpO2, consciousness, and oxygen status
    admit_query = """
    SELECT physical_examination, document_content, intact_physical_examination,
           present_illness, chief_complaints, accessory_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    AND is_valid = true
    ORDER BY admission_time DESC
    LIMIT 1
    """.format(patient_id=patient_id)

    admit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admit_query}
    )

    # Parse admission record result
    # MCP returns a string that parses to: [{"sql_id": 0, "result": [{...}]}]
    admit_data = None
    if admit_result:
        try:
            if isinstance(admit_result, str):
                parsed = json.loads(admit_result)
            else:
                parsed = admit_result
            # parsed is a list of {"sql_id": ..., "result": [...]}
            if isinstance(parsed, list) and len(parsed) > 0:
                inner = parsed[0]
                if isinstance(inner, dict) and 'result' in inner:
                    records = inner['result']
                    if isinstance(records, list) and len(records) > 0:
                        admit_data = records[0]
                elif isinstance(inner, dict):
                    admit_data = inner
        except (json.JSONDecodeError, TypeError, KeyError, IndexError):
            pass

    physical_exam = ""
    document_content = ""
    intact_physical_exam = ""
    present_illness = ""
    chief_complaints = ""
    accessory_examination = ""
    if admit_data:
        physical_exam = admit_data.get('physical_examination', '') or ''
        document_content = admit_data.get('document_content', '') or ''
        intact_physical_exam = admit_data.get('intact_physical_examination', '') or ''
        present_illness = admit_data.get('present_illness', '') or ''
        chief_complaints = admit_data.get('chief_complaints', '') or ''
        accessory_examination = admit_data.get('accessory_examination', '') or ''

    # Combine all fields for parsing
    combined_text = physical_exam + " " + document_content + " " + intact_physical_exam + " " + present_illness + " " + chief_complaints + " " + accessory_examination

    spo2 = (parse_spo2_from_text(physical_exam) or parse_spo2_from_text(document_content)
            or parse_spo2_from_text(intact_physical_exam) or parse_spo2_from_text(present_illness)
            or parse_spo2_from_text(chief_complaints) or parse_spo2_from_text(accessory_examination))
    consciousness = parse_consciousness_from_text(combined_text)
    # Default to 'Alert' if no altered consciousness is documented
    if consciousness is None:
        consciousness = 'Alert'
    supplemental_oxygen = parse_supplemental_oxygen_from_text(combined_text)

    # Validate all required parameters
    missing = []
    if respiratory_rate is None:
        missing.append('Respiratory Rate')
    if heart_rate is None:
        missing.append('Heart Rate')
    if temperature is None:
        missing.append('Temperature')
    if systolic_bp is None:
        missing.append('Systolic BP')
    if spo2 is None:
        missing.append('SpO2')
    if consciousness is None:
        missing.append('Consciousness (AVPU)')

    if missing:
        print(f"ERROR: Missing required parameters: {', '.join(missing)}")
        await manager.cleanup()
        sys.exit(1)

    # Calculate individual scores
    rr_score = score_respiratory_rate(int(respiratory_rate))
    spo2_score = score_spo2(int(spo2))
    o2_score = score_supplemental_oxygen(supplemental_oxygen)
    temp_score = score_temperature(float(temperature))
    sbp_score = score_systolic_bp(int(systolic_bp))
    hr_score = score_heart_rate(int(heart_rate))
    conscious_score = score_consciousness(consciousness)

    # Calculate total NEWS score
    total_news = rr_score + spo2_score + o2_score + temp_score + sbp_score + hr_score + conscious_score

    # Determine risk category
    risk_category = determine_risk_category(total_news)

    # Check for single parameter score of 3
    single_score_3 = any(s == 3 for s in [rr_score, spo2_score, o2_score, temp_score, sbp_score, hr_score, conscious_score])

    # Output results
    print("=" * 60)
    print("NATIONAL EARLY WARNING SCORE (NEWS)")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print("-" * 60)
    print(f"{'Parameter':<25} {'Value':<15} {'Score':<10}")
    print("-" * 60)
    print(f"{'Respiratory Rate':<25} {int(respiratory_rate):<15} {rr_score:<10}")
    print(f"{'SpO2':<25} {int(spo2)}%{'(O2)' if supplemental_oxygen else '(Air)':<12} {spo2_score:<10}")
    print(f"{'Supplemental Oxygen':<25} {'Yes' if supplemental_oxygen else 'No':<15} {o2_score:<10}")
    print(f"{'Temperature':<25} {float(temperature):<15.1f} {temp_score:<10}")
    print(f"{'Systolic BP':<25} {int(systolic_bp):<15} {sbp_score:<10}")
    print(f"{'Heart Rate':<25} {int(heart_rate):<15} {hr_score:<10}")
    print(f"{'Consciousness (AVPU)':<25} {consciousness:<15} {conscious_score:<10}")
    print("-" * 60)
    print(f"{'TOTAL NEWS SCORE':<25} {'':<15} {total_news:<10}")
    print("=" * 60)
    print(f"Risk Category: {risk_category}")
    if single_score_3:
        print("ALERT: A single parameter scored 3 - urgent ward-based review required!")
    print("=" * 60)
    print()
    print("Clinical Guidance:")
    if total_news == 0:
        print("  - Low risk: Routine clinical assessment")
        print("  - Standard monitoring frequency")
    elif 1 <= total_news <= 4:
        print("  - Low risk: Urgent ward-based review recommended")
        print("  - Increase monitoring frequency")
        print("  - Inform registered nurse")
    elif 5 <= total_news <= 6:
        print("  - Medium risk: Urgent ward-based review needed")
        print("  - Monitoring at least hourly")
        print("  - Consider transfer to higher level of care")
        print("  - Urgent referral to clinical team")
    else:
        print("  - High risk: Emergency assessment by critical care team")
        print("  - Continuous monitoring")
        print("  - Transfer to higher level of care likely needed")
        print("  - Immediate clinical review")

    # Output JSON result for programmatic use
    result = {
        "patient_id": patient_id,
        "parameters": {
            "respiratory_rate": int(respiratory_rate),
            "spo2": int(spo2),
            "supplemental_oxygen": supplemental_oxygen,
            "temperature": float(temperature),
            "systolic_bp": int(systolic_bp),
            "heart_rate": int(heart_rate),
            "consciousness": consciousness
        },
        "scores": {
            "respiratory_rate_score": rr_score,
            "spo2_score": spo2_score,
            "supplemental_oxygen_score": o2_score,
            "temperature_score": temp_score,
            "systolic_bp_score": sbp_score,
            "heart_rate_score": hr_score,
            "consciousness_score": conscious_score
        },
        "total_news_score": total_news,
        "risk_category": risk_category,
        "single_parameter_score_3": single_score_3
    }
    print()
    print("JSON_RESULT:", json.dumps(result))

    await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate National Early Warning Score (NEWS)")
    parser.add_argument("--patient_id", required=True, help="Patient ID for NEWS calculation")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
