#!/usr/bin/env python3
"""
Surgery in Asymptomatic Aortic Stenosis - Clinical Assessment

Evaluates ACC/AHA guideline criteria for AVR in severe AS patients
who are asymptomatic or have equivocal symptoms.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


async def execute_sql(manager, query):
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                return parsed[0].get("result", parsed)
            return parsed
        except json.JSONDecodeError:
            return result
    return result


def extract_number(text):
    """Extract first numeric value from text."""
    if text is None:
        return None
    match = re.search(r'[\d]+\.?[\d]*', str(text))
    if match:
        return float(match.group())
    return None


def parse_echo_findings(findings_text):
    """Parse key echo parameters from findings text."""
    data = {}
    if not findings_text:
        return data

    text = findings_text

    # Peak jet velocity - look for 'peak jet velocity' specifically, exclude LVOT
    m = re.search(r'peak jet velocity\s*[~≈]?\s*([\d.]+)\s*m/s', text, re.IGNORECASE)
    if m:
        data['peak_jet_velocity'] = float(m.group(1))
    if 'peak_jet_velocity' not in data:
        # Fallback: 'Aortic valve: peak ... velocity' pattern
        m = re.search(r'[Aa]ortic valve[^\n]*?peak[^\n]*?velocity\s*[~≈]?\s*([\d.]+)\s*m/s', text, re.IGNORECASE)
        if m:
            data['peak_jet_velocity'] = float(m.group(1))
    if 'peak_jet_velocity' not in data:
        # Last resort: 'peak velocity' NOT preceded by LVOT
        m = re.search(r'peak(?!.*LVOT)[^\n]*?velocity\s*[~≈]?\s*([\d.]+)\s*m/s', text, re.IGNORECASE)
        if m:
            data['peak_jet_velocity'] = float(m.group(1))

    # Mean gradient - use [^\d] to avoid matching wrong numbers
    m = re.search(r'mean[^\n]*?gradient[^\d]*([\d.]+)\s*mmHg', text, re.IGNORECASE)
    if m:
        data['mean_gradient'] = float(m.group(1))

    # AVA
    m = re.search(r'aortic valve area[^\d]*?([\d.]+)\s*cm[²2]', text, re.IGNORECASE)
    if m:
        data['ava'] = float(m.group(1))

    # LVEF - multiple patterns
    m = re.search(r'LVEF\s*[~≈≈]?\s*([\d.]+)\s*%', text, re.IGNORECASE)
    if m:
        data['lvef'] = float(m.group(1))
    if 'lvef' not in data:
        m = re.search(r'ejection fraction[^\d]*?([\d.]+)\s*%', text, re.IGNORECASE)
        if m:
            data['lvef'] = float(m.group(1))
    if 'lvef' not in data:
        m = re.search(r'EF[^\d]*?([\d.]+)\s*%', text, re.IGNORECASE)
        if m:
            data['lvef'] = float(m.group(1))

    # LVEDD
    m = re.search(r'[Ee]nd-diastolic dimension\s*[~≈]?\s*([\d.]+)\s*mm', text)
    if m:
        data['lvedd'] = float(m.group(1))
    # Also try LVEDD label
    if 'lvedd' not in data:
        m = re.search(r'LVEDD\s*[~≈]?\s*([\d.]+)\s*mm', text, re.IGNORECASE)
        if m:
            data['lvedd'] = float(m.group(1))

    # LVESD
    m = re.search(r'[Ee]nd-systolic dimension\s*[~≈]?\s*([\d.]+)\s*mm', text)
    if m:
        data['lvesd'] = float(m.group(1))
    if 'lvesd' not in data:
        m = re.search(r'LVESD\s*[~≈]?\s*([\d.]+)\s*mm', text, re.IGNORECASE)
        if m:
            data['lvesd'] = float(m.group(1))

    # TR velocity (for pulmonary HTN)
    m = re.search(r'TR[^\n]*?[Vv]max[^\n]*?([\d.]+)\s*m/s', text, re.IGNORECASE)
    if m:
        data['tr_velocity'] = float(m.group(1))
    if 'tr_velocity' not in data:
        m = re.search(r'tricuspid regurgit[^\n]*?velocity[^\d]*?([\d.]+)\s*m/s', text, re.IGNORECASE)
        if m:
            data['tr_velocity'] = float(m.group(1))

    # RVSP - handle tilde and 'estimated' prefix
    m = re.search(r'RVSP\s*[~≈]?\s*([\d.]+)\s*mmHg', text, re.IGNORECASE)
    if m:
        data['rvsp'] = float(m.group(1))
    if 'rvsp' not in data:
        m = re.search(r'right ventricular systolic pressure[^\d]*?([\d.]+)\s*mmHg', text, re.IGNORECASE)
        if m:
            data['rvsp'] = float(m.group(1))

    # RA pressure
    m = re.search(r'right atrial pressure[^\d]*?([\d.]+)\s*mmHg', text, re.IGNORECASE)
    if m:
        data['ra_pressure'] = float(m.group(1))
    if 'ra_pressure' not in data:
        m = re.search(r'RA\s*(?:pressure)?[^\d]*?([\d.]+)\s*mmHg', text, re.IGNORECASE)
        if m:
            data['ra_pressure'] = float(m.group(1))

    # LV wall thickness
    m = re.search(r'(?:septal|posterior|wall)\s*thickness[^\d]*?([\d.]+)\s*mm', text, re.IGNORECASE)
    if m:
        data['wall_thickness'] = float(m.group(1))

    # Stroke volume
    m = re.search(r'stroke volume[^\d]*?([\d.]+)\s*mL', text, re.IGNORECASE)
    if m:
        data['stroke_volume'] = float(m.group(1))

    # Cardiac output
    m = re.search(r'cardiac output[^\d]*?([\d.]+)\s*L/min', text, re.IGNORECASE)
    if m:
        data['cardiac_output'] = float(m.group(1))

    # Heart rate
    m = re.search(r'[Hh]eart rate[^\d]*?([\d.]+)\s*bpm', text)
    if m:
        data['heart_rate'] = float(m.group(1))

    # LVOT diameter
    m = re.search(r'LVOT[^)]*diameter[^)]*([\d.]+)\s*cm', text, re.IGNORECASE)
    if m:
        data['lvot_diameter'] = float(m.group(1))

    # LVOT VTI
    m = re.search(r'LVOT VTI[^)]*([\d.]+)\s*cm', text, re.IGNORECASE)
    if m:
        data['lvot_vti'] = float(m.group(1))

    # AV VTI
    m = re.search(r'aortic valve VTI[^)]*([\d.]+)\s*cm', text, re.IGNORECASE)
    if m:
        data['av_vti'] = float(m.group(1))

    # Peak LVOT velocity
    m = re.search(r'peak LVOT velocity[^)]*([\d.]+)\s*m/s', text, re.IGNORECASE)
    if m:
        data['peak_lvot_velocity'] = float(m.group(1))

    return data


def calculate_ef(lvedd_mm, lvesd_mm):
    """Calculate EF using Teichholz method."""
    lvedd = lvedd_mm / 10.0  # Convert to cm
    lvesd = lvesd_mm / 10.0
    edv = 7.0 / (2.4 + lvedd) * lvedd**3
    esv = 7.0 / (2.4 + lvesd) * lvesd**3
    ef = (edv - esv) / edv * 100
    return round(ef, 1)


def calculate_sv_index(sv_ml, height_cm, weight_kg):
    """Calculate stroke volume index."""
    bsa = 0.007184 * (height_cm ** 0.725) * (weight_kg ** 0.425)
    svi = sv_ml / bsa
    return round(svi, 1), round(bsa, 2)


async def main():
    parser = argparse.ArgumentParser(description='Surgery in Asymptomatic Aortic Stenosis Assessment')
    parser.add_argument('--patient_id', required=True, help='Patient ID in the EHR system')
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # ========== QUERY 1: Echo data ==========
        echo_query = f"""
        SELECT exam_findings, exam_conclusion, intact_exam_report
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        AND (exam_type ILIKE '%echo%' OR exam_item_name ILIKE '%echo%'
             OR exam_item_name ILIKE '%TTE%' OR exam_item_name ILIKE '%Doppler%')
        AND exam_type NOT ILIKE '%cath%'
        AND exam_item_name NOT ILIKE '%hemodynamic%'
        AND is_valid = true
        ORDER BY exam_time DESC LIMIT 3
        """
        echo_results = await execute_sql(manager, echo_query)

        # ========== QUERY 2: Cath data ==========
        cath_query = f"""
        SELECT exam_findings, exam_conclusion
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        AND (exam_type ILIKE '%cath%' OR exam_item_name ILIKE '%hemodynamic%')
        AND is_valid = true
        ORDER BY exam_time DESC LIMIT 3
        """
        cath_results = await execute_sql(manager, cath_query)

        # ========== QUERY 3: Lab data (BNP, NT-proBNP) - expanded search ==========
        lab_query = f"""
        SELECT test_item_name, test_result, unit, abnormal_flag, reference_range, normal_high
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
        AND (test_item_name ILIKE '%BNP%' OR test_item_name ILIKE '%NT-proBNP%'
             OR test_item_name ILIKE '%Natriuretic%'
             OR test_item_name ILIKE '%troponin%')
        AND is_valid = true
        ORDER BY report_time DESC LIMIT 10
        """
        lab_results = await execute_sql(manager, lab_query)

        # ========== QUERY 4: Vital signs ==========
        vitals_query = f"""
        SELECT systolic_pressure, diastolic_pressure, heart_rate, height, weight
        FROM vital_signs
        WHERE patient_id = '{patient_id}'
        AND is_valid = true
        ORDER BY measure_time DESC LIMIT 5
        """
        vitals_results = await execute_sql(manager, vitals_query)

        # ========== QUERY 5: Diagnostic records ==========
        diag_query = f"""
        SELECT diagnosis_name, main_flag
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}'
        AND is_valid = true
        ORDER BY diagnosis_time DESC LIMIT 10
        """
        diag_results = await execute_sql(manager, diag_query)

        # ========== QUERY 6: Exercise test ==========
        exercise_query = f"""
        SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        AND (exam_type ILIKE '%exercise%' OR exam_type ILIKE '%stress%'
             OR exam_item_name ILIKE '%exercise%' OR exam_item_name ILIKE '%stress%'
             OR exam_item_name ILIKE '%treadmill%')
        AND is_valid = true
        ORDER BY exam_time DESC LIMIT 3
        """
        exercise_results = await execute_sql(manager, exercise_query)

        # ========== QUERY 7: Admission record for symptoms ==========
        admit_query = f"""
        SELECT chief_complaints, present_illness, admission_diagnosis, initial_diagnosis
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        AND is_valid = true
        ORDER BY create_time DESC LIMIT 3
        """
        admit_results = await execute_sql(manager, admit_query)

        # ========== PARSE ECHO DATA ==========
        echo_data = {}
        echo_conclusion = ""
        if isinstance(echo_results, list) and len(echo_results) > 0:
            for row in echo_results:
                # Parse from exam_findings first, then also from intact_exam_report
                findings = row.get('exam_findings', '') or ''
                intact = row.get('intact_exam_report', '') or ''
                conclusion = row.get('exam_conclusion', '') or ''
                echo_conclusion += conclusion + " "
                # Parse from both sources
                for source_text in [findings, intact]:
                    if source_text:
                        parsed = parse_echo_findings(source_text)
                        for k, v in parsed.items():
                            echo_data[k] = v  # Later/complete data overwrites

        # ========== PARSE CATH DATA ==========
        cath_data = {}
        if isinstance(cath_results, list) and len(cath_results) > 0:
            for row in cath_results:
                findings = row.get('exam_findings', '') or ''
                parsed = parse_echo_findings(findings)
                for k, v in parsed.items():
                    if k not in cath_data or cath_data[k] is None:
                        cath_data[k] = v
                # Look for invasive AVA
                m = re.search(r'valve area[^\d]*?([\d.]+)\s*cm[²2]', findings, re.IGNORECASE)
                if m:
                    cath_data['invasive_ava'] = float(m.group(1))

        # ========== PARSE LAB DATA ==========
        bnp_value = None
        bnp_unit = None
        bnp_ref_high = None
        nt_probnp_value = None
        troponin_value = None

        if isinstance(lab_results, list):
            for row in lab_results:
                test_name = (row.get('test_item_name', '') or '').upper()
                test_result = row.get('test_result', '')
                unit = row.get('unit', '') or ''
                ref_range = row.get('reference_range', '') or ''
                normal_high = row.get('normal_high')

                if ('BNP' in test_name or 'B-TYPE NATRIURETIC' in test_name or 'B TYPE NATRIURETIC' in test_name) and 'NT' not in test_name:
                    bnp_value = extract_number(test_result)
                    bnp_unit = unit
                    if normal_high:
                        bnp_ref_high = float(normal_high)
                    else:
                        m_ref = re.search(r'[\d.]+', ref_range.split('–')[-1] if '–' in ref_range else ref_range)
                        if m_ref:
                            bnp_ref_high = float(m_ref.group())
                elif 'NT-PROBNP' in test_name:
                    nt_probnp_value = extract_number(test_result)
                elif 'TROPONIN' in test_name:
                    troponin_value = extract_number(test_result)

        # ========== PARSE VITALS ==========
        height_cm = None
        weight_kg = None
        if isinstance(vitals_results, list) and len(vitals_results) > 0:
            for row in vitals_results:
                if row.get('height'):
                    h = extract_number(row['height'])
                    if h and (height_cm is None or h > height_cm):
                        height_cm = h
                if row.get('weight'):
                    w = extract_number(row['weight'])
                    if w and (weight_kg is None or w > weight_kg):
                        weight_kg = w

        # ========== PARSE DIAGNOSES ==========
        diagnoses = []
        symptomatic = False
        nyha_class = None
        if isinstance(diag_results, list):
            for row in diag_results:
                dname = row.get('diagnosis_name', '') or ''
                diagnoses.append(dname)
                dname_upper = dname.upper()
                if any(kw in dname_upper for kw in ['DYSPNEA', 'SYNCOPE', 'ANGINA', 'CHEST PAIN', 'SYMPTOM']):
                    symptomatic = True
                # Check for NYHA class in diagnoses
                m = re.search(r'NYHA[^\d]*?class[^\d]*?([IV]+)', dname, re.IGNORECASE)
                if m:
                    nyha_class = m.group(1).upper()

        # Also check admission record for symptoms and NYHA
        admit_text = ""
        if isinstance(admit_results, list):
            for row in admit_results:
                for field in ['chief_complaints', 'present_illness', 'admission_diagnosis', 'initial_diagnosis']:
                    val = row.get(field, '') or ''
                    admit_text += val + " "

        admit_upper = admit_text.upper()
        # Check for symptom keywords in admission record
        if any(kw in admit_upper for kw in ['DYSPNEA', 'SHORTNESS OF BREATH', 'FATIGUE', 'SYNCOPE', 'ANGINA', 'CHEST PAIN', 'EXERTIONAL']):
            symptomatic = True

        # Extract NYHA from admission record
        if nyha_class is None:
            m = re.search(r'NYHA[^\d]*?class[^\d]*?([IV]+)', admit_text, re.IGNORECASE)
            if m:
                nyha_class = m.group(1).upper()

        # Also check echo conclusion for NYHA
        if nyha_class is None and echo_conclusion:
            m = re.search(r'NYHA[^\d]*?class[^\d]*?([IV]+)', echo_conclusion, re.IGNORECASE)
            if m:
                nyha_class = m.group(1).upper()

        # If NYHA II-IV, patient is symptomatic
        if nyha_class in ['II', 'III', 'IV']:
            symptomatic = True

        # ========== COMPUTE DERIVED VALUES ==========
        # LVEF: prefer directly parsed, then Teichholz from dimensions
        lvef = echo_data.get('lvef')
        if lvef is None and echo_data.get('lvedd') and echo_data.get('lvesd'):
            lvef = calculate_ef(echo_data['lvedd'], echo_data['lvesd'])

        # Calculate SV and SVI if possible
        sv_ml = echo_data.get('stroke_volume')
        svi = None
        bsa = None
        if height_cm and weight_kg and sv_ml:
            svi, bsa = calculate_sv_index(sv_ml, height_cm, weight_kg)
        elif height_cm and weight_kg:
            bsa_calc = 0.007184 * (height_cm ** 0.725) * (weight_kg ** 0.425)
            bsa = round(bsa_calc, 2)

        # Recalculate SV from LVOT if not directly available
        if sv_ml is None and echo_data.get('lvot_diameter') and echo_data.get('lvot_vti'):
            lvot_r = echo_data['lvot_diameter'] / 2.0
            sv_ml = round(3.14159 * lvot_r**2 * echo_data['lvot_vti'], 1)
            if bsa and height_cm and weight_kg:
                svi = round(sv_ml / bsa, 1)

        # Key hemodynamic values
        peak_jet_v = echo_data.get('peak_jet_velocity')
        mean_gradient = echo_data.get('mean_gradient')
        ava = echo_data.get('ava')
        rvsp = echo_data.get('rvsp')
        wall_thickness = echo_data.get('wall_thickness')

        # Use cath data to supplement echo if needed
        if ava is None and cath_data.get('invasive_ava'):
            ava = cath_data['invasive_ava']
        if mean_gradient is None and cath_data.get('mean_gradient'):
            mean_gradient = cath_data['mean_gradient']

        # Calculate RVSP from TR velocity + RA pressure if not directly available
        if rvsp is None and echo_data.get('tr_velocity'):
            ra_p = echo_data.get('ra_pressure', 5)  # Default RA pressure
            rvsp = round(4 * (echo_data['tr_velocity'] ** 2) + ra_p, 1)

        # ========== EVALUATE CRITERIA ==========
        print("=" * 50)
        print("SURGERY IN ASYMPTOMATIC AORTIC STENOSIS - ASSESSMENT")
        print("=" * 50)
        print()

        # --- Step 1: Confirm Severe AS ---
        print("STEP 1: CONFIRM SEVERE AORTIC STENOSIS")
        print("-" * 40)
        severe_as = False
        severe_as_criteria = []

        if peak_jet_v is not None:
            print(f"  Peak jet velocity: {peak_jet_v} m/s (threshold ≥4.0 m/s)")
            if peak_jet_v >= 4.0:
                severe_as_criteria.append("Vmax ≥4.0 m/s")

        if mean_gradient is not None:
            print(f"  Mean gradient: {mean_gradient} mmHg (threshold ≥40 mmHg)")
            if mean_gradient >= 40:
                severe_as_criteria.append("Mean gradient ≥40 mmHg")

        if ava is not None:
            print(f"  Aortic valve area: {ava} cm² (threshold ≤1.0 cm²)")
            if ava <= 1.0:
                severe_as_criteria.append("AVA ≤1.0 cm²")

        # Low-flow low-gradient severe AS: AVA ≤1.0 with low gradient but reduced LVEF
        low_flow_lg = False
        if ava is not None and ava <= 1.0 and mean_gradient is not None and mean_gradient < 40:
            if lvef is not None and lvef < 50:
                low_flow_lg = True
                severe_as_criteria.append("Low-flow low-gradient severe AS (AVA ≤1.0, mean gradient <40, LVEF <50%)")

        if len(severe_as_criteria) >= 1:
            severe_as = True
            print(f"  ✓ Severe AS CONFIRMED ({', '.join(severe_as_criteria)})")
        else:
            print("  ✗ Severe AS NOT confirmed by available data")
        print()

        # --- Step 2: Classify AS severity ---
        print("STEP 2: AS SEVERITY CLASSIFICATION")
        print("-" * 40)
        very_severe_as = False
        if peak_jet_v is not None:
            if peak_jet_v >= 5.0:
                very_severe_as = True
                print(f"  VERY SEVERE AS: Vmax = {peak_jet_v} m/s (≥5.0 m/s) ✓")
            elif peak_jet_v >= 4.0:
                print(f"  Severe AS (not very severe): Vmax = {peak_jet_v} m/s (<5.0 m/s)")
            else:
                print(f"  Low-flow low-gradient severe AS: Vmax = {peak_jet_v} m/s (<4.0 m/s, reduced EF)")
        if ava is not None:
            if ava < 0.6:
                print(f"  Critically severe AVA: {ava} cm² (<0.6 cm²)")
            elif ava <= 0.8:
                print(f"  Very severe AVA: {ava} cm² (0.6-0.8 cm²)")
            else:
                print(f"  AVA: {ava} cm²")
        if low_flow_lg:
            print("  Pattern: Low-flow, low-gradient severe AS with reduced LVEF")
        print()

        # --- Step 3: Evaluate Symptomatic Status ---
        print("STEP 3: SYMPTOMATIC STATUS")
        print("-" * 40)
        if symptomatic:
            print("  ⚠ PATIENT IS SYMPTOMATIC")
            if nyha_class:
                print(f"  NYHA Class: {nyha_class}")
            print("  → AVR is a CLASS I INDICATION for symptomatic severe AS")
            print("  (The 'asymptomatic' criteria below are supplementary)")
        else:
            print("  Patient appears asymptomatic")
            if nyha_class:
                print(f"  NYHA Class noted: {nyha_class}")
        print()

        # --- Step 4: Evaluate Class IIa Criteria ---
        print("STEP 4: CLASS IIa CRITERIA FOR AVR IN ASYMPTOMATIC SEVERE AS")
        print("-" * 40)
        criteria_met = []
        criteria_not_met = []
        criteria_unknown = []

        # Criterion 1: Very Severe AS
        if peak_jet_v is not None:
            if peak_jet_v >= 5.0:
                criteria_met.append(("Very Severe AS", f"Vmax = {peak_jet_v} m/s (≥5.0 m/s)"))
            else:
                criteria_not_met.append(("Very Severe AS", f"Vmax = {peak_jet_v} m/s (<5.0 m/s)"))
        else:
            criteria_unknown.append(("Very Severe AS", "Peak velocity not available"))

        # Criterion 2: Abnormal Exercise Test
        exercise_test_done = isinstance(exercise_results, list) and len(exercise_results) > 0
        if exercise_test_done:
            exercise_abnormal = False
            for row in exercise_results:
                conc = (row.get('exam_conclusion', '') or '').upper()
                if any(kw in conc for kw in ['ABNORMAL', 'POSITIVE', 'SYMPTOM', 'HYPTENSION', 'ARRHYTHMIA']):
                    exercise_abnormal = True
                    break
            if exercise_abnormal:
                criteria_met.append(("Abnormal Exercise Test", "Exercise test shows abnormal response"))
            else:
                criteria_not_met.append(("Abnormal Exercise Test", "Exercise test normal"))
        else:
            criteria_unknown.append(("Abnormal Exercise Test", "No exercise test on record - CONSIDER PERFORMING"))

        # Criterion 3: Elevated BNP
        if bnp_value is not None:
            ref_val = bnp_ref_high if bnp_ref_high else 100
            bnp_threshold = 3 * ref_val
            bnp_ratio = bnp_value / ref_val
            if bnp_value > bnp_threshold:
                criteria_met.append(("Markedly Elevated BNP", f"BNP = {bnp_value} {bnp_unit} (>3x upper normal = {bnp_threshold:.0f}, ratio = {bnp_ratio:.1f}x)"))
            elif bnp_value > ref_val:
                criteria_met.append(("Elevated BNP", f"BNP = {bnp_value} {bnp_unit} (above normal {ref_val:.0f} but <3x; ratio = {bnp_ratio:.1f}x) - supports intervention"))
            else:
                criteria_not_met.append(("Elevated BNP", f"BNP = {bnp_value} {bnp_unit} (within normal range)"))
        elif nt_probnp_value is not None:
            criteria_unknown.append(("Elevated BNP/NT-proBNP", f"NT-proBNP available but BNP not; NT-proBNP = {nt_probnp_value}"))
        else:
            criteria_unknown.append(("Elevated BNP", "BNP/NT-proBNP not available - CONSIDER CHECKING"))

        # Criterion 4: Rapid Progression
        criteria_unknown.append(("Rapid Progression", "Serial echo data not available for progression assessment - REVIEW PRIOR ECHOS"))

        # Criterion 5: Excessive LV Hypertrophy
        if wall_thickness is not None:
            if wall_thickness >= 15:
                criteria_met.append(("Excessive LV Hypertrophy", f"Wall thickness = {wall_thickness} mm (≥15 mm)"))
            else:
                criteria_not_met.append(("Excessive LV Hypertrophy", f"Wall thickness = {wall_thickness} mm (<15 mm)"))
        else:
            criteria_unknown.append(("Excessive LV Hypertrophy", "Wall thickness not reported in available echo data"))

        # Criterion 6: Pulmonary Hypertension
        if rvsp is not None:
            if rvsp > 60:
                criteria_met.append(("Pulmonary Hypertension", f"RVSP = {rvsp} mmHg (>60 mmHg)"))
            elif rvsp > 50:
                criteria_not_met.append(("Pulmonary Hypertension", f"RVSP = {rvsp} mmHg (elevated but ≤60 mmHg) - borderline"))
            else:
                criteria_not_met.append(("Pulmonary Hypertension", f"RVSP = {rvsp} mmHg (≤60 mmHg)"))
        else:
            criteria_unknown.append(("Pulmonary Hypertension", "RVSP not available"))

        # Criterion 7: Reduced LVEF (Class I indication if <50%)
        if lvef is not None:
            if lvef < 50:
                criteria_met.append(("Reduced LVEF", f"LVEF = {lvef}% (<50%) → CLASS I INDICATION for AVR"))
            elif lvef < 55:
                criteria_not_met.append(("Reduced LVEF", f"LVEF = {lvef}% (50-55%, borderline low)"))
            else:
                criteria_not_met.append(("Reduced LVEF", f"LVEF = {lvef}% (≥50%, preserved)"))
        else:
            criteria_unknown.append(("Reduced LVEF", "LVEF could not be calculated from available data"))

        # Print criteria evaluation
        if criteria_met:
            print("\n  ✓ CRITERIA MET:")
            for name, detail in criteria_met:
                print(f"    • {name}: {detail}")

        if criteria_not_met:
            print("\n  ✗ CRITERIA NOT MET:")
            for name, detail in criteria_not_met:
                print(f"    • {name}: {detail}")

        if criteria_unknown:
            print("\n  ? CRITERIA WITH INSUFFICIENT DATA:")
            for name, detail in criteria_unknown:
                print(f"    • {name}: {detail}")
        print()

        # --- Step 5: Flow Status ---
        print("STEP 5: FLOW STATUS ASSESSMENT")
        print("-" * 40)
        if sv_ml is not None and bsa is not None and svi is not None:
            flow_status = "Low flow" if svi < 35 else "Normal flow"
            print(f"  Stroke Volume: {sv_ml} mL")
            print(f"  BSA: {bsa} m²")
            print(f"  Stroke Volume Index: {svi} mL/m²")
            print(f"  Flow Status: {flow_status} (threshold <35 mL/m² for low flow)")
        elif sv_ml is not None:
            print(f"  Stroke Volume: {sv_ml} mL (BSA not available for indexed calculation)")
        else:
            print("  Insufficient data to calculate flow status")
        print()

        # --- Step 6: Summary and Recommendation ---
        print("=" * 50)
        print("SUMMARY AND RECOMMENDATION")
        print("=" * 50)
        print()

        num_criteria_met = len(criteria_met)
        num_criteria_unknown = len(criteria_unknown)

        if symptomatic and severe_as:
            print(f"  ⚠ IMPORTANT: This patient IS SYMPTOMATIC (NYHA Class {nyha_class or 'not specified'})")
            print("  According to ACC/AHA 2020/2021 guidelines:")
            print("  → AVR is a CLASS I INDICATION (Level of Evidence: A)")
            print("  for symptomatic severe aortic stenosis.")
            print()
            print("  Additional supporting factors for early intervention:")
        elif symptomatic:
            print("  ⚠ IMPORTANT: This patient IS SYMPTOMATIC")
            if nyha_class:
                print(f"  NYHA Class: {nyha_class}")
            print("  → AVR is a CLASS I INDICATION for symptomatic severe AS")
            print()
            print("  Additional supporting factors:")

        if severe_as:
            print(f"  Severe AS confirmed: {', '.join(severe_as_criteria)}")

        if low_flow_lg:
            print("  Low-flow, low-gradient phenotype with reduced LVEF confirmed")
            print("  → Low-dose dobutamine stress echo may help confirm true severe AS")

        print(f"  Class IIa/I criteria met: {num_criteria_met}")
        if num_criteria_met > 0:
            for name, detail in criteria_met:
                print(f"    → {name}")

        print(f"  Criteria with insufficient data: {num_criteria_unknown}")
        if num_criteria_unknown > 0:
            for name, detail in criteria_unknown:
                print(f"    → {name}")

        print()

        # Final recommendation
        if symptomatic and severe_as:
            print("  RECOMMENDATION: AVR STRONGLY INDICATED (Class I)")
            print("  Reason: Symptomatic severe aortic stenosis")
            if lvef is not None and lvef < 50:
                print("  Additional Class I factor: Reduced LVEF <50%")
            print("  Consider: Surgical AVR (SAVR) or Transcatheter AVR (TAVR)")
            print("  based on surgical risk assessment and patient preference.")
            print("  Heart Team discussion recommended.")
        elif not symptomatic and severe_as and num_criteria_met > 0:
            print("  RECOMMENDATION: AVR REASONABLE (Class IIa)")
            print(f"  Reason: Asymptomatic severe AS with {num_criteria_met} Class IIa trigger(s)")
        elif not symptomatic and severe_as and num_criteria_met == 0:
            print("  RECOMMENDATION: Watchful waiting with close surveillance")
            print("  Serial echocardiography every 6-12 months")
            print("  Prompt re-evaluation if symptoms develop")
        elif not severe_as:
            print("  RECOMMENDATION: Severe AS not confirmed; reassess stenosis severity")

        print()
        print("  Additional workup to consider:")
        if not exercise_test_done and not symptomatic:
            print("    • Exercise stress test (to unmask latent symptoms)")
        if bnp_value is None and nt_probnp_value is None:
            print("    • BNP/NT-proBNP measurement")
        if low_flow_lg:
            print("    • Low-dose dobutamine stress echocardiography (confirm true severe AS)")
        print("    • CT calcium scoring of aortic valve")
        print("    • Cardiac MRI for detailed LV assessment (if echo suboptimal)")
        print("    • STS risk score for surgical risk stratification")
        print()

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())