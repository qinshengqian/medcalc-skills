import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


def parse_mcp_result(result):
    """Parse MCP result which may be a string containing JSON."""
    if result is None:
        return None
    if isinstance(result, dict):
        return result
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            return parsed
        except json.JSONDecodeError:
            return result
    return result


def extract_rows_from_sql_result(parsed):
    """Extract rows from SQL query result, handling various formats."""
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and 'result' in first:
            # Format: [{"sql_id": 0, "result": [...]}]
            return first['result']
        else:
            # Could be rows directly
            return parsed
    elif isinstance(parsed, dict):
        if 'result' in parsed:
            return parsed['result']
        return [parsed]
    return None


async def main():
    parser = argparse.ArgumentParser(description='Gupta Perioperative Risk for MICA Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient age from visit_inpatient
        age_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={'query': f"SELECT patient_age FROM visit_inpatient WHERE patient_id = '{patient_id}' LIMIT 1;"}
        )
        age_parsed = parse_mcp_result(age_result)
        age_rows = extract_rows_from_sql_result(age_parsed)
        age = None
        if age_rows and len(age_rows) > 0:
            row = age_rows[0]
            if isinstance(row, dict) and 'patient_age' in row:
                age = int(row['patient_age'])

        # Query ASA class and procedure from anesthesia_record
        asa_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={'query': f"SELECT asa_class_code, propose_surgery_name, intraoperative_surgical_name FROM anethesia_record WHERE patient_id = '{patient_id}' LIMIT 1;"}
        )
        asa_parsed = parse_mcp_result(asa_result)
        asa_rows = extract_rows_from_sql_result(asa_parsed)
        asa_class_code = None
        propose_surgery = None
        intraop_surgery = None
        if asa_rows and len(asa_rows) > 0:
            row = asa_rows[0]
            if isinstance(row, dict):
                asa_class_code = row.get('asa_class_code')
                propose_surgery = row.get('propose_surgery_name')
                intraop_surgery = row.get('intraoperative_surgical_name')

        # Query creatinine from laboratory_result
        cr_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={'query': f"SELECT test_result FROM laboratory_result WHERE patient_id = '{patient_id}' AND test_item_name ILIKE '%creatinine%' ORDER BY report_time DESC LIMIT 1;"}
        )
        cr_parsed = parse_mcp_result(cr_result)
        cr_rows = extract_rows_from_sql_result(cr_parsed)
        creatinine = None
        if cr_rows and len(cr_rows) > 0:
            row = cr_rows[0]
            if isinstance(row, dict) and 'test_result' in row:
                try:
                    creatinine = float(row['test_result'])
                except (ValueError, TypeError):
                    creatinine = None

        # Query functional status from admission_record
        func_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={'query': f"SELECT present_illness, past_medical_history FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1;"}
        )
        func_parsed = parse_mcp_result(func_result)
        func_rows = extract_rows_from_sql_result(func_parsed)
        present_illness = ''
        past_medical_history = ''
        if func_rows and len(func_rows) > 0:
            row = func_rows[0]
            if isinstance(row, dict):
                present_illness = row.get('present_illness', '') or ''
                past_medical_history = row.get('past_medical_history', '') or ''

    finally:
        await manager.cleanup()

    # Determine functional status
    combined_text = (present_illness + ' ' + past_medical_history).lower()
    if 'totally dependent' in combined_text or 'fully dependent' in combined_text:
        functional_status = 'Totally dependent'
    elif 'partially dependent' in combined_text or 'some dependence' in combined_text or 'assistance with adl' in combined_text:
        functional_status = 'Partially dependent'
    else:
        functional_status = 'Independent'

    # Parse ASA class (handles both Arabic digits and Roman numerals)
    asa_numeric = None
    if asa_class_code:
        asa_str = str(asa_class_code).upper().strip()
        # Try Arabic digits first
        match = re.search(r'(\d+)', asa_str)
        if match:
            asa_numeric = int(match.group(1))
        else:
            # Try Roman numerals (check longer ones first to avoid partial matches)
            roman_map = [('III', 3), ('II', 2), ('IV', 4), ('I', 1), ('V', 5)]
            for roman, val in roman_map:
                if roman in asa_str:
                    asa_numeric = val
                    break

    # Determine procedure risk
    surgery_text = ((propose_surgery or '') + ' ' + (intraop_surgery or '')).lower()
    high_risk_keywords = ['aortic', 'vascular', 'intraperitoneal', 'intrathoracic',
                          'colectomy', 'hemicolec', 'laparotomy', 'hepatectomy',
                          'gastrectomy', 'esophagectomy', 'pancreatectomy', 'nephrectomy',
                          'abdominal', 'thoracotomy', 'lobectomy', 'pneumonectomy']
    is_high_risk = any(kw in surgery_text for kw in high_risk_keywords)
    procedure_risk = 'High' if is_high_risk else 'Intermediate'

    # Calculate Gupta MICA risk points
    risk_points = 0

    # Age >= 75
    age_point = 0
    if age is not None and age >= 75:
        risk_points += 1
        age_point = 1
        age_point_reason = 'Age >= 75'
    else:
        age_point_reason = f'Age {age} < 75' if age else 'Age unknown'

    # Functional status (partially or totally dependent)
    func_point = 0
    if functional_status in ['Partially dependent', 'Totally dependent']:
        risk_points += 1
        func_point = 1
        func_point_reason = f'Functional status: {functional_status} (dependent)'
    else:
        func_point_reason = f'Functional status: {functional_status}'

    # ASA class >= III
    asa_point = 0
    if asa_numeric is not None and asa_numeric >= 3:
        risk_points += 1
        asa_point = 1
        asa_point_reason = f'ASA class {asa_numeric} >= III'
    else:
        asa_point_reason = f'ASA class {asa_numeric} < III' if asa_numeric else 'ASA class unknown'

    # Creatinine > 1.5 mg/dL
    cr_point = 0
    if creatinine is not None and creatinine > 1.5:
        risk_points += 1
        cr_point = 1
        cr_point_reason = f'Creatinine {creatinine} > 1.5 mg/dL'
    else:
        cr_point_reason = f'Creatinine {creatinine} <= 1.5 mg/dL' if creatinine else 'Creatinine unknown'

    # High-risk procedure
    proc_point = 0
    if is_high_risk:
        risk_points += 1
        proc_point = 1
        proc_point_reason = f'Procedure: {propose_surgery} (High risk - intraperitoneal/major)'
    else:
        proc_point_reason = f'Procedure: {propose_surgery} (Intermediate risk)'

    # Map risk points to estimated MICA probability
    risk_map = {
        0: 0.1,
        1: 0.3,
        2: 0.8,
        3: 1.6,
        4: 3.0,
        5: 5.0
    }
    mica_risk_pct = risk_map.get(risk_points, None)

    # Output results
    print('=' * 60)
    print('Gupta Perioperative Risk for MICA Calculator')
    print('=' * 60)
    print(f'Patient ID: {patient_id}')
    print()
    print('Input Parameters:')
    print(f'  Age: {age} years')
    print(f'  Functional Status: {functional_status}')
    print(f'  ASA Class: {asa_class_code} (numeric: {asa_numeric})')
    print(f'  Creatinine: {creatinine} mg/dL')
    print(f'  Procedure: {propose_surgery}')
    print(f'  Procedure Risk: {procedure_risk}')
    print()
    print('Risk Point Calculation:')
    print(f'  {age_point_reason}: +{age_point} points')
    print(f'  {func_point_reason}: +{func_point} points')
    print(f'  {asa_point_reason}: +{asa_point} points')
    print(f'  {cr_point_reason}: +{cr_point} points')
    print(f'  {proc_point_reason}: +{proc_point} points')
    print()
    print(f'Total Risk Points: {risk_points}')
    print(f'Estimated 30-Day MICA Risk: {mica_risk_pct}%')
    print()
    if risk_points <= 1:
        print('Interpretation: LOW RISK - Standard perioperative monitoring generally sufficient.')
    elif risk_points == 2:
        print('Interpretation: INTERMEDIATE RISK - Consider clinical context; enhanced monitoring may be considered.')
    else:
        print('Interpretation: HIGH RISK - Consider additional cardiovascular evaluation (cardiology consult, stress testing, echo). Enhanced intraoperative monitoring and postoperative telemetry recommended.')
    print('=' * 60)


if __name__ == '__main__':
    asyncio.run(main())