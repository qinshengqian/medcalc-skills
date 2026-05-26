#!/usr/bin/env python3
"""
ProVent 14 Score Calculator

Calculates the ProVent 14 Score for prolonged mechanical ventilation,
which predicts 1-year mortality risk in patients requiring ≥14 days
of mechanical ventilation.

Uses 5 clinical variables measured on day 14 of mechanical ventilation:
1. Age (≥60 years = 1 point)
2. Platelet count (<150 ×10³/uL = 1 point)
3. Vasopressor use (= 1 point)
4. Renal replacement therapy / dialysis (= 1 point)
5. Trauma admission (= 1 point)

References:
- Carson SS et al., Crit Care Med 2012;40(4):1171-1176
- Hough CL et al., Crit Care Med 2015;43(11):2339-2345
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient demographics, labs, orders, and admission records
        query = f"""
        SELECT jsonb_build_object(
          'patient', (
            SELECT row_to_json(pi)
            FROM (
              SELECT p.patient_id, p.patient_name, p.gender, p.birth_date
            ) pi
          ),
          'labs', (
            SELECT jsonb_agg(row_to_json(lr))
            FROM (
              SELECT l.patient_id, l.visit_id, l.report_id, l.report_item_id,
                     l.test_item_name, l.test_result, l.unit, l.report_time,
                     l.normal_low, l.normal_high, l.abnormal_flag, l.comment
              FROM laboratory_result l
              WHERE l.patient_id = '{patient_id}'
              ORDER BY l.report_time DESC
            ) lr
          ),
          'admissions', (
            SELECT jsonb_agg(row_to_json(ar))
            FROM (
              SELECT a.patient_id, a.visit_id, a.admission_time,
                     a.chief_complaints, a.present_illness, a.past_medical_history,
                     a.admission_diagnosis, a.initial_diagnosis, a.document_content
              FROM admission_record a
              WHERE a.patient_id = '{patient_id}'
              ORDER BY a.record_time DESC
            ) ar
          ),
          'orders', (
            SELECT jsonb_agg(row_to_json(oi))
            FROM (
              SELECT o.patient_id, o.visit_id, o.order_name, o.order_class,
                     o.order_type, o.drug_flag, o.order_begin_time,
                     o.order_end_time, o.order_state_name, o.frequency,
                     o.usage, o.procedure_name
              FROM order_inpatient o
              WHERE o.patient_id = '{patient_id}'
              ORDER BY o.submit_time DESC NULLS LAST
            ) oi
          ),
          'visits', (
            SELECT jsonb_agg(row_to_json(vi))
            FROM (
              SELECT v.patient_id, v.visit_id, v.patient_age,
                     v.patient_age_unit, v.admission_time
              FROM visit_inpatient v
              WHERE v.patient_id = '{patient_id}'
              ORDER BY v.admission_time DESC
            ) vi
          )
        )
        FROM patient_information p
        WHERE p.patient_id = '{patient_id}';
        """

        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query}
        )

        # Parse the result from MCPManager
        parsed_result = result

        # Step 1: Parse outer JSON if string
        if isinstance(result, str):
            try:
                parsed_result = json.loads(result)
            except (json.JSONDecodeError, TypeError):
                return {}

        # Step 2: Navigate to jsonb_build_object
        try:
            if isinstance(parsed_result, list) and len(parsed_result) > 0:
                first = parsed_result[0]
                if isinstance(first, dict) and 'result' in first:
                    inner_result = first['result']
                    if isinstance(inner_result, list) and len(inner_result) > 0:
                        inner_first = inner_result[0]
                        if isinstance(inner_first, dict) and 'jsonb_build_object' in inner_first:
                            obj = inner_first['jsonb_build_object']
                            if isinstance(obj, str):
                                try:
                                    return json.loads(obj)
                                except (json.JSONDecodeError, TypeError):
                                    return {}
                            return obj
        except (KeyError, IndexError, TypeError) as e:
            print(f"Error parsing result: {e}")
            return {}

        return {}

    finally:
        await manager.cleanup()


def extract_age(data: dict) -> int:
    """Extract patient age from EHR data.

    Tries birth_date first, then falls back to parsing age from
    admission fields (present_illness, chief_complaints, document_content, etc.).
    """
    patient = data.get('patient', {})
    birth_date = patient.get('birth_date')

    if birth_date:
        if isinstance(birth_date, str):
            birth_date = datetime.fromisoformat(birth_date).date()
        admissions = data.get('admissions', [])
        if admissions:
            admission_time = admissions[0].get('admission_time')
            if admission_time:
                if isinstance(admission_time, str):
                    admission_time = datetime.fromisoformat(admission_time).date()
                age = (admission_time - birth_date).days // 365
                return age
        # Fallback: use current date
        age = (datetime.now().date() - birth_date).days // 365
        return age

    # Fallback: check visit_inpatient for patient_age
    visits = data.get('visits', [])
    for visit in visits:
        patient_age = visit.get('patient_age')
        if patient_age is not None:
            try:
                return int(patient_age)
            except (ValueError, TypeError):
                continue

    # Fallback: parse age from multiple admission fields
    admissions = data.get('admissions', [])
    for adm in admissions:
        fields_to_check = [
            adm.get('present_illness', '') or '',
            adm.get('chief_complaints', '') or '',
            adm.get('document_content', '') or '',
            adm.get('past_medical_history', '') or '',
            adm.get('admission_diagnosis', '') or '',
            adm.get('initial_diagnosis', '') or '',
        ]
        for field in fields_to_check:
            age_match = re.search(r'(\d+)-year-old', field)
            if age_match:
                return int(age_match.group(1))

    return None


def extract_platelet_count_day14(data: dict) -> float:
    """Extract platelet count on day 14 of mechanical ventilation.

    Looks for platelet count lab results, prioritizing those with
    'Day 14' in the comment or the latest available platelet count.
    """
    labs = data.get('labs', [])

    # First, look for platelet count with 'Day 14' or 'ICU day 14' comment
    for lab in labs:
        test_name = (lab.get('test_item_name', '') or '').lower()
        comment = (lab.get('comment', '') or '').lower()
        if 'platelet' in test_name and ('day 14' in comment or 'icu day 14' in comment):
            try:
                return float(lab.get('test_result', 0))
            except (ValueError, TypeError):
                continue

    # Fallback: get the most recent platelet count
    for lab in labs:
        test_name = (lab.get('test_item_name', '') or '').lower()
        if 'platelet' in test_name:
            try:
                return float(lab.get('test_result', 0))
            except (ValueError, TypeError):
                continue

    return None


def _get_day14_date(data: dict):
    """Calculate the date of day 14 of mechanical ventilation based on admission time."""
    admissions = data.get('admissions', [])
    if admissions:
        admission_time = admissions[0].get('admission_time')
        if admission_time:
            if isinstance(admission_time, str):
                admission_time = datetime.fromisoformat(admission_time)
            # Day 14 = admission + 13 days (day 1 is admission day)
            return admission_time + __import__('datetime').timedelta(days=13)
    # Fallback: use visits
    visits = data.get('visits', [])
    if visits:
        admission_time = visits[0].get('admission_time')
        if admission_time:
            if isinstance(admission_time, str):
                admission_time = datetime.fromisoformat(admission_time)
            return admission_time + __import__('datetime').timedelta(days=13)
    return None


def extract_vasopressor_use(data: dict) -> bool:
    """Determine if the patient is on vasopressors on day 14 of mechanical ventilation.

    Searches inpatient orders for vasopressor medications.
    Checks whether the vasopressor order is active specifically on day 14.
    Also recognizes 'Discontinue [vasopressor]' orders as evidence that
    the vasopressor has been stopped.
    """
    vasopressor_keywords = [
        'norepinephrine', 'vasopressin', 'epinephrine', 'phenylephrine',
        'dopamine', 'dobutamine', 'levophed', 'neosynephrine',
        'vasopressor', 'pressors'
    ]

    day14 = _get_day14_date(data)

    orders = data.get('orders', [])

    # First pass: collect which vasopressors have been discontinued
    discontinued_vasopressors = set()
    for order in orders:
        order_name = (order.get('order_name', '') or '').lower()
        # Detect discontinuation orders (e.g., 'Discontinue norepinephrine')
        if order_name.startswith('discontinue') or order_name.startswith('d/c') or order_name.startswith('dc '):
            for keyword in vasopressor_keywords:
                if keyword in order_name:
                    discontinued_vasopressors.add(keyword)

    # Second pass: check for active vasopressor orders that haven't been discontinued
    for order in orders:
        order_name = (order.get('order_name', '') or '').lower()
        order_advice = (order.get('procedure_name', '') or '').lower()

        # Skip discontinuation orders themselves
        if order_name.startswith('discontinue') or order_name.startswith('d/c') or order_name.startswith('dc '):
            continue

        # Check if order is cancelled/discontinued
        state = (order.get('order_state_name', '') or '').lower()
        if state in ['cancelled', 'discontinued'] or 'discontinu' in state:
            continue

        for keyword in vasopressor_keywords:
            if keyword in order_name or keyword in order_advice:
                # Check if this vasopressor has been discontinued via a separate order
                if keyword in discontinued_vasopressors:
                    continue

                # If we can determine day 14, check if vasopressor was active on that day
                if day14 is not None:
                    begin_time = order.get('order_begin_time')
                    end_time = order.get('order_end_time')
                    if begin_time:
                        if isinstance(begin_time, str):
                            begin_time = datetime.fromisoformat(begin_time)
                        # Order started after day 14 - not active on day 14
                        if begin_time > day14:
                            continue
                    if end_time:
                        if isinstance(end_time, str):
                            end_time = datetime.fromisoformat(end_time)
                        # Order ended before day 14 - not active on day 14
                        if end_time < day14:
                            continue
                return True

    return False


def extract_dialysis_requirement(data: dict) -> bool:
    """Determine if the patient is receiving renal replacement therapy on day 14.

    Searches inpatient orders for dialysis-related procedures.
    Checks whether dialysis is active specifically on day 14 of ventilation.
    Also recognizes 'Discontinue [dialysis]' orders as evidence that
    dialysis has been stopped.
    """
    dialysis_keywords = [
        'dialysis', 'hemodialysis', 'cvvh', 'crrt', 'continuous renal',
        'renal replacement', 'hemofiltration', 'ultrafiltration'
    ]

    day14 = _get_day14_date(data)

    orders = data.get('orders', [])

    # First pass: collect which dialysis modalities have been discontinued
    discontinued_dialysis = set()
    for order in orders:
        order_name = (order.get('order_name', '') or '').lower()
        # Detect discontinuation orders (e.g., 'Discontinue CVVH')
        if order_name.startswith('discontinue') or order_name.startswith('d/c') or order_name.startswith('dc '):
            for keyword in dialysis_keywords:
                if keyword in order_name:
                    discontinued_dialysis.add(keyword)

    # Second pass: check for active dialysis orders that haven't been discontinued
    for order in orders:
        order_name = (order.get('order_name', '') or '').lower()
        procedure_name = (order.get('procedure_name', '') or '').lower()

        # Skip discontinuation orders themselves
        if order_name.startswith('discontinue') or order_name.startswith('d/c') or order_name.startswith('dc '):
            continue

        # Check if order is cancelled/discontinued
        state = (order.get('order_state_name', '') or '').lower()
        if state in ['cancelled', 'discontinued'] or 'discontinu' in state:
            continue

        for keyword in dialysis_keywords:
            if keyword in order_name or keyword in procedure_name:
                # Check if this dialysis modality has been discontinued via a separate order
                if keyword in discontinued_dialysis:
                    continue

                # If we can determine day 14, check if dialysis was active on that day
                if day14 is not None:
                    begin_time = order.get('order_begin_time')
                    end_time = order.get('order_end_time')
                    if begin_time:
                        if isinstance(begin_time, str):
                            begin_time = datetime.fromisoformat(begin_time)
                        if begin_time > day14:
                            continue
                    if end_time:
                        if isinstance(end_time, str):
                            end_time = datetime.fromisoformat(end_time)
                        if end_time < day14:
                            continue
                return True

    return False


def extract_trauma_admission(data: dict) -> bool:
    """Determine if the patient was admitted for trauma.

    Checks admission records for trauma-related diagnoses or history.
    Handles negation context (e.g., 'no history of trauma' → NOT trauma).
    Excludes medical 'injury' terms (e.g., 'acute kidney injury', 'liver injury').
    """
    # Medical injury terms that should NOT be considered trauma
    medical_injury_exclusions = [
        'kidney injury', 'renal injury', 'liver injury', 'hepatic injury',
        'lung injury', 'pulmonary injury', 'cardiac injury', 'myocardial injury',
        'brain injury', 'spinal cord injury', 'acute injury',
        'acute kidney injury', 'aki', 'brain injury',
    ]

    trauma_keywords = [
        'trauma', 'fracture', 'motor vehicle',
        'mvc', 'assault', 'gunshot', 'stab', 'penetrating'
    ]

    # Use 'injury' only with trauma-specific qualifiers
    trauma_injury_prefixes = [
        'traumatic injury', 'blunt injury', 'penetrating injury',
        'multiple injury', 'severe injury'
    ]

    # Negation patterns that indicate the patient does NOT have trauma
    negation_patterns = [
        r'no\s+(history\s+of\s+)?(\w+\s+)*trauma',
        r'no\s+(history\s+of\s+)?(\w+\s+)*injury',
        r'denies\s+(\w+\s+)*trauma',
        r'denies\s+(\w+\s+)*injury',
        r'without\s+(\w+\s+)*trauma',
        r'negative\s+for\s+(\w+\s+)*trauma',
    ]

    admissions = data.get('admissions', [])
    for adm in admissions:
        positive_fields = [
            adm.get('chief_complaints', '') or '',
            adm.get('present_illness', '') or '',
            adm.get('admission_diagnosis', '') or '',
            adm.get('initial_diagnosis', '') or '',
        ]

        all_fields = [
            adm.get('chief_complaints', '') or '',
            adm.get('present_illness', '') or '',
            adm.get('admission_diagnosis', '') or '',
            adm.get('initial_diagnosis', '') or '',
            adm.get('past_medical_history', '') or '',
            adm.get('document_content', '') or ''
        ]

        has_negation = False
        for field in all_fields:
            field_lower = field.lower()
            for pattern in negation_patterns:
                if re.search(pattern, field_lower):
                    has_negation = True
                    break
            if has_negation:
                break

        for field in positive_fields:
            field_lower = field.lower()
            # Check for standalone trauma keywords
            for keyword in trauma_keywords:
                if keyword in field_lower:
                    keyword_idx = field_lower.find(keyword)
                    preceding_text = field_lower[max(0, keyword_idx - 30):keyword_idx]
                    negation_words = ['no ', 'not ', 'denies ', 'without ', 'negative ']
                    if any(neg in preceding_text for neg in negation_words):
                        continue
                    return True
            # Check for trauma-specific injury compounds
            for keyword in trauma_injury_prefixes:
                if keyword in field_lower:
                    return True
            # Check for 'injury' only if not a medical injury
            if 'injury' in field_lower:
                # Find all occurrences of 'injury'
                start = 0
                while True:
                    idx = field_lower.find('injury', start)
                    if idx == -1:
                        break
                    # Get surrounding context
                    context_start = max(0, idx - 40)
                    context_end = min(len(field_lower), idx + 20)
                    context = field_lower[context_start:context_end]
                    # Check if this is a medical injury
                    is_medical = False
                    for med_term in medical_injury_exclusions:
                        if med_term in context:
                            is_medical = True
                            break
                    if not is_medical:
                        # Check for negation
                        preceding_text = field_lower[max(0, idx - 30):idx]
                        negation_words = ['no ', 'not ', 'denies ', 'without ', 'negative ']
                        if not any(neg in preceding_text for neg in negation_words):
                            return True
                    start = idx + 6

    return False


def calculate_provent14_score(
    age: int,
    platelet_count: float,
    on_vasopressors: bool,
    requiring_dialysis: bool,
    trauma_admission: bool
) -> dict:
    """Calculate the ProVent 14 Score.

    Returns a dictionary with the total score, individual component points,
    and the estimated 1-year mortality risk.
    """
    score = 0
    components = {}

    # 1. Age ≥60 years → 1 point
    age_point = 1 if age >= 60 else 0
    components['age'] = {
        'value': age,
        'points': age_point,
        'criterion': 'Age ≥60 years'
    }
    score += age_point

    # 2. Platelet count <150 ×10³/uL → 1 point
    platelet_point = 1 if platelet_count < 150 else 0
    components['platelet_count'] = {
        'value': platelet_count,
        'points': platelet_point,
        'criterion': 'Platelet count <150 ×10³/uL'
    }
    score += platelet_point

    # 3. Vasopressor use → 1 point
    vasopressor_point = 1 if on_vasopressors else 0
    components['vasopressor_use'] = {
        'value': on_vasopressors,
        'points': vasopressor_point,
        'criterion': 'On vasopressors'
    }
    score += vasopressor_point

    # 4. Renal replacement therapy → 1 point
    dialysis_point = 1 if requiring_dialysis else 0
    components['dialysis'] = {
        'value': requiring_dialysis,
        'points': dialysis_point,
        'criterion': 'Requiring dialysis'
    }
    score += dialysis_point

    # 5. Trauma admission → 1 point
    trauma_point = 1 if trauma_admission else 0
    components['trauma_admission'] = {
        'value': trauma_admission,
        'points': trauma_point,
        'criterion': 'Admitted for trauma'
    }
    score += trauma_point

    # Map score to 1-year mortality risk
    mortality_map = {
        0: '~15%',
        1: '~35%',
        2: '~56%',
        3: '~81%',
        4: '>90%',
        5: '>90%'
    }
    mortality_risk = mortality_map.get(score, 'Unknown')

    return {
        'provent14_score': score,
        'components': components,
        'one_year_mortality_risk': mortality_risk
    }


async def main_async(patient_id: str):
    """Main async function to calculate ProVent 14 Score for a patient."""
    data = await fetch_patient_data(patient_id)

    if not data:
        print(f"Error: No data found for patient_id '{patient_id}'")
        return

    # Extract variables
    age = extract_age(data)
    platelet_count = extract_platelet_count_day14(data)
    on_vasopressors = extract_vasopressor_use(data)
    requiring_dialysis = extract_dialysis_requirement(data)
    trauma_admission = extract_trauma_admission(data)

    # Validate required variables
    if age is None:
        print("Error: Could not determine patient age from EHR data")
        return
    if platelet_count is None:
        print("Error: Could not find platelet count in lab results")
        return

    # Calculate score
    result = calculate_provent14_score(
        age=age,
        platelet_count=platelet_count,
        on_vasopressors=on_vasopressors,
        requiring_dialysis=requiring_dialysis,
        trauma_admission=trauma_admission
    )

    # Print results
    print("=" * 60)
    print("ProVent 14 Score for Prolonged Mechanical Ventilation")
    print("=" * 60)
    print()
    print(f"Patient ID: {patient_id}")
    print()
    print("Scoring Components:")
    print("-" * 40)
    for component, details in result['components'].items():
        value_str = details['value']
        if isinstance(details['value'], bool):
            value_str = 'Yes' if details['value'] else 'No'
        elif component == 'platelet_count':
            value_str = f"{details['value']} ×10³/uL"
        elif component == 'age':
            value_str = f"{details['value']} years"
        print(f"  {component}: {value_str} → {details['points']} point(s) ({details['criterion']})")
    print("-" * 40)
    print(f"  Total ProVent 14 Score: {result['provent14_score']}")
    print()
    print(f"Estimated 1-Year Mortality Risk: {result['one_year_mortality_risk']}")
    print()
    print("Interpretation:")
    if result['provent14_score'] <= 1:
        print("  Lower risk category. Favorable prognosis relative to")
        print("  other prolonged MV patients. Continue current management")
        print("  and reassess ventilator liberation readiness regularly.")
    elif result['provent14_score'] == 2:
        print("  Intermediate risk category. Significant 1-year mortality.")
        print("  Consider goals-of-care discussion and tracheostomy for")
        print("  prolonged ventilator management if not already performed.")
    else:
        print("  High risk category. Very high 1-year mortality risk.")
        print("  Strongly recommend goals-of-care discussion with patient")
        print("  and family. Consider whether ongoing aggressive support")
        print("  aligns with patient values and preferences.")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description='Calculate ProVent 14 Score for prolonged mechanical ventilation'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID in the EHR database'
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == '__main__':
    main()
