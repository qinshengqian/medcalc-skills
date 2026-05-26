import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(raw):
    """Robustly parse MCP result into a list of dicts."""
    if isinstance(raw, dict) and "result" in raw:
        data = raw["result"]
    else:
        data = raw
    if isinstance(data, str):
        data = json.loads(data)
    # Handle nested sql_id wrapper from postgres_executor
    if isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict) and "result" in data[0] and "sql_id" in data[0]:
        data = data[0]["result"]
    return data


async def main():
    parser = argparse.ArgumentParser(description="Glasgow Alcoholic Hepatitis Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ── 1. Get patient age ──────────────────────────────────────────────
    age = None

    # Try from patient_information.birth_date
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"SELECT birth_date, gender FROM patient_information WHERE patient_id = '{patient_id}'"
        }
    )
    demo_data = parse_mcp_result(demo_result)
    if demo_data and len(demo_data) > 0 and demo_data[0].get("birth_date"):
        birth_date = demo_data[0]["birth_date"]
        if isinstance(birth_date, str):
            birth_date = datetime.strptime(birth_date, "%Y-%m-%d").date()
        age = (datetime.now().date() - birth_date).days // 365

    # Fallback: extract age from admission_record document_content
    if age is None:
        adm_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"SELECT document_content FROM admission_record WHERE patient_id = '{patient_id}' LIMIT 1"
            }
        )
        adm_data = parse_mcp_result(adm_result)
        if adm_data and len(adm_data) > 0 and adm_data[0].get("document_content"):
            content = adm_data[0]["document_content"]
            match = re.search(r'(\d+)-year-old', content)
            if match:
                age = int(match.group(1))

    print(f"Age: {age} years")

    # ── 2. Get lab results ──────────────────────────────────────────────
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
                SELECT test_item_name, test_result, unit, normal_low, normal_high, reference_range, report_time
                FROM laboratory_result
                WHERE patient_id = '{patient_id}'
                AND (
                    test_item_name ILIKE '%白细胞%'
                    OR test_item_name ILIKE '%WBC%'
                    OR test_item_name ILIKE '%White blood%'
                    OR test_item_name ILIKE '%尿素%'
                    OR test_item_name ILIKE '%BUN%'
                    OR test_item_name ILIKE '%urea%'
                    OR test_item_name ILIKE '%Urea%'
                    OR test_item_name ILIKE '%凝血酶原时间%'
                    OR test_item_name ILIKE '%prothrombin%'
                    OR test_item_name ILIKE '%PT%'
                    OR test_item_name ILIKE '%胆红素%'
                    OR test_item_name ILIKE '%bilirubin%'
                    OR test_item_name ILIKE '%TBIL%'
                    OR test_item_name ILIKE '%总胆红素%'
                    OR test_item_name ILIKE '%Total bilirubin%'
                )
                ORDER BY report_time DESC
            """
        }
    )
    lab_data = parse_mcp_result(lab_result)

    # Extract latest values with flexible name matching
    wbc = None
    bun = None
    pt = None
    bilirubin = None
    pt_control = None

    for row in lab_data:
        item = row["test_item_name"].strip()
        value = float(row["test_result"])

        # WBC
        if wbc is None and ("WBC" in item.upper() or "white blood" in item.lower() or "白细胞" in item):
            wbc = value

        # BUN / Urea
        if bun is None and ("BUN" in item.upper() or item.lower().startswith("urea") or "尿素" in item):
            bun = value

        # Prothrombin Time
        if pt is None and ("prothrombin" in item.lower() or item.upper() == "PT" or "PT" in item.upper() or "凝血酶原" in item):
            pt = value
            # Determine control PT from reference range upper limit
            if row.get("normal_high"):
                pt_control = float(row["normal_high"])

        # Total bilirubin
        if bilirubin is None and ("bilirubin" in item.lower() or "TBIL" in item.upper() or "胆红素" in item):
            bilirubin = value

    # Default PT control if not determined from lab reference
    if pt_control is None:
        pt_control = 12.0

    pt_ratio = pt / pt_control if pt is not None and pt_control is not None else None

    # Convert units for GAHS calculation
    # BUN: mg/dL -> mmol/L (x 0.357)
    bun_mmol = bun * 0.357 if bun is not None else None
    # Bilirubin: mg/dL -> umol/L (x 17.1)
    bilirubin_umol = bilirubin * 17.1 if bilirubin is not None else None

    print(f"\n--- Input Parameters ---")
    print(f"  Age: {age} years")
    print(f"  WBC: {wbc} x10^9/L")
    if bun_mmol is not None:
        print(f"  BUN: {bun} mg/dL ({bun_mmol:.1f} mmol/L)")
    else:
        print(f"  BUN: None")
    if pt_ratio is not None:
        print(f"  PT: {pt} sec (control: {pt_control} sec, ratio: {pt_ratio:.2f})")
    else:
        print(f"  PT: None")
    if bilirubin_umol is not None:
        print(f"  Bilirubin: {bilirubin} mg/dL ({bilirubin_umol:.1f} umol/L)")
    else:
        print(f"  Bilirubin: None")

    # ── 3. Calculate GAHS (multi-tier scoring, range 5-12) ─────────────
    # Per Forrest et al. (2005) as documented in SKILL.md:
    #   Age:          <50 -> 1,  >=50 -> 2
    #   WBC (x10^9/L): <15 -> 1,  >=15 -> 2
    #   Urea (mmol/L): <5 -> 1,  5-14 -> 2,  >14 -> 3
    #   PT ratio:      <1.5 -> 1, 1.5-2.0 -> 2, >2.0 -> 3
    #   Bilirubin (umol/L): <125 -> 1, 125-250 -> 2, >250 -> 3
    #   Total range: 5-12; >=9 = severe

    points = {}

    # Age
    if age is not None:
        points["Age"] = 2 if age >= 50 else 1
    else:
        points["Age"] = None

    # WBC
    if wbc is not None:
        points["WBC"] = 2 if wbc >= 15 else 1
    else:
        points["WBC"] = None

    # Urea (BUN in mmol/L)
    if bun_mmol is not None:
        if bun_mmol > 14:
            points["Urea"] = 3
        elif bun_mmol >= 5:
            points["Urea"] = 2
        else:
            points["Urea"] = 1
    else:
        points["Urea"] = None

    # PT ratio
    if pt_ratio is not None:
        if pt_ratio > 2.0:
            points["PT ratio"] = 3
        elif pt_ratio >= 1.5:
            points["PT ratio"] = 2
        else:
            points["PT ratio"] = 1
    else:
        points["PT ratio"] = None

    # Bilirubin (umol/L)
    if bilirubin_umol is not None:
        if bilirubin_umol > 250:
            points["Bilirubin"] = 3
        elif bilirubin_umol >= 125:
            points["Bilirubin"] = 2
        else:
            points["Bilirubin"] = 1
    else:
        points["Bilirubin"] = None

    total_score = sum(v for v in points.values() if v is not None)

    print(f"\n--- Component Scores ---")
    for criterion, pts in points.items():
        print(f"  {criterion}: {pts} point(s)")

    # ── 4. Interpretation ───────────────────────────────────────────────
    if total_score >= 9:
        severity = "Severe"
        mortality_28d = "~42-52% without treatment"
        mortality_84d = "~56-64% without treatment"
        recommendation = "Corticosteroids may improve survival; consider early liver transplant evaluation and intensive monitoring."
    else:
        severity = "Non-severe"
        mortality_28d = "~5-9%"
        mortality_84d = "~11-17%"
        recommendation = "Corticosteroids unlikely to provide benefit; good short-term prognosis with supportive care."

    print(f"\n===== GLASGOW ALCOHOLIC HEPATITIS SCORE =====")
    print(f"Total GAHS: {total_score} / 12")
    print(f"Severity: {severity} alcoholic hepatitis")
    print(f"28-day mortality: {mortality_28d}")
    print(f"84-day mortality: {mortality_84d}")
    print(f"Recommendation: {recommendation}")

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
