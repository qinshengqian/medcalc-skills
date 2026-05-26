import argparse
import asyncio
import json
import math
import os
import re
from mymcp.manager import MCPManager


def safe_get_rows(result_data):
    """Safely extract rows from SQL query result, handling empty/no-result cases."""
    if not result_data:
        return []
    res = result_data[0].get("result")
    if isinstance(res, list):
        return res
    return []


async def fetch_patient_data(patient_id: str, waist_cm_override: float = None) -> dict:
    """Fetch BMI, waist circumference, triglycerides, and GGT from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query height and weight from vital_signs
    vitals_query = f"""
    SELECT height, weight
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND height IS NOT NULL AND weight IS NOT NULL
    ORDER BY measure_time DESC
    LIMIT 1
    """
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vitals_query}
    )
    vitals_data = json.loads(vitals_result)
    vitals_rows = safe_get_rows(vitals_data)
    vitals_row = vitals_rows[0] if vitals_rows else None

    height_cm = float(vitals_row["height"]) if vitals_row else None
    weight_kg = float(vitals_row["weight"]) if vitals_row else None

    # Use waist circumference override if provided (from clinical measurements)
    waist_cm = waist_cm_override
    if waist_cm is None:
        # Query waist circumference from examination_report (check multiple text fields)
        waist_query = f"""
        SELECT COALESCE(exam_findings, '') AS exam_findings,
               COALESCE(medical_history, '') AS medical_history,
               COALESCE(intact_exam_report, '') AS intact_exam_report
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND (exam_findings ILIKE '%waist%'
               OR medical_history ILIKE '%waist%'
               OR intact_exam_report ILIKE '%waist%')
        ORDER BY report_time DESC
        LIMIT 1
        """
        waist_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": waist_query}
        )
        waist_data = json.loads(waist_result)
        waist_rows = safe_get_rows(waist_data)
        waist_row = waist_rows[0] if waist_rows else None

        # Extract waist circumference from combined text fields
        if waist_row and isinstance(waist_row, dict):
            combined_text = " ".join([
                waist_row.get("exam_findings", "") or "",
                waist_row.get("medical_history", "") or "",
                waist_row.get("intact_exam_report", "") or ""
            ])
            # Match patterns like "waist 44 in", "waist circumference 44", "Waist 44"
            waist_match = re.search(r'[Ww]aist\s*(?:circumference\s*)?(\d+(?:\.\d+)?)\s*(?:in|inch|cm)?', combined_text)
            if waist_match:
                waist_val = float(waist_match.group(1))
                # If value < 70, assume inches and convert to cm
                if waist_val < 70:
                    waist_cm = waist_val * 2.54
                else:
                    waist_cm = waist_val

    # Query triglycerides and GGT from laboratory_result
    labs_query = f"""
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND (test_item_name ILIKE '%triglyceride%'
        OR test_item_name ILIKE '%Gamma-Glutamyl Transferase%'
        OR test_item_name ILIKE '%GGT%')
    ORDER BY report_time DESC
    """
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": labs_query}
    )
    labs_data = json.loads(labs_result)
    labs_rows = safe_get_rows(labs_data)

    triglycerides_mg_dL = None
    ggt_u_L = None

    for row in labs_rows:
        item_name = row["test_item_name"].lower()
        if "triglyceride" in item_name and triglycerides_mg_dL is None:
            triglycerides_mg_dL = float(row["test_result"])
        elif ("gamma-glutamyl" in item_name or "ggt" in item_name) and ggt_u_L is None:
            ggt_u_L = float(row["test_result"])

    await manager.cleanup()

    return {
        "height_cm": height_cm,
        "weight_kg": weight_kg,
        "waist_cm": waist_cm,
        "triglycerides_mg_dL": triglycerides_mg_dL,
        "ggt_u_L": ggt_u_L
    }


def calculate_fli(bmi: float, waist_cm: float, triglycerides_mg_dL: float, ggt_u_L: float) -> dict:
    """
    Calculate the Fatty Liver Index (FLI).

    Formula (Bedogni et al., 2006):
        y = 0.953 × ln(TG) + 0.139 × BMI + 0.718 × ln(WC) + 0.053 × GGT - 15.745
        FLI = (e^y / (1 + e^y)) × 100

    Where:
        TG = triglycerides in mg/dL
        BMI = body mass index in kg/m²
        WC = waist circumference in cm
        GGT = gamma-glutamyl transferase in U/L

    Interpretation:
        FLI < 30:  Low probability of hepatic steatosis
        FLI 30-59: Indeterminate
        FLI >= 60: High probability of hepatic steatosis
    """
    # Compute the log terms
    log_tg = math.log(triglycerides_mg_dL)
    log_wc = math.log(waist_cm)

    # Compute the exponent using the correct Bedogni et al. formula
    y = 0.953 * log_tg + 0.139 * bmi + 0.718 * log_wc + 0.053 * ggt_u_L - 15.745

    # Compute FLI using the logistic function
    fli = (math.exp(y) / (1 + math.exp(y))) * 100

    # Determine risk category
    if fli < 30:
        risk_category = "Low probability of hepatic steatosis"
    elif fli < 60:
        risk_category = "Indeterminate (intermediate probability)"
    else:
        risk_category = "High probability of hepatic steatosis"

    return {
        "fli_score": round(fli, 2),
        "risk_category": risk_category,
        "inputs_used": {
            "bmi_kg_m2": round(bmi, 1),
            "waist_circumference_cm": waist_cm,
            "triglycerides_mg_dL": triglycerides_mg_dL,
            "ggt_u_L": ggt_u_L
        }
    }


async def main():
    parser = argparse.ArgumentParser(description="Fatty Liver Index (FLI) Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    parser.add_argument("--waist_cm", type=float, default=None, help="Waist circumference in cm (override if not in DB)")
    args = parser.parse_args()

    # Fetch patient data from the database
    data = await fetch_patient_data(args.patient_id, waist_cm_override=args.waist_cm)

    # Calculate BMI from height and weight
    height_m = data["height_cm"] / 100.0
    bmi = data["weight_kg"] / (height_m ** 2)

    # Calculate FLI
    result = calculate_fli(
        bmi=round(bmi, 1),
        waist_cm=data["waist_cm"],
        triglycerides_mg_dL=data["triglycerides_mg_dL"],
        ggt_u_L=data["ggt_u_L"]
    )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())