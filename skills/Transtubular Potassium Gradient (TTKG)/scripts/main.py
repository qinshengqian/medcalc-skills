#!/usr/bin/env python3
"""
Transtubular Potassium Gradient (TTKG) Calculator

Calculates TTKG to assess whether the kidneys are appropriately excreting
potassium in the setting of hyperkalemia.

TTKG = (Urine K × Serum Osm) / (Serum K × Urine Osm)

Prerequisite: Urine osmolality must be > Serum osmolality for valid TTKG.
"""

import os
import asyncio
import argparse
import json
from mymcp.manager import MCPManager


async def get_lab_values(manager: MCPManager, patient_id: str) -> dict:
    """Query the database for TTKG-related lab values."""

    # Query for serum potassium
    # Strategy: match test_item_name containing 'potassium'/'钾' and explicitly EXCLUDE urine items;
    # also fall back to sample_name matching when available.
    result_k_serum = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%potassium%' OR test_item_name ILIKE '%钾%')
              AND test_item_name NOT ILIKE '%urine%'
              AND test_item_name NOT ILIKE '%尿%'
              AND (sample_name IS NULL
                   OR sample_name ILIKE '%serum%'
                   OR sample_name ILIKE '%plasma%'
                   OR sample_name ILIKE '%blood%')
              AND (sample_name IS NULL OR (sample_name NOT ILIKE '%urine%' AND sample_name NOT ILIKE '%尿%'))
              AND is_valid IS NOT FALSE
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )

    # Query for urine potassium
    result_k_urine = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%potassium%' OR test_item_name ILIKE '%钾%')
              AND (test_item_name ILIKE '%urine%' OR test_item_name ILIKE '%尿%'
                   OR sample_name ILIKE '%urine%' OR sample_name ILIKE '%尿%')
              AND is_valid IS NOT FALSE
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )

    # Query for serum osmolality
    result_osm_serum = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%osmolality%' OR test_item_name ILIKE '%渗透压%')
              AND test_item_name NOT ILIKE '%urine%'
              AND test_item_name NOT ILIKE '%尿%'
              AND (sample_name IS NULL
                   OR sample_name ILIKE '%serum%'
                   OR sample_name ILIKE '%plasma%'
                   OR sample_name ILIKE '%blood%')
              AND (sample_name IS NULL OR (sample_name NOT ILIKE '%urine%' AND sample_name NOT ILIKE '%尿%'))
              AND is_valid IS NOT FALSE
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )

    # Query for urine osmolality
    result_osm_urine = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%osmolality%' OR test_item_name ILIKE '%渗透压%')
              AND (test_item_name ILIKE '%urine%' OR test_item_name ILIKE '%尿%'
                   OR sample_name ILIKE '%urine%' OR sample_name ILIKE '%尿%')
              AND is_valid IS NOT FALSE
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1
            """
        }
    )

    # Parse results
    def parse_result(result_str, field_name):
        try:
            # Step 1: if it's a string, try to parse as JSON
            if isinstance(result_str, str):
                parsed = json.loads(result_str)
            else:
                parsed = result_str

            # Step 2: navigate nested structure (MCP may wrap in "result" key)
            if isinstance(parsed, dict) and "result" in parsed:
                inner = parsed["result"]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, ValueError):
                        pass
                parsed = inner

            # Step 3: if still a dict with content/items, try unwrapping further
            if isinstance(parsed, dict) and "content" in parsed:
                content = parsed["content"]
                if isinstance(content, list) and len(content) > 0:
                    first_content = content[0]
                    if isinstance(first_content, dict) and "text" in first_content:
                        try:
                            parsed = json.loads(first_content["text"])
                        except (json.JSONDecodeError, ValueError):
                            parsed = first_content["text"]

            # Step 4: if parsed is a string again after unwrapping, re-parse
            if isinstance(parsed, str):
                try:
                    parsed = json.loads(parsed)
                except (json.JSONDecodeError, ValueError):
                    pass

            # Helper: extract test_result value from a row dict
            def extract_val(row):
                if not isinstance(row, dict):
                    return None
                val = row.get("test_result")
                if val is None:
                    return None
                # Handle list-type test_result values
                if isinstance(val, list):
                    if len(val) > 0:
                        val = val[0]
                    else:
                        return None
                return float(val)

            # Now parsed might be a list of sql results
            if isinstance(parsed, list) and len(parsed) > 0:
                first = parsed[0]
                # Check if it's a sql result wrapper {"sql_id": 0, "result": [...]}
                if isinstance(first, dict) and "result" in first:
                    rows = first["result"]
                    if isinstance(rows, list) and len(rows) > 0:
                        row = rows[0]
                        val = extract_val(row)
                        if val is not None:
                            return val
                # Or it might be directly a list of rows
                elif isinstance(first, dict):
                    val = extract_val(first)
                    if val is not None:
                        return val
            elif isinstance(parsed, dict):
                # Maybe it's a single row
                val = extract_val(parsed)
                if val is not None:
                    return val
                # Or a wrapper with result key (already handled above, but just in case)
                if "result" in parsed:
                    inner = parsed["result"]
                    if isinstance(inner, list) and len(inner) > 0:
                        val = extract_val(inner[0])
                        if val is not None:
                            return val

        except (json.JSONDecodeError, ValueError, TypeError) as e:
            print(f"  DEBUG: parse error for {field_name}: {e}")
        return None

    values = {
        "serum_potassium": parse_result(result_k_serum, "Serum Potassium"),
        "urine_potassium": parse_result(result_k_urine, "Urine Potassium"),
        "serum_osmolality": parse_result(result_osm_serum, "Serum Osmolality"),
        "urine_osmolality": parse_result(result_osm_urine, "Urine Osmolality"),
    }

    return values


def calculate_ttkg(serum_k: float, urine_k: float, serum_osm: float, urine_osm: float) -> dict:
    """Calculate the Transtubular Potassium Gradient."""

    # Check prerequisite: urine osm must be > serum osm
    if urine_osm <= serum_osm:
        return {
            "ttkg": None,
            "valid": False,
            "reason": f"Urine osmolality ({urine_osm} mOsm/kg) must be greater than serum osmolality ({serum_osm} mOsm/kg) for TTKG to be valid.",
            "interpretation": "TTKG is not reliable when urine osmolality ≤ serum osmolality (ADH effect not ensured)."
        }

    ttkg = (urine_k * serum_osm) / (serum_k * urine_osm)

    # Determine clinical context based on serum potassium
    hypokalemia_threshold = 3.5
    hyperkalemia_threshold = 5.0

    if serum_k < hypokalemia_threshold:
        # HYPOKALEMIA context: kidneys should be conserving K+
        if ttkg < 2:
            interp = (
                f"TTKG = {round(ttkg, 2)} (< 2) in HYPOKALEMIA (serum K = {serum_k} mEq/L): "
                f"Appropriate renal potassium conservation. The kidneys are appropriately "
                f"minimizing potassium excretion, suggesting an extrarenal cause of hypokalemia "
                f"(e.g., transcellular shift, GI losses, inadequate intake)."
            )
        elif ttkg < 4:
            interp = (
                f"TTKG = {round(ttkg, 2)} (2–4) in HYPOKALEMIA (serum K = {serum_k} mEq/L): "
                f"Suggests some renal potassium conservation but may be inadequate. "
                f"Borderline — consider both renal and extrarenal contributions to hypokalemia."
            )
        elif ttkg < 7:
            interp = (
                f"TTKG = {round(ttkg, 2)} (4–7) in HYPOKALEMIA (serum K = {serum_k} mEq/L): "
                f"Inappropriate renal potassium wasting. The kidneys should be conserving "
                f"potassium in the setting of hypokalemia, but the TTKG indicates ongoing "
                f"distal K+ secretion. Consider: renal tubular acidosis, diuretic use, "
                f"mineralocorticoid excess, or magnesium depletion."
            )
        else:
            interp = (
                f"TTKG = {round(ttkg, 2)} (> 7) in HYPOKALEMIA (serum K = {serum_k} mEq/L): "
                f"Markedly inappropriate renal potassium wasting. In hypokalemia, the kidneys "
                f"should be aggressively conserving potassium (TTKG < 2–3). A TTKG this high "
                f"indicates significant inappropriate distal potassium secretion despite systemic "
                f"depletion. Strongly suggests: renal tubular acidosis (esp. Type 1 or 2), "
                f"mineralocorticoid excess (hyperaldosteronism), diuretic effect, or severe "
                f"magnesium depletion. This patient needs aggressive potassium repletion and "
                f"addressing the underlying cause of renal K+ wasting."
            )
    elif serum_k > hyperkalemia_threshold:
        # HYPERKALEMIA context: kidneys should be excreting K+
        if ttkg < 3:
            interp = (
                f"TTKG = {round(ttkg, 2)} (< 3) in HYPERKALEMIA (serum K = {serum_k} mEq/L): "
                f"Strongly suggests impaired distal potassium secretion (mineralocorticoid "
                f"deficiency/resistance). In hyperkalemia, this indicates inadequate renal K+ "
                f"excretion — consider aldosterone deficiency, tubular resistance, or obstructive nephropathy."
            )
        elif ttkg < 7:
            interp = (
                f"TTKG = {round(ttkg, 2)} (3–7) in HYPERKALEMIA (serum K = {serum_k} mEq/L): "
                f"Suggests impaired distal potassium secretion relative to the hyperkalemic "
                f"stimulus. Renal response is inadequate for the degree of hyperkalemia."
            )
        elif ttkg < 10:
            interp = (
                f"TTKG = {round(ttkg, 2)} (7–10) in HYPERKALEMIA (serum K = {serum_k} mEq/L): "
                f"Borderline appropriate response to hyperkalemia. May still indicate some "
                f"impairment in potassium excretion."
            )
        else:
            interp = (
                f"TTKG = {round(ttkg, 2)} (> 10) in HYPERKALEMIA (serum K = {serum_k} mEq/L): "
                f"Appropriate renal response to hyperkalemia. Suggests extrarenal cause "
                f"(e.g., increased potassium load, transcellular shift). Renal potassium "
                f"handling appears intact."
            )
    else:
        # NORMOKALEMIA context
        if ttkg < 3:
            interp = (
                f"TTKG = {round(ttkg, 2)} (< 3) in NORMOKALEMIA (serum K = {serum_k} mEq/L): "
                f"Low TTKG suggests reduced distal potassium secretion, consistent with "
                f"suppressed aldosterone effect or low dietary potassium intake."
            )
        elif ttkg <= 12:
            interp = (
                f"TTKG = {round(ttkg, 2)} (3–12) in NORMOKALEMIA (serum K = {serum_k} mEq/L): "
                f"Normal range. In normokalemia, TTKG is typically 6–12, reflecting "
                f"normal aldosterone-mediated potassium secretion."
            )
        else:
            interp = (
                f"TTKG = {round(ttkg, 2)} (> 12) in NORMOKALEMIA (serum K = {serum_k} mEq/L): "
                f"Elevated TTKG suggests increased distal potassium secretion, which may "
                f"indicate mineralocorticoid excess or high potassium intake."
            )

    return {
        "ttkg": round(ttkg, 2),
        "valid": True,
        "reason": None,
        "interpretation": interp
    }


async def main(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get lab values
        values = await get_lab_values(manager, patient_id)

        print("=" * 60)
        print("Transtubular Potassium Gradient (TTKG) Calculator")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Input Values:")
        print(f"  Serum Potassium:   {values['serum_potassium']} mEq/L" if values['serum_potassium'] else "  Serum Potassium:   NOT FOUND")
        print(f"  Urine Potassium:   {values['urine_potassium']} mEq/L" if values['urine_potassium'] else "  Urine Potassium:   NOT FOUND")
        print(f"  Serum Osmolality:  {values['serum_osmolality']} mOsm/kg" if values['serum_osmolality'] else "  Serum Osmolality:  NOT FOUND")
        print(f"  Urine Osmolality:  {values['urine_osmolality']} mOsm/kg" if values['urine_osmolality'] else "  Urine Osmolality:  NOT FOUND")
        print()

        # Check for missing values
        missing = [k for k, v in values.items() if v is None]
        if missing:
            print(f"ERROR: Missing required values: {', '.join(missing)}")
            print("Cannot calculate TTKG without all four input values.")
            return

        # Calculate TTKG
        result = calculate_ttkg(
            serum_k=values['serum_potassium'],
            urine_k=values['urine_potassium'],
            serum_osm=values['serum_osmolality'],
            urine_osm=values['urine_osmolality']
        )

        print("Calculation:")
        print(f"  TTKG = (Urine K × Serum Osm) / (Serum K × Urine Osm)")
        print(f"  TTKG = ({values['urine_potassium']} × {values['serum_osmolality']}) / ({values['serum_potassium']} × {values['urine_osmolality']})")
        print(f"  TTKG = {values['urine_potassium'] * values['serum_osmolality']} / {values['serum_potassium'] * values['urine_osmolality']:.1f}")

        if result['valid']:
            print(f"  TTKG = {result['ttkg']}")
        else:
            print(f"  TTKG = INVALID")

        print()
        print("Result:")
        if result['valid']:
            print(f"  TTKG = {result['ttkg']}")
        else:
            print(f"  TTKG is not valid for this patient.")
            print(f"  Reason: {result['reason']}")

        print()
        print("Interpretation:")
        print(f"  {result['interpretation']}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Transtubular Potassium Gradient (TTKG)")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID for lab value retrieval")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
