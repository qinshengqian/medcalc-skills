#!/usr/bin/env python3
"""
Mayo Early Screen for Discharge Planning (ESDP) Calculator

Identifies patients early in their hospital stay who may need specialized
discharge planning services based on age, Rankin disability, living status,
and self-reported walking limitation.

Reference:
Holland DE, Harris MR, Leibson CL, Pankratz VS, Krichbaum KE.
Development and validation of a screen for specialized discharge planning services.
Nursing Research. 2006;55(1):62-71.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import date

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP execute result into a list of rows.

    The MCP SQL executor typically returns:
    [{"sql_id": 0, "result": [{...row1...}, {...row2...}]}]
    """
    data = result
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return []

    if isinstance(data, dict):
        # Check if it's a single sql_id/result wrapper
        if "result" in data and "sql_id" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            return inner if isinstance(inner, list) else []
        # Try result key without sql_id
        if "result" in data:
            inner = data["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            if isinstance(inner, list):
                # Check if inner is itself a list of sql_id/result wrappers
                if len(inner) > 0 and isinstance(inner[0], dict) and "sql_id" in inner[0] and "result" in inner[0]:
                    all_rows = []
                    for item in inner:
                        rows = item["result"]
                        if isinstance(rows, str):
                            try:
                                rows = json.loads(rows)
                            except json.JSONDecodeError:
                                continue
                        if isinstance(rows, list):
                            all_rows.extend(rows)
                    return all_rows
                return inner
        return []

    if isinstance(data, list):
        # Check if it's a list of sql_id/result wrappers
        if len(data) > 0 and isinstance(data[0], dict) and "sql_id" in data[0] and "result" in data[0]:
            all_rows = []
            for item in data:
                rows = item["result"]
                if isinstance(rows, str):
                    try:
                        rows = json.loads(rows)
                    except json.JSONDecodeError:
                        continue
                if isinstance(rows, list):
                    all_rows.extend(rows)
            return all_rows
        return data

    return []


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query joining demographics, visit, and admission data
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT pi.patient_id, pi.birth_date, pi.marriage_status,
                   vi.patient_age, vi.patient_age_unit,
                   ar.chief_complaints, ar.present_illness,
                   ar.personal_history, ar.physical_examination,
                   ar.document_content, ar.past_medical_history
            FROM patient_information pi
            JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
            LEFT JOIN admission_record ar ON pi.patient_id = ar.patient_id
            WHERE pi.patient_id = '{patient_id}'
            LIMIT 5
            """
        }
    )

    await manager.cleanup()

    rows = parse_mcp_result(result)
    if not rows:
        raise ValueError(f"No data found for patient {patient_id}")

    return rows[0]


def determine_rankin_score(record: dict) -> int:
    """Determine the Modified Rankin Disability Scale score from clinical text.

    The Rankin score should reflect the patient's BASELINE (pre-morbid)
    functional status, not their current acute state. We prioritize
    explicit baseline descriptions in the HPI over physical exam findings
    that may reflect acute illness (e.g., 'chairfast' during delirium).
    """
    # Prioritize present_illness and personal_history for baseline function
    baseline_fields = [
        (record.get("present_illness") or "").lower(),
        (record.get("personal_history") or "").lower(),
    ]
    baseline_text = " ".join(baseline_fields)

    # All fields for broader search if needed
    all_fields = baseline_fields + [
        (record.get("physical_examination") or "").lower(),
        (record.get("document_content") or "").lower(),
        (record.get("past_medical_history") or "").lower(),
    ]
    combined = " ".join(all_fields)

    # Check for explicit Rankin mentions first
    rankin_match = re.search(r'rankin[^0-9]*(\d)', combined)
    if rankin_match:
        return int(rankin_match.group(1))

    # Check baseline text for explicit disability levels
    if re.search(r'severe disability|bedridden|total dependence|bedbound', baseline_text):
        return 5
    if re.search(r'moderately severe disability', baseline_text):
        return 4
    if re.search(r'moderate disability', baseline_text):
        return 3
    if re.search(r'slight disability', baseline_text):
        return 2
    if re.search(r'no significant disability|no symptoms', baseline_text):
        return 0

    # Check baseline for functional descriptions (not acute state)
    # Rankin 4: unable to walk without assistance AND/OR unable to attend to own bodily needs
    if re.search(r'unable to walk without assist|requires? hands for transfer|needs? hands for transfer|requires? assistance to (walk|ambulate)|needs? another person to (walk|ambulate)|requires? assistance for|assistance for \d+ m|needs? help with (bathing|dressing|toileting|feeding|personal care|adl)|chairfast|chair-bound|chair bound|confined to (a )?chair|bedbound|bed-bound', baseline_text):
        return 4
    # Rankin 4 compound: uses walker AND needs assistance (not independent with device)
    if re.search(r'(walker|cane|rollator)', baseline_text) and re.search(r'(assistance|help|assist)\b', baseline_text):
        return 4
    if re.search(r'needs? help with iadl|assistance for iadl|uses? a? (cane|walker|rollator)|limited walking distance|needs? help|requires? some help|unable to walk \d+ m|unable to walk \d+ meters|unable to walk \d+ meter|cannot walk \d+ m|limited.*mobility|slowed.*unsteady gait|unsteady gait|uses? walker|walking limitation|significant walking|severely? limited (?:walking|mobility|ambulation)', baseline_text):
        return 3
    if re.search(r'independent in basic adl|slow gait|unable to carry out all previous|slowed gait', baseline_text):
        return 2

    # Fall back to combined text but be cautious about acute-state terms
    # 'chairfast' in physical exam often reflects acute illness, not baseline Rankin
    if re.search(r'severe disability|bedridden|total dependence|bedbound', combined):
        return 5
    if re.search(r'moderately severe|unable to walk without assist|requires? hands for transfer|needs? hands for transfer|requires? assistance for|assistance for \d+ m|needs? help with (bathing|dressing|toileting|feeding|personal care|adl)|chairfast|chair-bound|chair bound|confined to (a )?chair', combined):
        return 4
    if re.search(r'(walker|cane|rollator)', combined) and re.search(r'(assistance|help|assist)\b', combined):
        return 4
    if re.search(r'moderate disability|uses? a? (cane|walker|rollator)|limited walking distance|unable to walk \d+ m|unable to walk \d+ meter|limited.*mobility|unsteady gait|walking limitation|significant walking|severely? limited (?:walking|mobility|ambulation)', combined):
        return 3
    if re.search(r'slight disability|slow gait|slowed gait', combined):
        return 2

    # Check for independence clues
    if re.search(r'independent without|fully independent|ambulat.*independent', baseline_text):
        return 1

    return 0


def determine_lives_alone(record: dict) -> bool:
    """Determine if the patient lives alone from clinical text."""
    fields = [
        (record.get("present_illness") or "").lower(),
        (record.get("personal_history") or "").lower(),
        (record.get("document_content") or "").lower(),
    ]
    combined = " ".join(fields)

    if re.search(r'lives? alone|living alone|lives at home alone|resides? alone', combined):
        return True
    if re.search(r'lives? with|living with|resides? with|at home with', combined):
        return False

    return False


def determine_walking_limitation(record: dict) -> bool:
    """Determine if the patient has a self-reported walking limitation."""
    fields = [
        (record.get("present_illness") or "").lower(),
        (record.get("personal_history") or "").lower(),
        (record.get("physical_examination") or "").lower(),
        (record.get("past_medical_history") or "").lower(),
        (record.get("document_content") or "").lower(),
    ]
    combined = " ".join(fields)

    if re.search(
        r'walk.*limit|limited.*walk|limited.*distance|limited.*endurance|less than \d+ m|<\d+ m'
        r'|frequent rests|assistive device|walker|cane|rollator|wheelchair'
        r'|cannot walk|unable to walk|unable to ambulate|<100'
        r'|less than a block|uses? a? (cane|walker|rollator)|limited walking'
        r'|ambulates? with|fatigued|fatigue.*walk|before rest',
        combined
    ):
        return True

    return False


def calculate_esdp(age: int, rankin_score: int, lives_alone: bool, walking_limitation: bool) -> dict:
    """Calculate the ESDP score.

    Scoring:
    - Age: <60=0, 60-69=1, 70-79=2, >=80=3
    - Rankin: 0-1=0, 2=1, 3=2, 4=3, 5=4
    - Lives alone: No=0, Yes=1
    - Walking limitation: No=0, Yes=2

    Threshold: >=10 triggers referral for specialized discharge planning.
    """
    # Age points
    if age >= 80:
        age_points = 3
    elif age >= 70:
        age_points = 2
    elif age >= 60:
        age_points = 1
    else:
        age_points = 0

    # Rankin points
    if rankin_score >= 5:
        rankin_points = 4
    elif rankin_score == 4:
        rankin_points = 3
    elif rankin_score == 3:
        rankin_points = 2
    elif rankin_score == 2:
        rankin_points = 1
    else:
        rankin_points = 0

    # Living status points
    living_points = 1 if lives_alone else 0

    # Walking limitation points
    walking_points = 2 if walking_limitation else 0

    total = age_points + rankin_points + living_points + walking_points
    referral_needed = total >= 10

    return {
        "age": age,
        "age_points": age_points,
        "rankin_score": rankin_score,
        "rankin_points": rankin_points,
        "lives_alone": lives_alone,
        "living_points": living_points,
        "walking_limitation": walking_limitation,
        "walking_points": walking_points,
        "esdp_total_score": total,
        "referral_needed": referral_needed,
        "interpretation": (
            "Refer for specialized discharge planning services"
            if referral_needed
            else "Routine discharge planning sufficient"
        ),
    }


async def main_async(patient_id: str):
    """Main async function."""
    # Fetch patient data
    record = await get_patient_data(patient_id)

    # Determine age
    age = record.get("patient_age")
    if age is not None:
        age = int(age)
    else:
        birth_date = record.get("birth_date")
        if birth_date:
            if isinstance(birth_date, str):
                birth_date = date.fromisoformat(birth_date)
            age = (date.today() - birth_date).days // 365
        else:
            raise ValueError("Cannot determine patient age")

    # Determine Rankin score
    rankin_score = determine_rankin_score(record)

    # Determine living status
    lives_alone = determine_lives_alone(record)

    # Determine walking limitation
    walking_limitation = determine_walking_limitation(record)

    # Calculate ESDP
    result = calculate_esdp(age, rankin_score, lives_alone, walking_limitation)

    # Output
    print("=" * 60)
    print("Mayo Early Screen for Discharge Planning (ESDP)")
    print("=" * 60)
    print(f"Patient ID:          {patient_id}")
    print(f"Age:                 {age} years -> {result['age_points']} points")
    print(f"Rankin Score:        {rankin_score} -> {result['rankin_points']} points")
    print(f"Lives Alone:         {'Yes' if lives_alone else 'No'} -> {result['living_points']} points")
    print(f"Walking Limitation:  {'Yes' if walking_limitation else 'No'} -> {result['walking_points']} points")
    print("-" * 60)
    print(f"ESDP Total Score:    {result['esdp_total_score']}/10")
    print(f"Interpretation:      {result['interpretation']}")
    if referral_needed := result['referral_needed']:
        print("ACTION:              REFER for specialized discharge planning services")
    else:
        print("NOTE:                Score below 10; routine discharge planning may suffice")
    print("=" * 60)

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Mayo Early Screen for Discharge Planning (ESDP) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for ESDP calculation",
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()