#!/usr/bin/env python3
"""
Pediatric Ins and Outs Calculator

Calculates and tracks pediatric fluid balance (intake vs output) by weight
and time, with clinical interpretation for resuscitation management.
"""

import argparse
import json
import asyncio
import os
from datetime import datetime

from mymcp.manager import MCPManager


async def query_db(manager, sql):
    """Execute a read-only SQL query via MCP and return result rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    # Result format: '[{"sql_id": 0, "result": [...]}]'
    parsed = json.loads(result)
    if isinstance(parsed, list) and len(parsed) > 0:
        res = parsed[0].get("result", [])
        # Handle case where result is a string (e.g., "No results returned")
        if isinstance(res, list):
            return res
        return []
    return []


def safe_float(val, default=0.0):
    """Safely convert a value to float."""
    if val is None:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


async def calculate_fluid_balance(patient_id: str):
    """Calculate pediatric fluid balance for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # --- Step 1: Get patient weight ---
        weight_sql = f"""
        SELECT CAST(weight AS FLOAT) AS weight_kg
        FROM vital_signs
        WHERE patient_id = '{patient_id}' AND is_valid = true
          AND weight IS NOT NULL AND weight != ''
        ORDER BY measure_time DESC NULLS LAST LIMIT 1
        """
        weight_result = await query_db(manager, weight_sql)
        weight_kg = None
        if weight_result and len(weight_result) > 0:
            weight_kg = safe_float(weight_result[0].get("weight_kg"), None)
            if weight_kg == 0:
                weight_kg = None

        # Fallback: check anesthesia record
        if weight_kg is None:
            anes_weight_sql = f"""
            SELECT weight AS weight_kg
            FROM anethesia_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND weight IS NOT NULL
            ORDER BY create_time DESC NULLS LAST LIMIT 1
            """
            anes_weight_result = await query_db(manager, anes_weight_sql)
            if anes_weight_result and len(anes_weight_result) > 0:
                weight_kg = safe_float(anes_weight_result[0].get("weight_kg"), None)

        # --- Step 2: Get intake from order_inpatient (IV fluids) ---
        intake_sql = f"""
        SELECT order_name, once_dose, dose_unit, frequency, usage,
               order_type, order_class, drug_flag, specification,
               quantity, quantity_unit,
               order_begin_time, order_end_time, order_state_name
        FROM order_inpatient
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY order_begin_time
        """
        intake_result = await query_db(manager, intake_sql)

        total_intake_ml = 0.0
        intake_details = []

        for order in intake_result:
            order_name = order.get("order_name") or ""
            once_dose = order.get("once_dose")
            dose_unit = (order.get("dose_unit") or "").lower()
            frequency = order.get("frequency") or ""
            usage_val = order.get("usage") or ""
            order_type = (order.get("order_type") or "").lower()
            specification = order.get("specification") or ""
            quantity = order.get("quantity")
            quantity_unit = (order.get("quantity_unit") or "").lower()
            order_state = (order.get("order_state_name") or "").lower()
            drug_flag = order.get("drug_flag") or "0"

            # Skip cancelled orders
            if order_state in ["cancelled", "stopped", "discontinued"]:
                continue

            # Determine if this is an IV fluid order
            is_fluid = False
            fluid_volume_ml = 0.0

            # Check order_type = IV Fluids
            if "iv" in order_type and "fluid" in order_type:
                is_fluid = True
            # Check by name keywords
            elif any(kw in order_name.lower() for kw in [
                "sodium chloride", "saline", "lactated ringer", "ringer",
                "d5", "dextrose", "plasmalyte", "normosol", "bolus",
                "ns ", "0.9%", "lr ", "d5w", "d5ns", "d5lr"
            ]):
                is_fluid = True
            # Check for IV medication with large fluid volume
            elif drug_flag == "1" and "intravenous" in usage_val.lower():
                dose_val = safe_float(once_dose)
                if dose_val >= 50 and "ml" in dose_unit:
                    is_fluid = True

            if is_fluid:
                # Determine volume from once_dose or quantity
                dose_val = safe_float(once_dose)
                qty_val = safe_float(quantity)

                if dose_val > 0 and "ml" in dose_unit:
                    fluid_volume_ml = dose_val
                elif dose_val > 0 and "l" in dose_unit and "ml" not in dose_unit:
                    fluid_volume_ml = dose_val * 1000
                elif qty_val > 0 and "ml" in quantity_unit:
                    fluid_volume_ml = qty_val
                elif qty_val > 0 and "l" in quantity_unit and "ml" not in quantity_unit:
                    fluid_volume_ml = qty_val * 1000

                # Estimate doses based on frequency
                freq_lower = frequency.lower()
                if "once" in freq_lower or "stat" in freq_lower:
                    multiplier = 1
                elif "continuous" in freq_lower:
                    multiplier = 1  # Total volume already specified
                elif "bid" in freq_lower or "twice" in freq_lower:
                    multiplier = 2
                elif "tid" in freq_lower or "three" in freq_lower:
                    multiplier = 3
                elif "qid" in freq_lower or "four" in freq_lower:
                    multiplier = 4
                else:
                    multiplier = 1  # Default to 1 for unknown

                volume = fluid_volume_ml * multiplier
                total_intake_ml += volume
                intake_details.append({
                    "source": order_name,
                    "specification": specification,
                    "dose_ml": fluid_volume_ml,
                    "frequency": frequency,
                    "usage": usage_val,
                    "estimated_total_ml": volume
                })

        # --- Step 3: Get output from vital_signs ---
        output_vs_sql = f"""
        SELECT measure_time,
               urine_volume, drainage_volume, emesis_volume,
               output_total_volume, income_volume, defecate_frequency
        FROM vital_signs
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY measure_time
        """
        output_vs_result = await query_db(manager, output_vs_sql)

        total_urine_vs = 0.0
        total_drainage_vs = 0.0
        total_emesis_vs = 0.0
        total_output_vs = 0.0
        total_income_vs = 0.0
        total_defecate_freq = 0
        stool_count = 0

        for rec in output_vs_result:
            total_urine_vs += safe_float(rec.get("urine_volume"))
            total_drainage_vs += safe_float(rec.get("drainage_volume"))
            total_emesis_vs += safe_float(rec.get("emesis_volume"))
            total_output_vs += safe_float(rec.get("output_total_volume"))
            total_income_vs += safe_float(rec.get("income_volume"))
            def_freq = safe_float(rec.get("defecate_frequency"), 0)
            if def_freq > 0:
                total_defecate_freq += int(def_freq)
                stool_count += 1

        # --- Step 4: Get output from anesthesia_record ---
        output_anes_sql = f"""
        SELECT urine_volume, blood_lossed
        FROM anethesia_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        """
        output_anes_result = await query_db(manager, output_anes_sql)

        total_urine_anes = 0.0
        total_blood_loss_anes = 0.0
        for rec in output_anes_result:
            total_urine_anes += safe_float(rec.get("urine_volume"))
            total_blood_loss_anes += safe_float(rec.get("blood_lossed"))

        # --- Step 5: Calculate totals ---
        # Add income_volume from vital_signs to intake if present
        total_intake_ml += total_income_vs

        # Calculate total output: prefer output_total_volume if available,
        # otherwise sum individual components
        if total_output_vs > 0:
            total_output_ml = total_output_vs
        else:
            total_output_ml = (total_urine_vs + total_drainage_vs +
                               total_emesis_vs + total_urine_anes +
                               total_blood_loss_anes)

        # Total urine output from all sources
        total_urine_ml = total_urine_vs + total_urine_anes

        # --- Step 6: Derive metrics ---
        net_balance_ml = total_intake_ml - total_output_ml

        if weight_kg and weight_kg > 0:
            net_balance_ml_kg = round(net_balance_ml / weight_kg, 2)
            intake_ml_kg = round(total_intake_ml / weight_kg, 2)
            output_ml_kg = round(total_output_ml / weight_kg, 2)
        else:
            net_balance_ml_kg = None
            intake_ml_kg = None
            output_ml_kg = None

        # Calculate monitoring period for UOP rate
        hours_monitored = None
        uop_ml_kg_hr = None

        time_sql = f"""
        SELECT MIN(measure_time) AS first_time, MAX(measure_time) AS last_time
        FROM vital_signs
        WHERE patient_id = '{patient_id}' AND is_valid = true
          AND measure_time IS NOT NULL
        """
        time_result = await query_db(manager, time_sql)
        if time_result and len(time_result) > 0:
            first = time_result[0].get("first_time")
            last = time_result[0].get("last_time")
            if first and last:
                if isinstance(first, str):
                    first = datetime.fromisoformat(first.replace("Z", "+00:00"))
                if isinstance(last, str):
                    last = datetime.fromisoformat(last.replace("Z", "+00:00"))
                delta_hours = (last - first).total_seconds() / 3600
                if delta_hours > 0:
                    hours_monitored = round(delta_hours, 2)

        # Calculate UOP rate if we have data
        if total_urine_ml > 0 and weight_kg and weight_kg > 0:
            if hours_monitored and hours_monitored > 0:
                uop_ml_kg_hr = round(total_urine_ml / weight_kg / hours_monitored, 2)

        # --- Step 7: Clinical Interpretation ---
        interpretation_parts = []

        # Assess net balance in context of dehydration
        if net_balance_ml > 0:
            if weight_kg and net_balance_ml_kg is not None and net_balance_ml_kg > 20:
                interpretation_parts.append(
                    f"Significant positive fluid balance (+{net_balance_ml_kg} mL/kg). "
                    f"Monitor for signs of fluid overload—periorbital edema, crackles, hepatomegaly, worsening "
                    f"respiratory distress. In hypernatremic dehydration, positive balance is expected during "
                    f"repletion but must be carefully controlled to avoid too-rapid sodium correction."
                )
            elif weight_kg and net_balance_ml_kg is not None and net_balance_ml_kg > 0:
                interpretation_parts.append(
                    f"Positive fluid balance (+{net_balance_ml_kg} mL/kg). "
                    f"In dehydration resuscitation, a positive balance is expected. Monitor that sodium "
                    f"correction stays within safe limits (≤10-12 mEq/L per 24 hours for hypernatremia)."
                )
            else:
                interpretation_parts.append(
                    f"Positive fluid balance of {net_balance_ml:.0f} mL."
                )
        elif net_balance_ml < 0:
            if weight_kg and net_balance_ml_kg is not None and net_balance_ml_kg < -10:
                interpretation_parts.append(
                    f"Significant negative fluid balance ({net_balance_ml_kg} mL/kg). "
                    f"This indicates ongoing losses are outpacing intake—dehydration is worsening. "
                    f"Increase fluid rate or add replacement for ongoing stool losses. Reassess "
                    f"perfusion, mental status, and electrolytes frequently."
                )
            else:
                balance_str = f"{net_balance_ml_kg} mL/kg" if net_balance_ml_kg is not None else f"{net_balance_ml:.0f} mL"
                interpretation_parts.append(
                    f"Negative fluid balance ({balance_str}). "
                    f"Ongoing losses exceed current intake. Consider increasing fluid rate "
                    f"or supplementing with replacement fluids for measured stool output."
                )
        else:
            interpretation_parts.append(
                "Neutral fluid balance. Continue monitoring."
            )

        # Assess urine output
        if uop_ml_kg_hr is not None:
            if uop_ml_kg_hr < 0.5:
                interpretation_parts.append(
                    f"UOP {uop_ml_kg_hr} mL/kg/hr is critically low (<0.5), indicating severe renal hypoperfusion. "
                    f"Aggressive resuscitation needed—consider isotonic bolus (20 mL/kg NS). "
                    f"Monitor for signs of acute kidney injury."
                )
            elif uop_ml_kg_hr < 1.0:
                interpretation_parts.append(
                    f"UOP {uop_ml_kg_hr} mL/kg/hr is inadequate (<1.0), suggesting insufficient renal perfusion. "
                    f"Continue fluid resuscitation; target ≥1 mL/kg/hr. Reassess after each intervention."
                )
            elif uop_ml_kg_hr <= 2.0:
                interpretation_parts.append(
                    f"UOP {uop_ml_kg_hr} mL/kg/hr is adequate (1-2 mL/kg/hr), suggesting improving renal perfusion. "
                    f"Continue current plan and monitor."
                )
            else:
                interpretation_parts.append(
                    f"UOP {uop_ml_kg_hr} mL/kg/hr is generous (>2 mL/kg/hr). Consider whether "
                    f"fluid rate can be tapered or if diuresis signals recovery from dehydration."
                )
        elif total_urine_ml == 0:
            interpretation_parts.append(
                "No urine output recorded. In the setting of severe dehydration with poor perfusion "
                "(delayed cap refill, diminished pulses, cool extremities, tachycardia), this is "
                "concerning for inadequate renal perfusion and possible acute kidney injury. "
                "Consider Foley catheter placement for accurate hourly UOP monitoring. "
                "Reassess after initial fluid bolus—if UOP remains absent, escalate resuscitation."
            )

        # Assess resuscitation volume relative to estimated deficit
        if weight_kg and weight_kg > 0 and intake_ml_kg is not None:
            # For severe dehydration: ~10% body weight deficit = 100 mL/kg
            # For moderate: ~5% = 50 mL/kg
            severe_deficit_ml = 100 * weight_kg
            moderate_deficit_ml = 50 * weight_kg
            interpretation_parts.append(
                f"Current total intake: {total_intake_ml:.0f} mL ({intake_ml_kg:.1f} mL/kg). "
                f"For context: 5% dehydration deficit ≈ {moderate_deficit_ml:.0f} mL, "
                f"10% dehydration deficit ≈ {severe_deficit_ml:.0f} mL. "
                f"Ongoing stool losses should be measured and replaced mL-for-mL on top of "
                f"maintenance + deficit replacement."
            )

        # Stool loss guidance
        if total_defecate_freq > 0:
            avg_stool_vol_per_kg = 5  # estimate ~5 mL/kg per diarrheal stool in toddlers
            estimated_stool_loss = total_defecate_freq * avg_stool_vol_per_kg * (weight_kg or 1)
            interpretation_parts.append(
                f"Stool frequency recorded: {total_defecate_freq} episode(s) across {stool_count} "
                f"measurement interval(s). Estimated diarrheal stool losses: ~{estimated_stool_loss:.0f} mL "
                f"(~{total_defecate_freq} × ~{avg_stool_vol_per_kg} mL/kg × {weight_kg} kg). "
                f"Replace ongoing stool losses mL-for-mL with an isotonic or near-isotonic solution "
                f"in addition to maintenance + deficit correction fluids."
            )

        # Hypernatremia-specific guidance
        interpretation_parts.append(
            "Hypernatremia Reminder: In hypernatremic dehydration, correct sodium no faster than "
            "0.5 mEq/L/hr (≤10-12 mEq/L per 24 hrs) to minimize cerebral edema risk. "
            "Recheck serum sodium every 2-4 hours during active correction. "
            "If the patient develops altered mental status or seizures during correction, "
            "consider too-rapid correction and administer hypertonic saline (3% NaCl) emergently."
        )

        interpretation = " ".join(interpretation_parts)

        # --- Build output ---
        result = {
            "patient_id": patient_id,
            "weight_kg": weight_kg,
            "total_intake_ml": round(total_intake_ml, 1),
            "total_output_ml": round(total_output_ml, 1),
            "net_balance_ml": round(net_balance_ml, 1),
            "net_balance_ml_kg": net_balance_ml_kg,
            "intake_ml_kg": intake_ml_kg,
            "output_ml_kg": output_ml_kg,
            "total_urine_ml": round(total_urine_ml, 1),
            "hours_monitored": hours_monitored,
            "uop_ml_kg_hr": uop_ml_kg_hr,
            "intake_details": intake_details,
            "output_components": {
                "urine_vital_signs_ml": round(total_urine_vs, 1),
                "drainage_vital_signs_ml": round(total_drainage_vs, 1),
                "emesis_vital_signs_ml": round(total_emesis_vs, 1),
                "output_total_vital_signs_ml": round(total_output_vs, 1),
                "urine_anesthesia_ml": round(total_urine_anes, 1),
                "blood_loss_anesthesia_ml": round(total_blood_loss_anes, 1),
                "stool_episodes": total_defecate_freq,
                "stool_measurement_intervals": stool_count
            },
            "interpretation": interpretation
        }

        # Print formatted report
        print("=" * 60)
        print("PEDIATRIC INS AND OUTS - FLUID BALANCE REPORT")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"Weight: {weight_kg} kg")
        print()
        print("--- INTAKE ---")
        print(f"Total Intake: {total_intake_ml:.0f} mL", end="")
        if intake_ml_kg is not None:
            print(f" ({intake_ml_kg:.1f} mL/kg)")
        else:
            print()
        for d in intake_details:
            print(f"  * {d['source']}: {d['estimated_total_ml']:.0f} mL ({d['specification']}, {d['frequency']}, {d['usage']})")
        print()
        print("--- OUTPUT ---")
        print(f"Total Output: {total_output_ml:.0f} mL", end="")
        if output_ml_kg is not None:
            print(f" ({output_ml_kg:.1f} mL/kg)")
        else:
            print()
        print(f"  Urine (vital signs): {total_urine_vs:.0f} mL")
        print(f"  Drainage: {total_drainage_vs:.0f} mL")
        print(f"  Emesis: {total_emesis_vs:.0f} mL")
        print(f"  Urine (anesthesia): {total_urine_anes:.0f} mL")
        print(f"  Blood loss (anesthesia): {total_blood_loss_anes:.0f} mL")
        print(f"  Stool episodes: {total_defecate_freq} (across {stool_count} measurement interval(s))")
        print()
        print("--- NET BALANCE ---")
        print(f"Net Balance: {net_balance_ml:.0f} mL", end="")
        if net_balance_ml_kg is not None:
            print(f" ({net_balance_ml_kg:.1f} mL/kg)")
        else:
            print()
        print()
        print("--- URINE OUTPUT RATE ---")
        if uop_ml_kg_hr is not None:
            print(f"UOP: {uop_ml_kg_hr:.2f} mL/kg/hr (over {hours_monitored} hrs)")
        else:
            print("UOP rate: Cannot calculate - requires Foley catheter and time-stamped recordings")
        print()
        print("--- INTERPRETATION ---")
        print(interpretation)
        print("=" * 60)

        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Pediatric Ins and Outs Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for fluid balance calculation"
    )
    args = parser.parse_args()
    asyncio.run(calculate_fluid_balance(args.patient_id))


if __name__ == "__main__":
    main()
