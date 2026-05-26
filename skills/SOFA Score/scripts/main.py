#!/usr/bin/env python3
"""
SOFA Score Calculator - Sequential Organ Failure Assessment

Calculates the SOFA score for a given patient by querying the EHR database
for relevant clinical parameters across 6 organ systems.
"""

import os
import sys
import json
import re
import argparse
import asyncio
from mymcp.manager import MCPManager


async def execute_sql(manager, query):
    """Execute a SQL query via MCP and return parsed data rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    def parse_result(r):
        """Recursively parse result to extract data rows."""
        if isinstance(r, str):
            try:
                r = json.loads(r)
            except json.JSONDecodeError:
                return None

        if isinstance(r, list) and len(r) > 0:
            first = r[0]
            if isinstance(first, dict) and "result" in first:
                return first["result"]
            return r

        if isinstance(r, dict) and "result" in r:
            return parse_result(r["result"])

        return r

    parsed = parse_result(result)

    # Ensure all items are dicts
    if isinstance(parsed, list):
        normalized = []
        for item in parsed:
            if isinstance(item, dict):
                normalized.append(item)
            elif isinstance(item, str):
                try:
                    obj = json.loads(item)
                    if isinstance(obj, dict):
                        normalized.append(obj)
                except json.JSONDecodeError:
                    pass
        return normalized

    return parsed


async def get_patient_data(manager, patient_id):
    """Retrieve all SOFA-relevant data from the EHR."""

    data = {}

    # 1. Get visit information
    visit_query = f"""
    SELECT patient_id, visit_id, admission_time
    FROM visit_inpatient
    WHERE patient_id = '{patient_id}'
    AND is_valid = true
    ORDER BY admission_time DESC
    LIMIT 1
    """
    visit_result = await execute_sql(manager, visit_query)
    if visit_result and len(visit_result) > 0:
        data["visit"] = visit_result[0]
    else:
        raise ValueError(f"No visit found for patient {patient_id}")

    # 2. Get vital signs (blood pressure, heart rate, temperature)
    vitals_query = f"""
    SELECT patient_id, measure_time, breathe, pulse, heart_rate,
           temperature, systolic_pressure, diastolic_pressure, urine_volume
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    AND is_valid = true
    ORDER BY measure_time DESC
    LIMIT 10
    """
    vitals_result = await execute_sql(manager, vitals_query)
    data["vitals"] = vitals_result if vitals_result else []

    # 3. Get laboratory results for SOFA components
    lab_query = f"""
    SELECT patient_id, test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
    AND is_valid = true
    AND (test_item_name ILIKE '%pao2%'
         OR test_item_name ILIKE '%platelet%'
         OR test_item_name ILIKE '%bilirubin%'
         OR test_item_name ILIKE '%creatinine%'
         OR test_item_name ILIKE '%fio2%'
         OR test_item_name ILIKE '%ph%')
    ORDER BY report_time DESC
    LIMIT 30
    """
    lab_result = await execute_sql(manager, lab_query)
    data["labs"] = lab_result if lab_result else []

    # 4. Get vasopressor orders
    vasopressor_query = f"""
    SELECT patient_id, order_name, once_dose, dose_unit, frequency, usage,
           order_begin_time, order_end_time, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
    AND is_valid = true
    AND (order_name ILIKE '%norepinephrine%'
         OR order_name ILIKE '%dopamine%'
         OR order_name ILIKE '%epinephrine%'
         OR order_name ILIKE '%dobutamine%'
         OR order_name ILIKE '%vasopressin%'
         OR order_name ILIKE '%phenylephrine%'
         OR order_name ILIKE '%levophed%')
    ORDER BY order_begin_time DESC
    LIMIT 20
    """
    vaso_result = await execute_sql(manager, vasopressor_query)
    data["vasopressors"] = vaso_result if vaso_result else []

    # 5. Get admission record for GCS and other clinical details
    admit_query = f"""
    SELECT patient_id, physical_examination, intact_physical_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    AND is_valid = true
    LIMIT 1
    """
    admit_result = await execute_sql(manager, admit_query)
    data["admission"] = admit_result if admit_result else []

    return data


def parse_float(value, default=None):
    """Safely parse a float value."""
    if value is None:
        return default
    try:
        return float(str(value).strip())
    except (ValueError, TypeError):
        return default


def extract_latest_lab(labs, keyword):
    """Extract the most recent lab value matching a keyword."""
    for lab in labs:
        if not isinstance(lab, dict):
            continue
        if keyword.lower() in lab.get("test_item_name", "").lower():
            val = parse_float(lab.get("test_result"))
            if val is not None:
                return val, lab.get("unit", "")
    return None, ""


def calculate_respiration_score(pao2, fio2_value):
    """
    Calculate SOFA respiration subscore based on PaO2/FiO2 ratio.

    Score 0: PaO2/FiO2 >= 400
    Score 1: PaO2/FiO2 < 400
    Score 2: PaO2/FiO2 < 300
    Score 3: PaO2/FiO2 < 200 (with respiratory support)
    Score 4: PaO2/FiO2 < 100 (with respiratory support)
    """
    if pao2 is None or fio2_value is None:
        return 0, "Insufficient data"

    # Normalize FiO2 to decimal (0.21-1.0)
    # If FiO2 > 1, it's likely a percentage (e.g., 60 for 60%)
    # If FiO2 <= 1, it's already a fraction (e.g., 0.60)
    if fio2_value > 1.0:
        fio2_decimal = fio2_value / 100.0
    else:
        fio2_decimal = fio2_value
    ratio = pao2 / fio2_decimal

    if ratio >= 400:
        return 0, f"PaO2/FiO2 = {ratio:.1f} (>= 400)"
    elif ratio >= 300:
        return 1, f"PaO2/FiO2 = {ratio:.1f} (< 400)"
    elif ratio >= 200:
        return 2, f"PaO2/FiO2 = {ratio:.1f} (< 300)"
    elif ratio >= 100:
        return 3, f"PaO2/FiO2 = {ratio:.1f} (< 200 with respiratory support)"
    else:
        return 4, f"PaO2/FiO2 = {ratio:.1f} (< 100 with respiratory support)"


def calculate_coagulation_score(platelets):
    """
    Calculate SOFA coagulation subscore based on platelet count.

    Score 0: Platelets >= 150
    Score 1: Platelets < 150
    Score 2: Platelets < 100
    Score 3: Platelets < 50
    Score 4: Platelets < 20
    """
    if platelets is None:
        return 0, "Insufficient data"

    if platelets >= 150:
        return 0, f"Platelets = {platelets} (>= 150)"
    elif platelets >= 100:
        return 1, f"Platelets = {platelets} (< 150)"
    elif platelets >= 50:
        return 2, f"Platelets = {platelets} (< 100)"
    elif platelets >= 20:
        return 3, f"Platelets = {platelets} (< 50)"
    else:
        return 4, f"Platelets = {platelets} (< 20)"


def calculate_liver_score(bilirubin_mgdl):
    """
    Calculate SOFA liver subscore based on bilirubin.

    Score 0: Bilirubin < 1.2 mg/dL
    Score 1: Bilirubin 1.2-1.9 mg/dL
    Score 2: Bilirubin 2.0-5.9 mg/dL
    Score 3: Bilirubin 6.0-11.9 mg/dL
    Score 4: Bilirubin >= 12.0 mg/dL
    """
    if bilirubin_mgdl is None:
        return 0, "Insufficient data"

    if bilirubin_mgdl < 1.2:
        return 0, f"Bilirubin = {bilirubin_mgdl} mg/dL (< 1.2)"
    elif bilirubin_mgdl < 2.0:
        return 1, f"Bilirubin = {bilirubin_mgdl} mg/dL (1.2-1.9)"
    elif bilirubin_mgdl < 6.0:
        return 2, f"Bilirubin = {bilirubin_mgdl} mg/dL (2.0-5.9)"
    elif bilirubin_mgdl < 12.0:
        return 3, f"Bilirubin = {bilirubin_mgdl} mg/dL (6.0-11.9)"
    else:
        return 4, f"Bilirubin = {bilirubin_mgdl} mg/dL (>= 12.0)"


def calculate_cardiovascular_score(vitals, vasopressors):
    """
    Calculate SOFA cardiovascular subscore based on MAP and vasopressor use.

    Score 0: MAP >= 70 mmHg
    Score 1: MAP < 70 mmHg
    Score 2: Dopamine <= 5 mcg/kg/min OR dobutamine (any dose)
    Score 3: Dopamine > 5 OR epinephrine <= 0.1 OR norepinephrine <= 0.1 mcg/kg/min
    Score 4: Dopamine > 15 OR epinephrine > 0.1 OR norepinephrine > 0.1 mcg/kg/min

    All vasopressor doses in mcg/kg/min for at least 1 hour.
    """
    # Calculate MAP from latest vitals
    systolic = None
    diastolic = None
    if vitals:
        latest = vitals[0]
        if isinstance(latest, dict):
            systolic = parse_float(latest.get("systolic_pressure"))
            diastolic = parse_float(latest.get("diastolic_pressure"))

    map_val = None
    if systolic is not None and diastolic is not None:
        map_val = diastolic + (systolic - diastolic) / 3.0
    elif systolic is not None:
        map_val = systolic * 2.0 / 3.0

    # Check vasopressor orders
    max_vaso_score = -1
    vaso_details = []

    for vaso in vasopressors:
        if not isinstance(vaso, dict):
            continue
        order_name = (vaso.get("order_name") or "").lower()
        dose = parse_float(vaso.get("once_dose"))
        dose_unit = vaso.get("dose_unit") or ""
        state = (vaso.get("order_state_name") or "").lower()

        # Skip cancelled orders
        if "cancel" in state:
            continue

        if dose is None:
            continue

        if "norepinephrine" in order_name or "levophed" in order_name:
            vaso_details.append(f"Norepinephrine at {dose} mcg/kg/min")
            if dose <= 0.1:
                score = 3
            else:
                score = 4
            max_vaso_score = max(max_vaso_score, score)

        elif "epinephrine" in order_name or "adrenaline" in order_name:
            vaso_details.append(f"Epinephrine at {dose} mcg/kg/min")
            if dose <= 0.1:
                score = 3
            else:
                score = 4
            max_vaso_score = max(max_vaso_score, score)

        elif "dopamine" in order_name:
            vaso_details.append(f"Dopamine at {dose} mcg/kg/min")
            if dose <= 5:
                score = 2
            elif dose <= 15:
                score = 3
            else:
                score = 4
            max_vaso_score = max(max_vaso_score, score)

        elif "dobutamine" in order_name:
            vaso_details.append(f"Dobutamine at {dose} mcg/kg/min")
            score = 2
            max_vaso_score = max(max_vaso_score, score)

        elif "phenylephrine" in order_name or "neosynephrine" in order_name:
            vaso_details.append(f"Phenylephrine at {dose} mcg/kg/min")
            if dose <= 0.1:
                score = 3
            else:
                score = 4
            max_vaso_score = max(max_vaso_score, score)

        elif "vasopressin" in order_name:
            vaso_details.append(f"Vasopressin at {dose} units/min")
            score = 3
            max_vaso_score = max(max_vaso_score, score)

    if max_vaso_score >= 0:
        detail = "; ".join(vaso_details)
        return max_vaso_score, detail

    # No vasopressors - assess based on MAP
    if map_val is not None:
        if map_val >= 70:
            return 0, f"MAP = {map_val:.0f} mmHg (>= 70)"
        else:
            return 1, f"MAP = {map_val:.0f} mmHg (< 70)"

    # If only systolic available, estimate
    if systolic is not None:
        est_map = systolic * 2.0 / 3.0
        if est_map >= 70:
            return 0, f"Estimated MAP ~ {est_map:.0f} mmHg (SBP={systolic}, >= 70)"
        else:
            return 1, f"Estimated MAP ~ {est_map:.0f} mmHg (SBP={systolic}, < 70)"

    return 0, "Insufficient data"


def calculate_cns_score(gcs):
    """
    Calculate SOFA CNS subscore based on Glasgow Coma Scale.

    Score 0: GCS = 15
    Score 1: GCS 13-14
    Score 2: GCS 10-12
    Score 3: GCS 6-9
    Score 4: GCS < 6
    """
    if gcs is None:
        return 0, "Insufficient data (defaulting to 0)"

    if gcs == 15:
        return 0, f"GCS = {gcs}"
    elif gcs >= 13:
        return 1, f"GCS = {gcs} (13-14)"
    elif gcs >= 10:
        return 2, f"GCS = {gcs} (10-12)"
    elif gcs >= 6:
        return 3, f"GCS = {gcs} (6-9)"
    else:
        return 4, f"GCS = {gcs} (< 6)"


def calculate_renal_score(creatinine_mgdl, urine_output_ml_day=None):
    """
    Calculate SOFA renal subscore based on creatinine and/or urine output.

    Score 0: Creatinine < 1.2 mg/dL
    Score 1: Creatinine 1.2-1.9 mg/dL
    Score 2: Creatinine 2.0-3.4 mg/dL
    Score 3: Creatinine 3.5-4.9 mg/dL OR urine output < 500 mL/day
    Score 4: Creatinine >= 5.0 mg/dL OR urine output < 200 mL/day
    """
    creat_score = 0
    creat_detail = "No creatinine data"

    if creatinine_mgdl is not None:
        if creatinine_mgdl < 1.2:
            creat_score = 0
            creat_detail = f"Creatinine = {creatinine_mgdl} mg/dL (< 1.2)"
        elif creatinine_mgdl < 2.0:
            creat_score = 1
            creat_detail = f"Creatinine = {creatinine_mgdl} mg/dL (1.2-1.9)"
        elif creatinine_mgdl < 3.5:
            creat_score = 2
            creat_detail = f"Creatinine = {creatinine_mgdl} mg/dL (2.0-3.4)"
        elif creatinine_mgdl < 5.0:
            creat_score = 3
            creat_detail = f"Creatinine = {creatinine_mgdl} mg/dL (3.5-4.9)"
        else:
            creat_score = 4
            creat_detail = f"Creatinine = {creatinine_mgdl} mg/dL (>= 5.0)"

    urine_score = 0
    urine_detail = "No urine output data"

    if urine_output_ml_day is not None:
        if urine_output_ml_day >= 500:
            urine_score = 0
            urine_detail = f"Urine output = {urine_output_ml_day} mL/day (>= 500)"
        elif urine_output_ml_day >= 200:
            urine_score = 3
            urine_detail = f"Urine output = {urine_output_ml_day} mL/day (< 500)"
        else:
            urine_score = 4
            urine_detail = f"Urine output = {urine_output_ml_day} mL/day (< 200)"

    # Take the higher of the two scores
    final_score = max(creat_score, urine_score)
    details = []
    if creatinine_mgdl is not None:
        details.append(creat_detail)
    if urine_output_ml_day is not None:
        details.append(urine_detail)

    if not details:
        details.append("Insufficient data")

    return final_score, "; ".join(details)


async def calculate_sofa(patient_id):
    """Main function to calculate SOFA score for a patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await get_patient_data(manager, patient_id)

        labs = data.get("labs", [])
        vitals = data.get("vitals", [])
        vasopressors = data.get("vasopressors", [])

        # Extract lab values
        pao2, pao2_unit = extract_latest_lab(labs, "pao2")
        fio2, fio2_unit = extract_latest_lab(labs, "fio2")
        platelets, platelets_unit = extract_latest_lab(labs, "platelet")
        bilirubin, bilirubin_unit = extract_latest_lab(labs, "bilirubin")
        creatinine, creatinine_unit = extract_latest_lab(labs, "creatinine")

        # Get urine output from vitals
        urine_output = None
        if vitals:
            latest_vital = vitals[0]
            if isinstance(latest_vital, dict):
                urine_vol = parse_float(latest_vital.get("urine_volume"))
                if urine_vol is not None:
                    urine_output = urine_vol

        # GCS - check lab results first, then admission record
        gcs = None
        for lab in labs:
            if not isinstance(lab, dict):
                continue
            if "gcs" in lab.get("test_item_name", "").lower() or "glasgow" in lab.get("test_item_name", "").lower():
                gcs = parse_float(lab.get("test_result"))
                if gcs is not None:
                    break

        # If GCS not found in labs, search admission record
        if gcs is None:
            admission = data.get("admission", [])
            for record in admission:
                if not isinstance(record, dict):
                    continue
                phys_exam = record.get("physical_examination", "") or ""
                intact_exam = record.get("intact_physical_examination", "") or ""
                combined_text = phys_exam + " " + intact_exam
                gcs_patterns = [
                    r'GCS\s*(?:=|:|is)?\s*(\d+)',
                    r'Glasgow\s+Coma\s+Scale\s*(?:=|:|is)?\s*(\d+)',
                ]
                for pattern in gcs_patterns:
                    match = re.search(pattern, combined_text, re.IGNORECASE)
                    if match:
                        gcs = int(match.group(1))
                        break
                if gcs is not None:
                    break

        # Calculate each subscore
        resp_score, resp_detail = calculate_respiration_score(pao2, fio2)
        coag_score, coag_detail = calculate_coagulation_score(platelets)
        liver_score, liver_detail = calculate_liver_score(bilirubin)
        cv_score, cv_detail = calculate_cardiovascular_score(vitals, vasopressors)
        cns_score, cns_detail = calculate_cns_score(gcs)
        renal_score, renal_detail = calculate_renal_score(creatinine, urine_output)

        total_sofa = resp_score + coag_score + liver_score + cv_score + cns_score + renal_score

        # Calculate PaO2/FiO2 for display
        pao2_fio2_ratio = None
        if pao2 is not None and fio2 is not None:
            fio2_decimal = fio2 / 100.0 if fio2 > 1.0 else fio2
            pao2_fio2_ratio = pao2 / fio2_decimal

        result = {
            "patient_id": patient_id,
            "sofa_score": total_sofa,
            "respiration": {
                "score": resp_score,
                "detail": resp_detail,
                "pao2": pao2,
                "fio2": fio2,
                "pao2_fio2_ratio": round(pao2_fio2_ratio, 1) if pao2_fio2_ratio else None
            },
            "coagulation": {
                "score": coag_score,
                "detail": coag_detail,
                "platelets": platelets
            },
            "liver": {
                "score": liver_score,
                "detail": liver_detail,
                "bilirubin": bilirubin
            },
            "cardiovascular": {
                "score": cv_score,
                "detail": cv_detail
            },
            "cns": {
                "score": cns_score,
                "detail": cns_detail,
                "gcs": gcs
            },
            "renal": {
                "score": renal_score,
                "detail": renal_detail,
                "creatinine": creatinine,
                "urine_output": urine_output
            }
        }

        # Print results
        print("=" * 60)
        print("SOFA Score Calculation Result")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print("-" * 60)
        print(f"Respiration:      Score {resp_score} | {resp_detail}")
        print(f"Coagulation:      Score {coag_score} | {coag_detail}")
        print(f"Liver:            Score {liver_score} | {liver_detail}")
        print(f"Cardiovascular:   Score {cv_score} | {cv_detail}")
        print(f"CNS:              Score {cns_score} | {cns_detail}")
        print(f"Renal:            Score {renal_score} | {renal_detail}")
        print("-" * 60)
        print(f"TOTAL SOFA SCORE: {total_sofa} / 24")
        print("=" * 60)

        # Interpretation
        if total_sofa <= 6:
            mortality = "~10%"
            severity = "Low organ dysfunction"
        elif total_sofa <= 12:
            mortality = "~15-30%"
            severity = "Moderate organ dysfunction"
        elif total_sofa <= 19:
            mortality = "~50-80%"
            severity = "Severe organ dysfunction"
        else:
            mortality = ">80%"
            severity = "Very severe organ dysfunction"

        print(f"\nInterpretation: {severity}")
        print(f"Estimated ICU Mortality: {mortality}")
        if total_sofa >= 2:
            print("Note: SOFA >= 2 suggests sepsis-related organ dysfunction (per Sepsis-3)")

        print("\n" + json.dumps(result, indent=2))

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(description="Calculate SOFA Score for a patient")
    parser.add_argument("--patient_id", required=True, help="The patient ID in the EHR system")
    args = parser.parse_args()

    result = asyncio.run(calculate_sofa(args.patient_id))
    return result


if __name__ == "__main__":
    main()
