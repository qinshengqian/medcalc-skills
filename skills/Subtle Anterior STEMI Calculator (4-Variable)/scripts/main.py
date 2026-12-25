#!/usr/bin/env python3
"""
Subtle Anterior STEMI Calculator (4-Variable)
Differentiates normal variant ST elevation (benign early repolarization)
from subtle anterior STEMI (LAD occlusion).

Formula: Score = (0.052 * QTc) - (0.151 * QRS_V2) - (0.268 * R_V4) + (1.062 * STE60_V3)
Score >= 18.2: Likely anterior STEMI (LAD occlusion)
Score < 18.2: Likely benign early repolarization

Reference: Driver BE, Khalil A, Henry T, et al. J Electrocardiol. 2017;50(5):561-569.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def extract_ecg_values(text):
    """Extract QTc, QRS V2, R V4, and STE60 V3 values from ECG report text."""
    values = {}

    # Extract QTc (e.g., "QTc 420 ms", "QTc: 420 ms", "QTc ~440 ms", "QTc (Bazett) 430 ms")
    qtc_match = re.search(r'QTc\s*(?:\([^)]*\))?\s*(?:=|:)?\s*~?\s*(\d+(?:\.\d+)?)\s*ms', text, re.IGNORECASE)
    if qtc_match:
        values['QTc'] = float(qtc_match.group(1))

    # Extract QRS amplitude in V2
    # Pattern 1: "QRS V2 12 mm", "QRS amplitude V2 12 mm" (V2 before value, no 'in')
    qrs_v2_match = re.search(r'QRS\s*(?:amplitude)?\s*V2\s*(?:=|:)?\s*~?\s*(\d+(?:\.\d+)?)\s*mm', text, re.IGNORECASE)
    if qrs_v2_match:
        values['QRSV2'] = float(qrs_v2_match.group(1))
    else:
        # Pattern 2: "QRS amplitude ~8 mm in V2" (value before 'in V2')
        qrs_v2_match2 = re.search(r'QRS\s+amplitude\s*~?\s*(\d+(?:\.\d+)?)\s*mm\s+in\s*V2', text, re.IGNORECASE)
        if qrs_v2_match2:
            values['QRSV2'] = float(qrs_v2_match2.group(1))
        else:
            # Pattern 3: "QRS amplitude in V2 ~20 mm" or "QRS amplitude in V2 is 5 mm" (value after 'in V2')
            qrs_v2_match3a = re.search(r'QRS\s+amplitude\s+in\s*V2\s*(?:=|:)?\s*(?:is\s+)?~?\s*(\d+(?:\.\d+)?)\s*mm', text, re.IGNORECASE)
            if qrs_v2_match3a:
                values['QRSV2'] = float(qrs_v2_match3a.group(1))
            else:
                # Pattern 4: "QRSV2 12 mm"
                qrs_v2_match3b = re.search(r'QRSV2\s*(?:=|:)?\s*~?\s*(\d+(?:\.\d+)?)\s*mm', text, re.IGNORECASE)
                if qrs_v2_match3b:
                    values['QRSV2'] = float(qrs_v2_match3b.group(1))

    # Extract R-wave amplitude in V4
    # Pattern 1: "R-wave amplitude V4 14 mm", "R in V4 14 mm" (V4 before value, no 'in')
    r_v4_match = re.search(r'R[- ]?wave\s*(?:amplitude)?\s*V4\s*(?:=|:)?\s*~?\s*(\d+(?:\.\d+)?)\s*mm', text, re.IGNORECASE)
    if r_v4_match:
        values['RAV4'] = float(r_v4_match.group(1))
    else:
        # Pattern 2: "R-wave amplitude ~6 mm in V4" (value before 'in V4')
        r_v4_match2 = re.search(r'R[- ]?wave\s+amplitude\s*~?\s*(\d+(?:\.\d+)?)\s*mm\s+in\s*V4', text, re.IGNORECASE)
        if r_v4_match2:
            values['RAV4'] = float(r_v4_match2.group(1))
        else:
            # Pattern 3: "R-wave amplitude in V4 ~3 mm" or "R-wave amplitude in V4 is 6 mm" (value after 'in V4')
            r_v4_match3a = re.search(r'R[- ]?wave\s+amplitude\s+in\s*V4\s*(?:=|:)?\s*(?:is\s+)?~?\s*(\d+(?:\.\d+)?)\s*mm', text, re.IGNORECASE)
            if r_v4_match3a:
                values['RAV4'] = float(r_v4_match3a.group(1))
            else:
                # Pattern 4: "RAV4 14 mm"
                r_v4_match3b = re.search(r'RAV4\s*(?:=|:)?\s*~?\s*(\d+(?:\.\d+)?)\s*mm', text, re.IGNORECASE)
                if r_v4_match3b:
                    values['RAV4'] = float(r_v4_match3b.group(1))

    # Extract STE60 V3 - pattern: "0.8 mm measured 60 ms after the J point"
    # Also handles: "approximately 2.0 mm elevation measured 60 ms after the J point in V3"
    ste60_match = re.search(r'(\d+(?:\.\d+)?)\s*mm\s+(?:elevation\s+)?(?:measured|at)\s+60\s*ms', text, re.IGNORECASE)
    if ste60_match:
        values['STE60V3'] = float(ste60_match.group(1))
    else:
        # Alternative: "maximal ~2.5 mm at 60 ms after the J-point in V3"
        ste60_match2 = re.search(
            r'(?:maximal|max|approximately|about|~)\s*~?\s*(\d+(?:\.\d+)?)\s*mm\s+at\s+60\s*ms',
            text, re.IGNORECASE
        )
        if ste60_match2:
            values['STE60V3'] = float(ste60_match2.group(1))
        else:
            # Alternative: "ST elevation at 60 ms after the J point in V3 0.5 mm" (value after V3)
            ste60_match3 = re.search(
                r'ST\s+elevation\s+at\s+60\s*ms.*?(?:V3|v3)\s*~?\s*(\d+(?:\.\d+)?)\s*mm',
                text, re.IGNORECASE
            )
            if ste60_match3:
                values['STE60V3'] = float(ste60_match3.group(1))
            else:
                # Alternative: generic STE60 pattern
                ste60_match5 = re.search(r'STE\s*60\s*(?:=|:)?\s*(\d+(?:\.\d+)?)', text, re.IGNORECASE)
                if ste60_match5:
                    values['STE60V3'] = float(ste60_match5.group(1))

    return values


def get_clinical_estimates(patient_info):
    """Estimate missing ECG values based on patient demographics and clinical context."""
    age = patient_info.get('age', 70)
    gender = patient_info.get('gender', 'Male')
    has_htn = patient_info.get('has_htn', False)
    lvef = patient_info.get('lvef', None)

    # Base estimates for elderly male
    qrsv2_estimate = 18.0  # mm, moderate for elderly male with possible LVH
    rav4_estimate = 14.0   # mm, moderate for elderly male

    # Adjust for hypertension (tends to increase QRS amplitude due to LVH)
    if has_htn:
        qrsv2_estimate = 20.0  # Higher QRS amplitude with LVH
        rav4_estimate = 15.0   # Slightly higher R-wave with LVH

    # Adjust for reduced LVEF (may reduce voltages)
    if lvef is not None and lvef < 50:
        qrsv2_estimate -= 2.0
        rav4_estimate -= 1.0

    return qrsv2_estimate, rav4_estimate


def calculate_score(qtc, qrsv2, rav4, ste60v3):
    """Calculate the 4-variable Subtle Anterior STEMI score."""
    score = (0.052 * qtc) - (0.151 * qrsv2) - (0.268 * rav4) + (1.062 * ste60v3)

    if score >= 18.2:
        interpretation = "Likely anterior STEMI (LAD occlusion) — cath lab activation should be considered"
        action = "Cath lab activation appropriate; at minimum, very frequent serial ECGs and echocardiography"
    else:
        interpretation = "Likely benign early repolarization — but proceed with caution if STEMI is clinically suspected"
        action = "Proceed with caution if STEMI otherwise suspected; do not let a negative result dissuade clinical judgment"

    return {
        'score': round(score, 4),
        'cutoff': 18.2,
        'interpretation': interpretation,
        'action': action,
        'inputs': {
            'QTc (ms)': qtc,
            'QRS amplitude V2 (mm)': qrsv2,
            'R-wave amplitude V4 (mm)': rav4,
            'STE60 V3 (mm)': ste60v3
        },
        'calculation_detail': f"(0.052 x {qtc}) - (0.151 x {qrsv2}) - (0.268 x {rav4}) + (1.062 x {ste60v3}) = {score:.4f}"
    }


def parse_mcp_result(result):
    """Parse MCP SQL result following the pattern: [{"sql_id": 0, "result": [{...}]}]"""
    if result is None:
        return None
    try:
        if isinstance(result, str):
            parsed = json.loads(result)
        else:
            parsed = result
        if isinstance(parsed, list) and len(parsed) > 0:
            inner = parsed[0]
            if isinstance(inner, dict) and 'result' in inner:
                records = inner['result']
                if isinstance(records, list) and len(records) > 0:
                    return records[0]
            elif isinstance(inner, dict):
                return inner
    except (json.JSONDecodeError, TypeError, KeyError, IndexError):
        pass
    return None


def parse_mcp_result_list(result):
    """Parse MCP SQL result and return all records as a list."""
    if result is None:
        return []
    try:
        if isinstance(result, str):
            parsed = json.loads(result)
        else:
            parsed = result
        if isinstance(parsed, list) and len(parsed) > 0:
            inner = parsed[0]
            if isinstance(inner, dict) and 'result' in inner:
                records = inner['result']
                if isinstance(records, list):
                    return records
    except (json.JSONDecodeError, TypeError, KeyError, IndexError):
        pass
    return []


def run_sensitivity_analysis(qtc, qrsv2_range, rav4_range, ste60v3_range):
    """Run sensitivity analysis across plausible ranges of QRSV2, RAV4, and STE60V3."""
    results = []
    for qrsv2 in qrsv2_range:
        for rav4 in rav4_range:
            for ste60v3 in ste60v3_range:
                score = (0.052 * qtc) - (0.151 * qrsv2) - (0.268 * rav4) + (1.062 * ste60v3)
                results.append({
                    'QRSV2': qrsv2,
                    'RAV4': rav4,
                    'STE60V3': ste60v3,
                    'score': round(score, 2),
                    'above_cutoff': score >= 18.2
                })
    return results


async def main(patient_id):
    """Main function to calculate 4-Variable Subtle Anterior STEMI score."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query ECG data from examination_report
    ecg_query = """
    SELECT exam_findings, intact_exam_report, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_type ILIKE '%ECG%' OR exam_type ILIKE '%electrocardiogram%'
           OR exam_item_name ILIKE '%ECG%' OR exam_item_name ILIKE '%electrocardiogram%'
           OR exam_item_name ILIKE '%心电%')
    ORDER BY exam_time DESC NULLS LAST
    LIMIT 5
    """.format(patient_id=patient_id)

    ecg_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": ecg_query}
    )

    ecg_records = parse_mcp_result_list(ecg_result)

    # Also query admission_record for additional ECG data
    admission_query = """
    SELECT accessory_examination, special_examination, past_medical_history, physical_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    ORDER BY admission_time DESC NULLS LAST
    LIMIT 1
    """.format(patient_id=patient_id)

    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admission_query}
    )

    admission_data = parse_mcp_result(admission_result)

    # Query echo data for LVEF
    echo_query = """
    SELECT exam_findings, intact_exam_report, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_type ILIKE '%echo%' OR exam_item_name ILIKE '%echo%'
           OR exam_item_name ILIKE '%cardio%' OR exam_type ILIKE '%cardio%')
    ORDER BY exam_time DESC NULLS LAST
    LIMIT 3
    """.format(patient_id=patient_id)

    echo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": echo_query}
    )

    echo_data = parse_mcp_result(echo_result)

    # Query patient demographics
    patient_query = """
    SELECT p.gender, p.birth_date, v.patient_age, v.patient_age_unit
    FROM patient_information p
    LEFT JOIN visit_inpatient v ON p.patient_id = v.patient_id
    WHERE p.patient_id = '{patient_id}'
    LIMIT 1
    """.format(patient_id=patient_id)

    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": patient_query}
    )

    patient_data = parse_mcp_result(patient_result)

    if not ecg_records and not admission_data:
        print(f"ERROR: No ECG data found for patient {patient_id}")
        await manager.cleanup()
        sys.exit(1)

    # Collect all text fields to search for ECG values
    all_text = ""
    if ecg_records:
        for rec in ecg_records:
            for field in ['exam_findings', 'intact_exam_report', 'exam_conclusion']:
                val = rec.get(field, '') or ''
                all_text += val + " "
    if admission_data:
        for field in ['accessory_examination', 'special_examination']:
            val = admission_data.get(field, '') or ''
            all_text += val + " "

    print(f"Patient ID: {patient_id}")
    # Show the most detailed ECG findings
    best_ecg_findings = 'N/A'
    if ecg_records:
        for rec in ecg_records:
            findings = rec.get('exam_findings', '') or ''
            if len(findings) > len(best_ecg_findings):
                best_ecg_findings = findings
    print(f"ECG Findings: {best_ecg_findings}")

    # Extract ECG values
    values = extract_ecg_values(all_text)
    print(f"\nExtracted ECG Values:")

    required_params = ['QTc', 'QRSV2', 'RAV4', 'STE60V3']
    missing = [p for p in required_params if p not in values]

    for param in required_params:
        if param in values:
            unit = 'ms' if param == 'QTc' else 'mm'
            print(f"  {param}: {values[param]} {unit}")
        else:
            print(f"  {param}: NOT FOUND in ECG report")

    # Build patient info for clinical estimates
    patient_info = {
        'age': 70,
        'gender': 'Male',
        'has_htn': False,
        'lvef': None
    }
    if patient_data:
        patient_info['gender'] = patient_data.get('gender', 'Male')
        patient_info['age'] = patient_data.get('patient_age', 70) or 70
    # Check for hypertension in past medical history
    if admission_data and admission_data.get('past_medical_history', ''):
        pmh = admission_data['past_medical_history'].lower()
        if 'hypertension' in pmh or 'htn' in pmh or '高血压' in pmh:
            patient_info['has_htn'] = True
    # Check for LVEF in echo data
    if echo_data:
        echo_text = (echo_data.get('exam_findings', '') or '') + ' ' + (echo_data.get('intact_exam_report', '') or '')
        lvef_match = re.search(r'LVEF\s*~?\s*(\d+(?:\.\d+)?)', echo_text, re.IGNORECASE)
        if lvef_match:
            patient_info['lvef'] = float(lvef_match.group(1))
    # Also check admission accessory examination for LVEF
    if patient_info['lvef'] is None and admission_data:
        acc_text = admission_data.get('accessory_examination', '') or ''
        lvef_match2 = re.search(r'LVEF\s*~?\s*(\d+(?:\.\d+)?)', acc_text, re.IGNORECASE)
        if lvef_match2:
            patient_info['lvef'] = float(lvef_match2.group(1))
    # Also check for hypertension in accessory examination
    if admission_data:
        acc_text = admission_data.get('accessory_examination', '') or ''
        pmh_text = admission_data.get('past_medical_history', '') or ''
        combined = acc_text.lower() + ' ' + pmh_text.lower()
        if 'hypertension' in combined or 'htn' in combined or '高血压' in combined:
            patient_info['has_htn'] = True

    # Handle missing values with clinical estimates
    used_estimates = False
    if 'QRSV2' not in values or 'RAV4' not in values:
        used_estimates = True
        qrsv2_est, rav4_est = get_clinical_estimates(patient_info)
        if 'QRSV2' not in values:
            values['QRSV2'] = qrsv2_est
        if 'RAV4' not in values:
            values['RAV4'] = rav4_est

    # Handle missing STE60V3 - estimate from ST elevation data if available
    ste60_estimated = False
    if 'STE60V3' not in values:
        used_estimates = True
        ste60_estimated = True
        # Try multiple patterns to extract ST elevation value
        ste_proxy = None

        # Pattern A: Number appears BEFORE lead name - "1.0 mm ST elevation in V3", "~1.0 mm STE in V3"
        ste_proxy_match_before = re.search(
            r'~?\s*(\d+(?:\.\d+)?)\s*mm\s+(?:ST[- ]?segment\s*)?(?:elevation|STE).*?(?:V[2-4])',
            all_text, re.IGNORECASE
        )
        if ste_proxy_match_before:
            ste_proxy = float(ste_proxy_match_before.group(1))
        else:
            # Pattern B: Number appears AFTER lead name - "ST elevation in V3 of 1.0 mm", "V3: 1.0 mm STE"
            ste_proxy_match_after = re.search(
                r'(?:ST[- ]?segment\s*)?(?:elevation|STE).*?(?:V[2-4]).*?~?\s*(\d+(?:\.\d+)?)\s*mm',
                all_text, re.IGNORECASE
            )
            # Only use this if the captured number is plausibly an STE value (< 5 mm)
            if ste_proxy_match_after:
                candidate = float(ste_proxy_match_after.group(1))
                if candidate <= 5.0:
                    ste_proxy = candidate

        if ste_proxy is not None:
            # Use J-point STE directly as estimate for STE60V3
            # Note: STE60V3 is measured at 60ms after J-point; without precise measurement,
            # J-point STE is used as the best available proxy (conservative middle-ground)
            values['STE60V3'] = round(ste_proxy, 1)
        else:
            # Default conservative estimate: 1.0 mm (mild ST elevation typical for this presentation)
            values['STE60V3'] = 1.0
        print(f"\n  Warning: STE60V3 was ESTIMATED at {values['STE60V3']} mm (not directly measured)")
        print(f"     Note: STE60V3 (at 60ms after J-point) was not in the ECG report.")
        print(f"     J-point ST elevation was used as the best available proxy.")
        print(f"     True STE60V3 may differ - sensitivity analysis will follow.")

    # Check if QTc is missing
    if 'QTc' not in values:
        used_estimates = True
        values['QTc'] = 440.0  # Default estimate
        print(f"\n  Warning: QTc was ESTIMATED at {values['QTc']} ms (not directly measured)")

    # Calculate score with best estimates
    result = calculate_score(
        qtc=values['QTc'],
        qrsv2=values['QRSV2'],
        rav4=values['RAV4'],
        ste60v3=values['STE60V3']
    )

    print(f"\n{'='*60}")
    print(f"Subtle Anterior STEMI Calculator (4-Variable) Results")
    print(f"{'='*60}")
    print(f"Inputs:")
    # Track which parameters were estimated
    estimated_keys = set()
    if 'QTc' in missing:
        estimated_keys.add('QTc (ms)')
    if 'QRSV2' in missing:
        estimated_keys.add('QRS amplitude V2 (mm)')
    if 'RAV4' in missing:
        estimated_keys.add('R-wave amplitude V4 (mm)')
    if 'STE60V3' in missing:
        estimated_keys.add('STE60 V3 (mm)')

    for key, val in result['inputs'].items():
        source = "(ESTIMATED)" if key in estimated_keys else "(MEASURED)"
        print(f"  {key}: {val} {source}")

    if used_estimates:
        print(f"\n  ESTIMATED VALUES USED:")
        if 'QRSV2' in missing:
            print(f"  QRS amplitude in V2 was not in the ECG report.")
            print(f"  Estimated at {values['QRSV2']:.1f} mm based on: {patient_info['age']}yo {patient_info['gender']}, HTN={'Yes' if patient_info['has_htn'] else 'No'}, LVEF={patient_info.get('lvef', 'N/A')}")
        if 'RAV4' in missing:
            print(f"  R-wave amplitude in V4 was not in the ECG report.")
            print(f"  Estimated at {values['RAV4']:.1f} mm based on: {patient_info['age']}yo {patient_info['gender']}, HTN={'Yes' if patient_info['has_htn'] else 'No'}, LVEF={patient_info.get('lvef', 'N/A')}")

    print(f"\nCalculation: {result['calculation_detail']}")
    print(f"Score: {result['score']}")
    print(f"Cutoff: {result['cutoff']}")
    diff = result['score'] - result['cutoff']
    print(f"Difference from cutoff: {diff:.2f}")
    print(f"\nInterpretation: {result['interpretation']}")
    print(f"\nRecommended Action: {result['action']}")

    if -2 <= diff <= 2:
        print(f"\n  WARNING: Score is very close to the cutoff ({abs(diff):.2f} points away).")
        print(f"  In borderline cases, clinical context should heavily influence decision-making.")
        print(f"  Consider serial ECGs, echocardiography, and trending troponins.")

    # Sensitivity analysis when estimates were used
    if used_estimates:
        print(f"\n{'='*60}")
        print(f"SENSITIVITY ANALYSIS (for estimated parameters)")
        print(f"{'='*60}")
        print(f"Since one or more parameters were estimated, we test a range of plausible values:")

        # Define plausible ranges
        # QRSV2: typical range 10-30 mm
        qrsv2_range = [10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30]
        # RAV4: typical range 8-22 mm
        rav4_range = [8, 10, 12, 14, 16, 18, 20, 22]
        # STE60V3: when estimated from J-point STE, test range from 0.5x to 1.5x
        # (STE60 can be less than, equal to, or greater than J-point STE depending on morphology)
        if ste60_estimated:
            j_point_ste = values['STE60V3']
            ste60v3_range = [round(j_point_ste * 0.5, 1), round(j_point_ste * 0.75, 1),
                             j_point_ste, round(j_point_ste * 1.25, 1), round(j_point_ste * 1.5, 1)]
        else:
            ste60v3_range = [values['STE60V3']]

        # If a parameter was measured, fix it to the measured value
        if 'QRSV2' not in missing:
            qrsv2_range = [values['QRSV2']]
        if 'RAV4' not in missing:
            rav4_range = [values['RAV4']]

        sensitivity_results = run_sensitivity_analysis(
            values['QTc'], qrsv2_range, rav4_range, ste60v3_range
        )

        # Find range of scores
        scores = [r['score'] for r in sensitivity_results]
        min_score = min(scores)
        max_score = max(scores)
        n_above = sum(1 for r in sensitivity_results if r['above_cutoff'])
        n_total = len(sensitivity_results)

        print(f"\nQTc = {values['QTc']} ms (measured)")
        if 'QRSV2' in missing:
            print(f"QRSV2 range tested: {min(qrsv2_range)}-{max(qrsv2_range)} mm")
        else:
            print(f"QRSV2 = {values['QRSV2']} mm (measured)")
        if 'RAV4' in missing:
            print(f"RAV4 range tested: {min(rav4_range)}-{max(rav4_range)} mm")
        else:
            print(f"RAV4 = {values['RAV4']} mm (measured)")
        if ste60_estimated:
            print(f"STE60V3 range tested: {min(ste60v3_range)}-{max(ste60v3_range)} mm (estimated from J-point STE)")
        else:
            print(f"STE60V3 = {values['STE60V3']} mm (measured)")

        print(f"\nScore range across all combinations: {min_score:.2f} to {max_score:.2f}")
        print(f"Combinations above cutoff (18.2): {n_above}/{n_total} ({100*n_above/n_total:.0f}%)")

        if n_above == n_total:
            print(f"\n-> All plausible combinations yield score ABOVE cutoff -> Likely LAD occlusion regardless")
        elif n_above == 0:
            print(f"\n-> All plausible combinations yield score BELOW cutoff -> Likely benign early repolarization")
        else:
            print(f"\n-> MIXED RESULTS: Some combinations suggest LAD occlusion, others benign early repolarization")
            print(f"  This means the result depends heavily on the actual estimated values.")
            print(f"  STRONGLY RECOMMEND: Obtain precise ECG waveform measurements before deciding.")

            # Show which combinations are above/below
            print(f"\n  Detailed breakdown (score >= 18.2 = LAD occlusion):")
            for r in sensitivity_results:
                marker = "*** ABOVE ***" if r['above_cutoff'] else "    below   "
                parts = []
                if 'QRSV2' in missing:
                    parts.append(f"QRSV2={r['QRSV2']:4.0f}")
                if 'RAV4' in missing:
                    parts.append(f"RAV4={r['RAV4']:4.0f}")
                if ste60_estimated:
                    parts.append(f"STE60V3={r['STE60V3']:4.1f}")
                params_str = ", ".join(parts)
                print(f"    {params_str} -> Score={r['score']:6.2f} {marker}")

    print(f"\n{'='*60}")

    # Output JSON result for programmatic use
    json_output = {
        "patient_id": patient_id,
        "inputs": result['inputs'],
        "estimated_params": missing,
        "patient_info": patient_info,
        "score": result['score'],
        "cutoff": result['cutoff'],
        "interpretation": result['interpretation'],
        "action": result['action']
    }
    if used_estimates:
        json_output["sensitivity"] = {
            "min_score": min_score,
            "max_score": max_score,
            "n_above_cutoff": n_above,
            "n_total": n_total
        }
    print()
    print("JSON_RESULT:", json.dumps(json_output))

    await manager.cleanup()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Subtle Anterior STEMI Calculator (4-Variable)')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
