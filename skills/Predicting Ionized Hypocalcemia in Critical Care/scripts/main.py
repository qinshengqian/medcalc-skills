#!/usr/bin/env python3
"""
Predicting Ionized Hypocalcemia in Critical Care
Uses the validated Yap-Goldwasser ICa model to estimate ionized calcium
from total calcium, albumin, and anion gap components (Na, Cl, tCO2).

Reference:
  Yap E et al. J Appl Lab Med 2020;5(1):4-14. doi:10.1373/jalm.2019.029314
  Yap E et al. Ann Clin Biochem 2022;59(2):110-115. doi:10.1177/00045632211049983
"""

import argparse
import asyncio
import json
import math
import os
from mymcp.manager import MCPManager


async def get_lab_values(patient_id: str) -> dict:
    """Query the EHR database for the required lab values."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    sql = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name ILIKE ANY (ARRAY[
        '%calcium%', '%albumin%', '%sodium%', '%chloride%',
        '%co2%', '%bicarb%', '%total co2%', '%tco2%',
        '%二氧化碳%', '%钙%', '%白蛋白%', '%钠%', '%氯%'
      ])
      AND is_valid = true
    ORDER BY report_time DESC
    LIMIT 30
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    await manager.cleanup()

    # Parse results - handle various possible formats from MCP
    rows = []
    if result is not None:
        parsed = result
        if isinstance(result, str):
            try:
                parsed = json.loads(result)
            except json.JSONDecodeError:
                print(f"DEBUG: Could not parse result as JSON")
                return {}

        # Handle format: [{"sql_id": 0, "result": [...lab rows...]}]
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                inner = first["result"]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except json.JSONDecodeError:
                        print(f"DEBUG: Could not parse inner result as JSON")
                        return {}
                rows = inner if isinstance(inner, list) else []
            elif isinstance(first, dict):
                rows = parsed  # Already a list of row dicts
        elif isinstance(parsed, dict) and "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return {}
            rows = inner if isinstance(inner, list) else []
        elif isinstance(parsed, list):
            rows = parsed

    # Extract lab values from rows
    labs = {}
    for row in rows:
        if isinstance(row, dict):
            name = row.get("test_item_name", "")
            value = row.get("test_result", "")
            unit = row.get("unit", "")
            name_lower = name.lower()
            try:
                float_val = float(value)
            except (ValueError, TypeError):
                continue
            if "albumin" in name_lower and "albumin" not in labs:
                labs["albumin"] = {"value": float_val, "unit": unit}
            elif "calcium" in name_lower and "total" in name_lower and "total_calcium" not in labs:
                labs["total_calcium"] = {"value": float_val, "unit": unit}
            elif "calcium" in name_lower and "ionized" not in name_lower and "total" not in name_lower and "total_calcium" not in labs:
                labs["total_calcium"] = {"value": float_val, "unit": unit}
            elif "sodium" in name_lower and "sodium" not in labs:
                labs["sodium"] = {"value": float_val, "unit": unit}
            elif "chloride" in name_lower and "chloride" not in labs:
                labs["chloride"] = {"value": float_val, "unit": unit}
            elif ("co2" in name_lower or "bicarb" in name_lower) and "total_co2" not in labs:
                labs["total_co2"] = {"value": float_val, "unit": unit}

    return labs


def calculate_predicted_ica(total_ca_mg_dL: float, albumin_g_dL: float,
                            na_mEq_L: float, cl_mEq_L: float,
                            tco2_mEq_L: float) -> dict:
    """
    Calculate predicted ionized calcium using the Yap-Goldwasser ICa model.

    ICa (mmol/L) = 0.219 + 0.365*TCa - 0.0034*Albumin - 0.0042*Na + 0.0073*Cl + 0.0047*tCO2

    Where:
      - TCa in mmol/L (convert from mg/dL by multiplying by 0.2495)
      - Albumin in g/L (convert from g/dL by multiplying by 10)
      - Na, Cl, tCO2 in mmol/L (= mEq/L)
    """
    # Unit conversions
    tca_mmol_L = total_ca_mg_dL * 0.2495
    albumin_g_L = albumin_g_dL * 10

    # ICa Model equation
    predicted_ica = (0.219
                     + 0.365 * tca_mmol_L
                     - 0.0034 * albumin_g_L
                     - 0.0042 * na_mEq_L
                     + 0.0073 * cl_mEq_L
                     + 0.0047 * tco2_mEq_L)

    # 95% Prediction Interval
    pi_half_width = 0.115
    ica_lower = predicted_ica - pi_half_width
    ica_upper = predicted_ica + pi_half_width

    # Anion gap
    anion_gap = na_mEq_L - cl_mEq_L - tco2_mEq_L

    # Corrected total calcium (Payne formula)
    ctca = tca_mmol_L + 0.02 * (40 - albumin_g_L)

    # US-style corrected calcium
    corrected_ca_us = total_ca_mg_dL + 0.8 * (4.0 - albumin_g_dL)

    # Hypocalcemia risk assessment
    HYPO_THRESHOLD = 1.11
    NORMAL_LOW = 1.15

    if predicted_ica < HYPO_THRESHOLD:
        risk_category = "HIGH"
        risk_description = "Predicted ICa below hypocalcemia threshold (<1.11 mmol/L); ionized hypocalcemia likely"
    elif predicted_ica < NORMAL_LOW:
        risk_category = "MODERATE-HIGH"
        risk_description = "Predicted ICa below normal range but above hypocalcemia cutoff; significant risk in critically ill/transfused patients"
    else:
        risk_category = "LOW-MODERATE"
        risk_description = "Predicted ICa within normal range; low immediate risk, but monitor in context of ongoing citrate exposure"

    lower_bound_flag = ica_lower < HYPO_THRESHOLD

    # Logistic model for P(ICa < 1.10 mmol/L) from Yap et al. (2020)
    # P = 1/[1 + exp(12.417×TCa - 0.0721×Alb - 0.174×Na + 0.294×Cl + 0.177×tCO2 - 32.272)]
    logistic_exp = (12.417 * tca_mmol_L - 0.0721 * albumin_g_L
                   - 0.174 * na_mEq_L + 0.294 * cl_mEq_L
                   + 0.177 * tco2_mEq_L - 32.272)
    prob_hypocalcemia_logistic = 1 / (1 + math.exp(logistic_exp))

    # Normal approximation as secondary estimate
    z_score = (predicted_ica - 1.10) / pi_half_width
    prob_hypocalcemia_normal = 0.5 * (1 + math.erf(-z_score / math.sqrt(2)))
    prob_hypocalcemia = prob_hypocalcemia_logistic

    return {
        "inputs": {
            "total_calcium_mg_dL": total_ca_mg_dL,
            "total_calcium_mmol_L": round(tca_mmol_L, 4),
            "albumin_g_dL": albumin_g_dL,
            "albumin_g_L": albumin_g_L,
            "sodium_mEq_L": na_mEq_L,
            "chloride_mEq_L": cl_mEq_L,
            "total_co2_mEq_L": tco2_mEq_L,
        },
        "results": {
            "predicted_ica_mmol_L": round(predicted_ica, 3),
            "predicted_ica_lower_95PI": round(ica_lower, 3),
            "predicted_ica_upper_95PI": round(ica_upper, 3),
            "anion_gap_mEq_L": anion_gap,
            "corrected_ca_payne_mmol_L": round(ctca, 3),
            "corrected_ca_us_mg_dL": round(corrected_ca_us, 1),
        },
        "risk_assessment": {
            "hypocalcemia_risk_category": risk_category,
            "risk_description": risk_description,
            "lower_95PI_below_hypocalcemia_threshold": lower_bound_flag,
            "estimated_prob_ICa_below_1_10_logistic": round(prob_hypocalcemia_logistic, 3),
            "estimated_prob_ICa_below_1_10_normal": round(prob_hypocalcemia_normal, 3),
            "normal_ica_range": "1.15 - 1.29 mmol/L",
            "hypocalcemia_threshold": "<1.10 mmol/L (logistic model)",
        }
    }


async def main_async(patient_id: str):
    """Main async function."""
    labs = await get_lab_values(patient_id)

    required = {
        "total_calcium": "Total Calcium (mg/dL)",
        "albumin": "Albumin (g/dL)",
        "sodium": "Sodium (mEq/L)",
        "chloride": "Chloride (mEq/L)",
        "total_co2": "Total CO2 (mEq/L)",
    }

    missing = []
    values = {}
    for key, label in required.items():
        if key not in labs:
            missing.append(label)
        else:
            values[key] = labs[key]["value"]

    if missing:
        print(f"ERROR: Missing required lab values: {', '.join(missing)}")
        print(f"Available labs found: {list(labs.keys())}")
        return

    result = calculate_predicted_ica(
        total_ca_mg_dL=values["total_calcium"],
        albumin_g_dL=values["albumin"],
        na_mEq_L=values["sodium"],
        cl_mEq_L=values["chloride"],
        tco2_mEq_L=values["total_co2"]
    )

    print("=" * 50)
    print("PREDICTING IONIZED HYPOCALCEMIA IN CRITICAL CARE")
    print("Yap-Goldwasser ICa Model (J Appl Lab Med 2020)")
    print("=" * 50)

    print("\n--- Input Values ---")
    for k, v in result["inputs"].items():
        print(f"  {k}: {v}")

    print("\n--- Predicted Ionized Calcium ---")
    r = result["results"]
    print(f"  Predicted ICa: {r['predicted_ica_mmol_L']} mmol/L")
    print(f"  95% PI: {r['predicted_ica_lower_95PI']} - {r['predicted_ica_upper_95PI']} mmol/L")
    print(f"  Anion Gap: {r['anion_gap_mEq_L']} mEq/L")
    print(f"  Corrected Ca (Payne): {r['corrected_ca_payne_mmol_L']} mmol/L")
    print(f"  Corrected Ca (US formula): {r['corrected_ca_us_mg_dL']} mg/dL")

    print("\n--- Hypocalcemia Risk Assessment ---")
    ra = result["risk_assessment"]
    print(f"  Risk Category: {ra['hypocalcemia_risk_category']}")
    print(f"  Description: {ra['risk_description']}")
    print(f"  Normal ICa range: {ra['normal_ica_range']}")
    print(f"  Hypocalcemia threshold: {ra['hypocalcemia_threshold']}")
    print(f"  Lower 95% PI below threshold: {'YES' if ra['lower_95PI_below_hypocalcemia_threshold'] else 'NO'}")
    print(f"  P(ICa < 1.10) [Logistic model]: {ra['estimated_prob_ICa_below_1_10_logistic'] * 100:.1f}%")
    print(f"  P(ICa < 1.10) [Normal approx]: {ra['estimated_prob_ICa_below_1_10_normal'] * 100:.1f}%")

    print("\n--- Clinical Context ---")
    if ra['hypocalcemia_risk_category'] == "HIGH":
        print("  ACTION: Ionized hypocalcemia likely. Initiate/escalate calcium replacement.")
        print("  Obtain direct ICa measurement for confirmation.")
    elif ra['hypocalcemia_risk_category'] == "MODERATE-HIGH":
        print("  ACTION: Borderline hypocalcemia with significant probability of true deficiency.")
        print("  In massive transfusion setting, proactive calcium replacement strongly recommended.")
        print("  Citrate from blood products will further lower ICa.")
        print("  Obtain direct ICa measurement if available.")
    else:
        print("  ACTION: Predicted ICa within normal range.")
        print("  Continue monitoring, especially with ongoing citrated blood product administration.")

    if ra['lower_95PI_below_hypocalcemia_threshold']:
        print("  WARNING: Lower 95% PI bound is below hypocalcemia threshold.")
        print("  There is a meaningful probability of true ionized hypocalcemia.")

    print("\n" + json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Predict ionized hypocalcemia in critical care using the Yap-Goldwasser ICa model"
    )
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
