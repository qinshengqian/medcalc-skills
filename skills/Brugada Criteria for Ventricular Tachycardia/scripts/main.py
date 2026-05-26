#!/usr/bin/env python3
"""
Brugada Criteria for Ventricular Tachycardia Calculator

A stepwise algorithm to differentiate ventricular tachycardia (VT)
from supraventricular tachycardia (SVT) with aberrant conduction
in wide-complex tachycardias.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def query_ecg_data(patient_id: str) -> dict:
    """Query ECG examination data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    sql = f"""
    SELECT report_id, exam_type, exam_item_name, exam_findings, exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_item_name ILIKE '%心电图%'
        OR exam_item_name ILIKE '%ECG%'
        OR exam_item_name ILIKE '%electrocardiogram%'
        OR exam_item_name ILIKE '%ekg%'
        OR exam_type ILIKE '%心电图%'
        OR exam_type ILIKE '%ECG%'
        OR exam_type ILIKE '%cardiology%'
        OR exam_item_name ILIKE '%心电%')
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    await manager.cleanup()
    return result


def parse_ecg_findings(exam_findings: str, intact_report: str) -> dict:
    """Parse ECG findings text to extract Brugada criteria relevant features."""
    findings = {}
    combined_text = f"{exam_findings} {intact_report}".lower()

    # Step 1: Absence of RS complexes in all precordial leads
    # Look for explicit statements about absence of RS complexes
    if re.search(r'absence of rs complex|no rs complex|absent rs complex|without rs complex|no rs in v|no rs in all|rs complex.*absent|rs complex.*absence', combined_text):
        findings['absent_rs_all_precordial'] = True
    elif re.search(r'rs complex.*present|rs complex.*seen', combined_text):
        findings['absent_rs_all_precordial'] = False
    else:
        findings['absent_rs_all_precordial'] = None  # Unknown

    # Step 2: RS interval > 100ms
    rs_interval_match = re.search(r'rs interval[\s:]+(\d+)\s*ms', combined_text)
    if rs_interval_match:
        findings['rs_interval_ms'] = int(rs_interval_match.group(1))
    else:
        findings['rs_interval_ms'] = None  # Unknown

    # Step 3: AV dissociation
    if re.search(r'av dissociation|atrioventricular dissociation|fusion beat|capture beat', combined_text):
        findings['av_dissociation'] = True
    elif re.search(r'no av dissociation|av dissociation.*absent', combined_text):
        findings['av_dissociation'] = False
    else:
        findings['av_dissociation'] = None  # Unknown

    # Step 4: Morphology criteria
    # Precordial concordance
    if re.search(r'precordial concordance|concordant morphology|concordance|concordant qrs|concordant', combined_text):
        findings['precordial_concordance'] = True
    else:
        findings['precordial_concordance'] = False

    # QRS morphology details
    findings['qrs_morphology_details'] = combined_text

    # Heart rate - match various formats like 'heart rate: 150', 'hr 150', 'rate 150 bpm', 'tachycardia at 150 bpm'
    hr_match = re.search(r'(?:heart rate|hr|rate)[:\s]*(\d+)', combined_text)
    if not hr_match:
        hr_match = re.search(r'(?:tachycardia|rhythm) at (\d+)', combined_text)
    if hr_match:
        findings['heart_rate'] = int(hr_match.group(1))
    else:
        findings['heart_rate'] = None

    return findings


def apply_brugada_criteria(findings: dict) -> dict:
    """
    Apply the Brugada stepwise algorithm.
    
    Step 1: Absence of RS complex in all precordial leads → VT
    Step 2: RS interval > 100ms in any precordial lead → VT
    Step 3: AV dissociation / fusion beats / capture beats → VT
    Step 4: Morphology criteria in V1 and V6 for VT → VT
    If all steps negative → SVT with aberrancy
    """
    results = {
        'step1_absent_rs_precordial': None,
        'step2_rs_interval': None,
        'step3_av_dissociation': None,
        'step4_morphology': None,
        'diagnosis': None,
        'step_diagnosed': None,
        'reasoning': []
    }

    # Step 1: Absence of RS complexes in all precordial leads
    absent_rs = findings.get('absent_rs_all_precordial')
    if absent_rs is True:
        results['step1_absent_rs_precordial'] = 'POSITIVE - No RS complexes in any precordial lead'
        results['diagnosis'] = 'Ventricular Tachycardia'
        results['step_diagnosed'] = 'Step 1'
        results['reasoning'].append(
            'Step 1 POSITIVE: Absence of RS complexes in all precordial leads '
            'definitively indicates ventricular tachycardia per Brugada criteria.'
        )
        return results
    elif absent_rs is False:
        results['step1_absent_rs_precordial'] = 'NEGATIVE - RS complexes present in precordial leads'
        results['reasoning'].append(
            'Step 1 NEGATIVE: At least one RS complex identified in precordial leads.'
        )
    else:
        results['step1_absent_rs_precordial'] = 'INCONCLUSIVE - RS complex presence could not be determined from ECG report'
        results['reasoning'].append(
            'Step 1 INCONCLUSIVE: Cannot determine RS complex presence from available data.'
        )

    # Step 2: RS interval > 100ms
    rs_interval = findings.get('rs_interval_ms')
    if rs_interval is not None:
        if rs_interval > 100:
            results['step2_rs_interval'] = f'POSITIVE - RS interval = {rs_interval}ms (> 100ms)'
            results['diagnosis'] = 'Ventricular Tachycardia'
            results['step_diagnosed'] = 'Step 2'
            results['reasoning'].append(
                f'Step 2 POSITIVE: RS interval of {rs_interval}ms exceeds 100ms threshold, '
                'indicating ventricular tachycardia.'
            )
            return results
        else:
            results['step2_rs_interval'] = f'NEGATIVE - RS interval = {rs_interval}ms (≤ 100ms)'
            results['reasoning'].append(
                f'Step 2 NEGATIVE: RS interval of {rs_interval}ms does not exceed 100ms.'
            )
    else:
        results['step2_rs_interval'] = 'INCONCLUSIVE - RS interval not reported'
        results['reasoning'].append(
            'Step 2 INCONCLUSIVE: RS interval not available from ECG data.'
        )

    # Step 3: AV dissociation
    av_dissoc = findings.get('av_dissociation')
    if av_dissoc is True:
        results['step3_av_dissociation'] = 'POSITIVE - AV dissociation / fusion / capture beats present'
        results['diagnosis'] = 'Ventricular Tachycardia'
        results['step_diagnosed'] = 'Step 3'
        results['reasoning'].append(
            'Step 3 POSITIVE: AV dissociation (or fusion/capture beats) present, '
            'confirming ventricular tachycardia.'
        )
        return results
    elif av_dissoc is False:
        results['step3_av_dissociation'] = 'NEGATIVE - No AV dissociation detected'
        results['reasoning'].append(
            'Step 3 NEGATIVE: No evidence of AV dissociation or fusion/capture beats.'
        )
    else:
        results['step3_av_dissociation'] = 'INCONCLUSIVE - AV dissociation not assessed'
        results['reasoning'].append(
            'Step 3 INCONCLUSIVE: AV dissociation cannot be determined from available ECG data.'
        )

    # Step 4: Morphology criteria
    # Precordial concordance is a strong indicator for VT (all QRS deflections same direction in V1-V6)
    concordance = findings.get('precordial_concordance', False)
    if concordance:
        results['step4_morphology'] = 'POSITIVE - Precordial concordance present (VT morphology criteria met)'
        results['diagnosis'] = 'Ventricular Tachycardia'
        results['step_diagnosed'] = 'Step 4'
        results['reasoning'].append(
            'Step 4 POSITIVE: Precordial concordance (all QRS complexes in V1-V6 deflected '
            'in the same direction) strongly suggests ventricular tachycardia.'
        )
        return results
    else:
        results['step4_morphology'] = 'NEGATIVE - Morphology criteria for VT not met'
        results['reasoning'].append(
            'Step 4 NEGATIVE: Morphology criteria for VT not satisfied.'
        )

    # If all steps are negative, diagnosis is SVT with aberrancy
    # But if some steps were inconclusive, we need to note that
    all_negative = all(
        r is not None and 'NEGATIVE' in str(r)
        for r in [
            results['step1_absent_rs_precordial'],
            results['step2_rs_interval'],
            results['step3_av_dissociation'],
            results['step4_morphology']
        ]
        if r is not None
    )

    if all_negative:
        results['diagnosis'] = 'SVT with Aberrancy'
        results['step_diagnosed'] = 'All steps negative'
        results['reasoning'].append(
            'All four Brugada criteria steps are negative. '
            'The rhythm is most consistent with SVT with aberrant conduction.'
        )
    else:
        results['diagnosis'] = 'Inconclusive - Insufficient ECG data for definitive determination'
        results['step_diagnosed'] = 'N/A'
        results['reasoning'].append(
            'Some Brugada criteria steps could not be assessed from available data. '
            'Clinical correlation and expert ECG interpretation recommended.'
        )

    return results


async def main(patient_id: str):
    """Main function to run Brugada Criteria assessment."""
    print(f"=" * 60)
    print(f"Brugada Criteria for Ventricular Tachycardia")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 60)

    # Query ECG data
    print("\n[1] Querying ECG data from EHR...")
    ecg_result = await query_ecg_data(patient_id)

    # Parse the result - handle various MCP response formats
    ecg_data = ecg_result
    if isinstance(ecg_result, str):
        try:
            ecg_data = json.loads(ecg_result)
        except json.JSONDecodeError:
            ecg_data = ecg_result

    # Extract rows from result
    rows = None

    def extract_rows(data):
        """Recursively extract row data from nested MCP result structures."""
        if isinstance(data, list):
            # Check if it's the MCP wrapper format [{sql_id, result: [...]}]
            if len(data) > 0 and isinstance(data[0], dict):
                if 'result' in data[0]:
                    inner = data[0]['result']
                    if isinstance(inner, str):
                        try:
                            inner = json.loads(inner)
                        except json.JSONDecodeError:
                            pass
                    if isinstance(inner, list):
                        return inner
                    return extract_rows(inner)
                # Could be actual row data
                elif any(k in data[0] for k in ['report_id', 'exam_findings', 'exam_type']):
                    return data
            return data
        elif isinstance(data, dict):
            if 'result' in data:
                inner = data['result']
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except json.JSONDecodeError:
                        pass
                return extract_rows(inner)
        return None

    rows = extract_rows(ecg_data)

    # Debug: if rows found but keys don't match expected, try to normalize
    if rows and isinstance(rows, list) and len(rows) > 0 and isinstance(rows[0], dict):
        # Check if the row has alternative key formats (e.g., uppercase or different naming)
        sample = rows[0]
        if 'exam_findings' not in sample and 'examFindings' not in sample:
            # Try to find keys case-insensitively
            normalized = {}
            for k, v in sample.items():
                normalized[k.lower().replace(' ', '_')] = v
            if 'exam_findings' in normalized or 'report_id' in normalized:
                rows = [{k.lower().replace(' ', '_'): v for k, v in row.items()} for row in rows]

    if not rows:
        print("ERROR: No ECG data found for this patient.")
        print(f"DEBUG: Raw result type: {type(ecg_result)}")
        print(f"DEBUG: Raw result (first 1000 chars): {str(ecg_result)[:1000]}")
        return

    # Find the ECG report (not echocardiogram)
    ecg_report = None
    for row in rows:
        if isinstance(row, dict):
            exam_type = str(row.get('exam_type', '') or '').lower()
            exam_item = str(row.get('exam_item_name', '') or '').lower()
            if 'ecg' in exam_type or 'ecg' in exam_item or '心电图' in exam_type or '心电图' in exam_item:
                ecg_report = row
                break

    if not ecg_report:
        # Use first available report
        ecg_report = rows[0] if rows else None

    if not ecg_report:
        print("ERROR: No suitable ECG report found.")
        return

    exam_findings = str(ecg_report.get('exam_findings', '') or '')
    intact_report = str(ecg_report.get('intact_exam_report', '') or '')
    exam_conclusion = str(ecg_report.get('exam_conclusion', '') or '')

    print(f"\n[2] ECG Report Found:")
    print(f"   Type: {ecg_report.get('exam_type', 'N/A')}")
    print(f"   Item: {ecg_report.get('exam_item_name', 'N/A')}")
    print(f"   Findings: {exam_findings}")
    print(f"   Conclusion: {exam_conclusion}")

    # Parse ECG findings for Brugada criteria
    print("\n[3] Parsing ECG findings for Brugada criteria...")
    parsed = parse_ecg_findings(exam_findings, intact_report)
    print(f"   Parsed findings: {json.dumps(parsed, indent=2)}")

    # Apply Brugada criteria
    print("\n[4] Applying Brugada Stepwise Algorithm...")
    results = apply_brugada_criteria(parsed)

    # Display results
    print(f"\n{'=' * 60}")
    print(f"BRUGADA CRITERIA RESULTS")
    print(f"{'=' * 60}")

    not_assessed = 'NOT ASSESSED - Algorithm terminated at earlier step'

    print(f"\nStep 1 - Absence of RS complexes in all precordial leads:")
    step1_val = results['step1_absent_rs_precordial'] or not_assessed
    print(f"   {step1_val}")

    print(f"\nStep 2 - RS interval > 100ms in any precordial lead:")
    step2_val = results['step2_rs_interval'] or not_assessed
    print(f"   {step2_val}")

    print(f"\nStep 3 - AV dissociation / fusion beats / capture beats:")
    step3_val = results['step3_av_dissociation'] or not_assessed
    print(f"   {step3_val}")

    print(f"\nStep 4 - Morphology criteria (V1 and V6) for VT:")
    step4_val = results['step4_morphology'] or not_assessed
    print(f"   {step4_val}")

    print(f"\n{'=' * 60}")
    print(f"DIAGNOSIS: {results['diagnosis']}")
    print(f"Diagnosed at: {results['step_diagnosed']}")
    print(f"{'=' * 60}")

    print(f"\nReasoning:")
    for i, reason in enumerate(results['reasoning'], 1):
        print(f"   {i}. {reason}")

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Brugada Criteria for Ventricular Tachycardia Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data lookup"
    )
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
