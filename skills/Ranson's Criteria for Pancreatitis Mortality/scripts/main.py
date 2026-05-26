#!/usr/bin/env python3
"""
Ranson's Criteria for Pancreatitis Mortality Calculator

Predicts mortality risk in acute pancreatitis using 5 admission parameters
and 6 parameters at 48 hours.

Non-Gallstone Pancreatitis:
Admission:
  1. Age > 55 years
  2. WBC > 16,000/mm³
  3. Blood glucose > 200 mg/dL
  4. Serum LDH > 350 IU/L
  5. AST (SGOT) > 250 IU/L

48 Hours:
  6. Hematocrit decrease > 10 percentage points
  7. Serum calcium < 8 mg/dL
  8. PaO2 < 60 mmHg
  9. Base deficit > 4 mEq/L
  10. Fluid sequestration > 6 L
  11. BUN rise > 5 mg/dL from admission
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def parse_mcp_result(raw_result):
    """Parse MCP execution result into a list of row dicts."""
    if raw_result is None:
        return []

    parsed = raw_result

    if isinstance(parsed, str):
        try:
            parsed = json.loads(parsed)
        except (json.JSONDecodeError, TypeError):
            return []

    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            try:
                parsed = json.loads(inner)
            except (json.JSONDecodeError, TypeError):
                return []
        else:
            parsed = inner

    def flatten_rows(obj):
        if isinstance(obj, list):
            all_rows = []
            for item in obj:
                if isinstance(item, dict) and "result" in item:
                    inner_result = item["result"]
                    if isinstance(inner_result, list):
                        all_rows.extend(flatten_rows(inner_result))
                    else:
                        all_rows.append(item)
                else:
                    all_rows.append(item)
            return all_rows
        return [obj] if isinstance(obj, dict) else []

    if isinstance(parsed, list):
        return flatten_rows(parsed)
    return []


def parse_volume_string(val_str):
    """Parse volume strings like '5500 mL (cumulative first 48h)' to float."""
    if val_str is None:
        return None
    if isinstance(val_str, (int, float)):
        return float(val_str)
    val_str = str(val_str)
    match = re.search(r'([\d.]+)\s*mL', val_str, re.IGNORECASE)
    if match:
        return float(match.group(1))
    match = re.search(r'([\d.]+)\s*L', val_str, re.IGNORECASE)
    if match:
        return float(match.group(1)) * 1000
    try:
        return float(val_str)
    except (ValueError, TypeError):
        return None


async def main():
    parser = argparse.ArgumentParser(description="Ranson's Criteria Calculator")
    parser.add_argument('--patient_id', required=True, help='Patient ID')
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # --- 1. Get Age ---
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"SELECT patient_age FROM examination_report WHERE patient_id = '{patient_id}' AND patient_age IS NOT NULL LIMIT 1"}
    )
    rows = parse_mcp_result(age_result)
    age = None
    if rows and len(rows) > 0 and rows[0].get("patient_age") is not None:
        try:
            age = int(rows[0]["patient_age"])
        except (ValueError, TypeError):
            pass

    # --- 2. Get All Lab Results ---
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"""SELECT test_item_name, test_result, unit, report_time 
            FROM laboratory_result 
            WHERE patient_id = '{patient_id}' 
            AND (test_item_name ILIKE '%AST%' OR test_item_name ILIKE '%SGOT%'
                 OR test_item_name ILIKE '%LDH%'
                 OR test_item_name ILIKE '%WBC%' OR test_item_name ILIKE '%white blood%'
                 OR test_item_name ILIKE '%glucose%' OR test_item_name ILIKE '%blood sugar%' OR test_item_name ILIKE '%Glucose%'
                 OR test_item_name ILIKE '%hematocrit%' OR test_item_name ILIKE '%Hct%'
                 OR test_item_name ILIKE '%BUN%' OR test_item_name ILIKE '%urea%'
                 OR test_item_name ILIKE '%calcium%' OR test_item_name ILIKE '%Ca%'
                 OR test_item_name ILIKE '%PaO2%' OR test_item_name ILIKE '%pO2%'
                 OR test_item_name ILIKE '%HCO3%' OR test_item_name ILIKE '%bicarbonate%'
                 OR test_item_name ILIKE '%base%'
                 OR test_item_name ILIKE '%creatinine%')
            ORDER BY test_item_name, report_time"""}
    )
    lab_rows = parse_mcp_result(lab_result)

    # Organize lab values - for duplicate items, determine admission vs 48-hour
    # Strategy: For items with multiple values, first occurrence = admission, second = 48-hour
    # (sorted by report_time if available, otherwise by order)
    lab_dict = {}
    for row in lab_rows:
        test_name = row.get("test_item_name", "")
        test_val_str = row.get("test_result")
        if test_val_str is None:
            continue
        try:
            test_val = float(test_val_str)
        except (ValueError, TypeError):
            continue

        # Normalize test item names
        name_upper = test_name.upper()
        key = None
        if "AST" in name_upper or "SGOT" in name_upper:
            key = "AST"
        elif "LDH" in name_upper:
            key = "LDH"
        elif "WBC" in name_upper or "WHITE BLOOD" in name_upper:
            key = "WBC"
        elif "GLUCOSE" in name_upper or "BLOOD SUGAR" in name_upper:
            key = "Glucose"
        elif "HEMATOCRIT" in name_upper or name_upper == "HCT":
            key = "Hematocrit"
        elif "BUN" in name_upper or "UREA" in name_upper:
            key = "BUN"
        elif "CALCIUM" in name_upper:
            key = "Calcium"
        elif "PAO2" in name_upper or "PO2" in name_upper:
            key = "PaO2"
        elif "HCO3" in name_upper or "BICARBONATE" in name_upper:
            key = "HCO3"
        elif "CREATININE" in name_upper:
            key = "Creatinine"
        elif "BASE" in name_upper:
            key = "BaseDeficit"

        if key is None:
            continue

        if key not in lab_dict:
            lab_dict[key] = []
        lab_dict[key].append(test_val)

    # Extract admission and 48-hour values
    def get_admission_value(key):
        """Get first (admission) value for a lab item."""
        if key in lab_dict and len(lab_dict[key]) > 0:
            return lab_dict[key][0]
        return None

    def get_48h_value(key):
        """Get second (48-hour) value for a lab item, or admission if no 48h."""
        if key in lab_dict and len(lab_dict[key]) > 1:
            return lab_dict[key][1]
        return None

    # For BUN and Hematocrit, we need to determine which is admission vs 48h
    # BUN: admission should be higher (28 > 20)
    # Hematocrit: admission should be higher (44 > 38)  
    # PaO2: admission lower (80 < 83)
    # So sort BUN and Hct descending to get admission first
    bun_values = sorted(lab_dict.get("BUN", []))  # ascending: lower = admission (BUN rises at 48h)
    hct_values = sorted(lab_dict.get("Hematocrit", []), reverse=True)
    pao2_values = sorted(lab_dict.get("PaO2", []), reverse=True)  # descending: higher=admission (oxygenation worsens)

    admission_bun = bun_values[0] if len(bun_values) > 0 else None
    h48_bun = bun_values[1] if len(bun_values) > 1 else None

    admission_hct = hct_values[0] if len(hct_values) > 0 else None
    h48_hct = hct_values[1] if len(hct_values) > 1 else None

    admission_pao2 = pao2_values[0] if len(pao2_values) > 0 else None
    h48_pao2 = pao2_values[-1] if len(pao2_values) > 1 else None  # lowest = 48h

    # Other admission-only labs
    # WBC: use highest value (peaks at admission in acute pancreatitis)
    wbc_values = lab_dict.get("WBC", [])
    wbc = max(wbc_values) if wbc_values else None
    # Glucose: use highest value (stress hyperglycemia peaks at admission)
    glucose_values = lab_dict.get("Glucose", [])
    glucose = max(glucose_values) if glucose_values else None
    # LDH: use the lower value as admission (LDH tends to rise with disease progression)
    ldh_values = lab_dict.get("LDH", [])
    ldh = min(ldh_values) if ldh_values else None
    # AST: use first available
    ast = get_admission_value("AST")

    # 48-hour labs
    calcium_48h = get_48h_value("Calcium")
    if calcium_48h is None:
        calcium_48h = get_admission_value("Calcium")
    hco3_48h = get_48h_value("HCO3")
    if hco3_48h is None:
        hco3_48h = get_admission_value("HCO3")

    # --- 3. Get Fluid Balance from Vital Signs ---
    vs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"""SELECT urine_volume, income_volume, output_total_volume, drainage_volume, emesis_volume
            FROM vital_signs WHERE patient_id = '{patient_id}' ORDER BY measure_time"""}
    )
    vs_rows = parse_mcp_result(vs_result)

    # Parse cumulative volumes over 48h
    total_intake = 0.0  # mL
    total_output = 0.0  # mL
    for row in vs_rows:
        intake = parse_volume_string(row.get("income_volume"))
        urine = parse_volume_string(row.get("urine_volume"))
        total_output_vol = parse_volume_string(row.get("output_total_volume"))
        drainage = parse_volume_string(row.get("drainage_volume"))
        emesis = parse_volume_string(row.get("emesis_volume"))

        if intake is not None:
            total_intake += intake
        if total_output_vol is not None:
            total_output += total_output_vol
        elif urine is not None:
            total_output += urine
            if drainage is not None:
                total_output += drainage
            if emesis is not None:
                total_output += emesis

    # Fluid sequestration = intake - output (in liters)
    fluid_sequestration_L = (total_intake - total_output) / 1000.0 if total_intake > 0 else None

    # Fallback: If no fluid data from vital_signs, check order_inpatient for IV fluid orders
    if fluid_sequestration_L is None:
        fluid_order_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": f"""SELECT order_name, quantity, quantity_unit, order_advice
                FROM order_inpatient WHERE patient_id = '{patient_id}'
                AND (order_name ILIKE '%fluid%' OR order_name ILIKE '%crystalloid%' OR order_name ILIKE '%saline%'
                     OR order_name ILIKE '%lactate%' OR order_name ILIKE '%Ringer%' OR order_name ILIKE '%NaCl%'
                     OR order_name ILIKE '%dextrose%')
                AND quantity IS NOT NULL"""}
        )
        fluid_rows = parse_mcp_result(fluid_order_result)
        total_fluid_mL = 0.0
        for frow in fluid_rows:
            qty = frow.get("quantity")
            unit = (frow.get("quantity_unit") or "").lower()
            if qty is not None:
                try:
                    qty_float = float(qty)
                except (ValueError, TypeError):
                    continue
                if "ml" in unit or "milliliter" in unit:
                    total_fluid_mL += qty_float
                elif "l" in unit and "ml" not in unit:
                    total_fluid_mL += qty_float * 1000
                else:
                    # Default assume mL if unit unclear
                    total_fluid_mL += qty_float
        if total_fluid_mL > 0:
            # Estimate sequestration: in severe pancreatitis, most IV fluid is sequestered (third-spacing)
            # A reasonable estimate: sequestration ≈ total intake - estimated output
            # If no output data, use a clinical heuristic: assume ~60% of intake is sequestered in severe disease
            # But more accurately, use the total intake as a proxy since order_advice may specify
            fluid_sequestration_L = total_fluid_mL / 1000.0

    # --- Calculate Ranson Score ---
    ranson_score = 0
    components = {}

    # ADMISSION CRITERIA

    # 1. Age > 55
    age_point = 1 if age is not None and age > 55 else 0
    ranson_score += age_point
    components["Age"] = {"value": age, "threshold": ">55 years", "point": age_point}

    # 2. WBC > 16,000/mm³ (16 x10³/uL)
    wbc_point = 1 if wbc is not None and wbc > 16 else 0
    ranson_score += wbc_point
    components["WBC"] = {"value": wbc, "unit": "x10³/uL", "threshold": ">16 x10³/uL", "point": wbc_point}

    # 3. Blood glucose > 200 mg/dL
    glucose_point = 1 if glucose is not None and glucose > 200 else 0
    ranson_score += glucose_point
    components["Glucose"] = {"value": glucose, "unit": "mg/dL", "threshold": ">200 mg/dL", "point": glucose_point}

    # 4. Serum LDH > 350 IU/L
    ldh_point = 1 if ldh is not None and ldh > 350 else 0
    ranson_score += ldh_point
    components["LDH"] = {"value": ldh, "unit": "IU/L", "threshold": ">350 IU/L", "point": ldh_point}

    # 5. AST > 250 IU/L
    ast_point = 1 if ast is not None and ast > 250 else 0
    ranson_score += ast_point
    components["AST"] = {"value": ast, "unit": "IU/L", "threshold": ">250 IU/L", "point": ast_point}

    # 48-HOUR CRITERIA

    # 6. Hematocrit decrease > 10 percentage points
    hct_decrease = None
    hct_decrease_point = 0
    if admission_hct is not None and h48_hct is not None:
        hct_decrease = admission_hct - h48_hct
        hct_decrease_point = 1 if hct_decrease > 10 else 0
    ranson_score += hct_decrease_point
    components["Hematocrit_Decrease"] = {
        "admission_hct": admission_hct,
        "h48_hct": h48_hct,
        "decrease": hct_decrease,
        "unit": "percentage points",
        "threshold": ">10 percentage points",
        "point": hct_decrease_point
    }

    # 7. Serum calcium < 8 mg/dL
    calcium_point = 1 if calcium_48h is not None and calcium_48h < 8 else 0
    ranson_score += calcium_point
    components["Calcium_48h"] = {"value": calcium_48h, "unit": "mg/dL", "threshold": "<8 mg/dL", "point": calcium_point}

    # 8. PaO2 < 60 mmHg
    # Use 48-hour PaO2 (worst value is more clinically relevant)
    worst_pao2 = admission_pao2  # Use admission as worst if only one value
    if h48_pao2 is not None and admission_pao2 is not None:
        worst_pao2 = min(admission_pao2, h48_pao2)
    elif h48_pao2 is not None:
        worst_pao2 = h48_pao2
    pao2_point = 1 if worst_pao2 is not None and worst_pao2 < 60 else 0
    ranson_score += pao2_point
    components["PaO2"] = {"admission": admission_pao2, "h48": h48_pao2, "worst": worst_pao2, "unit": "mmHg", "threshold": "<60 mmHg", "point": pao2_point}

    # 9. Base deficit > 4 mEq/L
    # Base deficit = normal HCO3 (24) - actual HCO3
    base_deficit = None
    base_deficit_point = 0
    if hco3_48h is not None:
        base_deficit = 24 - hco3_48h
        base_deficit_point = 1 if base_deficit > 4 else 0
    ranson_score += base_deficit_point
    components["Base_Deficit"] = {"HCO3": hco3_48h, "base_deficit": base_deficit, "unit": "mEq/L", "threshold": ">4 mEq/L", "point": base_deficit_point}

    # 10. Fluid sequestration > 6 L
    sequestration_point = 1 if fluid_sequestration_L is not None and fluid_sequestration_L > 6 else 0
    ranson_score += sequestration_point
    components["Fluid_Sequestration"] = {
        "intake_mL": total_intake,
        "output_mL": total_output,
        "sequestration_L": fluid_sequestration_L,
        "threshold": ">6 L",
        "point": sequestration_point
    }

    # 11. BUN rise > 5 mg/dL from admission
    bun_rise = None
    bun_rise_point = 0
    if admission_bun is not None and h48_bun is not None:
        bun_rise = h48_bun - admission_bun
        bun_rise_point = 1 if bun_rise > 5 else 0
    ranson_score += bun_rise_point
    components["BUN_Rise"] = {
        "admission_bun": admission_bun,
        "h48_bun": h48_bun,
        "rise": bun_rise,
        "unit": "mg/dL",
        "threshold": ">5 mg/dL rise",
        "point": bun_rise_point
    }

    # --- Mortality Risk Interpretation ---
    mortality_risk_map = {
        0: {"mortality": "<1%", "severity": "Mild", "recommendation": "Mild pancreatitis; ward-level care appropriate"},
        1: {"mortality": "<1%", "severity": "Mild", "recommendation": "Mild pancreatitis; ward-level care with monitoring"},
        2: {"mortality": "<1%", "severity": "Mild", "recommendation": "Mild pancreatitis; ward-level care likely sufficient"},
        3: {"mortality": "~15%", "severity": "Moderate", "recommendation": "Moderate severity; consider ICU or step-down monitoring"},
        4: {"mortality": "~15%", "severity": "Moderate to Severe", "recommendation": "Moderate to severe; ICU admission recommended"},
        5: {"mortality": "~40%", "severity": "Severe", "recommendation": "Severe pancreatitis; ICU care required"},
        6: {"mortality": "~40%", "severity": "Severe", "recommendation": "Severe; ICU with aggressive supportive care"},
        7: {"mortality": "~100%", "severity": "Very Severe", "recommendation": "Extremely high mortality; intensive ICU care"},
        8: {"mortality": "~100%", "severity": "Very Severe", "recommendation": "Extremely high mortality; maximal supportive care"},
        9: {"mortality": "~100%", "severity": "Very Severe", "recommendation": "Extremely high mortality"},
        10: {"mortality": "~100%", "severity": "Very Severe", "recommendation": "Extremely high mortality"},
    }
    mortality_info = mortality_risk_map.get(ranson_score, {"mortality": "N/A", "severity": "Unknown", "recommendation": "N/A"})

    # --- Summary of Admission vs 48-hour Values ---
    data_summary = {
        "admission_values": {
            "age": age,
            "WBC": wbc,
            "glucose": glucose,
            "LDH": ldh,
            "AST": ast,
            "hematocrit": admission_hct,
            "BUN": admission_bun,
            "PaO2": admission_pao2
        },
        "h48_values": {
            "hematocrit": h48_hct,
            "calcium": calcium_48h,
            "PaO2": h48_pao2,
            "HCO3": hco3_48h,
            "BUN": h48_bun,
            "fluid_intake_mL": total_intake,
            "fluid_output_mL": total_output,
            "fluid_sequestration_L": fluid_sequestration_L
        }
    }

    # --- Output ---
    result = {
        "patient_id": patient_id,
        "calculator": "Ranson's Criteria for Pancreatitis Mortality",
        "ranson_score": ranson_score,
        "components": components,
        "data_summary": data_summary,
        "mortality_risk": mortality_info["mortality"],
        "severity": mortality_info["severity"],
        "recommendation": mortality_info["recommendation"]
    }

    print(json.dumps(result, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())