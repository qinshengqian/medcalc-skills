import argparse
import asyncio
import os
import json
from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse the SQL result from MCP executor, handling various formats."""
    if isinstance(raw_result, str):
        data = json.loads(raw_result)
    else:
        data = raw_result
    if isinstance(data, list) and len(data) > 0:
        result = data[0].get('result', data[0])
    else:
        result = data
    # If result is a string (e.g. 'Query executed successfully. No results returned.'), return None
    if isinstance(result, str):
        return None
    return result


async def main():
    parser = argparse.ArgumentParser(description='Cockcroft-Gault Creatinine Clearance Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    parser.add_argument('--age', type=int, default=None, help='Patient age in years (overrides birth_date calculation if provided)')
    parser.add_argument('--weight', type=float, default=None, help='Patient weight in kg (if not found in EHR)')
    parser.add_argument('--creatinine', type=float, default=None, help='Serum creatinine in mg/dL (overrides EHR value if provided, e.g. baseline creatinine)')
    args = parser.parse_args()

    patient_id = args.patient_id

    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()

    # 1. Get patient demographics (gender, birth_date)
    demo_result = await manager.execute(
        server_name='postgres_executor',
        tool_name='run_read_only_sql',
        arguments={
            'query': f"SELECT patient_id, gender, birth_date FROM patient_information WHERE patient_id = '{patient_id}'"
        }
    )

    demo_rows = parse_sql_result(demo_result)
    gender = None
    birth_date = None
    if demo_rows:
        gender = demo_rows[0].get('gender')
        birth_date = demo_rows[0].get('birth_date')

    # Fallback: try visit_inpatient for gender and age
    if not gender:
        visit_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT gender, patient_age FROM visit_inpatient WHERE patient_id = '{patient_id}' LIMIT 1"
            }
        )
        visit_rows = parse_sql_result(visit_result)
        if visit_rows:
            gender = visit_rows[0].get('gender')
            if args.age is None and visit_rows[0].get('patient_age'):
                args.age = int(visit_rows[0]['patient_age'])

    # Determine age: use --age argument if provided, otherwise calculate from birth_date
    age = args.age
    if age is None and birth_date:
        from datetime import datetime, date
        if isinstance(birth_date, str):
            birth_date = datetime.strptime(birth_date, '%Y-%m-%d').date()
        today = date.today()
        age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))

    # 2. Get weight: check vital_signs first, then anethesia_record
    weight_kg = None
    if args.weight is not None:
        weight_kg = args.weight
    else:
        # Try vital_signs
        weight_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT weight FROM vital_signs WHERE patient_id = '{patient_id}' AND weight IS NOT NULL ORDER BY measure_time DESC LIMIT 1"
            }
        )
        weight_rows = parse_sql_result(weight_result)
        if weight_rows and weight_rows[0].get('weight'):
            weight_str = str(weight_rows[0]['weight'])
            weight_kg = float(weight_str.replace('kg', '').replace('KG', '').replace('Kg', '').strip())
        else:
            # Try anethesia_record
            weight_result2 = await manager.execute(
                server_name='postgres_executor',
                tool_name='run_read_only_sql',
                arguments={
                    'query': f"SELECT weight FROM anethesia_record WHERE patient_id = '{patient_id}' AND weight IS NOT NULL LIMIT 1"
                }
            )
            weight_rows2 = parse_sql_result(weight_result2)
            if weight_rows2 and weight_rows2[0].get('weight'):
                weight_str = str(weight_rows2[0]['weight'])
                weight_kg = float(weight_str.replace('kg', '').replace('KG', '').replace('Kg', '').strip())

    # 3. Get creatinine: use --creatinine argument if provided, otherwise from laboratory_result
    if args.creatinine is not None:
        creatinine_mg_dL = args.creatinine
        cr_source = 'provided (baseline/specified)'
    else:
        cr_result = await manager.execute(
            server_name='postgres_executor',
            tool_name='run_read_only_sql',
            arguments={
                'query': f"SELECT test_item_name, test_result, unit, report_time FROM laboratory_result WHERE patient_id = '{patient_id}' AND test_item_name ILIKE '%creatinine%' AND test_item_name NOT ILIKE '%urine%' AND test_item_name NOT ILIKE '%clearance%' AND test_item_name NOT ILIKE '%ratio%' ORDER BY report_time DESC NULLS LAST LIMIT 1"
            }
        )

        cr_rows = parse_sql_result(cr_result)
        if not cr_rows:
            print('ERROR: No serum creatinine found in laboratory results and none provided via --creatinine argument.')
            await manager.cleanup()
            return

        creatinine_mg_dL = float(cr_rows[0]['test_result'])
        cr_unit = cr_rows[0].get('unit', '')

        # If creatinine is in µmol/L, convert to mg/dL (divide by 88.4)
        if cr_unit and 'umol' in cr_unit.lower():
            creatinine_mg_dL = creatinine_mg_dL / 88.4

        cr_source = 'EHR (most recent)'

    # 4. Validate required inputs
    if age is None:
        print('WARNING: Age not provided and birth date not available in EHR. Calculation requires age.')
        print('Use --age argument to provide patient age.')
        await manager.cleanup()
        return

    if weight_kg is None:
        # Cannot calculate without weight - show partial results
        print('=' * 60)
        print('Cockcroft-Gault Creatinine Clearance')
        print('=' * 60)
        print(f'Patient ID:        {patient_id}')
        print(f'Age:               {age} years')
        print(f'Gender:            {gender}')
        print(f'Serum Creatinine:  {creatinine_mg_dL:.2f} mg/dL ({cr_source})')
        print(f'Weight:            MISSING')
        print('-' * 60)
        print('WARNING: Weight not found in EHR and not provided via --weight argument.')
        print('The Cockcroft-Gault equation requires body weight.')
        print(f'Formula: CrCl = [(140 - {age}) x Weight(kg)] / [72 x {creatinine_mg_dL:.2f}]')
        if gender and gender.lower() in ['female', 'f']:
            print(f'  = [{140 - age} x Weight(kg)] / {72 * creatinine_mg_dL:.2f} x 0.85')
        else:
            print(f'  = [{140 - age} x Weight(kg)] / {72 * creatinine_mg_dL:.2f}')
        print('Use --weight argument to provide patient weight in kg.')
        print('=' * 60)
        await manager.cleanup()
        return

    # 5. Cockcroft-Gault calculation
    # CrCl = [(140 - Age) x Weight(kg)] / [72 x Scr(mg/dL)]
    # If female, multiply by 0.85
    crcl = ((140 - age) * weight_kg) / (72 * creatinine_mg_dL)

    is_female = gender and gender.lower() in ['female', 'f']
    if is_female:
        crcl = crcl * 0.85

    crcl = round(crcl, 1)

    # 6. Output results
    print('=' * 60)
    print('Cockcroft-Gault Creatinine Clearance')
    print('=' * 60)
    print(f'Patient ID:        {patient_id}')
    print(f'Age:               {age} years')
    print(f'Gender:            {gender}')
    print(f'Weight:            {weight_kg} kg')
    print(f'Serum Creatinine:  {creatinine_mg_dL:.2f} mg/dL ({cr_source})')
    print('-' * 60)
    print(f'CrCl:              {crcl} mL/min')
    print('=' * 60)

    # Interpretation
    if crcl >= 90:
        stage = 'Normal renal function (CKD Stage 0)'
    elif crcl >= 60:
        stage = 'Mildly decreased (CKD Stage 2)'
    elif crcl >= 30:
        stage = 'Moderately decreased (CKD Stage 3)'
    elif crcl >= 15:
        stage = 'Severely decreased (CKD Stage 4)'
    else:
        stage = 'Kidney failure (CKD Stage 5)'

    print(f'Interpretation:    {stage}')
    print()
    print('Note: Use this CrCl for renal dosing adjustments of')
    print('medications such as TMP-SMX, amphotericin B, etc.')
    print('=' * 60)

    await manager.cleanup()


if __name__ == '__main__':
    asyncio.run(main())
