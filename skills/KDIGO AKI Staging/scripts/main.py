#!/usr/bin/env python3
"""
KDIGO AKI Staging Calculator
"""

import argparse
import json
import os
import sys

import psycopg2
import psycopg2.extras

def get_db_connection():
    dsn = os.environ.get("DB_DSN", "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database")
    conn = psycopg2.connect(dsn)
    conn.set_session(autocommit=True, readonly=True)
    return conn

def query_patient_data(patient_id):
    conn = get_db_connection()
    result = {"baseline_creatinine": 0.9, "current_creatinine": None, "weight": None, "urine_output_24h": None}
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("""SELECT test_result, report_time FROM laboratory_result WHERE patient_id = %s AND test_item_name = Creatinine ORDER BY report_time""", (patient_id,))
        cr_records = cur.fetchall()
        if cr_records:
            result["current_creatinine"] = float(cr_records[0]["test_result"])
            if len(cr_records) > 1: result["baseline_creatinine"] = float(cr_records[-1]["test_result"])
        cur.execute("""SELECT weight, urine_volume FROM vital_signs WHERE patient_id = %s ORDER BY measure_time DESC LIMIT 10""", (patient_id,))
        vs_records = cur.fetchall()
        for rec in vs_records:
            if rec.get("weight") and result["weight"] is None: result["weight"] = float(rec["weight"])
            if rec.get("urine_volume") and result["urine_output_24h"] is None: result["urine_output_24h"] = float(rec["urine_volume"])
        cur.close()
    finally: conn.close()
    return result

def stage_aki(uo_rate, cr_ratio):
    aki_uo = 3 if uo_rate < 0.3 else (2 if uo_rate < 0.5 else 0)
    aki_cr = 3 if cr_ratio >= 3.0 else (2 if cr_ratio >= 2.0 else (1 if cr_ratio >= 1.5 else 0))
    overall = max(aki_uo, aki_cr)
    names = {0: "No AKI", 1: "Stage 1 (Mild AKI)", 2: "Stage 2 (Moderate AKI)", 3: "Stage 3 (Severe AKI)"}
    return {"aki_stage_uo": aki_uo, "aki_stage_cr": aki_cr, "aki_stage_overall": overall, "stage_name": names.get(overall)}

def main():
    parser = argparse.ArgumentParser(description="KDIGO AKI Staging")
    parser.add_argument("--patient_id", type=str, required=True)
    args = parser.parse_args()
    data = query_patient_data(args.patient_id)
    uo_rate = data["urine_output_24h"] / (data["weight"] * 24)
    cr_ratio = data["current_creatinine"] / data["baseline_creatinine"]
    s = stage_aki(uo_rate, cr_ratio)
    result = {"patient_id": args.patient_id, "baseline_creatinine_mg_dL": data["baseline_creatinine"], "current_creatinine_mg_dL": data["current_creatinine"], "weight_kg": data["weight"], "urine_output_24h_mL": data["urine_output_24h"], "urine_output_rate_mL_kg_h": round(uo_rate, 3), "creatinine_ratio": round(cr_ratio, 3), "aki_stage_uo": s["aki_stage_uo"], "aki_stage_cr": s["aki_stage_cr"], "aki_stage_overall": s["aki_stage_overall"], "stage_description": s["stage_name"]}
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    main()
