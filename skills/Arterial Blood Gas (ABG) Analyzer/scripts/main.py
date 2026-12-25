#!/usr/bin/env python3
"""
Arterial Blood Gas (ABG) Analyzer
Comprehensive ABG analysis including primary disorder identification,
respiratory compensation assessment (Winter's formula), anion gap,
delta-delta ratio, osmolal gap, and oxygenation evaluation.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


async def query_lab_results(manager, patient_id):
    """Query laboratory results for ABG and electrolyte data."""
    sql = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
    AND test_item_name IN (
        'pH', 'pH, arterial', 'pH (arterial)', 'pH (venous)',
        'PaCO2', 'PaCO2 (arterial)', 'Partial pressure of carbon dioxide (PaCO2)', 'Arterial partial pressure of carbon dioxide (PaCO2)',
        'Arterial carbon dioxide tension (PaCO2)', 'pCO2 (Arterial)', 'pCO2 (arterial)', 'pCO2',
        'pCO2, arterial',
        'PaO2 (Arterial)', 'PaO2 (arterial)', 'Partial pressure of oxygen (PaO2)',
        'pO2, arterial', 'pO2 (arterial)', 'PaO2', 'pO2',
        'Bicarbonate (arterial)', 'HCO3 (arterial)',
        'Bicarbonate (HCO3-), arterial', 'CO2 (bicarbonate)',
        'CO2 (Total Bicarbonate)', 'HCO3- (Calculated)', 'HCO3- (arterial)', 'HCO3-',
        'HCO3-, arterial',
        'Bicarbonate (CO2)', 'Bicarbonate (HCO3-)', 'Bicarbonate',
        'HCO3- (calculated)', 'HCO3',
        'Base Excess',
        'Arterial oxygen saturation', 'Oxygen Saturation (SaO2)',
        'FiO2 (reported)', 'FiO2 (delivered)', 'FiO2',
        'Sodium', 'Chloride', 'Albumin', 'Anion gap',
        'BUN', 'Creatinine', 'Glucose',
        'Osmolality, measured', 'Measured serum osmolality', 'Osmolality, calculated', 'Osmolal gap',
        'L-Lactate', 'Serum Lactate', 'Lactate (venous)', 'Lactate',
        'Ethylene glycol', 'Methanol', 'Methanol (plasma)',
        'Potassium', 'Magnesium'
    )
    ORDER BY report_time DESC
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    return result


async def query_patient_info(manager, patient_id):
    """Query patient age from patient_information."""
    sql = f"""
    SELECT EXTRACT(YEAR FROM AGE(CURRENT_DATE, birth_date))::int as age
    FROM patient_information
    WHERE patient_id = '{patient_id}'
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    return result


async def query_patient_age_from_exams(manager, patient_id):
    """Fallback: query patient age from examination_report when birth_date is null."""
    sql = f"""
    SELECT DISTINCT patient_age, patient_age_unit
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    AND patient_age IS NOT NULL
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    return result


async def query_patient_weight(manager, patient_id):
    """Query patient weight from vital_signs table."""
    sql = f"""
    SELECT weight
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    AND weight IS NOT NULL
    ORDER BY measure_time DESC
    LIMIT 1
    """
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    return result


def parse_mcp_result(raw_result):
    """Parse the MCP SQL result format: [{"sql_id": 0, "result": [{...}, {...}]}]"""
    rows = []
    if raw_result is None:
        return rows
    data = raw_result
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return rows
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                inner = item.get('result', None)
                if inner is not None and isinstance(inner, list):
                    rows.extend(inner)
                elif 'test_item_name' in item or 'age' in item:
                    rows.append(item)
    return rows


def build_lab_dict(rows):
    """Build a dictionary from lab result rows (first = most recent)."""
    lab_data = {}
    for row in rows:
        if isinstance(row, dict) and 'test_item_name' in row:
            name = row.get('test_item_name', '')
            value = row.get('test_result', '')
            if name and name not in lab_data:
                try:
                    lab_data[name] = float(value)
                except (ValueError, TypeError):
                    lab_data[name] = value
    return lab_data


def get_value(lab_data, possible_keys, default=None):
    """Get a value from lab_data trying multiple possible key names."""
    for key in possible_keys:
        if key in lab_data:
            val = lab_data[key]
            if isinstance(val, (int, float)):
                return val
            try:
                return float(val)
            except (ValueError, TypeError):
                continue
    return default


def analyze_abg(ph, paco2, hco3, pao2=None, age=None, fio2=0.21,
                na=None, cl=None, albumin=None,
                glucose=None, bun=None, osmolality_measured=None,
                lactate=None, weight=None):
    """Perform comprehensive ABG analysis."""
    results = {}

    # === Step 1: Acid-Base Classification ===
    if ph > 7.45:
        ph_status = "Alkalemia"
    elif ph < 7.35:
        ph_status = "Acidemia"
    else:
        ph_status = "Normal pH"

    results['pH'] = ph
    results['pH_status'] = ph_status
    results['PaCO2'] = paco2
    results['HCO3'] = hco3
    if pao2 is not None:
        results['PaO2'] = pao2

    # Classify primary disorder
    primary_disorder = ""
    compensation_detail = ""
    expected_paco2 = None

    if ph < 7.35:
        # Acidemia
        if hco3 < 22 and paco2 <= 45:
            primary_disorder = "Metabolic Acidosis"
            # Winter's Formula
            expected_paco2 = 1.5 * hco3 + 8
            paco2_low = expected_paco2 - 2
            paco2_high = expected_paco2 + 2
            results['expected_PaCO2_range'] = f"{paco2_low:.1f} - {paco2_high:.1f} mmHg"
            results['expected_PaCO2_center'] = round(expected_paco2, 1)
            results['winters_formula'] = f"Expected PaCO2 = 1.5 × {hco3} + 8 = {expected_paco2:.1f} ± 2 mmHg"

            if paco2 < paco2_low:
                compensation_detail = ("Appropriate compensation with additional respiratory alkalosis — "
                                       "PaCO2 is LOWER than expected by Winter's formula. "
                                       "This indicates the patient is hyperventilating beyond what is needed "
                                       "for pure metabolic compensation, which can occur with concurrent "
                                       "respiratory alkalosis or additional respiratory drive.")
            elif paco2 > paco2_high:
                compensation_detail = ("INADEQUATE respiratory compensation — PaCO2 is HIGHER than expected "
                                       "by Winter's formula. This suggests concurrent respiratory acidosis "
                                       "or impending respiratory fatigue/failure. Consider early airway support.")
            else:
                compensation_detail = ("APPROPRIATE respiratory compensation — PaCO2 is within the expected "
                                       "range per Winter's formula. The respiratory system is adequately "
                                       "compensating for the metabolic acidosis.")

        elif paco2 > 45 and hco3 >= 22:
            primary_disorder = "Respiratory Acidosis"
            pco2_rise = paco2 - 40
            expected_hco3_acute = 24 + (1 * pco2_rise / 10)
            expected_hco3_chronic = 24 + (3.5 * pco2_rise / 10)
            results['expected_HCO3_acute'] = round(expected_hco3_acute, 1)
            results['expected_HCO3_chronic'] = round(expected_hco3_chronic, 1)
            if abs(hco3 - expected_hco3_acute) <= 3:
                compensation_detail = "Acute respiratory acidosis"
            elif abs(hco3 - expected_hco3_chronic) <= 3:
                compensation_detail = "Chronic respiratory acidosis"
            elif hco3 < expected_hco3_acute - 3:
                compensation_detail = "Respiratory acidosis with concurrent metabolic acidosis"
            else:
                compensation_detail = "Respiratory acidosis with concurrent metabolic alkalosis"

        elif paco2 > 45 and hco3 < 22:
            primary_disorder = "Mixed Respiratory and Metabolic Acidosis"
            compensation_detail = "Dual acidotic processes — both respiratory and metabolic"
        else:
            primary_disorder = "Metabolic Acidosis"
            compensation_detail = "Primary metabolic process"

    elif ph > 7.45:
        # Alkalemia
        if paco2 < 35 and hco3 <= 26:
            primary_disorder = "Respiratory Alkalosis"
            pco2_drop = 40 - paco2
            expected_hco3_acute = 24 - (2 * pco2_drop / 10)
            expected_hco3_chronic = 24 - (4 * pco2_drop / 10)
            results['expected_HCO3_acute'] = round(expected_hco3_acute, 1)
            results['expected_HCO3_chronic'] = round(expected_hco3_chronic, 1)
            if abs(hco3 - expected_hco3_acute) <= 3:
                compensation_detail = "Acute respiratory alkalosis"
            elif abs(hco3 - expected_hco3_chronic) <= 3:
                compensation_detail = "Chronic respiratory alkalosis"
            else:
                compensation_detail = "Partially compensated respiratory alkalosis"

        elif hco3 > 26 and paco2 >= 35:
            primary_disorder = "Metabolic Alkalosis"
            expected_paco2_mbal = 0.7 * hco3 + 21
            results['expected_PaCO2'] = round(expected_paco2_mbal, 1)
            if abs(paco2 - expected_paco2_mbal) <= 2:
                compensation_detail = "Appropriately compensated metabolic alkalosis"
            elif paco2 < expected_paco2_mbal - 2:
                compensation_detail = "Metabolic alkalosis with concurrent respiratory alkalosis"
            else:
                compensation_detail = "Metabolic alkalosis with concurrent respiratory acidosis"

        elif paco2 < 35 and hco3 > 26:
            primary_disorder = "Mixed Respiratory and Metabolic Alkalosis"
            compensation_detail = "Dual alkalotic processes"
        else:
            primary_disorder = "Alkalemia (borderline)"
            compensation_detail = "Cannot clearly classify"
    else:
        # Normal pH
        if paco2 < 35 and hco3 < 22:
            primary_disorder = "Mixed Respiratory Alkalosis and Metabolic Acidosis (normalizing)"
            compensation_detail = "Dual opposing processes normalizing pH"
        elif paco2 > 45 and hco3 > 26:
            primary_disorder = "Mixed Respiratory Acidosis and Metabolic Alkalosis (normalizing)"
            compensation_detail = "Dual opposing processes normalizing pH"
        else:
            primary_disorder = "Normal acid-base status"
            compensation_detail = "No significant acid-base disturbance"

    results['primary_disorder'] = primary_disorder
    results['compensation_status'] = compensation_detail

    # === Step 2: A-a Gradient (if PaO2 available) ===
    if pao2 is not None:
        Patm = 760
        PH2O = 47
        RQ = 0.8
        PAO2 = fio2 * (Patm - PH2O) - (paco2 / RQ)
        a_a_gradient = PAO2 - pao2
        results['FiO2'] = fio2
        results['PAO2'] = round(PAO2, 1)
        results['A_a_gradient'] = round(a_a_gradient, 1)
        if age is not None:
            expected_a_a = (age / 4) + 4
            results['expected_A_a_gradient'] = round(expected_a_a, 1)
            if a_a_gradient > expected_a_a:
                results['A_a_interpretation'] = "Elevated A-a gradient — suggests V/Q mismatch, shunt, or diffusion impairment"
            else:
                results['A_a_interpretation'] = "A-a gradient within expected range for age"
        else:
            results['A_a_interpretation'] = "Cannot fully assess without age"

        # Oxygenation assessment
        if pao2 < 50:
            results['oxygenation'] = "Severe hypoxemia (PaO2 < 50 mmHg)"
        elif pao2 < 60:
            results['oxygenation'] = "Moderate-to-severe hypoxemia (PaO2 50-59)"
        elif pao2 < 80:
            results['oxygenation'] = "Mild hypoxemia (PaO2 60-79)"
        else:
            results['oxygenation'] = "Normal oxygenation (PaO2 >= 80)"

        pf_ratio = pao2 / fio2
        results['PF_ratio'] = round(pf_ratio, 1)
        # ARDS classification by Berlin criteria
        if pf_ratio >= 400:
            results['ARDS_classification'] = 'Normal (P/F ≥ 400)'
        elif pf_ratio >= 300:
            results['ARDS_classification'] = 'At risk / ALI (P/F 300-400)'
        elif pf_ratio > 200:
            results['ARDS_classification'] = 'Mild ARDS (P/F 200-300)'
        elif pf_ratio > 100:
            results['ARDS_classification'] = 'Moderate ARDS (P/F 100-200)'
        else:
            results['ARDS_classification'] = 'Severe ARDS (P/F ≤ 100)'

    # === Step 3: Anion Gap ===
    effective_ag = None
    if na is not None and cl is not None:
        anion_gap = na - cl - hco3
        results['anion_gap'] = round(anion_gap, 1)
        results['anion_gap_formula'] = f"AG = Na ({na}) - Cl ({cl}) - HCO3 ({hco3}) = {anion_gap}"

        if albumin is not None and albumin < 4.0:
            corrected_ag = anion_gap + 2.5 * (4.0 - albumin)
            results['corrected_anion_gap'] = round(corrected_ag, 1)
            results['albumin_correction'] = f"Corrected AG = {anion_gap} + 2.5 × (4.0 - {albumin}) = {corrected_ag:.1f}"
            effective_ag = corrected_ag
        else:
            effective_ag = anion_gap

        if effective_ag > 16:
            results['anion_gap_interpretation'] = "HIGH anion gap metabolic acidosis (HAGMA)"
        elif effective_ag > 12:
            results['anion_gap_interpretation'] = "Mildly elevated anion gap — possible early AGMA (consider lactic acidosis, check lactate)"
        elif effective_ag < 8:
            results['anion_gap_interpretation'] = "LOW anion gap"
        else:
            results['anion_gap_interpretation'] = "Normal anion gap (NAGMA)"
    else:
        results['anion_gap_interpretation'] = "Insufficient data for anion gap calculation"

    # === Step 4: Delta-Delta Ratio ===
    if effective_ag is not None and effective_ag > 16:
        delta_ag = effective_ag - 12
        delta_hco3 = 24 - hco3
        if delta_hco3 > 0:
            delta_ratio = delta_ag / delta_hco3
            results['delta_ag'] = round(delta_ag, 1)
            results['delta_hco3'] = round(delta_hco3, 1)
            results['delta_ratio'] = round(delta_ratio, 2)
            results['delta_ratio_formula'] = (
                f"ΔΔ = (AG - 12) / (24 - HCO3) = ({effective_ag:.1f} - 12) / "
                f"(24 - {hco3}) = {delta_ag:.1f} / {delta_hco3:.1f} = {delta_ratio:.2f}"
            )
            if delta_ratio < 1.0:
                results['delta_ratio_interpretation'] = (
                    "Delta ratio < 1.0 → Concurrent NAGMA in addition to HAGMA. "
                    "The fall in HCO3 is greater than the rise in AG."
                )
            elif delta_ratio <= 2.0:
                results['delta_ratio_interpretation'] = (
                    "Delta ratio 1.0-2.0 → Pure HAGMA. "
                    "The rise in AG matches the fall in HCO3."
                )
            else:
                results['delta_ratio_interpretation'] = (
                    "Delta ratio > 2.0 → Concurrent metabolic alkalosis in addition to HAGMA. "
                    "The fall in HCO3 is less than the rise in AG."
                )
    elif effective_ag is not None:
        results['delta_ratio_interpretation'] = "Anion gap not elevated — delta-delta not applicable"

    # === Step 5: Osmolal Gap ===
    if na is not None and glucose is not None and bun is not None:
        calculated_osmolality = 2 * na + glucose / 18 + bun / 2.8
        results['calculated_osmolality'] = round(calculated_osmolality, 1)
        results['osmolality_formula'] = (
            f"Calc Osm = 2×Na + Gluc/18 + BUN/2.8 = 2×{na} + {glucose}/18 + {bun}/2.8 = {calculated_osmolality:.1f}"
        )
        if osmolality_measured is not None:
            osmolal_gap = osmolality_measured - calculated_osmolality
            results['measured_osmolality'] = osmolality_measured
            results['osmolal_gap'] = round(osmolal_gap, 1)
            if osmolal_gap > 10:
                results['osmolal_gap_interpretation'] = (
                    f"ELEVATED osmolal gap ({osmolal_gap:.1f} mOsm/kg) — suggests unmeasured osmoles. "
                    f"Consider: toxic alcohol ingestion (methanol, ethylene glycol), "
                    f"isopropanol, severe DKA, or severe lactic acidosis."
                )
            else:
                results['osmolal_gap_interpretation'] = f"Normal osmolal gap ({osmolal_gap:.1f} mOsm/kg)"

    # === Step 6: Lactate ===
    if lactate is not None:
        results['lactate'] = lactate
        if lactate > 4.0:
            results['lactate_interpretation'] = "ELEVATED — concerning for tissue hypoperfusion/sepsis"
        elif lactate > 2.0:
            results['lactate_interpretation'] = "Mildly elevated — monitor closely"
        else:
            results['lactate_interpretation'] = "Normal"

    # === Step 7: Bicarbonate Deficit ===
    # HCO3 deficit (mEq) = 0.4 × weight(kg) × (target HCO3 - measured HCO3)
    # 0.4 is the apparent volume of distribution of bicarbonate (L/kg)
    # Target HCO3 is typically 24 mEq/L (or 10-12 for initial correction in severe acidosis)
    if weight is not None and hco3 < 22:
        target_full = 24  # full correction target
        target_initial = 10  # initial conservative correction target
        deficit_full = 0.4 * weight * (target_full - hco3)
        deficit_initial = 0.4 * weight * (target_initial - hco3)
        results['weight_kg'] = weight
        results['bicarbonate_deficit_full'] = round(deficit_full, 1)
        results['bicarbonate_deficit_initial'] = round(deficit_initial, 1)
        results['bicarbonate_deficit_formula'] = (
            f"HCO3 deficit = 0.4 × weight(kg) × (target HCO3 - measured HCO3)\n"
            f"  Full correction (→24): 0.4 × {weight} × ({target_full} - {hco3}) = {deficit_full:.1f} mEq\n"
            f"  Initial correction (→10): 0.4 × {weight} × ({target_initial} - {hco3}) = {deficit_initial:.1f} mEq"
        )
        results['bicarbonate_deficit_interpretation'] = (
            f"To fully correct HCO3 from {hco3} to 24 mEq/L: {deficit_full:.1f} mEq. "
            f"Initial conservative target of 10 mEq/L: {deficit_initial:.1f} mEq. "
            f"Note: In toxic alcohol ingestion, bicarbonate therapy alone is insufficient — "
            f"antidotal therapy (fomepizole or ethanol) and hemodialysis are primary treatments. "
            f"Bicarbonate can be used as adjunct to correct severe acidemia (pH < 7.10) "
            f"and improve hemodynamics while awaiting dialysis."
        )
    elif hco3 < 22 and weight is None:
        results['bicarbonate_deficit_interpretation'] = (
            "Cannot calculate bicarbonate deficit without patient weight. "
            "Provide weight via --weight argument."
        )

    return results


async def main_async(patient_id, cli_ph=None, cli_paco2=None, cli_hco3=None, cli_pao2=None, cli_fio2=None, cli_age=None, cli_weight=None):
    """Main async function."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query lab results
        lab_raw = await query_lab_results(manager, patient_id)
        lab_rows = parse_mcp_result(lab_raw)
        lab_data = build_lab_dict(lab_rows)

        # Query patient age from patient_information first
        age_raw = await query_patient_info(manager, patient_id)
        age_rows = parse_mcp_result(age_raw)
        age = None
        for row in age_rows:
            if isinstance(row, dict) and 'age' in row:
                age = row['age']
                break
        # Fallback: try examination_report for age
        if age is None:
            age_exam_raw = await query_patient_age_from_exams(manager, patient_id)
            age_exam_rows = parse_mcp_result(age_exam_raw)
            for row in age_exam_rows:
                if isinstance(row, dict) and 'patient_age' in row:
                    age = row['patient_age']
                    break
        if cli_age is not None:
            age = cli_age

        # Query patient weight from vital_signs
        weight = None
        weight_raw = await query_patient_weight(manager, patient_id)
        weight_rows = parse_mcp_result(weight_raw)
        for row in weight_rows:
            if isinstance(row, dict) and 'weight' in row:
                try:
                    weight = float(row['weight'])
                except (ValueError, TypeError):
                    pass
                break
        if cli_weight is not None:
            weight = cli_weight

        print("=" * 70)
        print("ARTERIAL BLOOD GAS (ABG) ANALYSIS REPORT")
        print("=" * 70)
        print(f"\nPatient ID: {patient_id}")
        if age:
            print(f"Age: {age} years")

        print(f"\n--- Retrieved Lab Data ---")
        for key, val in sorted(lab_data.items()):
            print(f"  {key}: {val}")

        # Extract ABG values - prefer CLI overrides, then DB values
        ph = cli_ph or get_value(lab_data, ['pH', 'pH, arterial', 'pH (arterial)'])
        paco2 = cli_paco2 or get_value(lab_data, ['PaCO2', 'PaCO2 (arterial)', 'Partial pressure of carbon dioxide (PaCO2)', 'Arterial partial pressure of carbon dioxide (PaCO2)',
                                              'Arterial carbon dioxide tension (PaCO2)', 'pCO2 (Arterial)', 'pCO2 (arterial)', 'pCO2',
                                              'pCO2, arterial'])
        hco3 = cli_hco3 or get_value(lab_data, ['Bicarbonate (arterial)', 'HCO3 (arterial)',
                                         'Bicarbonate (HCO3-), arterial', 'CO2 (bicarbonate)',
                                         'CO2 (Total Bicarbonate)', 'HCO3- (Calculated)', 'HCO3- (arterial)', 'HCO3-',
                                         'HCO3-, arterial',
                                         'Bicarbonate (CO2)', 'Bicarbonate (HCO3-)', 'Bicarbonate',
                                         'HCO3- (calculated)', 'HCO3'])
        pao2 = cli_pao2 or get_value(lab_data, ['PaO2 (Arterial)', 'PaO2 (arterial)', 'Partial pressure of oxygen (PaO2)',
                                           'pO2, arterial', 'pO2 (arterial)', 'PaO2', 'pO2'])
        # If PaO2 not available, try to estimate from SpO2 using the oxyhemoglobin dissociation curve
        spo2 = get_value(lab_data, ['Arterial oxygen saturation', 'Oxygen Saturation (SaO2)', 'SpO2', 'SaO2'])
        pao2_estimated = False
        if pao2 is None and spo2 is not None:
            # Estimate PaO2 from SpO2 using a simplified oxyhemoglobin dissociation curve
            if spo2 >= 99:
                pao2_est = 100.0
            elif spo2 >= 97:
                pao2_est = 90.0
            elif spo2 >= 95:
                pao2_est = 80.0
            elif spo2 >= 93:
                pao2_est = 68.0
            elif spo2 >= 92:
                pao2_est = 63.0
            elif spo2 >= 90:
                pao2_est = 60.0
            elif spo2 >= 88:
                pao2_est = 55.0
            elif spo2 >= 85:
                pao2_est = 50.0
            elif spo2 >= 80:
                pao2_est = 45.0
            elif spo2 >= 75:
                pao2_est = 40.0
            elif spo2 >= 70:
                pao2_est = 37.0
            else:
                pao2_est = 30.0
            pao2 = pao2_est
            pao2_estimated = True
        # FiO2: try DB first, may be stored as percentage (e.g., 40) or decimal (e.g., 0.4)
        if cli_fio2 is not None:
            fio2 = cli_fio2 / 100.0 if cli_fio2 > 1.0 else cli_fio2
        else:
            fio2_db = get_value(lab_data, ['FiO2 (reported)', 'FiO2 (delivered)', 'FiO2'])
            if fio2_db is not None:
                fio2 = fio2_db / 100.0 if fio2_db > 1.0 else fio2_db
            else:
                fio2 = 0.21

        # Extract electrolyte values
        na = get_value(lab_data, ['Sodium'])
        cl = get_value(lab_data, ['Chloride'])
        albumin = get_value(lab_data, ['Albumin'])
        glucose = get_value(lab_data, ['Glucose'])
        bun = get_value(lab_data, ['BUN', 'Blood Urea Nitrogen (BUN)'])
        osmolality_measured = get_value(lab_data, ['Osmolality, measured', 'Measured serum osmolality'])
        lactate = get_value(lab_data, ['L-Lactate', 'Serum Lactate', 'Lactate (venous)', 'Lactate'])

        # Validate required values
        missing = []
        if ph is None:
            missing.append('pH')
        if paco2 is None:
            missing.append('PaCO2')
        if hco3 is None:
            missing.append('HCO3')

        if missing:
            print(f"\nERROR: Missing required ABG values: {', '.join(missing)}")
            print("Please provide via CLI: --ph, --paco2, --hco3")
            sys.exit(1)

        print(f"\n--- ABG Values ---")
        print(f"  pH:    {ph}")
        print(f"  PaCO2: {paco2} mmHg")
        print(f"  HCO3:  {hco3} mEq/L")
        if pao2 is not None:
            if pao2_estimated:
                print(f"  PaO2:  ~{pao2} mmHg (estimated from SpO2)")
            else:
                print(f"  PaO2:  {pao2} mmHg")
            print(f"  FiO2:  {fio2}")

        # Run analysis
        analysis = analyze_abg(
            ph=ph, paco2=paco2, hco3=hco3, pao2=pao2,
            age=age, fio2=fio2,
            na=na, cl=cl, albumin=albumin,
            glucose=glucose, bun=bun,
            osmolality_measured=osmolality_measured,
            lactate=lactate, weight=weight
        )

        # Print formatted results
        print(f"\n{'=' * 70}")
        print("ANALYSIS RESULTS")
        print("=" * 70)

        print(f"--- Acid-Base Classification ---")
        print(f"  pH Status:       {analysis['pH_status']}")
        print(f"  Primary Disorder: {analysis['primary_disorder']}")
        print(f"  Compensation:    {analysis['compensation_status']}")
        if 'winters_formula' in analysis:
            print(f"  Winter's Formula: {analysis['winters_formula']}")
        if 'expected_PaCO2_range' in analysis:
            print(f"  Expected PaCO2:  {analysis['expected_PaCO2_range']} (actual: {paco2} mmHg)")

        if pao2 is not None and 'A_a_gradient' in analysis:
            print(f"\n--- A-a Gradient ---")
            print(f"  PAO2 (alveolar): {analysis['PAO2']} mmHg")
            print(f"  A-a Gradient:    {analysis['A_a_gradient']} mmHg")
            if analysis.get('expected_A_a_gradient'):
                print(f"  Expected A-a:    {analysis['expected_A_a_gradient']} mmHg (age-adjusted)")
            print(f"  Interpretation:  {analysis['A_a_interpretation']}")
            print(f"  Oxygenation:     {analysis['oxygenation']}")
            print(f"  P/F Ratio:       {analysis['PF_ratio']}")
            if 'ARDS_classification' in analysis:
                print(f"  ARDS Class:      {analysis['ARDS_classification']}")

        print(f"\n--- Anion Gap ---")
        if analysis.get('anion_gap') is not None:
            print(f"  Anion Gap:       {analysis['anion_gap']} mEq/L (normal: 12 ± 4)")
            if analysis.get('anion_gap_formula'):
                print(f"  Formula:         {analysis['anion_gap_formula']}")
            print(f"  Interpretation:  {analysis['anion_gap_interpretation']}")
            if analysis.get('corrected_anion_gap') is not None:
                print(f"  Corrected AG:    {analysis['corrected_anion_gap']} mEq/L (albumin-corrected)")
                print(f"  Interpretation:  {analysis.get('corrected_AG_interpretation', analysis['anion_gap_interpretation'])}")
        else:
            print(f"  {analysis.get('anion_gap_interpretation', 'N/A')}")

        if 'delta_ratio' in analysis:
            print(f"\n--- Delta-Delta Ratio ---")
            print(f"  Delta Ratio:     {analysis['delta_ratio']}")
            if analysis.get('delta_ratio_formula'):
                print(f"  Formula:         {analysis['delta_ratio_formula']}")
            print(f"  Interpretation:  {analysis['delta_ratio_interpretation']}")

        if 'osmolal_gap' in analysis:
            print(f"\n--- Osmolal Gap ---")
            print(f"  Calculated Osm:  {analysis['calculated_osmolality']} mOsm/kg")
            print(f"  Measured Osm:    {analysis['measured_osmolality']} mOsm/kg")
            print(f"  Osmolal Gap:     {analysis['osmolal_gap']} mOsm/kg")
            print(f"  Interpretation:  {analysis['osmolal_gap_interpretation']}")

        if 'lactate' in analysis:
            print(f"\n--- Lactate ---")
            print(f"  Value:           {analysis['lactate']}")
            print(f"  Interpretation:  {analysis['lactate_interpretation']}")

        if 'bicarbonate_deficit_full' in analysis or 'bicarbonate_deficit_interpretation' in analysis:
            print(f"\n--- Bicarbonate Deficit ---")
            if 'bicarbonate_deficit_formula' in analysis:
                print(f"  Formula:         {analysis['bicarbonate_deficit_formula']}")
                print(f"  Full correction: {analysis['bicarbonate_deficit_full']} mEq (target HCO3 → 24)")
                print(f"  Initial target:  {analysis['bicarbonate_deficit_initial']} mEq (target HCO3 → 10)")
            if 'bicarbonate_deficit_interpretation' in analysis:
                print(f"  Interpretation:  {analysis['bicarbonate_deficit_interpretation']}")

        # Clinical Summary
        print(f"\n{'=' * 70}")
        print("CLINICAL SUMMARY")
        print("=" * 70)
        summary = []
        summary.append(f"{analysis['pH_status']} — {analysis['primary_disorder']}")
        summary.append(analysis['compensation_status'])
        if analysis.get('anion_gap') is not None and analysis['anion_gap'] > 16:
            summary.append(f"Anion gap is {analysis['anion_gap']} mEq/L — {analysis['anion_gap_interpretation']}")
        if 'delta_ratio' in analysis:
            summary.append(f"Delta-delta ratio: {analysis['delta_ratio']} — {analysis['delta_ratio_interpretation']}")
        if 'osmolal_gap' in analysis and analysis['osmolal_gap'] > 10:
            summary.append(f"Osmolal gap is {analysis['osmolal_gap']} mOsm/kg — {analysis['osmolal_gap_interpretation']}")
        if 'bicarbonate_deficit_full' in analysis:
            summary.append(f"Bicarbonate deficit: {analysis['bicarbonate_deficit_full']} mEq for full correction (→24), {analysis['bicarbonate_deficit_initial']} mEq for initial target (→10)")
        for s in summary:
            print(f"  • {s}")

        print(f"\n{'=' * 70}")
        print("JSON OUTPUT")
        print("=" * 70)
        print(json.dumps(analysis, indent=2, default=str))

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description='Arterial Blood Gas (ABG) Analyzer')
    parser.add_argument('--patient_id', required=True, help='Patient ID for EHR data retrieval')
    parser.add_argument('--ph', type=float, default=None, help='Arterial blood pH')
    parser.add_argument('--paco2', type=float, default=None, help='PaCO2 in mmHg')
    parser.add_argument('--hco3', type=float, default=None, help='Bicarbonate in mEq/L')
    parser.add_argument('--pao2', type=float, default=None, help='PaO2 in mmHg')
    parser.add_argument('--fio2', type=float, default=None, help='FiO2 as decimal (default 0.21)')
    parser.add_argument('--age', type=int, default=None, help='Patient age in years')
    parser.add_argument('--weight', type=float, default=None, help='Patient weight in kg')
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id, args.ph, args.paco2, args.hco3, args.pao2, args.fio2, args.age, args.weight))


if __name__ == '__main__':
    main()
