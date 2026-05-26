#!/usr/bin/env python3
"""
Respiratory Score for Asthma (Liu et al.)
Stratifies severity of asthma exacerbation in pediatric patients using
respiratory rate, retractions, dyspnea, and wheezing.
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all necessary patient data from the EHR database."""
    data = {}

    # Query patient demographics (age)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.birth_date, vi.patient_age, vi.patient_age_unit, vi.visit_id
            FROM patient_information pi
            JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            WHERE pi.patient_id = '{patient_id}'
            ORDER BY vi.admission_time DESC LIMIT 1;
            """
        }
    )
    parsed = json.loads(result)
    rows = parsed[0]['result'] if isinstance(parsed, list) and len(parsed) > 0 else parsed
    if rows:
        data['demographics'] = rows[0]
    else:
        raise ValueError(f"No demographics found for patient {patient_id}")

    # Query vital signs (respiratory rate) - get the earliest recorded to capture arrival RR
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, breathe, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time ASC LIMIT 1;
            """
        }
    )
    parsed = json.loads(result)
    rows = parsed[0]['result'] if isinstance(parsed, list) and len(parsed) > 0 else parsed
    if rows:
        data['vitals'] = rows[0]

    # Query admission record for clinical findings
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, chief_complaints, present_illness,
                   physical_examination, intact_physical_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY admission_time DESC LIMIT 1;
            """
        }
    )
    parsed = json.loads(result)
    rows = parsed[0]['result'] if isinstance(parsed, list) and len(parsed) > 0 else parsed
    if rows:
        data['admission'] = rows[0]

    # Query examination report for additional clinical details
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, exam_item_name, exam_findings, exam_conclusion, medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY exam_time DESC LIMIT 1;
            """
        }
    )
    parsed = json.loads(result)
    rows = parsed[0]['result'] if isinstance(parsed, list) and len(parsed) > 0 else parsed
    if rows:
        data['exam'] = rows[0]

    return data


def parse_age(data: dict) -> int:
    """Parse patient age in years."""
    demographics = data.get('demographics', {})
    age = demographics.get('patient_age')
    age_unit = demographics.get('patient_age_unit', 'years')
    if age is not None:
        age = int(age)
        if age_unit and 'month' in age_unit.lower():
            age = age / 12  # Convert months to years
        elif age_unit and 'day' in age_unit.lower():
            age = age / 365
    return age


def parse_respiratory_rate(data: dict) -> int:
    """Parse respiratory rate from vital signs."""
    vitals = data.get('vitals', {})
    breathe = vitals.get('breathe')
    if breathe:
        return int(breathe)
    return None


def get_rr_score(rr: int, age_years: float) -> int:
    """
    Calculate respiratory rate score based on age-adjusted thresholds.
    All age groups use the same RR thresholds: ≤60=1, 61-69=2, ≥70=3
    """
    if rr <= 60:
        return 1
    elif rr <= 69:
        return 2
    else:
        return 3


def parse_retractions(data: dict) -> int:
    """
    Parse retraction findings from clinical text and score.
    - None: 0
    - Intercostal: 1
    - Intercostal and substernal: 2
    - Intercostal, substernal, and supraclavicular/suprasternal: 3
    """
    clinical_text = ''
    admission = data.get('admission', {})
    exam = data.get('exam', {})

    # Combine physical examination and exam findings
    clinical_text = (
        (admission.get('physical_examination') or '') + ' ' +
        (exam.get('exam_findings') or '')
    ).lower()

    has_suprasternal = bool(re.search(r'suprasternal|supraclavicular', clinical_text))
    has_intercostal = bool(re.search(r'intercostal', clinical_text))
    has_substernal = bool(re.search(r'substernal', clinical_text))

    if has_intercostal and has_substernal and has_suprasternal:
        return 3
    elif has_intercostal and has_substernal:
        return 2
    elif has_intercostal:
        return 1
    elif re.search(r'no retrac', clinical_text):
        return 0
    else:
        # Check for explicit mention of no retractions
        return 0


def parse_dyspnea(data: dict) -> int:
    """
    Parse dyspnea findings from clinical text and score.
    - Normal feeding, vocalizations, activity: 0
    - 1 of: difficulty feeding, decreased vocalization, agitated: 1
    - 2 of: difficulty feeding, decreased vocalization, agitated: 2
    - Stops feeding, no vocalizations, drowsy/confused: 3
    """
    clinical_text = ''
    admission = data.get('admission', {})
    exam = data.get('exam', {})

    clinical_text = (
        (admission.get('physical_examination') or '') + ' ' +
        (admission.get('present_illness') or '') + ' ' +
        (admission.get('chief_complaints') or '') + ' ' +
        (exam.get('exam_findings') or '') + ' ' +
        (exam.get('medical_history') or '')
    ).lower()

    # Check for severe dyspnea indicators first
    stops_feeding = bool(re.search(r'stops? feed|unable to feed|cannot feed|no feed', clinical_text))
    no_vocalizations = bool(re.search(r'no vocaliz|absent vocaliz|unable to speak|cannot speak|no speech', clinical_text))
    drowsy_confused = bool(re.search(r'drowsy|confused|lethargic|obtunded', clinical_text))

    if stops_feeding or no_vocalizations or drowsy_confused:
        return 3

    # Count moderate dyspnea indicators
    difficulty_feeding = bool(re.search(r'difficulty feed|feeding difficult|difficult.*feed|feed.*difficult|feeding difficulty', clinical_text))
    decreased_vocalization = bool(re.search(r'decreased vocaliz|reduced vocaliz|hoarse|quiet.*voice|weak cry', clinical_text))
    agitated = bool(re.search(r'agitat|restless', clinical_text))

    count = sum([difficulty_feeding, decreased_vocalization, agitated])

    if count >= 2:
        return 2
    elif count == 1:
        return 1

    return 0


def parse_wheezing(data: dict) -> int:
    """
    Parse wheezing findings from clinical text and score.
    - No wheezing: 0
    - End-expiratory wheeze only: 1
    - Expiratory wheeze only: 2
    - Inspiratory and expiratory wheeze and/or diminished breath sounds: 3
    """
    clinical_text = ''
    admission = data.get('admission', {})
    exam = data.get('exam', {})

    clinical_text = (
        (admission.get('physical_examination') or '') + ' ' +
        (exam.get('exam_findings') or '')
    ).lower()

    # Check for inspiratory AND expiratory wheeze
    inspiratory_wheeze = bool(re.search(r'inspiratory.*wheeze|wheeze.*inspiratory|inspir.*expir.*wheeze', clinical_text))
    expiratory_wheeze = bool(re.search(r'expiratory.*wheeze|wheeze.*expiratory|inspir.*expir.*wheeze', clinical_text))
    diminished_breath_sounds = bool(re.search(r'diminished|decreased air|decreased breath|reduced breath|poor air', clinical_text))

    if inspiratory_wheeze and expiratory_wheeze:
        return 3
    elif diminished_breath_sounds and (inspiratory_wheeze or expiratory_wheeze):
        return 3
    elif diminished_breath_sounds:
        return 3
    elif expiratory_wheeze:
        # Check if it's end-expiratory only
        end_expiratory_only = bool(re.search(r'end.?expiratory', clinical_text)) and not expiratory_wheeze
        if end_expiratory_only:
            return 1
        return 2
    elif bool(re.search(r'end.?expiratory', clinical_text)):
        return 1
    elif bool(re.search(r'wheeze', clinical_text)):
        # General wheeze mentioned - default to end-expiratory if not specified
        end_expiratory_only = bool(re.search(r'end.?expiratory', clinical_text))
        if end_expiratory_only:
            return 1
        return 2

    return 0


def classify_severity(total_score: int) -> str:
    """Classify severity based on total score."""
    if total_score <= 4:
        return "Low"
    elif total_score <= 8:
        return "Moderate"
    else:
        return "High"


async def calculate_respiratory_score(patient_id: str):
    """Main function to calculate Respiratory Score for Asthma."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(patient_id, manager)

        # Parse age
        age = parse_age(data)

        # Parse respiratory rate
        rr = parse_respiratory_rate(data)
        if rr is None:
            raise ValueError(f"No respiratory rate found for patient {patient_id}")

        # Calculate component scores
        rr_score = get_rr_score(rr, age)
        retraction_score = parse_retractions(data)
        dyspnea_score = parse_dyspnea(data)
        wheezing_score = parse_wheezing(data)

        # Calculate total score
        total_score = rr_score + retraction_score + dyspnea_score + wheezing_score

        # Classify severity
        severity = classify_severity(total_score)

        result = {
            "patient_id": patient_id,
            "age_years": age,
            "respiratory_rate": rr,
            "component_scores": {
                "respiratory_rate_score": rr_score,
                "retractions_score": retraction_score,
                "dyspnea_score": dyspnea_score,
                "wheezing_score": wheezing_score
            },
            "total_score": total_score,
            "severity": severity,
            "interpretation": {
                "Low": "Consider systemic corticosteroids and bronchodilator therapy. Rescore frequently. May be appropriate for discharge if scores remain low.",
                "Moderate": "Systemic corticosteroids and bronchodilator therapy. If score remains moderate after several hours, consider inpatient management.",
                "High": "Intensive bronchodilator therapy, systemic corticosteroids, and magnesium sulfate. Strongly consider ICU admission for persistent high scores."
            }.get(severity, "")
        }

        print(json.dumps(result, indent=2))
        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Respiratory Score for Asthma (Liu et al.)")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    result = asyncio.run(calculate_respiratory_score(args.patient_id))


if __name__ == "__main__":
    main()
