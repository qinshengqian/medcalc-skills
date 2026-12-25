#!/usr/bin/env python3
"""
Lille Model for Alcoholic Hepatitis

Predicts treatment response to corticosteroids in patients with alcoholic
hepatitis at day 7 of therapy. Determines whether to continue or stop
therapy based on the Lille score.

Reference:
    Louvet A, et al. The Lille model: a new tool for therapeutic decision
    making in patients with severe alcoholic hepatitis treated with steroids.
    Hepatology. 2007;45(6):1348-1354.
"""

import argparse
import asyncio
import json
import math
import os

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch all required patient data from the EHR database.

    Retrieves:
        - Age (from visit_inpatient)
        - Albumin (g/dL, baseline / Day 0)
        - Total Bilirubin Day 0 (mg/dL)
        - Total Bilirubin Day 7 (mg/dL)
        - Creatinine (mg/dL, baseline / Day 0)
        - Prothrombin Time / PT (seconds, baseline / Day 0)
    """
    # Fetch age from visit_inpatient
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_age FROM visit_inpatient "
                f"WHERE patient_id = '{patient_id}' LIMIT 1;"
            )
        },
    )
    age_raw = json.loads(age_result)
    age = None
    if isinstance(age_raw, list) and len(age_raw) > 0:
        age_rows = age_raw[0].get("result", [])
        if age_rows and len(age_rows) > 0:
            age = age_rows[0].get("patient_age")
            if age is not None:
                age = int(age)

    # Fetch admission time
    adm_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT admission_time FROM visit_inpatient "
                f"WHERE patient_id = '{patient_id}' ORDER BY admission_time DESC LIMIT 1;"
            )
        },
    )
    adm_raw = json.loads(adm_result)
    admission_time = None
    if isinstance(adm_raw, list) and len(adm_raw) > 0:
        adm_rows = adm_raw[0].get("result", [])
        if adm_rows and len(adm_rows) > 0:
            admission_time = adm_rows[0].get("admission_time")

    # Fetch lab values using ILIKE patterns to catch naming variants
    lab_query = f"""
        SELECT test_item_name, test_result, unit, report_time
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
          AND (
              (test_item_name ILIKE 'albumin' AND unit ILIKE '%g/dl%')
              OR ((test_item_name ILIKE '%prothrombin%time%' OR test_item_name = 'PT' OR test_item_name ILIKE 'PT (%')
                  AND unit ILIKE '%sec%')
              OR ((test_item_name ILIKE '%total%bilirubin%' OR test_item_name ILIKE 'bilirubin%total%')
                  AND test_item_name NOT ILIKE '%neonate%'
                  AND unit ILIKE '%mg/dl%')
              OR (test_item_name IN ('Creatinine', 'Creatinine, Serum', 'Serum Creatinine')
                  AND unit ILIKE '%mg/dl%')
          )
        ORDER BY report_time ASC;
    """
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": lab_query},
    )
    lab_raw = json.loads(lab_result)
    lab_rows = []
    if isinstance(lab_raw, list) and len(lab_raw) > 0:
        lab_rows = lab_raw[0].get("result", [])

    # Extract values
    albumin = None
    creatinine = None
    pt_seconds = None
    bilirubin_records = []  # list of (value, report_time)

    for row in lab_rows:
        name = row.get("test_item_name", "")
        result_str = row.get("test_result", "")
        report_time = row.get("report_time")
        unit = row.get("unit", "")

        try:
            val = float(result_str)
        except (ValueError, TypeError):
            continue

        name_lower = name.lower().strip()

        # Albumin (serum only, not ACR)
        if name_lower == "albumin" and "g/dl" in unit.lower():
            if albumin is None:
                albumin = val

        # Serum creatinine
        elif name_lower in ("creatinine", "creatinine, serum", "serum creatinine") and "mg/dl" in unit.lower():
            if creatinine is None:
                creatinine = val

        # Prothrombin time
        elif ("prothrombin" in name_lower and "time" in name_lower) or name_lower == "pt" or name_lower.startswith("pt ("):
            if pt_seconds is None:
                pt_seconds = val

        # Total bilirubin
        elif ("total" in name_lower and "bilirubin" in name_lower) or ("bilirubin" in name_lower and "total" in name_lower):
            if "neonate" not in name_lower and "indirect" not in name_lower and "direct" not in name_lower:
                bilirubin_records.append({"value": val, "time": report_time})

    # Determine day 0 and day 7 bilirubin
    # Day 0 = closest to admission (or highest bilirubin near admission for AH presentation)
    # Day 7 = ~7 days after admission
    bilirubin_day0 = None
    bilirubin_day7 = None

    if len(bilirubin_records) > 0:
        # Parse admission time
        adm_dt = None
        if admission_time:
            from datetime import datetime
            if isinstance(admission_time, str):
                try:
                    adm_dt = datetime.fromisoformat(admission_time.replace("Z", "+00:00"))
                except:
                    adm_dt = None
            elif isinstance(admission_time, datetime):
                adm_dt = admission_time

        # Try to find day 0 (within 2 days of admission) and day 7 (5-9 days after)
        if adm_dt:
            for rec in bilirubin_records:
                rt = rec["time"]
                if rt is None:
                    continue
                from datetime import datetime
                if isinstance(rt, str):
                    try:
                        rt = datetime.fromisoformat(rt.replace("Z", "+00:00"))
                    except:
                        continue
                try:
                    delta_days = (rt - adm_dt).total_seconds() / 86400
                except:
                    delta_days = 0

                if delta_days <= 2 and bilirubin_day0 is None:
                    bilirubin_day0 = rec["value"]
                elif 5 <= delta_days <= 9 and bilirubin_day7 is None:
                    bilirubin_day7 = rec["value"]

        # Fallback: if no timestamp-based assignment, use the highest bilirubin as day 0
        if bilirubin_day0 is None and bilirubin_records:
            bili_sorted = sorted(bilirubin_records, key=lambda x: x["value"], reverse=True)
            bilirubin_day0 = bili_sorted[0]["value"]

        if bilirubin_day7 is None and len(bilirubin_records) > 1:
            # Use the most recent bilirubin that is different from day 0
            for rec in reversed(bilirubin_records):
                if rec["value"] != bilirubin_day0:
                    bilirubin_day7 = rec["value"]
                    break

    return {
        "age": age,
        "albumin_g_dl": albumin,
        "bilirubin_day0_mg_dl": bilirubin_day0,
        "bilirubin_day7_mg_dl": bilirubin_day7,
        "creatinine_mg_dl": creatinine,
        "pt_sec": pt_seconds,
    }


def calculate_lille_score(
    age: float,
    albumin_g_dl: float,
    bilirubin_day0_mg_dl: float,
    bilirubin_day7_mg_dl: float,
    creatinine_mg_dl: float,
    pt_sec: float,
) -> dict:
    """Calculate the Lille Model score.

    Formula (Louvet et al. Hepatology 2007 - original paper):
        R = 3.19
            - 0.101 * age(years)
            + 0.147 * albumin(g/L)
            + 0.0165 * Δbilirubin(μmol/L)
            - 0.0205 * creatinine(μmol/L)
            - 0.0065 * PT(seconds)
            - 0.0196 * bilirubin_D0(μmol/L)

        Lille Score = exp(-R) / (1 + exp(-R))

    Unit conversions:
        albumin: g/dL → g/L  (×10)
        creatinine: mg/dL → μmol/L (×88.4)
        bilirubin: mg/dL → μmol/L (×17.1)
        Δbilirubin = bilirubin_D0 - bilirubin_D7 (in μmol/L)

    Classification:
        < 0.45  = Responder (continue steroids, ~85% 6-month survival)
        0.45-0.56 = Partial Responder (intermediate prognosis)
        > 0.56  = Non-Responder (stop steroids, ~25% 6-month survival)
    """
    # Unit conversions
    albumin_g_l = albumin_g_dl * 10
    creatinine_umol_l = creatinine_mg_dl * 88.4
    bilirubin_d0_umol_l = bilirubin_day0_mg_dl * 17.1
    bilirubin_d7_umol_l = bilirubin_day7_mg_dl * 17.1
    delta_bilirubin_umol_l = bilirubin_d0_umol_l - bilirubin_d7_umol_l

    # Linear predictor R using original Louvet 2007 coefficients
    R = (
        3.19
        - 0.101 * age
        + 0.147 * albumin_g_l
        + 0.0165 * delta_bilirubin_umol_l
        - 0.0205 * creatinine_umol_l
        - 0.0065 * pt_sec
        - 0.0196 * bilirubin_d0_umol_l
    )

    # Lille score (logistic transformation)
    lille_score = math.exp(-R) / (1 + math.exp(-R))

    # Classify response
    if lille_score < 0.45:
        response_category = "Responder"
    elif lille_score <= 0.56:
        response_category = "Partial Responder"
    else:
        response_category = "Non-Responder"

    delta_bilirubin_mg_dl = bilirubin_day0_mg_dl - bilirubin_day7_mg_dl

    return {
        "lille_score": round(lille_score, 4),
        "response_category": response_category,
        "inputs": {
            "age": age,
            "albumin_g_dl": albumin_g_dl,
            "albumin_g_l": round(albumin_g_l, 1),
            "bilirubin_day0_mg_dl": bilirubin_day0_mg_dl,
            "bilirubin_day7_mg_dl": bilirubin_day7_mg_dl,
            "delta_bilirubin_mg_dl": round(delta_bilirubin_mg_dl, 1),
            "delta_bilirubin_umol_l": round(delta_bilirubin_umol_l, 1),
            "creatinine_mg_dl": creatinine_mg_dl,
            "creatinine_umol_l": round(creatinine_umol_l, 1),
            "pt_sec": pt_sec,
            "R_value": round(R, 4),
        },
    }


async def main():
    parser = argparse.ArgumentParser(
        description="Lille Model for Alcoholic Hepatitis"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR"
    )
    args = parser.parse_args()

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await fetch_patient_data(args.patient_id, manager)

        # Validate required inputs
        missing = [
            k for k, v in data.items() if v is None
        ]
        if missing:
            print(json.dumps({
                "error": f"Missing required parameters: {', '.join(missing)}",
                "data_retrieved": data,
            }, indent=2))
            return

        result = calculate_lille_score(
            age=data["age"],
            albumin_g_dl=data["albumin_g_dl"],
            bilirubin_day0_mg_dl=data["bilirubin_day0_mg_dl"],
            bilirubin_day7_mg_dl=data["bilirubin_day7_mg_dl"],
            creatinine_mg_dl=data["creatinine_mg_dl"],
            pt_sec=data["pt_sec"],
        )

        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
