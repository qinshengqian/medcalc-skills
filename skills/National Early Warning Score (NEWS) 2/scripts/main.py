#!/usr/bin/env python3
"""
National Early Warning Score (NEWS) 2 Calculator

Calculates the NEWS2 score based on patient vital signs and clinical data
retrieved from the EHR database.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# ============== NEWS2 Scoring Functions ==============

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


def score_spo2_scale1(spo2):
    """Score SpO2 using Scale 1 (standard - for patients WITHOUT hypercapnic respiratory failure)."""
    if spo2 <= 91:
        return 3
    elif 92 <= spo2 <= 93:
        return 2
    elif 94 <= spo2 <= 95:
        return 1
    else:  # >= 96
        return 0


def score_spo2_scale2(spo2):
    """Score SpO2 using Scale 2 (for patients WITH hypercapnic respiratory failure, e.g., COPD)."""
    if spo2 <= 83:
        return 3
    elif 84 <= spo2 <= 85:
        return 2
    elif 86 <= spo2 <= 87:
        return 1
    elif 88 <= spo2 <= 92:
        return 0  # target saturation range
    elif 93 <= spo2 <= 94:
        return 1
    elif 95 <= spo2 <= 96:
        return 2
    else:  # >= 97
        return 3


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


def score_consciousness_acvpu(acvpu):
    """Score consciousness using ACVPU scale (NEWS2).
    
    ACVPU = Alert, New Confusion, Voice, Pain, Unresponsive
    - Alert: 0 points
    - New Confusion (C): 3 points
    - Voice (V): 3 points
    - Pain (P): 3 points
    - Unresponsive (U): 3 points
    """
    acvpu_lower = acvpu.strip().lower()
    if acvpu_lower in ('alert', 'a'):
        return 0
    elif acvpu_lower in ('new confusion', 'confusion', 'confused', 'c', 'new confused'):
        return 3
    elif acvpu_lower in ('voice', 'v'):
        return 3
    elif acvpu_lower in ('pain', 'p'):
        return 3
    elif acvpu_lower in ('unresponsive', 'u'):
        return 3
    else:
        return 3  # Default to highest score if unknown


def determine_risk_category(news2_score):
    """Determine risk category based on total NEWS2 score."""
    if news2_score == 0:
        return "Low Risk"
    elif 1 <= news2_score <= 4:
        return "Low Risk"
    elif 5 <= news2_score <= 6:
        return "Medium Risk"
    else:  # >= 7
        return "High Risk"


# ============== Parsing Helpers ==============

def parse_vital_sign_value(value_str, pattern=r'[\d.]+'):
    """Extract numeric value from a vital sign string like '104 beats/min'."""
    if not value_str:
        return None
    match = re.search(pattern, value_str)
    if match:
        return float(match.group())
    return None


def parse_spo2_from_text(text):
    """Extract SpO2 value from physical examination or clinical text."""
    if not text:
        return None
    match = re.search(r'(?:SpO2|spo2|oxygen saturation|O2 sat)[\s:]*(\d+)%?', text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return None


def estimate_spo2_from_pao2(pao2):
    """Estimate SpO2 from PaO2 using the oxyhemoglobin dissociation curve.
    
    This is an approximation using a simplified sigmoid relationship.
    Only used when direct SpO2 measurement is not available.
    """
    if pao2 is None:
        return None
    # Simplified estimation based on standard oxyhemoglobin dissociation curve
    if pao2 >= 100:
        return 98
    elif pao2 >= 80:
        return 96
    elif pao2 >= 70:
        return 94
    elif pao2 >= 60:
        return 92
    elif pao2 >= 50:
        return 88
    elif pao2 >= 40:
        return 80
    else:
        return 75


def parse_consciousness_from_text(text):
    """Extract consciousness level from physical examination text using ACVPU scale."""
    if not text:
        return None
    text_lower = text.lower()

    # PRIORITY 1: Check GCS first - this is the most objective measure of consciousness
    gcs_match = re.search(r'GCS\s*(\d+)', text, re.IGNORECASE)
    if gcs_match:
        gcs = int(gcs_match.group(1))
        if gcs == 15:
            return 'Alert'
        elif gcs >= 13:
            return 'New Confusion'
        elif gcs >= 9:
            return 'Voice'
        elif gcs >= 4:
            return 'Pain'
        else:
            return 'Unresponsive'

    # PRIORITY 2: Check for unresponsive (most severe)
    if 'unresponsive' in text_lower or 'no response' in text_lower:
        return 'Unresponsive'
    # Check for pain response only
    if 'responsive to pain' in text_lower or 'responds to pain' in text_lower:
        return 'Pain'
    # Check for confusion (NEWS2 specific - New Confusion)
    if 'confus' in text_lower or 'deliri' in text_lower or 'disorient' in text_lower:
        return 'New Confusion'
    # Check for voice response
    if 'responsive to voice' in text_lower or 'responds to voice' in text_lower or 'voice' in text_lower:
        return 'Voice'
    # Check for 'arousable' - patient needs stimulus to wake, maps to Voice
    if 'arousable' in text_lower or 'can be aroused' in text_lower or 'arouses' in text_lower:
        return 'Voice'
    # Check for lethargic/obtunded/somnolent - altered consciousness, maps to Voice
    if 'lethargic' in text_lower or 'obtunded' in text_lower or 'somnolent' in text_lower or 'drowsy' in text_lower:
        return 'Voice'
    # Check for stuporous - maps to Pain
    if 'stuporous' in text_lower or 'stupor' in text_lower:
        return 'Pain'
    # Check for mechanically ventilated - not alert, scores 3
    if 'ventilat' in text_lower and 'mechanical' in text_lower:
        return 'Voice'
    # Check for intubated - not alert, scores 3
    if 'intubated' in text_lower:
        return 'Voice'
    # Check for sedated and intubated - not alert, scores 3
    if 'intubated' in text_lower and 'sedated' in text_lower:
        return 'Voice'
    # Check for sedated but responsive
    if 'sedated' in text_lower and ('follows' in text_lower or 'responsive' in text_lower):
        return 'Voice'
    # Check for sedated without further qualification - not alert
    if 'sedated' in text_lower:
        return 'Voice'
    # Check for Alert
    if 'alert' in text_lower and 'not' not in text_lower:
        return 'Alert'
    # Check for awake and oriented - maps to Alert
    if ('awake' in text_lower and 'oriented' in text_lower) or 'oriented x3' in text_lower or 'aox3' in text_lower or 'aox4' in text_lower:
        return 'Alert'
    # Check for normal neurological/neurologic findings that imply Alert
    if 'no focal deficit' in text_lower or 'no focal neurological' in text_lower or 'no focal neurologic' in text_lower or 'neurologically intact' in text_lower or 'neurologically normal' in text_lower or 'no neurological deficit' in text_lower or 'no neurologic deficit' in text_lower:
        return 'Alert'
    # Check for oriented without 'awake'
    if 'oriented' in text_lower and 'disoriented' not in text_lower:
        return 'Alert'
    return None


def parse_pao2_from_text(text):
    """Extract PaO2 value from clinical text (e.g., ABG results)."""
    if not text:
        return None
    match = re.search(r'(?:PaO2|pO2|paO2)[\s:]*(\d+\.?\d*)\s*(?:mmHg|mm Hg|kPa)?', text, re.IGNORECASE)
    if match:
        return float(match.group(1))
    return None


def parse_supplemental_oxygen_from_text(text):
    """Determine if patient is on supplemental oxygen from clinical text."""
    if not text:
        return False
    text_lower = text.lower()
    if 'room air' in text_lower or 'on air' in text_lower:
        return False
    oxygen_keywords = ['nasal cannula', 'face mask', 'oxygen therapy', 'on o2', 'on oxygen',
                       'supplemental oxygen', 'nc ', 'fm ', 'high flow', 'non-rebreather',
                       'venturi', 'cpap', 'bipap', 'ventilator', 'nasal prong',
                       'fio2', 'intubat', 'mechanical vent', 'ett']
    for keyword in oxygen_keywords:
        if keyword in text_lower:
            return True
    return False


def parse_vital_signs_from_text(text):
    """Parse vital sign values from clinical text (e.g., intact_physical_examination).

    Looks for patterns like:
      T 38.4 C; HR 128/min; RR 32/min; SBP 102 mmHg; SpO2 83%
    Returns a dict with keys: temperature, heart_rate, respiratory_rate, systolic_bp, spo2
    """
    result = {}
    if not text:
        return result

    # Temperature: T 38.4 C or Temp 38.4
    temp_match = re.search(r'(?:T|Temp|Temperature)\s*(\d+\.?\d*)\s*(?:C|°C|celsius)?', text, re.IGNORECASE)
    if temp_match:
        result['temperature'] = float(temp_match.group(1))

    # Heart Rate: HR 128/min or HR 128
    hr_match = re.search(r'(?:HR|Heart Rate|Pulse)\s*(\d+)\s*(?:/min|bpm)?', text, re.IGNORECASE)
    if hr_match:
        result['heart_rate'] = float(hr_match.group(1))

    # Respiratory Rate: RR 32/min or RR 32
    rr_match = re.search(r'(?:RR|Resp Rate|Respiratory Rate)\s*(\d+)\s*(?:/min)?', text, re.IGNORECASE)
    if rr_match:
        result['respiratory_rate'] = float(rr_match.group(1))

    # Systolic BP: SBP 102 mmHg or BP 102/68
    sbp_match = re.search(r'(?:SBP|Systolic)\s*(\d+)\s*(?:mmHg)?', text, re.IGNORECASE)
    if sbp_match:
        result['systolic_bp'] = float(sbp_match.group(1))
    else:
        # Try BP format: BP 102/68
        bp_match = re.search(r'(?:BP|Blood Pressure)\s*(\d+)/\d+', text, re.IGNORECASE)
        if bp_match:
            result['systolic_bp'] = float(bp_match.group(1))

    # SpO2: SpO2 83% or O2 sat 83%
    spo2_match = re.search(r'(?:SpO2|spo2|O2 sat|oxygen saturation)\s*(\d+)\s*%?', text, re.IGNORECASE)
    if spo2_match:
        result['spo2'] = int(spo2_match.group(1))

    return result


# ============== MCP Result Parsing ==============

def parse_mcp_result(result):
    """Parse MCP result from SQL query execution.
    
    Expected format: [{"sql_id": 0, "result": [{"col": "val", ...}]}]
    Returns the first data row dict, or None if no data found.
    """
    if not result:
        return None
    try:
        # Step 1: Parse string to JSON if needed
        if isinstance(result, str):
            parsed = json.loads(result)
        elif isinstance(result, dict):
            if 'result' in result:
                inner = result['result']
                if isinstance(inner, str):
                    parsed = json.loads(inner)
                else:
                    parsed = inner
            else:
                parsed = result
        else:
            parsed = result
        
        # Step 2: Navigate the structure
        if isinstance(parsed, list) and len(parsed) > 0:
            inner = parsed[0]
            if isinstance(inner, dict):
                if 'result' in inner:
                    records = inner['result']
                    if isinstance(records, list) and len(records) > 0:
                        return records[0]
                    elif isinstance(records, dict):
                        return records
                else:
                    return inner
        elif isinstance(parsed, dict):
            if 'result' in parsed:
                records = parsed['result']
                if isinstance(records, list) and len(records) > 0:
                    return records[0]
                elif isinstance(records, dict):
                    return records
            else:
                return parsed
    except (json.JSONDecodeError, TypeError, KeyError, IndexError):
        pass
    return None


async def main(patient_id):
    """Main function to calculate NEWS2 score for a patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ============== Step 1: Query vital signs ==============
    # Get the most recent non-null value for each vital sign parameter
    vs_query = """
    SELECT
        (SELECT breathe FROM vital_signs WHERE patient_id = '{patient_id}' AND is_valid = true AND breathe IS NOT NULL AND breathe != '' ORDER BY measure_time DESC LIMIT 1) AS breathe,
        (SELECT pulse FROM vital_signs WHERE patient_id = '{patient_id}' AND is_valid = true AND pulse IS NOT NULL AND pulse != '' ORDER BY measure_time DESC LIMIT 1) AS pulse,
        (SELECT heart_rate FROM vital_signs WHERE patient_id = '{patient_id}' AND is_valid = true AND heart_rate IS NOT NULL AND heart_rate != '' ORDER BY measure_time DESC LIMIT 1) AS heart_rate,
        (SELECT temperature FROM vital_signs WHERE patient_id = '{patient_id}' AND is_valid = true AND temperature IS NOT NULL AND temperature != '' ORDER BY measure_time DESC LIMIT 1) AS temperature,
        (SELECT systolic_pressure FROM vital_signs WHERE patient_id = '{patient_id}' AND is_valid = true AND systolic_pressure IS NOT NULL AND systolic_pressure != '' ORDER BY measure_time DESC LIMIT 1) AS systolic_pressure
    """.format(patient_id=patient_id)

    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vs_query}
    )

    vs_data = parse_mcp_result(vs_result)
    if not vs_data:
        print(f"ERROR: No vital signs data found for patient {patient_id}")
        await manager.cleanup()
        sys.exit(1)

    # Extract vital sign values
    respiratory_rate = parse_vital_sign_value(vs_data.get('breathe'))
    heart_rate = parse_vital_sign_value(vs_data.get('heart_rate') or vs_data.get('pulse'))
    temperature = parse_vital_sign_value(vs_data.get('temperature'))
    systolic_bp = parse_vital_sign_value(vs_data.get('systolic_pressure'))

    # ============== Step 1b: Fallback - parse vital signs from admission text if missing ==============
    admit_text_query = """
    SELECT intact_physical_examination, physical_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    AND is_valid = true
    ORDER BY admission_time DESC
    LIMIT 1
    """.format(patient_id=patient_id)

    if any(v is None for v in [respiratory_rate, heart_rate, temperature, systolic_bp]):
        admit_text_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": admit_text_query}
        )
        admit_text_data = parse_mcp_result(admit_text_result)
        if admit_text_data:
            text_for_vitals = (admit_text_data.get('intact_physical_examination', '') or '') + ' ' + (admit_text_data.get('physical_examination', '') or '')
            text_vitals = parse_vital_signs_from_text(text_for_vitals)
            if respiratory_rate is None and 'respiratory_rate' in text_vitals:
                respiratory_rate = text_vitals['respiratory_rate']
            if heart_rate is None and 'heart_rate' in text_vitals:
                heart_rate = text_vitals['heart_rate']
            if temperature is None and 'temperature' in text_vitals:
                temperature = text_vitals['temperature']
            if systolic_bp is None and 'systolic_bp' in text_vitals:
                systolic_bp = text_vitals['systolic_bp']

    # ============== Step 2: Query admission record for SpO2, consciousness, oxygen ==============
    admit_query = """
    SELECT physical_examination, accessory_examination, intact_physical_examination,
           admission_diagnosis, chief_complaints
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

    admit_data = parse_mcp_result(admit_result)

    # Combine all text fields for SpO2 and consciousness parsing
    physical_exam = ""
    accessory_exam = ""
    intact_exam = ""
    admission_diag = ""
    chief_complaints = ""
    if admit_data:
        physical_exam = admit_data.get('physical_examination', '') or ''
        accessory_exam = admit_data.get('accessory_examination', '') or ''
        intact_exam = admit_data.get('intact_physical_examination', '') or ''
        admission_diag = admit_data.get('admission_diagnosis', '') or ''
        chief_complaints = admit_data.get('chief_complaints', '') or ''

    combined_text = f"{physical_exam} {accessory_exam} {intact_exam}"

    # Parse SpO2 from clinical text
    spo2 = parse_spo2_from_text(combined_text)

    # Parse consciousness from all available text fields (prioritize physical_exam, then intact_exam, then chief_complaints)
    consciousness = parse_consciousness_from_text(physical_exam)
    if consciousness is None:
        consciousness = parse_consciousness_from_text(intact_exam)
    if consciousness is None:
        consciousness = parse_consciousness_from_text(chief_complaints)
    if consciousness is None:
        consciousness = parse_consciousness_from_text(accessory_exam)

    # Parse supplemental oxygen status from clinical text
    supplemental_oxygen = parse_supplemental_oxygen_from_text(combined_text)

    # ============== Step 3: Check for SpO2 from oxygen orders ==============
    o2_order_query = """
    SELECT order_name, specification, usage
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
    AND is_valid = true
    AND (order_name ILIKE '%oxygen%' OR order_name ILIKE '%O2%'
         OR order_name ILIKE '%nasal%' OR order_name ILIKE '%cannula%'
         OR order_name ILIKE '%ventilat%' OR order_name ILIKE '%cpap%'
         OR order_name ILIKE '%bipap%' OR order_name ILIKE '%mask%')
    ORDER BY order_begin_time DESC
    LIMIT 5
    """.format(patient_id=patient_id)

    o2_order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": o2_order_query}
    )

    o2_order_data = parse_mcp_result(o2_order_result)
    # If oxygen order found, confirm supplemental oxygen = True
    if o2_order_data:
        supplemental_oxygen = True
        # Try to extract SpO2 from order specification
        order_name = o2_order_data.get('order_name', '') or ''
        order_spec = o2_order_data.get('specification', '') or ''
        # Check for SpO2 target in order text
        spo2_match = re.search(r'(?:SpO2|spo2|sat)[\s:]*(\d+)', f"{order_name} {order_spec}", re.IGNORECASE)
        if spo2_match:
            spo2 = int(spo2_match.group(1))

    # ============== Step 4: Check for PaO2 to estimate SpO2 if not found ==============
    if spo2 is None:
        # First try to parse PaO2 from clinical text (e.g., ABG in accessory examination)
        pao2_val = parse_pao2_from_text(accessory_exam) or parse_pao2_from_text(physical_exam)
        if pao2_val is not None:
            spo2 = estimate_spo2_from_pao2(pao2_val)

    if spo2 is None:
        pao2_query = """
        SELECT test_result, unit
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
        AND is_valid = true
        AND (test_item_name ILIKE '%pO2%' OR test_item_name ILIKE '%paO2%')
        ORDER BY report_time DESC
        LIMIT 1
        """.format(patient_id=patient_id)

        pao2_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": pao2_query}
        )

        pao2_data = parse_mcp_result(pao2_result)
        if pao2_data:
            try:
                pao2_val = float(pao2_data.get('test_result', 0))
                spo2 = estimate_spo2_from_pao2(pao2_val)
            except (ValueError, TypeError):
                pass

    # ============== Step 5: Check for COPD/hypercapnic respiratory failure ==============
    copd_query = """
    SELECT diagnosis_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
    AND is_valid = true
    AND (diagnosis_name ILIKE '%COPD%' OR diagnosis_name ILIKE '%chronic obstructive%'
         OR diagnosis_name ILIKE '%hypercapnic%' OR diagnosis_name ILIKE '%CO2 retention%'
         OR diagnosis_name ILIKE '%chronic bronchitis%' OR diagnosis_name ILIKE '%emphysema%')
    LIMIT 1
    """.format(patient_id=patient_id)

    copd_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": copd_query}
    )

    copd_data = parse_mcp_result(copd_result)
    has_copd = copd_data is not None
    spo2_scale = 2 if has_copd else 1

    # Also check admission diagnosis text for COPD indicators
    if not has_copd:
        copd_keywords = ['copd', 'chronic obstructive', 'hypercapnic', 'co2 retention',
                         'emphysema', 'chronic bronchitis']
        diag_lower = f"{admission_diag} {chief_complaints}".lower()
        for kw in copd_keywords:
            if kw in diag_lower:
                has_copd = True
                spo2_scale = 2
                break

    # ============== Step 6: Validate required parameters ==============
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
        missing.append('Consciousness (ACVPU)')

    if missing:
        print(f"ERROR: Missing required parameters: {', '.join(missing)}")
        await manager.cleanup()
        sys.exit(1)

    # ============== Step 7: Calculate NEWS2 scores ==============
    rr_score = score_respiratory_rate(int(respiratory_rate))

    if spo2_scale == 2:
        spo2_score = score_spo2_scale2(int(spo2))
    else:
        spo2_score = score_spo2_scale1(int(spo2))

    o2_score = score_supplemental_oxygen(supplemental_oxygen)
    temp_score = score_temperature(float(temperature))
    sbp_score = score_systolic_bp(int(systolic_bp))
    hr_score = score_heart_rate(int(heart_rate))
    conscious_score = score_consciousness_acvpu(consciousness)

    # Calculate total NEWS2 score
    total_news2 = rr_score + spo2_score + o2_score + temp_score + sbp_score + hr_score + conscious_score

    # Determine risk category
    risk_category = determine_risk_category(total_news2)

    # Check for single parameter score of 3
    single_score_3 = any(s == 3 for s in [rr_score, spo2_score, o2_score, temp_score, sbp_score, hr_score, conscious_score])

    # ============== Step 8: Output results ==============
    spo2_scale_label = f"Scale {spo2_scale}{' (COPD/Hypercapnic)' if spo2_scale == 2 else ' (Standard)'}"

    print("=" * 60)
    print("NATIONAL EARLY WARNING SCORE (NEWS) 2")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"SpO2 Scale: {spo2_scale_label}")
    print("-" * 60)
    print(f"{'Parameter':<25} {'Value':<15} {'Score':<10}")
    print("-" * 60)
    print(f"{'Respiratory Rate':<25} {int(respiratory_rate):<15} {rr_score:<10}")
    print(f"{'SpO2':<25} {int(spo2)}%{'(O2)' if supplemental_oxygen else '(Air)':<12} {spo2_score:<10}")
    print(f"{'Supplemental Oxygen':<25} {'Yes' if supplemental_oxygen else 'No':<15} {o2_score:<10}")
    print(f"{'Temperature':<25} {float(temperature):<15.1f} {temp_score:<10}")
    print(f"{'Systolic BP':<25} {int(systolic_bp):<15} {sbp_score:<10}")
    print(f"{'Heart Rate':<25} {int(heart_rate):<15} {hr_score:<10}")
    print(f"{'Consciousness (ACVPU)':<25} {consciousness:<15} {conscious_score:<10}")
    print("-" * 60)
    print(f"{'TOTAL NEWS2 SCORE':<25} {'':<15} {total_news2:<10}")
    print("=" * 60)
    print(f"Risk Category: {risk_category}")
    if single_score_3:
        print("ALERT: A single parameter scored 3 - urgent clinical review required!")
    print("=" * 60)
    print()
    print("Clinical Guidance:")
    if total_news2 == 0:
        print("  - Low risk: Routine clinical assessment")
        print("  - Standard monitoring frequency (12 hourly)")
    elif 1 <= total_news2 <= 4:
        print("  - Low risk: Ward-based review recommended")
        print("  - Increase monitoring frequency (4-6 hourly)")
        print("  - Inform registered nurse")
    elif 5 <= total_news2 <= 6:
        print("  - Medium risk: Urgent ward-based review needed")
        print("  - Monitoring at least hourly")
        print("  - Consider transfer to higher level of care")
        print("  - Urgent referral to clinical team")
    else:
        print("  - High risk: Emergency assessment by critical care team")
        print("  - Continuous monitoring")
        print("  - Transfer to higher level of care likely needed")
        print("  - Immediate clinical review")
        print("  - Consider escalation to ICU")

    # Output JSON result for programmatic use
    result = {
        "patient_id": patient_id,
        "spo2_scale": spo2_scale,
        "has_copd_hypercapnic": has_copd,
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
        "total_news2_score": total_news2,
        "risk_category": risk_category,
        "single_parameter_score_3": single_score_3
    }
    print()
    print("JSON_RESULT:", json.dumps(result))

    await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate National Early Warning Score (NEWS) 2")
    parser.add_argument("--patient_id", required=True, help="Patient ID for NEWS2 calculation")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))