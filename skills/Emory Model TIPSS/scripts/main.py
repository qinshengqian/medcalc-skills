#!/usr/bin/env python3
"""
Emory Model (TIPSS) - Trial of Induction Prediction Score System

Predicts the probability of successful vaginal delivery following induction of labor.

TIPSS Scoring (1 point each, 0-6 total):
  1. Gestational age >= 40 weeks
  2. Multiparous (parity >= 1)
  3. Cervical dilation >= 2 cm
  4. Effacement >= 60%
  5. Station >= -2
  6. Cervical consistency soft

Score >= 5: ~80% | Score 4: ~65% | Score 3: ~50% | Score 0-2: <40%

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# ── Parsing helpers ─────────────────────────────────────────────────────────────

def parse_sql_result(raw_result) -> list:
    """Parse SQL query result from MCP into a list of row dicts."""
    rows = []
    data = raw_result

    # Unwrap nested structures
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return rows

    if isinstance(data, dict):
        if "result" in data:
            data = data["result"]
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except (json.JSONDecodeError, TypeError):
                    return rows

    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                if "result" in item and isinstance(item["result"], list):
                    rows.extend(item["result"])
                else:
                    rows.append(item)

    return rows


def parse_gestational_age(text: str) -> tuple:
    """Parse gestational age in format like '40w2d' from text."""
    if not text:
        return None, None
    match = re.search(r'(\d+)w(\d+)d', text)
    if match:
        return int(match.group(1)), int(match.group(2))
    return None, None


def parse_cervical_exam(text: str) -> dict:
    """Parse cervical examination findings from text."""
    result = {
        "cervical_dilation_cm": None,
        "effacement_percent": None,
        "station": None,
        "cervical_consistency": None,
        "cervical_position": None,
    }

    if not text:
        return result

    # Try to extract the vaginal/cervical exam section
    # Look for 'Sterile vaginal exam:', 'Cervical exam:', 'Cervix:' etc.
    exam_section_match = re.search(
        r'(?:sterile\s+)?(?:vaginal\s+exam|cervical\s+exam|cervi[xlc][^:]*)\s*:\s*(.+?)(?:\.\s|$)',
        text,
        re.IGNORECASE
    )
    if exam_section_match:
        cervix_text = exam_section_match.group(1)
    else:
        # No specific section found; use full text
        cervix_text = text

    # Parse dilation
    dil_match = re.search(
        r'(\d+(?:\.\d+)?)\s*[\u2013\-]\s*(\d+(?:\.\d+)?)\s*cm', cervix_text
    )
    if dil_match:
        result["cervical_dilation_cm"] = float(dil_match.group(2))
    else:
        dil_match = re.search(r'dilation\s+(\d+(?:\.\d+)?)\s*cm', cervix_text, re.IGNORECASE)
        if dil_match:
            result["cervical_dilation_cm"] = float(dil_match.group(1))
        else:
            dil_match = re.search(r'(\d+(?:\.\d+)?)\s*cm', cervix_text)
            if dil_match:
                result["cervical_dilation_cm"] = float(dil_match.group(1))

    # Parse effacement
    eff_match = re.search(
        r'(\d+)\s*[\u2013\-]\s*(\d+)\s*%', cervix_text
    )
    if eff_match:
        result["effacement_percent"] = int(eff_match.group(2))
    else:
        eff_match = re.search(r'effacement\s+(\d+)\s*%', cervix_text, re.IGNORECASE)
        if eff_match:
            result["effacement_percent"] = int(eff_match.group(1))
        else:
            eff_match = re.search(r'(\d+)\s*%', cervix_text)
            if eff_match:
                result["effacement_percent"] = int(eff_match.group(1))

    # Parse station
    sta_match = re.search(
        r'station\s*(?:is\s*)?([\u2013\-+]?)(\d+)', cervix_text, re.IGNORECASE
    )
    if sta_match:
        sign = -1 if sta_match.group(1) in ['-', '\u2013', '\u2212'] else 1
        val = int(sta_match.group(2))
        if val <= 5:
            result["station"] = sign * val
    else:
        sta_match = re.search(
            r'%\s*/\s*([\u2013\-+]?)(\d+)', cervix_text
        )
        if sta_match:
            sign = -1 if sta_match.group(1) in ['-', '\u2013', '\u2212'] else 1
            val = int(sta_match.group(2))
            if val <= 5:
                result["station"] = sign * val

    # Parse cervical consistency
    cons_match = re.search(
        r'\b(moderately\s+firm|medium|moderate|firm|soft)\b',
        cervix_text,
        re.IGNORECASE
    )
    if cons_match:
        result["cervical_consistency"] = cons_match.group(1).lower().strip()

    # Parse cervical position
    pos_match = re.search(
        r'\b(anterior|mid|posterior)\b',
        cervix_text,
        re.IGNORECASE
    )
    if pos_match:
        result["cervical_position"] = pos_match.group(1).lower()

    return result


def parse_parity(text: str) -> int:
    """Determine parity from obstetric history text."""
    if not text:
        return 0
    text_lower = text.lower()
    multiparous_indicators = [
        'multiparous', 'para 1', 'para 2', 'para 3', 'para1', 'para2', 'para3',
        'gravida 2', 'gravida 3', 'gravida2', 'gravida3',
        'prior vaginal', 'previous delivery', 'prior delivery',
        'history of vaginal', 'prior birth'
    ]
    for indicator in multiparous_indicators:
        if indicator in text_lower:
            return 1
    return 0


# ── TIPSS scoring ─────────────────────────────────────────────────────────────

def calculate_tipss(
    ga_weeks: int,
    parity: int,
    dilation_cm: float,
    effacement_pct: int,
    station: int,
    consistency: str
) -> dict:
    """
    Calculate the Emory TIPSS score and estimated vaginal delivery probability.
    """
    score = 0
    details = []

    # 1. Gestational age >= 40 weeks
    if ga_weeks is not None and ga_weeks >= 40:
        score += 1
        details.append("Gestational age >= 40 weeks: +1")
    else:
        details.append("Gestational age < 40 weeks: +0")

    # 2. Parity
    if parity is not None and parity >= 1:
        score += 1
        details.append("Multiparous: +1")
    else:
        details.append("Nulliparous: +0")

    # 3. Cervical dilation >= 2 cm
    if dilation_cm is not None and dilation_cm >= 2:
        score += 1
        details.append("Cervical dilation >= 2 cm: +1")
    else:
        details.append("Cervical dilation < 2 cm: +0")

    # 4. Effacement >= 60%
    if effacement_pct is not None and effacement_pct >= 60:
        score += 1
        details.append("Effacement >= 60%: +1")
    else:
        details.append("Effacement < 60%: +0")

    # 5. Station >= -2
    if station is not None and station >= -2:
        score += 1
        details.append("Station >= -2: +1")
    else:
        details.append("Station < -2: +0")

    # 6. Cervical consistency soft
    if consistency is not None and consistency.lower() == 'soft':
        score += 1
        details.append("Cervical consistency soft: +1")
    else:
        details.append("Cervical consistency not soft: +0")

    # Map score to probability
    if score >= 5:
        prob = 80
        interp = "High probability of vaginal delivery (~80%). Favorable for induction."
    elif score == 4:
        prob = 65
        interp = "Moderate probability of vaginal delivery (~65%). Reasonably favorable."
    elif score == 3:
        prob = 50
        interp = "Intermediate probability of vaginal delivery (~50%). Uncertain outcome."
    else:
        prob = 35
        interp = "Low probability of vaginal delivery (<40%). Consider cervical ripening or discuss cesarean possibility."

    return {
        "tipss_score": score,
        "max_score": 6,
        "probability_vaginal_delivery": prob,
        "score_details": details,
        "interpretation": interp,
    }


# ── Main logic ─────────────────────────────────────────────────────────────────

async def main():
    parser = argparse.ArgumentParser(
        description="Emory Model (TIPSS) - Trial of Induction Prediction Score System"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ── Step 1: Query admission_record for cervical exam, GA, and obstetric history ──
    sql = f"""
    SELECT present_illness, physical_examination, special_examination,
           marital_obstetrical_history, accessory_examination,
           document_content, intact_physical_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY create_time DESC NULLS LAST
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql},
    )

    rows = parse_sql_result(result)

    # Combine all text fields, but track special_examination separately
    combined_text = ""
    special_exam_text = ""
    for row in rows:
        if isinstance(row, dict):
            for field in ["present_illness", "physical_examination", "special_examination",
                         "marital_obstetrical_history", "accessory_examination",
                         "document_content", "intact_physical_examination"]:
                val = row.get(field) or ""
                combined_text += " " + val
                if field == "special_examination":
                    special_exam_text += " " + val

    # Parse gestational age - find ALL matches and prefer the one >= 20 weeks (current GA)
    all_ga_matches = re.findall(r'(\d+)w(\d+)d', combined_text)
    ga_weeks, ga_days = None, None
    for w_str, d_str in all_ga_matches:
        w, d = int(w_str), int(d_str)
        if ga_weeks is None or w > ga_weeks or (w == ga_weeks and d > ga_days):
            # Prefer larger GA (current gestation) over early ultrasound measurements
            if w >= 20:  # Only consider term/reasonable GA values
                ga_weeks, ga_days = w, d
    # If no GA >= 20 weeks found, take the last match (most recent mention)
    if ga_weeks is None and all_ga_matches:
        w_str, d_str = all_ga_matches[-1]
        ga_weeks, ga_days = int(w_str), int(d_str)

    # Parse cervical exam - prioritize special_examination field
    cervical = parse_cervical_exam(special_exam_text)
    # If any fields missing from special_exam, also check document_content
    if any(v is None for v in cervical.values()):
        for row in rows:
            if isinstance(row, dict):
                dc_text = row.get("document_content") or ""
                dc_cervical = parse_cervical_exam(dc_text)
                for k, v in dc_cervical.items():
                    if v is not None and cervical[k] is None:
                        cervical[k] = v

    # Parse parity
    parity = parse_parity(combined_text)

    # ── Step 2: If GA not found, also check examination_report ──
    if ga_weeks is None:
        sql2 = f"""
        SELECT exam_findings, exam_conclusion, medical_history
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND is_valid = true
        ORDER BY exam_time DESC NULLS LAST
        LIMIT 5
        """

        result2 = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql2},
        )

        rows2 = parse_sql_result(result2)
        for row in rows2:
            if isinstance(row, dict):
                er_text = (row.get("exam_findings") or "") + " " + (row.get("exam_conclusion") or "") + " " + (row.get("medical_history") or "")
                w, d = parse_gestational_age(er_text)
                if w is not None:
                    ga_weeks, ga_days = w, d
                    break

    # ── Step 3: Calculate TIPSS ──
    tipss = calculate_tipss(
        ga_weeks=ga_weeks,
        parity=parity,
        dilation_cm=cervical["cervical_dilation_cm"],
        effacement_pct=cervical["effacement_percent"],
        station=cervical["station"],
        consistency=cervical["cervical_consistency"],
    )

    # ── Output ──
    print("=" * 60)
    print("Emory Model (TIPSS) - Induction Success Prediction")
    print("=" * 60)
    print()
    print(f"Patient ID: {patient_id}")
    print()
    print("Input Parameters:")
    ga_str = f"{ga_weeks}w{ga_days}d" if ga_weeks is not None else "Not found"
    parity_str = "Multiparous" if parity >= 1 else "Nulliparous"
    dil_str = f"{cervical['cervical_dilation_cm']} cm" if cervical['cervical_dilation_cm'] is not None else "Not found"
    eff_str = f"{cervical['effacement_percent']}%" if cervical['effacement_percent'] is not None else "Not found"
    sta_str = f"{cervical['station']}" if cervical['station'] is not None else "Not found"
    con_str = cervical['cervical_consistency'] if cervical['cervical_consistency'] else "Not found"
    print(f"  Gestational Age:     {ga_str}")
    print(f"  Parity:              {parity_str}")
    print(f"  Cervical Dilation:   {dil_str}")
    print(f"  Effacement:          {eff_str}")
    print(f"  Station:             {sta_str}")
    print(f"  Cervical Consistency:{con_str}")
    print()
    print("Scoring Breakdown:")
    for detail in tipss["score_details"]:
        print(f"  {detail}")
    print()
    print(f"TIPSS Score: {tipss['tipss_score']}/{tipss['max_score']}")
    print(f"Estimated Probability of Vaginal Delivery: {tipss['probability_vaginal_delivery']}%")
    print()
    print(f"Interpretation: {tipss['interpretation']}")
    print()

    # JSON output for programmatic use
    output = {
        "calculator": "Emory Model (TIPSS)",
        "patient_id": patient_id,
        "inputs": {
            "gestational_age_weeks": ga_weeks,
            "gestational_age_days": ga_days,
            "parity": parity,
            "cervical_dilation_cm": cervical["cervical_dilation_cm"],
            "effacement_percent": cervical["effacement_percent"],
            "station": cervical["station"],
            "cervical_consistency": cervical["cervical_consistency"],
        },
        "tipss_score": tipss["tipss_score"],
        "max_score": tipss["max_score"],
        "probability_vaginal_delivery": tipss["probability_vaginal_delivery"],
        "interpretation": tipss["interpretation"],
    }
    print("JSON_OUTPUT:", json.dumps(output, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
