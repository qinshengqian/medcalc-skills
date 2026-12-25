#!/usr/bin/env python3
"""
El-Ganzouri Risk Index (EGRI) for Difficult Airway Calculator

Calculates the EGRI score based on seven clinical predictors:
1. Mouth opening (inter-incisor distance)
2. Thyromental distance
3. Modified Mallampati Classification
4. Neck movement (flexion + extension range)
5. Ability to prognath (advance lower jaw forward)
6. Weight
7. History of difficult intubation

Score range: 0-12, with higher scores indicating greater risk of difficult airway.
"""

import os
import asyncio
import argparse
import json
import re
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query EHR database for airway assessment data."""

    # Query examination_report for airway findings
    # Search broadly - airway data may be under various exam types
    exam_query = f"""
    SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name, exam_type
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
      AND (exam_type ILIKE '%airway%'
           OR exam_findings ILIKE '%mallampati%'
           OR exam_findings ILIKE '%thyromental%'
           OR exam_findings ILIKE '%mouth opening%'
           OR exam_findings ILIKE '%inter-incisor%'
           OR exam_findings ILIKE '%prognath%'
           OR exam_conclusion ILIKE '%airway%'
           OR exam_conclusion ILIKE '%intubat%')
    ORDER BY report_time DESC LIMIT 5
    """

    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )

    # Query anethesia_record for weight and airway-related info
    weight_query = f"""
    SELECT weight, preoperative_diagnosis, drug_before_anesthesia, tracheal_intubation_type, propose_surgery_name
    FROM anethesia_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY create_time DESC LIMIT 1
    """

    weight_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": weight_query}
    )

    # Query admission_record for past medical history
    history_query = f"""
    SELECT past_medical_history
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY create_time DESC LIMIT 1
    """

    history_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": history_query}
    )

    # Query vital_signs for weight backup
    vitals_query = f"""
    SELECT weight
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC LIMIT 1
    """

    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vitals_query}
    )

    return {
        "exam": exam_result,
        "weight": weight_result,
        "history": history_result,
        "vitals": vitals_result
    }


def extract_sql_rows(mcp_result) -> list:
    """Extract data rows from MCP SQL query result.

    MCP returns a string in format: [{"sql_id": 0, "result": [{"col": "val", ...}]}]
    This function extracts the actual data rows from that nested structure.
    """
    try:
        # Step 1: Parse string to JSON if needed
        if isinstance(mcp_result, str):
            parsed = json.loads(mcp_result)
        elif isinstance(mcp_result, (list, dict)):
            parsed = mcp_result
        else:
            return []

        # Step 2: Handle [{"sql_id": 0, "result": [...]}] format
        if isinstance(parsed, list) and len(parsed) > 0:
            first_item = parsed[0]
            if isinstance(first_item, dict) and "result" in first_item:
                rows = first_item["result"]
                if isinstance(rows, str):
                    rows = json.loads(rows)
                if isinstance(rows, list):
                    # Handle case where result contains a single string like "Query executed successfully. No results returned."
                    if len(rows) == 0:
                        return []
                    if isinstance(rows[0], dict):
                        return rows
                    return []
                return []
            # Direct list of row dicts
            if isinstance(first_item, dict):
                return parsed
            return []

        # Step 3: Handle {"result": ...} format
        if isinstance(parsed, dict) and "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, str):
                inner = json.loads(inner)
            return extract_sql_rows(inner)

        return []
    except (json.JSONDecodeError, TypeError, KeyError, IndexError):
        return []


def parse_airway_findings(exam_findings: str) -> dict:
    """Parse airway examination findings from clinical text."""
    findings = {}

    if not exam_findings:
        return findings

    text = exam_findings.lower()

    # Parse Mallampati class
    mallampati_match = re.search(r'mallampati\s+class\s+([iv]+)', text)
    if mallampati_match:
        findings['mallampati_class'] = mallampati_match.group(1).upper()
    elif 'mallampati iv' in text or 'class iv' in text:
        findings['mallampati_class'] = 'IV'
    elif 'mallampati iii' in text or 'class iii' in text:
        findings['mallampati_class'] = 'III'
    elif 'mallampati ii' in text or 'class ii' in text:
        findings['mallampati_class'] = 'II'
    elif 'mallampati i' in text or 'class i' in text:
        findings['mallampati_class'] = 'I'

    # Parse mouth opening (inter-incisor distance)
    mouth_match = re.search(r'(?:inter-incisor\s+distance|mouth\s+opening)\s+([\d.]+)\s*cm', text)
    if mouth_match:
        findings['mouth_opening_cm'] = float(mouth_match.group(1))

    # Parse thyromental distance
    thyromental_match = re.search(r'thyromental\s+distance\s+([\d.]+)\s*cm', text)
    if thyromental_match:
        findings['thyromental_distance_cm'] = float(thyromental_match.group(1))

    # Parse neck mobility
    neck_match = re.search(r'(?:neck\s+mobility|flexion.*extension)\s+(?:approximately\s+)?([\d.]+)\s*(?:degrees|°)', text)
    if neck_match:
        findings['neck_movement_degrees'] = float(neck_match.group(1))

    # Parse ability to prognath
    if 'unable to advance' in text or 'cannot prognath' in text or 'no effective prognath' in text:
        findings['ability_to_prognath'] = False
    elif 'able to prognath' in text or 'can advance' in text or 'prognath: yes' in text:
        findings['ability_to_prognath'] = True

    # Check for soft palate visibility (for Mallampati inference)
    if 'soft palate not visible' in text or 'only hard palate visible' in text:
        findings['mallampati_class'] = 'IV'
    elif 'soft palate and base of uvula' in text:
        findings['mallampati_class'] = 'III'
    elif 'soft palate, fauces, and uvula' in text:
        findings['mallampati_class'] = 'II'
    elif 'soft palate, fauces, uvula, and pillars' in text:
        findings['mallampati_class'] = 'I'

    return findings


def parse_history(history_text: str) -> str:
    """Parse history of difficult intubation from clinical text."""
    if not history_text:
        return 'None'

    text = history_text.lower()

    if 'difficult intubation' in text and ('prior' in text or 'previous' in text or 'history' in text):
        if 'no ' in text and 'difficult intubation' in text:
            return 'None'
        elif 'questionable' in text or 'possible' in text or 'uncertain' in text:
            return 'Questionable'
        else:
            return 'Definite'
    elif 'no documented prior difficult intubation' in text or 'no known prior difficult intubation' in text:
        return 'None'

    return 'None'


def calculate_egri(mallampati_class: str, mouth_opening_cm: float,
                   thyromental_distance_cm: float, neck_movement_degrees: float,
                   ability_to_prognath: bool, weight_kg: float,
                   history_difficult_intubation: str) -> dict:
    """Calculate the El-Ganzouri Risk Index score."""

    score = 0
    components = {}

    # 1. Mouth opening
    if mouth_opening_cm >= 4:
        mouth_pts = 0
    else:
        mouth_pts = 1
    score += mouth_pts
    components['mouth_opening'] = {
        'value': f'{mouth_opening_cm} cm',
        'points': mouth_pts,
        'criterion': '≥4 cm=0, <4 cm=1'
    }

    # 2. Thyromental distance
    if thyromental_distance_cm > 6.5:
        thyro_pts = 0
    elif 6.0 <= thyromental_distance_cm <= 6.5:
        thyro_pts = 1
    else:
        thyro_pts = 2
    score += thyro_pts
    components['thyromental_distance'] = {
        'value': f'{thyromental_distance_cm} cm',
        'points': thyro_pts,
        'criterion': '>6.5 cm=0, 6.0-6.5 cm=1, <6.0 cm=2'
    }

    # 3. Modified Mallampati Classification
    if mallampati_class == 'I':
        mall_pts = 0
    elif mallampati_class == 'II':
        mall_pts = 1
    elif mallampati_class in ('III', 'IV'):
        mall_pts = 2
    else:
        mall_pts = 0  # Default if unknown
    score += mall_pts
    components['mallampati_class'] = {
        'value': f'Class {mallampati_class}',
        'points': mall_pts,
        'criterion': 'I=0, II=1, III=2, IV=2'
    }

    # 4. Neck movement
    if neck_movement_degrees > 90:
        neck_pts = 0
    elif 80 <= neck_movement_degrees <= 90:
        neck_pts = 1
    else:
        neck_pts = 2
    score += neck_pts
    components['neck_movement'] = {
        'value': f'{neck_movement_degrees}°',
        'points': neck_pts,
        'criterion': '>90°=0, 80-90°=1, <80°=2'
    }

    # 5. Ability to prognath
    prognath_pts = 0 if ability_to_prognath else 1
    score += prognath_pts
    components['ability_to_prognath'] = {
        'value': 'Yes' if ability_to_prognath else 'No',
        'points': prognath_pts,
        'criterion': 'Yes=0, No=1'
    }

    # 6. Weight
    if weight_kg < 90:
        weight_pts = 0
    elif 90 <= weight_kg <= 110:
        weight_pts = 1
    else:
        weight_pts = 2
    score += weight_pts
    components['weight'] = {
        'value': f'{weight_kg} kg',
        'points': weight_pts,
        'criterion': '<90 kg=0, 90-110 kg=1, >110 kg=2'
    }

    # 7. History of difficult intubation
    if history_difficult_intubation == 'None':
        hist_pts = 0
    elif history_difficult_intubation == 'Questionable':
        hist_pts = 1
    else:
        hist_pts = 2
    score += hist_pts
    components['history_difficult_intubation'] = {
        'value': history_difficult_intubation,
        'points': hist_pts,
        'criterion': 'None=0, Questionable=1, Definite=2'
    }

    # Risk category
    if score <= 3:
        risk_category = 'Low risk'
    elif score <= 7:
        risk_category = 'Intermediate risk'
    else:
        risk_category = 'High risk'

    return {
        'egri_score': score,
        'risk_category': risk_category,
        'components': components
    }


async def main_async(patient_id: str):
    """Main async function to calculate EGRI for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(patient_id, manager)

        # Parse exam findings - iterate over all matching rows to aggregate airway data
        exam_rows = extract_sql_rows(data.get('exam'))
        exam_findings = ''
        exam_medical_history = ''
        findings = {}
        if exam_rows and len(exam_rows) > 0:
            for row in exam_rows:
                if isinstance(row, dict):
                    row_findings_text = row.get('exam_findings', '') or ''
                    row_medical_history = row.get('medical_history', '') or ''
                    if row_findings_text:
                        row_findings = parse_airway_findings(row_findings_text)
                        findings.update({k: v for k, v in row_findings.items() if v is not None})
                    if row_medical_history and not exam_medical_history:
                        exam_medical_history = row_medical_history
        else:
            # Also try a broader search if no airway-specific exams found
            broad_exam_query = f"""
            SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY report_time DESC LIMIT 10
            """
            broad_result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={"query": broad_exam_query}
            )
            broad_rows = extract_sql_rows(broad_result)
            if broad_rows:
                for row in broad_rows:
                    if isinstance(row, dict):
                        row_findings_text = row.get('exam_findings', '') or ''
                        if row_findings_text:
                            row_findings = parse_airway_findings(row_findings_text)
                            findings.update({k: v for k, v in row_findings.items() if v is not None})

        # Get weight from anesthesia record
        weight_rows = extract_sql_rows(data.get('weight'))
        weight_kg = None
        if weight_rows and len(weight_rows) > 0:
            row = weight_rows[0] if isinstance(weight_rows, list) else weight_rows
            if isinstance(row, dict):
                weight_kg = row.get('weight')

        # Backup weight from vitals
        if weight_kg is None:
            vitals_rows = extract_sql_rows(data.get('vitals'))
            if vitals_rows and len(vitals_rows) > 0:
                row = vitals_rows[0] if isinstance(vitals_rows, list) else vitals_rows
                if isinstance(row, dict):
                    weight_str = row.get('weight')
                    if weight_str:
                        weight_kg = float(weight_str)

        # Parse history of difficult intubation from admission record
        history_rows = extract_sql_rows(data.get('history'))
        history_text = ''
        if history_rows and len(history_rows) > 0:
            row = history_rows[0] if isinstance(history_rows, list) else history_rows
            if isinstance(row, dict):
                history_text = row.get('past_medical_history', '') or ''

        history_difficult_intubation = parse_history(history_text)

        # Also check exam medical_history for difficult intubation history
        if exam_medical_history:
            exam_hist_result = parse_history(exam_medical_history)
            if exam_hist_result != 'None':
                history_difficult_intubation = exam_hist_result

        # Extract parameters with defaults
        defaults_used = []
        mallampati_class = findings.get('mallampati_class')
        if mallampati_class is None:
            mallampati_class = 'I'
            defaults_used.append('Mallampati class (default: I)')
        mouth_opening_cm = findings.get('mouth_opening_cm')
        if mouth_opening_cm is None:
            mouth_opening_cm = 4.0
            defaults_used.append('Mouth opening (default: 4.0 cm)')
        thyromental_distance_cm = findings.get('thyromental_distance_cm')
        if thyromental_distance_cm is None:
            thyromental_distance_cm = 7.0
            defaults_used.append('Thyromental distance (default: 7.0 cm)')
        neck_movement_degrees = findings.get('neck_movement_degrees')
        if neck_movement_degrees is None:
            neck_movement_degrees = 90.0
            defaults_used.append('Neck movement (default: 90°)')
        ability_to_prognath = findings.get('ability_to_prognath')
        if ability_to_prognath is None:
            ability_to_prognath = True
            defaults_used.append('Ability to prognath (default: Yes)')
        if weight_kg is None:
            weight_kg = 70.0  # Default if not found
            defaults_used.append('Weight (default: 70.0 kg)')
        else:
            weight_kg = float(weight_kg)

        # Calculate EGRI
        result = calculate_egri(
            mallampati_class=mallampati_class,
            mouth_opening_cm=mouth_opening_cm,
            thyromental_distance_cm=thyromental_distance_cm,
            neck_movement_degrees=neck_movement_degrees,
            ability_to_prognath=ability_to_prognath,
            weight_kg=weight_kg,
            history_difficult_intubation=history_difficult_intubation
        )

        # Output results
        print(f"\nEl-Ganzouri Risk Index (EGRI) Calculation")
        print(f"=" * 50)
        print(f"Patient ID: {patient_id}")
        if defaults_used:
            print(f"\n⚠ WARNING: The following parameters were not found in the EHR and defaults were used:")
            for d in defaults_used:
                print(f"  - {d}")
            print(f"  Please verify with clinical assessment for accurate scoring.")
        print(f"\nExtracted Parameters:")
        print(f"  Mallampati Class: {mallampati_class}")
        print(f"  Mouth Opening: {mouth_opening_cm} cm")
        print(f"  Thyromental Distance: {thyromental_distance_cm} cm")
        print(f"  Neck Movement: {neck_movement_degrees}°")
        print(f"  Ability to Prognath: {'Yes' if ability_to_prognath else 'No'}")
        print(f"  Weight: {weight_kg} kg")
        print(f"  History of Difficult Intubation: {history_difficult_intubation}")
        print(f"\nComponent Breakdown:")
        for component, details in result['components'].items():
            print(f"  {component}: {details['value']} → {details['points']} point(s)")
        print(f"\nTotal EGRI Score: {result['egri_score']}/12")
        print(f"Risk Category: {result['risk_category']}")
        print(f"\nClinical Recommendation:")
        if result['egri_score'] <= 3:
            print("  Low risk - Standard airway management approach may be appropriate.")
        elif result['egri_score'] <= 7:
            print("  Intermediate risk - Enhanced preparation recommended; consider video-assisted laryngoscopy.")
        else:
            print("  High risk - Significant difficult airway risk. Consider awake intubation, advanced airway techniques, and calling for expert help.")

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description='Calculate El-Ganzouri Risk Index (EGRI) for Difficult Airway')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID in the EHR system')
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()