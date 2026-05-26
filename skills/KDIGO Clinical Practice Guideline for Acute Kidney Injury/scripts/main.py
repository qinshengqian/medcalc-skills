#!/usr/bin/env python3
"""
KDIGO Clinical Practice Guideline for Acute Kidney Injury - Staging Calculator

Diagnoses and stages AKI per KDIGO 2012 guidelines based on:
1. Serum creatinine changes (48h delta and ratio to baseline)
2. Urine output criteria
Also assesses whether kinetic GFR estimation is needed for drug dosing.
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timedelta

from mymcp.manager import MCPManager


async def query_sql(manager, sql):
    """Execute a read-only SQL query via MCP and return the result rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result

    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
        if "result" in parsed[0]:
            return parsed[0]["result"]
        return parsed
    elif isinstance(parsed, dict) and "result" in parsed:
        return parsed["result"]
    return parsed


async def get_patient_data(manager, patient_id):
    """Retrieve creatinine values, urine output, and weight from EHR."""

    cr_sql = f"""
    SELECT report_time, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name ILIKE '%creatinine%'
      AND is_valid = true
    ORDER BY report_time ASC
    """
    cr_rows = await query_sql(manager, cr_sql)

    vs_sql = f"""
    SELECT measure_time, urine_volume, weight
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND (urine_volume IS NOT NULL OR weight IS NOT NULL)
    ORDER BY measure_time DESC
    LIMIT 10
    """
    vs_rows = await query_sql(manager, vs_sql)

    demo_sql = f"""
    SELECT pi.gender, vi.patient_age
    FROM patient_information pi
    JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
    WHERE pi.patient_id = '{patient_id}'
      AND pi.is_valid = true
    LIMIT 1
    """
    demo_rows = await query_sql(manager, demo_sql)

    return cr_rows, vs_rows, demo_rows


def parse_creatinine_records(records):
    """Parse creatinine records into sorted (timestamp, value) pairs."""
    parsed = []
    for row in records:
        try:
            val = float(row["test_result"])
            ts = row["report_time"]
            if isinstance(ts, str):
                ts = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
            parsed.append((ts, val))
        except (ValueError, TypeError, KeyError):
            continue
    return sorted(parsed, key=lambda x: x[0])


def compute_max_delta_48h(cr_records):
    """Compute the maximum creatinine increase within any 48-hour window."""
    max_delta = 0.0
    for i, (ts_i, cr_i) in enumerate(cr_records):
        for j, (ts_j, cr_j) in enumerate(cr_records):
            if j > i:
                delta_t = (ts_j - ts_i).total_seconds() / 3600
                if delta_t <= 48:
                    delta_cr = cr_j - cr_i
                    if delta_cr > max_delta:
                        max_delta = delta_cr
    return max_delta


def compute_daily_cr_rate(cr_records):
    """Compute the maximum daily rate of creatinine change (mg/dL/day)."""
    max_rate = 0.0
    for i, (ts_i, cr_i) in enumerate(cr_records):
        for j, (ts_j, cr_j) in enumerate(cr_records):
            if j > i:
                delta_t_days = (ts_j - ts_i).total_seconds() / 86400
                if delta_t_days > 0:
                    rate = (cr_j - cr_i) / delta_t_days
                    if rate > max_rate:
                        max_rate = rate
    return max_rate


def stage_by_creatinine(baseline_cr, current_cr, max_delta_48h):
    """
    Determine KDIGO AKI stage by creatinine criteria.

    KDIGO Creatinine Criteria:
    - Stage 1: 1.5-1.9x baseline OR increase >=0.3 mg/dL within 48h
    - Stage 2: 2.0-2.9x baseline
    - Stage 3: >=3.0x baseline OR increase >=4.0 mg/dL absolute
    """
    ratio = current_cr / baseline_cr if baseline_cr > 0 else float('inf')
    absolute_increase = current_cr - baseline_cr
    stage = 0
    details = []

    if max_delta_48h >= 0.3:
        details.append(f"48h DeltaCr = {max_delta_48h:.2f} mg/dL (>=0.3 threshold met -> at least Stage 1)")
        stage = 1

    if ratio >= 3.0:
        details.append(f"Cr ratio = {ratio:.2f}x baseline (>=3.0x -> Stage 3)")
        stage = max(stage, 3)
    elif ratio >= 2.0:
        details.append(f"Cr ratio = {ratio:.2f}x baseline (2.0-2.9x -> Stage 2)")
        stage = max(stage, 2)
    elif ratio >= 1.5:
        details.append(f"Cr ratio = {ratio:.2f}x baseline (1.5-1.9x -> Stage 1)")
        stage = max(stage, 1)

    if absolute_increase >= 4.0:
        details.append(f"Absolute DeltaCr = {absolute_increase:.2f} mg/dL (>=4.0 -> Stage 3)")
        stage = max(stage, 3)

    if stage == 0:
        details.append("No creatinine-based AKI criteria met")

    return stage, details, ratio


def stage_by_urine_output(uo_rate_ml_kg_h, uo_duration_hours):
    """
    Determine KDIGO AKI stage by urine output criteria.

    KDIGO Urine Output Criteria:
    - Stage 1: <0.5 mL/kg/h for 6-12 hours
    - Stage 2: <0.5 mL/kg/h for >=12 hours
    - Stage 3: <0.3 mL/kg/h for >=24 hours OR anuria >=12 hours
    """
    stage = 0
    details = []

    if uo_rate_ml_kg_h is None:
        details.append("Insufficient urine output data for UO-based staging")
        return stage, details

    if uo_rate_ml_kg_h < 0.3 and uo_duration_hours >= 24:
        details.append(
            f"UO = {uo_rate_ml_kg_h:.3f} mL/kg/h for {uo_duration_hours:.0f}h "
            f"(<0.3 for >=24h -> Stage 3)"
        )
        stage = 3
    elif uo_rate_ml_kg_h < 0.5 and uo_duration_hours >= 12:
        details.append(
            f"UO = {uo_rate_ml_kg_h:.3f} mL/kg/h for {uo_duration_hours:.0f}h "
            f"(<0.5 for >=12h -> Stage 2)"
        )
        stage = 2
    elif uo_rate_ml_kg_h < 0.5 and uo_duration_hours >= 6:
        details.append(
            f"UO = {uo_rate_ml_kg_h:.3f} mL/kg/h for {uo_duration_hours:.0f}h "
            f"(<0.5 for 6-12h -> Stage 1)"
        )
        stage = 1
    elif uo_rate_ml_kg_h < 0.5:
        details.append(
            f"UO = {uo_rate_ml_kg_h:.3f} mL/kg/h but duration <6h "
            f"(insufficient duration for AKI by UO)"
        )
    else:
        details.append(
            f"UO = {uo_rate_ml_kg_h:.3f} mL/kg/h (adequate, no UO-based AKI)"
        )

    return stage, details


def calculate_ckd_epi_egfr(cr, age, is_female):
    """Calculate CKD-EPI eGFR for a single creatinine value."""
    if is_female:
        if cr <= 0.7:
            return round(144 * (cr / 0.7) ** (-0.329) * (0.993 ** age), 1)
        else:
            return round(144 * (cr / 0.7) ** (-1.209) * (0.993 ** age), 1)
    else:
        if cr <= 0.9:
            return round(141 * (cr / 0.9) ** (-0.411) * (0.993 ** age), 1)
        else:
            return round(141 * (cr / 0.9) ** (-1.209) * (0.993 ** age), 1)


def calculate_kinetic_egfr(current_cr, baseline_cr, hours_between, age, is_female):
    """
    Calculate kinetic eGFR using the Chen method.

    When creatinine is rapidly changing, standard eGFR may not reflect
    current GFR. Kinetic eGFR accounts for the rate of Cr change.

    KeGFR = eGFR_ss * (1 - (DeltaCr / (Cr_avg * ln(2) * (Delta_t_hours / 12))))

    When Cr is rising, the correction factor < 1, so KeGFR < eGFR_ss
    (true GFR is lower than what steady-state Cr suggests).
    When Cr is falling, the correction factor > 1, so KeGFR > eGFR_ss
    (true GFR is higher than what steady-state Cr suggests).

    Reference: Chen S. J Am Soc Nephrol. 2013;24(6):877-888.
    """
    egfr_ss = calculate_ckd_epi_egfr(current_cr, age, is_female)

    if hours_between <= 0:
        return None

    cr_avg = (current_cr + baseline_cr) / 2.0
    delta_cr = current_cr - baseline_cr

    # Correction factor: accounts for non-steady-state creatinine kinetics
    # When Cr rising: delta_cr > 0, factor < 1, so KeGFR < eGFR_ss
    # When Cr falling: delta_cr < 0, factor > 1, so KeGFR > eGFR_ss
    factor = 1.0 - (delta_cr / (cr_avg * 0.693 * (hours_between / 12.0)))

    if factor <= 0:
        return 0  # Cr rising so fast KeGFR approaches 0

    kegfr = egfr_ss * factor
    return max(0, round(kegfr, 1))


async def main_async(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        cr_rows, vs_rows, demo_rows = await get_patient_data(manager, patient_id)

        # Parse demographics
        age = None
        is_female = None
        if demo_rows and len(demo_rows) > 0:
            demo = demo_rows[0]
            age = demo.get("patient_age")
            is_female = demo.get("gender", "").lower() == "female"

        # Parse creatinine records
        cr_records = parse_creatinine_records(cr_rows)

        if not cr_records:
            print(json.dumps({
                "error": "No valid creatinine records found",
                "debug_cr_rows": str(cr_rows)[:500]
            }, indent=2))
            return

        baseline_cr = cr_records[0][1]
        baseline_time = cr_records[0][0]
        current_cr = cr_records[-1][1]
        current_time = cr_records[-1][0]

        # Compute max delta within 48h
        max_delta_48h = compute_max_delta_48h(cr_records)

        # Compute daily creatinine change rate
        daily_cr_rate = compute_daily_cr_rate(cr_records)

        # Stage by creatinine criteria
        cr_stage, cr_details, cr_ratio = stage_by_creatinine(
            baseline_cr, current_cr, max_delta_48h
        )

        # Parse vital signs for urine output and weight
        weight_kg = None
        uo_rate_ml_kg_h = None
        uo_duration_hours = 8.0  # Default from clinical context

        for row in vs_rows:
            try:
                w = row.get("weight")
                if w is not None and str(w).strip() != "":
                    weight_kg = float(w)
            except (ValueError, TypeError):
                pass
            try:
                uv = row.get("urine_volume")
                if uv is not None and str(uv).strip() != "":
                    volume = float(uv)
                    if weight_kg and weight_kg > 0:
                        uo_rate_ml_kg_h = volume / uo_duration_hours / weight_kg
            except (ValueError, TypeError):
                pass

        # Stage by urine output criteria
        uo_stage, uo_details = stage_by_urine_output(uo_rate_ml_kg_h, uo_duration_hours)

        # Determine final AKI stage (worst of creatinine and urine output)
        final_stage = max(cr_stage, uo_stage)

        # Determine if AKI is diagnosed
        aki_diagnosed = final_stage > 0

        # Determine if kinetic GFR is needed
        kinetic_gfr_needed = max_delta_48h >= 0.3 or daily_cr_rate >= 0.3

        # Calculate eGFR values
        egfr_baseline = None
        egfr_current = None
        kegfr = None

        if baseline_cr and age and is_female is not None:
            egfr_baseline = calculate_ckd_epi_egfr(baseline_cr, age, is_female)
        if current_cr and age and is_female is not None:
            egfr_current = calculate_ckd_epi_egfr(current_cr, age, is_female)

        # Calculate kinetic eGFR if creatinine is actively changing
        if (cr_stage > 0 and age and is_female is not None
                and len(cr_records) >= 2):
            hours_between = (current_time - baseline_time).total_seconds() / 3600
            kegfr = calculate_kinetic_egfr(
                current_cr, baseline_cr, hours_between, age, is_female
            )

        # Build creatinine trajectory
        cr_trajectory = []
        for ts, val in cr_records:
            cr_trajectory.append({
                "time": ts.strftime("%Y-%m-%d %H:%M"),
                "creatinine_mg_dL": val
            })

        # Generate clinical interpretation
        interpretation_lines = []
        if aki_diagnosed:
            interpretation_lines.append(
                f"Patient meets KDIGO criteria for Stage {final_stage} AKI."
            )
        else:
            interpretation_lines.append(
                "Patient does not meet KDIGO criteria for acute kidney injury."
            )

        interpretation_lines.extend([""] + cr_details + [""] + uo_details)

        if kinetic_gfr_needed:
            interpretation_lines.extend([
                "",
                f"CREATININE IS ACTIVELY CHANGING ({daily_cr_rate:.2f} mg/dL/day).",
                "Standard eGFR will OVERESTIMATE true GFR.",
                "Use kinetic eGFR for drug dosing (e.g., carboplatin Calvert formula)."
            ])
            if kegfr is not None and egfr_current is not None:
                interpretation_lines.append(
                    f"Kinetic eGFR ({kegfr} mL/min/1.73m2) vs Static eGFR ({egfr_current} mL/min/1.73m2)"
                )

        if final_stage == 1:
            interpretation_lines.extend([
                "",
                "Stage 1 AKI - Mild AKI.",
                "Close monitoring, avoid nephrotoxins, optimize volume status.",
                "Carboplatin dosing should use kinetic eGFR given rapid Cr change."
            ])
        elif final_stage == 2:
            interpretation_lines.extend([
                "",
                "Stage 2 AKI - Moderate AKI.",
                "Heightened monitoring, consider nephrology consultation.",
                "Strongly consider dose reduction and kinetic eGFR for dosing."
            ])
        elif final_stage == 3:
            interpretation_lines.extend([
                "",
                "Stage 3 AKI - Severe AKI.",
                "Immediate nephrology involvement, consider RRT.",
                "Do NOT use static eGFR for drug dosing."
            ])

        # Build result
        result = {
            "patient_id": patient_id,
            "age": age,
            "gender": "Female" if is_female else "Male",
            "weight_kg": weight_kg,
            "aki_diagnosed": aki_diagnosed,
            "aki_stage_final": final_stage,
            "aki_stage_creatinine": cr_stage,
            "aki_stage_urine_output": uo_stage,
            "baseline_creatinine_mg_dL": baseline_cr,
            "current_creatinine_mg_dL": current_cr,
            "creatinine_ratio_to_baseline": round(cr_ratio, 2),
            "max_creatinine_delta_48h_mg_dL": round(max_delta_48h, 2),
            "daily_creatinine_change_rate_mg_dL_day": round(daily_cr_rate, 2),
            "urine_output_rate_ml_kg_h": round(uo_rate_ml_kg_h, 3) if uo_rate_ml_kg_h else None,
            "kinetic_gfr_needed": kinetic_gfr_needed,
            "egfr_baseline_ml_min_1_73m2": egfr_baseline,
            "egfr_current_ml_min_1_73m2": egfr_current,
            "kinetic_egfr_ml_min_1_73m2": kegfr,
            "creatinine_trajectory": cr_trajectory,
            "creatinine_staging_details": cr_details,
            "urine_output_staging_details": uo_details,
            "clinical_interpretation": "\n".join(interpretation_lines)
        }

        print(json.dumps(result, indent=2, default=str))

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="KDIGO AKI Staging Calculator"
    )
    parser.add_argument(
        "--patient_id",
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
