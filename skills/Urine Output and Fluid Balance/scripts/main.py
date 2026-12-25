#!/usr/bin/env python3
"""
Urine Output and Fluid Balance Calculator

Calculates hourly urine output per kg, fluid balance, oliguria assessment,
and KDIGO AKI staging based on urine output and creatinine criteria.
"""

import argparse
import asyncio
import json
import os
from mymcp.manager import MCPManager


def parse_sql_result(raw_result) -> list:
    """Parse SQL query result, handling the wrapper format with sql_id and result keys."""
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        parsed = raw_result

    # Handle wrapper format: [{"sql_id": 0, "result": [...actual data...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        first_item = parsed[0]
        if isinstance(first_item, dict) and "result" in first_item:
            inner = first_item["result"]
            # If result is a string (e.g., "Query executed successfully. No results returned."),
            # it means no data was returned - return empty list
            if isinstance(inner, str):
                return []
            if isinstance(inner, list):
                return inner
            return []
        else:
            return parsed
    return parsed if isinstance(parsed, list) else []


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query vital signs for urine output, intake, weight
    vs_query = f"""
    SELECT patient_id, visit_id, measure_time, weight, urine_volume,
           output_total_volume, income_volume, drainage_volume, emesis_volume
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC
    LIMIT 5
    """
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vs_query}
    )
    vital_signs = parse_sql_result(vs_result)

    # Query creatinine results
    cr_query = f"""
    SELECT patient_id, visit_id, report_time, test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
      AND test_item_name ILIKE '%Creatinine%'
      AND test_item_name NOT ILIKE '%Urine%'
    ORDER BY report_time DESC
    LIMIT 10
    """
    cr_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": cr_query}
    )
    creatinine_results = parse_sql_result(cr_result)

    # Query admission record for baseline creatinine and admission time
    adm_query = f"""
    SELECT patient_id, visit_id, present_illness, admission_diagnosis, admission_time
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    LIMIT 1
    """
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": adm_query}
    )
    admission_data = parse_sql_result(adm_result)

    # Query examination report for baseline creatinine (fallback)
    exam_query = f"""
    SELECT patient_id, visit_id, medical_history, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    LIMIT 5
    """
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": exam_query}
    )
    exam_data = parse_sql_result(exam_result)

    # Query visit info for age
    visit_query = f"""
    SELECT patient_id, visit_id, patient_age, patient_age_unit
    FROM visit_inpatient
    WHERE patient_id = '{patient_id}' AND is_valid = true
    LIMIT 1
    """
    visit_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": visit_query}
    )
    visit_data = parse_sql_result(visit_result)

    await manager.cleanup()

    return {
        "vital_signs": vital_signs,
        "creatinine_results": creatinine_results,
        "admission_data": admission_data,
        "exam_data": exam_data,
        "visit_data": visit_data
    }


def extract_measurement_period_hours(admission_data: list) -> float:
    """Extract urine output measurement period from admission record text."""
    import re
    if not admission_data:
        return None
    for record in admission_data:
        present_illness = record.get("present_illness", "") or ""
        # Look for patterns like '200 mL over the last 12 hours' or 'over 12 hours'
        patterns = [
            r'(?:urine output|output)\s+[\d.]+\s*mL\s+over\s+(?:the\s+last\s+)?([\d.]+)\s*hours?',
            r'over\s+(?:the\s+last\s+)?([\d.]+)\s*hours?',
            r'([\d.]+)\s*hours?.*oliguria',
            r'oliguria.*?([\d.]+)\s*hours?',
        ]
        for pattern in patterns:
            match = re.search(pattern, present_illness, re.IGNORECASE)
            if match:
                return float(match.group(1))
    return None


def extract_baseline_creatinine(admission_data: list, exam_data: list = None) -> float:
    """Extract baseline creatinine from admission record text or examination report."""
    import re

    patterns = [
        r'[Bb]aseline\s+serum\s+creatinine\s+[~]?\s*([\d.]+)',
        r'[Bb]aseline\s+creatinine\s+(?:of\s+)?[~]?\s*([\d.]+)',
        r'[Bb]aseline\s+Cr\s+(?:of\s+)?[~]?\s*([\d.]+)',
        r'baseline\s+of\s+[~]?\s*([\d.]+)',
        r'baseline\s+[~]?\s*([\d.]+)\s*mg',
        r'creatinine\s+[~]?\s*([\d.]+)\s*mg/dL.*baseline',
        r'historical\s+baseline\s+creatinine\s+[~]?\s*([\d.]+)',
        r'baseline\s+[~]?\s*([\d.]+)\s*mg/dL',
    ]

    # First, check admission record
    if admission_data:
        for record in admission_data:
            if not isinstance(record, dict):
                continue
            present_illness = record.get("present_illness", "") or ""
            for pattern in patterns:
                match = re.search(pattern, present_illness, re.IGNORECASE)
                if match:
                    return float(match.group(1))

    # Fallback: check examination report
    if exam_data:
        for record in exam_data:
            if not isinstance(record, dict):
                continue
            for field in ["medical_history", "exam_findings", "exam_conclusion"]:
                text = record.get(field, "") or ""
                for pattern in patterns:
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        return float(match.group(1))

    return None


def parse_numeric(value):
    """Extract numeric value from a string that may contain units (e.g., '80 kg', '3.6 mg/dL')."""
    import re
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        match = re.search(r'([\d.]+)', value)
        if match:
            return float(match.group(1))
    return None


def calculate_urine_output_and_fluid_balance(patient_id: str, data: dict) -> dict:
    """Main calculation logic."""

    # Parse vital signs data - aggregate across all records
    vital_signs = data.get("vital_signs", [])
    if not vital_signs:
        return {"error": "No vital signs data found for this patient"}

    # Aggregate data across all vital_signs records
    weight = None
    total_urine_volume = 0.0
    total_output_volume = 0.0
    total_income_volume = 0.0
    total_drainage_volume = 0.0
    total_emesis_volume = 0.0
    has_output_total = False

    for vs in vital_signs:
        # Get weight from the first record that has it
        if weight is None:
            w = parse_numeric(vs.get("weight"))
            if w is not None and w > 0:
                weight = w

        # Accumulate urine output
        uv = parse_numeric(vs.get("urine_volume"))
        if uv is not None:
            total_urine_volume += uv

        # Accumulate total output volume
        otv = parse_numeric(vs.get("output_total_volume"))
        if otv is not None:
            total_output_volume += otv
            has_output_total = True

        # Accumulate income volume
        iv = parse_numeric(vs.get("income_volume"))
        if iv is not None:
            total_income_volume += iv

        # Accumulate drainage volume
        dv = parse_numeric(vs.get("drainage_volume"))
        if dv is not None:
            total_drainage_volume += dv

        # Accumulate emesis volume
        ev = parse_numeric(vs.get("emesis_volume"))
        if ev is not None:
            total_emesis_volume += ev

    if weight is None or weight == 0:
        return {"error": "Patient weight not available or is zero"}

    # Determine measurement period
    # 1. Try to extract from clinical notes
    extracted_hours = extract_measurement_period_hours(data.get("admission_data", []))
    if extracted_hours:
        hours = extracted_hours
    else:
        # 2. Calculate from admission_time to vital_signs measure_time
        from datetime import datetime
        admission_time = None
        adm_data = data.get("admission_data", [])
        if adm_data and isinstance(adm_data, list) and len(adm_data) > 0:
            adm_time_str = adm_data[0].get("admission_time")
            if adm_time_str:
                if isinstance(adm_time_str, str):
                    try:
                        admission_time = datetime.strptime(adm_time_str, "%Y-%m-%d %H:%M:%S")
                    except ValueError:
                        pass
                elif isinstance(adm_time_str, datetime):
                    admission_time = adm_time_str

        # Get latest vital signs measure_time
        latest_vs_time = None
        for vs in vital_signs:
            mt = vs.get("measure_time")
            if mt is not None:
                if isinstance(mt, str):
                    try:
                        mt_dt = datetime.strptime(mt, "%Y-%m-%d %H:%M:%S")
                        if latest_vs_time is None or mt_dt > latest_vs_time:
                            latest_vs_time = mt_dt
                    except ValueError:
                        pass
                elif isinstance(mt, datetime):
                    if latest_vs_time is None or mt > latest_vs_time:
                        latest_vs_time = mt

        if admission_time and latest_vs_time and latest_vs_time > admission_time:
            time_span = latest_vs_time - admission_time
            hours = max(time_span.total_seconds() / 3600.0, 1.0)
        else:
            # 3. Calculate from vital_signs time span
            measure_times = []
            for vs in vital_signs:
                mt = vs.get("measure_time")
                if mt is not None:
                    if isinstance(mt, str):
                        try:
                            measure_times.append(datetime.strptime(mt, "%Y-%m-%d %H:%M:%S"))
                        except ValueError:
                            pass
                    elif isinstance(mt, datetime):
                        measure_times.append(mt)
            if len(measure_times) >= 2:
                time_span = max(measure_times) - min(measure_times)
                hours = max(time_span.total_seconds() / 3600.0, 1.0)
            else:
                hours = 24.0

        # Sanity check: if calculated period is very short (< 6 hours) but urine output
        # is substantial (> 500 mL or > 10 mL/kg/h equivalent), default to 24 hours
        # as this is almost certainly a 24-hour collection in ICU setting
        if hours < 6 and total_urine_volume > 500:
            hours = 24.0
    urine_output_rate = total_urine_volume / (hours * weight)

    # Calculate fluid balance
    total_output = total_output_volume if has_output_total and total_output_volume > 0 else total_urine_volume + total_drainage_volume + total_emesis_volume
    net_fluid_balance = total_income_volume - total_output
    net_fluid_balance_per_kg = net_fluid_balance / weight
    intake_per_kg = total_income_volume / weight
    output_per_kg = total_output / weight

    # Oliguria assessment (< 0.5 mL/kg/h)
    is_oliguric = urine_output_rate < 0.5
    is_severely_oliguric = urine_output_rate < 0.3

    # KDIGO staging by urine output (duration-dependent)
    if urine_output_rate < 0.3 and hours >= 24:
        kdigo_uo_stage = "Stage 3"
        kdigo_uo_description = "< 0.3 mL/kg/h for >= 24h"
        kdigo_uo_stage_num = 3
    elif urine_output_rate < 0.3 and hours >= 12:
        # Severe oliguria/anuria > 12h also qualifies as Stage 3
        kdigo_uo_stage = "Stage 3"
        kdigo_uo_description = "< 0.3 mL/kg/h for >= 12h (anuria criteria)"
        kdigo_uo_stage_num = 3
    elif urine_output_rate < 0.5 and hours >= 12:
        kdigo_uo_stage = "Stage 2"
        kdigo_uo_description = "< 0.5 mL/kg/h for >= 12h"
        kdigo_uo_stage_num = 2
    elif urine_output_rate < 0.5 and hours >= 6:
        kdigo_uo_stage = "Stage 1"
        kdigo_uo_description = "< 0.5 mL/kg/h for >= 6h"
        kdigo_uo_stage_num = 1
    else:
        kdigo_uo_stage = "No AKI by UO criteria"
        kdigo_uo_description = ">= 0.5 mL/kg/h or duration < 6h"
        kdigo_uo_stage_num = 0

    # Parse creatinine data
    creatinine_results = data.get("creatinine_results", [])
    creatinine_current = None
    creatinine_previous = None

    if len(creatinine_results) >= 1:
        parsed = parse_numeric(creatinine_results[0].get("test_result"))
        if parsed is not None:
            creatinine_current = parsed
    if len(creatinine_results) >= 2:
        parsed = parse_numeric(creatinine_results[1].get("test_result"))
        if parsed is not None:
            creatinine_previous = parsed

    # Extract baseline creatinine from clinical notes first
    baseline_creatinine = extract_baseline_creatinine(data.get("admission_data", []), data.get("exam_data", []))

    # Fallback: use the earliest creatinine lab value as baseline
    if baseline_creatinine is None and len(creatinine_results) >= 2:
        # The last item in the desc-ordered list is the earliest result
        earliest_idx = len(creatinine_results) - 1
        earliest_cr = parse_numeric(creatinine_results[earliest_idx].get("test_result"))
        if earliest_cr is not None and earliest_cr > 0:
            baseline_creatinine = earliest_cr

    # KDIGO staging by creatinine
    kdigo_creatinine_stage = "Unknown"
    creatinine_ratio = None

    if baseline_creatinine and baseline_creatinine > 0 and creatinine_current:
        creatinine_ratio = creatinine_current / baseline_creatinine
        absolute_increase = creatinine_current - baseline_creatinine

        if creatinine_ratio >= 3.0 or creatinine_current >= 4.0:
            kdigo_creatinine_stage = "Stage 3"
        elif creatinine_ratio >= 2.0:
            kdigo_creatinine_stage = "Stage 2"
        elif creatinine_ratio >= 1.5 or absolute_increase >= 0.3:
            kdigo_creatinine_stage = "Stage 1"
        else:
            kdigo_creatinine_stage = "No AKI by creatinine criteria"

    # Overall KDIGO stage (worst of both)
    cr_stage_num = {"No AKI by creatinine criteria": 0, "Stage 1": 1, "Stage 2": 2, "Stage 3": 3}.get(kdigo_creatinine_stage, -1)
    overall_stage_num = max(kdigo_uo_stage_num, cr_stage_num)

    if overall_stage_num == 0:
        kdigo_overall_stage = "No AKI"
    elif overall_stage_num == 1:
        kdigo_overall_stage = "Stage 1"
    elif overall_stage_num == 2:
        kdigo_overall_stage = "Stage 2"
    elif overall_stage_num == 3:
        kdigo_overall_stage = "Stage 3"
    else:
        kdigo_overall_stage = "Unknown"

    # Fluid overload assessment
    fluid_overload_percent = (net_fluid_balance / (weight * 1000)) * 100  # % of body weight

    results = {
        "patient_id": patient_id,
        "weight_kg": weight,
        "measurement_period_hours": hours,
        "urine_output": {
            "total_ml": total_urine_volume,
            "rate_ml_kg_h": round(urine_output_rate, 4),
            "is_oliguric": is_oliguric,
            "is_severely_oliguric": is_severely_oliguric
        },
        "fluid_balance": {
            "total_intake_ml": total_income_volume,
            "total_output_ml": total_output,
            "net_balance_ml": round(net_fluid_balance, 1),
            "net_balance_ml_kg": round(net_fluid_balance_per_kg, 2),
            "intake_ml_kg": round(intake_per_kg, 2),
            "output_ml_kg": round(output_per_kg, 2),
            "fluid_overload_percent_body_weight": round(fluid_overload_percent, 2)
        },
        "creatinine": {
            "current_mg_dL": creatinine_current,
            "previous_mg_dL": creatinine_previous,
            "baseline_mg_dL": baseline_creatinine,
            "ratio_to_baseline": round(creatinine_ratio, 2) if creatinine_ratio else None
        },
        "kdigo_aki_staging": {
            "urine_output_stage": kdigo_uo_stage,
            "urine_output_criteria": kdigo_uo_description,
            "creatinine_stage": kdigo_creatinine_stage,
            "overall_stage": kdigo_overall_stage
        }
    }

    return results


async def main_async(patient_id: str):
    """Async main function."""
    data = await get_patient_data(patient_id)
    results = calculate_urine_output_and_fluid_balance(patient_id, data)

    print("=" * 70)
    print("URINE OUTPUT AND FLUID BALANCE ASSESSMENT")
    print("=" * 70)
    print(f"Patient ID: {results.get('patient_id', 'N/A')}")
    print(f"Weight: {results.get('weight_kg', 'N/A')} kg")
    print(f"Measurement Period: {results.get('measurement_period_hours', 'N/A')} hours")
    print()

    uo = results.get("urine_output", {})
    print("--- URINE OUTPUT ---")
    print(f"  Total Urine Output:        {uo.get('total_ml', 'N/A')} mL")
    print(f"  Urine Output Rate:         {uo.get('rate_ml_kg_h', 'N/A')} mL/kg/h")
    print(f"  Oliguric (<0.5 mL/kg/h):   {'YES' if uo.get('is_oliguric') else 'NO'}")
    print(f"  Severely Oliguric (<0.3):  {'YES' if uo.get('is_severely_oliguric') else 'NO'}")
    print()

    fb = results.get("fluid_balance", {})
    print("--- FLUID BALANCE ---")
    print(f"  Total Intake:              {fb.get('total_intake_ml', 'N/A')} mL")
    print(f"  Total Output:              {fb.get('total_output_ml', 'N/A')} mL")
    print(f"  Net Fluid Balance:         {fb.get('net_balance_ml', 'N/A')} mL")
    print(f"  Net Balance per kg:        {fb.get('net_balance_ml_kg', 'N/A')} mL/kg")
    print(f"  Intake per kg:             {fb.get('intake_ml_kg', 'N/A')} mL/kg")
    print(f"  Output per kg:             {fb.get('output_ml_kg', 'N/A')} mL/kg")
    print(f"  Fluid Overload (% BW):     {fb.get('fluid_overload_percent_body_weight', 'N/A')}%")
    print()

    cr = results.get("creatinine", {})
    print("--- CREATININE ---")
    print(f"  Current Creatinine:        {cr.get('current_mg_dL', 'N/A')} mg/dL")
    print(f"  Previous Creatinine:       {cr.get('previous_mg_dL', 'N/A')} mg/dL")
    print(f"  Baseline Creatinine:       {cr.get('baseline_mg_dL', 'N/A')} mg/dL")
    print(f"  Ratio to Baseline:         {cr.get('ratio_to_baseline', 'N/A')}x")
    print()

    kdigo = results.get("kdigo_aki_staging", {})
    print("--- KDIGO AKI STAGING ---")
    print(f"  Urine Output Stage:        {kdigo.get('urine_output_stage', 'N/A')}")
    print(f"    Criteria:                {kdigo.get('urine_output_criteria', 'N/A')}")
    print(f"  Creatinine Stage:          {kdigo.get('creatinine_stage', 'N/A')}")
    print(f"  Overall KDIGO Stage:       {kdigo.get('overall_stage', 'N/A')}")
    print("=" * 70)

    # Also output JSON for programmatic use
    print()
    print("JSON OUTPUT:")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Urine Output and Fluid Balance Calculator")
    parser.add_argument("--patient_id", required=True, help="The unique patient identifier")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))
