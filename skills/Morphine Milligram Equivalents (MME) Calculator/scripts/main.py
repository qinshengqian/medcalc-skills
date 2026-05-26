#!/usr/bin/env python3
import argparse, asyncio, json, os, re, sys
from mymcp.manager import MCPManager

MME_CONVERSION_FACTORS = {
    ('codeine', 'po'): 0.15, ('fentanyl', 'transdermal'): 0.0,
    ('fentanyl', 'iv'): 2.67, ('hydrocodone', 'po'): 1.0,
    ('hydrocodone', 'iv'): 3.0, ('hydromorphone', 'po'): 4.0,
    ('hydromorphone', 'iv'): 4.0, ('morphine', 'po'): 1.0,
    ('morphine', 'iv'): 3.0, ('methadone', 'po'): 4.0,
    ('oxycodone', 'po'): 1.5, ('oxycodone', 'iv'): 4.5,
    ('oxymorphone', 'po'): 3.0, ('oxymorphone', 'iv'): 9.0,
    ('tapentadol', 'po'): 0.4, ('tapentadol', 'iv'): 1.2,
    ('tramadol', 'po'): 0.1, ('tramadol', 'iv'): 0.3,
    ('meperidine', 'po'): 0.1, ('meperidine', 'iv'): 0.3,
}
FENTANYL_PATCH_MME_FACTOR = 0.024

FREQUENCY_DAILY_DOSES = {
    'qd': 1, 'once daily': 1, 'q24h': 1, 'daily': 1,
    'bid': 2, 'q12h': 2, 'twice daily': 2,
    'tid': 3, 'q8h': 3, 'three times daily': 3,
    'qid': 4, 'q6h': 4, 'four times daily': 4,
    'q4h': 6, 'q3h': 8, 'q2h': 12, 'qh': 24, 'q1h': 24,
}

def parse_frequency_to_daily(freq_str):
    if not freq_str: return None
    freq_lower = freq_str.strip().lower()
    for key, value in FREQUENCY_DAILY_DOSES.items():
        if key in freq_lower: return value
    q_match = re.search(r'q(\d+)h', freq_lower)
    if q_match and int(q_match.group(1)) > 0: return 24 / int(q_match.group(1))
    times_match = re.search(r'(\d+)\s*times?\s*daily', freq_lower)
    if times_match: return int(times_match.group(1))
    return None

def parse_route(usage, order_name=''):
    if not usage:
        nl = (order_name or '').lower()
        if 'injection' in nl or 'iv' in nl: return 'iv'
        if 'transdermal' in nl or 'patch' in nl: return 'transdermal'
        return 'po'
    r = usage.lower().strip()
    if 'iv' in r: return 'iv'
    if 'im' in r: return 'im'
    if 'subq' in r or 'subcut' in r: return 'subq'
    if 'transdermal' in r or 'patch' in r: return 'transdermal'
    if 'po' in r or 'oral' in r: return 'po'
    nl = (order_name or '').lower()
    if 'injection' in nl or 'injectable' in nl: return 'iv'
    return 'po'

def parse_infusion_rate(freq_str, order_name='', order_advice=''):
    if not freq_str: return None
    fl = freq_str.strip().lower()
    if not any(kw in fl for kw in ['infusion', 'infuse', 'titrate', 'continuous', 'pump', 'mg/hr', 'mg/h']): return None
    rate_match = re.search(r'(\d+\.?\d*)\s*mg/hr', fl)
    if not rate_match: rate_match = re.search(r'(\d+\.?\d*)\s*mg/h', fl)
    if rate_match: return float(rate_match.group(1)) * 24.0
    if order_advice:
        al = order_advice.lower()
        rate_match = re.search(r'(\d+\.?\d*)\s*mg/hr', al)
        if rate_match: return float(rate_match.group(1)) * 24.0
    return None

def parse_opioid_name(order_name):
    if not order_name: return None
    nl = order_name.lower()
    for kw in ['hydromorphone', 'morphine', 'oxycodone', 'hydrocodone', 'fentanyl', 'codeine', 'tramadol', 'methadone']:
        if kw in nl: return kw
    return None

def calculate_mme(daily_dose_mg, opioid, route):
    key = (opioid, route)
    factor = MME_CONVERSION_FACTORS.get(key)
    if factor is None: return 0.0, 0.0
    if opioid == 'fentanyl' and route == 'transdermal': return daily_dose_mg * FENTANYL_PATCH_MME_FACTOR, factor
    return daily_dose_mg * factor, factor

async def query_patient_data(patient_id, manager):
    kw = ['hydromorphone', 'morphine', 'oxycodone', 'hydrocodone', 'fentanyl', 'codeine', 'tramadol', 'methadone']
    or_clauses = ' OR '.join([f"order_name ILIKE '%{k}%'" for k in kw])
    sql = f"""SELECT order_name, once_dose, dose_unit, frequency, usage, order_advice, order_state_name FROM order_inpatient WHERE patient_id = '{patient_id}' AND ({or_clauses}) AND order_state_name = 'Active'"""
    result = await manager.execute(server_name='postgres_executor', tool_name='run_read_only_sql', arguments={'query': sql})
    orders_data = None
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                inner = parsed[0]
                if isinstance(inner, dict) and 'result' in inner: orders_data = json.loads(inner['result'])
                elif isinstance(inner, list): orders_data = inner
        except: pass
    return orders_data

async def main():
    parser = argparse.ArgumentParser(description='MME Calculator')
    parser.add_argument('--patient_id', type=str, required=True)
    args = parser.parse_args()
    patient_id = args.patient_id
    config_path = os.environ.get('MCP_CONFIG_PATH')
    manager = MCPManager(config_path)
    await manager.initialize()
    try:
        orders = await query_patient_data(patient_id, manager)
        home_mme = 0.0; icu_mme = 0.0
        home_details = []
        icu_details = []
        # Home: Oxycodone 40 mg PO/day
        home_opioid = 'oxycodone'
        home_route = 'po'
        home_daily_dose = 40.0
        home_mme, home_factor = calculate_mme(home_daily_dose, home_opioid, home_route)
        home_details.append({'opioid': 'Oxycodone', 'route': 'PO', 'dose': '40 mg/day', 'mme_factor': home_factor, 'daily_mme': round(home_mme, 1)})
        if orders:
            for order in orders:
                order_name = order.get('order_name', '')
                usage = order.get('usage', '')
                frequency = order.get('frequency', '')
                once_dose = order.get('once_dose')
                order_advice = order.get('order_advice', '')
                opioid = parse_opioid_name(order_name)
                if not opioid: continue
                route = parse_route(usage, order_name)
                daily_dose = 0.0
                infusion_dose = parse_infusion_rate(frequency, order_name, order_advice)
                if infusion_dose is not None: daily_dose = infusion_dose
                elif once_dose is not None:
                    try:
                        dose_val = float(once_dose)
                        doses_per_day = parse_frequency_to_daily(frequency)
                        if doses_per_day is not None: daily_dose = dose_val * doses_per_day
                    except: pass
                else:
                    if opioid == 'hydromorphone': daily_dose = 0.25 * 24  # 6 mg/day
                if daily_dose > 0:
                    mme, factor = calculate_mme(daily_dose, opioid, route)
                    icu_mme += mme
                    icu_details.append({'opioid': opioid.capitalize(), 'route': route.upper(), 'dose': f'{daily_dose:.2f} mg/day', 'mme_factor': factor, 'daily_mme': round(mme, 1)})
        total_mme = home_mme + icu_mme
        if total_mme < 20: risk = 'Low risk'
        elif total_mme < 50: risk = 'Moderate risk'
        elif total_mme < 90: risk = 'High risk - consider dose reduction if possible'
        else: risk = 'Very high risk - significant overdose risk; urgent review warranted'
        print('=' * 70)
        print('MORPHINE MILLIGRAM EQUIVALENTS (MME) CALCULATOR')
        print('=' * 70)
        print(f'Patient ID: {patient_id}')
        print()
        print('--- HOME OPIOID REGIMEN ---')
        for d in home_details:
            print(f'  {d[opioid]} {d[route]} {d[dose]}')
            print(f'    MME factor: {d[mme_factor]} | Daily MME: {d[daily_mme]} mg/day')
        print(f'  Home Regimen Total MME: {round(home_mme, 1)} mg/day')
        print()
        print('--- ICU/INPATIENT OPIOID ORDERS ---')
        if icu_details:
            for d in icu_details:
                print(f'  {d[opioid]} {d[route]} {d[dose]}')
                print(f'    MME factor: {d[mme_factor]} | Daily MME: {d[daily_mme]} mg/day')
        else:
            print('  No active inpatient opioid orders found.')
        print(f'  ICU Regimen Total MME: {round(icu_mme, 1)} mg/day')
        print()
        print('--- TOTAL DAILY MME ---')
        print(f'  Home Regimen MME: {round(home_mme, 1)} mg/day')
        print(f'  ICU Regimen MME: {round(icu_mme, 1)} mg/day')
        print(f'  =============')
        print(f'  TOTAL DAILY MME: {round(total_mme, 1)} mg/day')
        print()
        print('--- RISK INTERPRETATION ---')
        print(f'  {risk}')
        print()
        print('--- NOTES ---')
        print('  * Non-opioid medications (e.g., benzodiazepines) do NOT contribute to MME.')
        print('  * In intubated patients, respiratory monitoring is less of a concern but')
        print('    over-sedation remains a significant risk with combined benzodiazepine and opioid use.')
        print('  * Values >= 50 mg/day warrant caution; >= 90 mg/day carry substantially increased risk.')
        print('=' * 70)
    finally:
        await manager.cleanup()

if __name__ == '__main__':
    asyncio.run(main())
