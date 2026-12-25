#!/usr/bin/env python3
"""
Bishop Score for Vaginal Delivery and Induction of Labor

Calculates the Bishop Score based on cervical examination findings
retrieved from the patient's EHR admission record.

Bishop Score Scoring Table:
| Factor        | Score 0   | Score 1      | Score 2      | Score 3 |
|---------------|-----------|--------------|--------------|---------|
| Dilation (cm) | Closed    | 1-2          | 3-4          | 5-6     |
| Effacement (%)| 0-30      | 40-50        | 60-70        | >=80    |
| Station       | -3        | -2           | -1 to 0      | +1 to+2 |
| Consistency   | Firm      | Medium       | Soft         | --      |
| Position      | Posterior | Mid          | Anterior     | --      |

Total score 0-13. Score <= 6 = unfavorable (ripening needed); >= 7 = favorable.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# ── Bishop Score component scoring functions ────────────────────────────────────

def score_dilation(cm: float) -> int:
    """Score cervical dilation (cm)."""
    if cm is None or cm <= 0:
        return 0
    elif cm <= 2:
        return 1
    elif cm <= 4:
        return 2
    else:
        return 3  # 5-6


def score_effacement(pct: int) -> int:
    """Score cervical effacement (%)."""
    if pct is None or pct <= 30:
        return 0
    elif pct <= 50:
        return 1
    elif pct <= 70:
        return 2
    else:
        return 3  # >= 80


def score_station(station: int) -> int:
    """Score fetal station (-3 to +2 scale)."""
    if station is None:
        return 0
    elif station <= -3:
        return 0
    elif station == -2:
        return 1
    elif station in (-1, 0):
        return 2
    else:
        return 3  # +1, +2


def score_consistency(consistency: str) -> int:
    """Score cervical consistency."""
    if not consistency:
        return 0
    c = consistency.strip().lower()
    if c in ("firm",):
        return 0
    elif c in ("medium", "moderately firm", "moderate"):
        return 1
    elif c in ("soft",):
        return 2
    else:
        return 0  # default to firm if unknown


def score_position(position: str) -> int:
    """Score cervical position."""
    if not position:
        return 0
    p = position.strip().lower()
    if p in ("posterior",):
        return 0
    elif p in ("mid", "mid-position", "midposition"):
        return 1
    elif p in ("anterior",):
        return 2
    else:
        return 0  # default to posterior if unknown


def interpret_bishop(total: int) -> str:
    """Return clinical interpretation of the Bishop Score."""
    if total <= 4:
        return (
            f"Bishop Score {total}/13 — Unfavorable cervix. "
            f"Cervical ripening is recommended before oxytocin induction."
        )
    elif total <= 6:
        return (
            f"Bishop Score {total}/13 — Equivocal/moderately favorable cervix. "
            f"Cervical ripening may still be beneficial before oxytocin induction."
        )
    elif total <= 8:
        return (
            f"Bishop Score {total}/13 — Favorable cervix. "
            f"Induction with oxytocin is likely to be successful; "
            f"cervical ripening may not be necessary."
        )
    else:
        return (
            f"Bishop Score {total}/13 — Very favorable cervix. "
            f"High likelihood of successful vaginal delivery with induction."
        )


# ── Parsing helpers ─────────────────────────────────────────────────────────────

def parse_cervical_exam(physical_exam: str) -> dict:
    """
    Parse cervical examination findings from physical examination text.
    
    Handles formats like:
    - 'Cervix: 1–2 cm/40–50%/−2, mid, moderately firm'
    - 'Cervix: 3 cm dilated, 60% effaced, station -1, mid, soft'
    - 'Cervical exam: 1-2/40-50/-2/mid/medium'
    """
    result = {
        "dilation_cm": None,
        "effacement_pct": None,
        "station": None,
        "consistency": None,
        "position": None,
    }

    if not physical_exam:
        return result

    # Extract the cervix/cervical section
    cervix_match = re.search(
        r'cervi[xlc][^:]*:?\s*(.+?)(?:\.\s|$)',
        physical_exam,
        re.IGNORECASE
    )
    cervix_text = cervix_match.group(1) if cervix_match else physical_exam

    # ── Parse dilation ──
    # Match patterns like "1–2 cm", "1-2 cm", "3 cm"
    dil_match = re.search(
        r'(\d+(?:\.\d+)?)\s*[–\-]\s*(\d+(?:\.\d+)?)\s*cm', cervix_text
    )
    if dil_match:
        # Range given: use the higher value (more conservative for scoring)
        result["dilation_cm"] = float(dil_match.group(2))
    else:
        dil_match = re.search(r'(\d+(?:\.\d+)?)\s*cm', cervix_text)
        if dil_match:
            result["dilation_cm"] = float(dil_match.group(1))

    # ── Parse effacement ──
    eff_match = re.search(
        r'(\d+)\s*[–\-]\s*(\d+)\s*%', cervix_text
    )
    if eff_match:
        # Range given: use the higher value
        result["effacement_pct"] = int(eff_match.group(2))
    else:
        eff_match = re.search(r'(\d+)\s*%', cervix_text)
        if eff_match:
            result["effacement_pct"] = int(eff_match.group(1))

    # ── Parse station ──
    # Look for station after effacement percentage and slash
    # Format: "40–50%/−2" or after explicit "station" keyword
    sta_match = re.search(
        r'%\s*/\s*([−–\-+]?)(\d+)', cervix_text
    )
    if sta_match:
        sign = -1 if sta_match.group(1) in ['-', '–', '−'] else 1
        val = int(sta_match.group(2))
        if val <= 5:
            result["station"] = sign * val
    else:
        # Look for explicit station keyword
        sta_match = re.search(
            r'station\s*(?:is\s*)?([−–\-+]?)(\d+)', cervix_text, re.IGNORECASE
        )
        if sta_match:
            sign = -1 if sta_match.group(1) in ['-', '–', '−'] else 1
            val = int(sta_match.group(2))
            if val <= 5:
                result["station"] = sign * val
        else:
            # Look for -N or +N pattern after comma/slash (standalone station value)
            sta_match = re.search(
                r'[,\s/]\s*([−–\-+])(\d+)\s*[,\s]', cervix_text
            )
            if sta_match:
                sign = -1 if sta_match.group(1) in ['-', '–', '−'] else 1
                val = int(sta_match.group(2))
                if val <= 3:
                    result["station"] = sign * val

    # ── Parse consistency ──
    cons_match = re.search(
        r'\b(moderately\s+firm|medium|moderate|firm|soft)\b',
        cervix_text,
        re.IGNORECASE
    )
    if cons_match:
        result["consistency"] = cons_match.group(1).lower().strip()

    # ── Parse position ──
    pos_match = re.search(
        r'\b(anterior|mid|posterior)\b',
        cervix_text,
        re.IGNORECASE
    )
    if pos_match:
        result["position"] = pos_match.group(1).lower()

    return result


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


# ── Main logic ─────────────────────────────────────────────────────────────────

async def main():
    parser = argparse.ArgumentParser(
        description="Bishop Score Calculator"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ── Step 1: Query admission_record for cervical exam data ──
    sql = f"""
    SELECT physical_examination, special_examination, intact_physical_examination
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

    # Combine all text fields for parsing
    combined_text = ""
    for row in rows:
        if isinstance(row, dict):
            combined_text += " " + (row.get("physical_examination") or "")
            combined_text += " " + (row.get("special_examination") or "")
            combined_text += " " + (row.get("intact_physical_examination") or "")

    # Parse cervical exam findings
    extracted = parse_cervical_exam(combined_text)

    # ── Step 2: If not all fields found, also check examination_report ──
    if any(v is None for v in extracted.values()):
        sql2 = f"""
        SELECT exam_findings, exam_conclusion
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND (
            exam_findings ILIKE '%cervi%'
            OR exam_findings ILIKE '%dilat%'
            OR exam_findings ILIKE '%effac%'
            OR exam_findings ILIKE '%bishop%'
            OR exam_findings ILIKE '%station%'
            OR exam_conclusion ILIKE '%cervi%'
            OR exam_conclusion ILIKE '%bishop%'
          )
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
                findings = (row.get("exam_findings") or "") + " " + (row.get("exam_conclusion") or "")
                found = parse_cervical_exam(findings)
                for k, v in found.items():
                    if v is not None and extracted[k] is None:
                        extracted[k] = v

    # ── Step 3: Calculate Bishop Score ──
    d_score = score_dilation(extracted["dilation_cm"])
    e_score = score_effacement(extracted["effacement_pct"])
    s_score = score_station(extracted["station"])
    c_score = score_consistency(extracted["consistency"])
    p_score = score_position(extracted["position"])

    total = d_score + e_score + s_score + c_score + p_score
    interpretation = interpret_bishop(total)

    # ── Output ──
    print("=" * 60)
    print("Bishop Score for Vaginal Delivery and Induction of Labor")
    print("=" * 60)
    print()
    print(f"Patient ID: {patient_id}")
    print()
    print("Cervical Exam Findings:")
    dil_str = f"{extracted['dilation_cm']} cm" if extracted['dilation_cm'] is not None else "Not found"
    eff_str = f"{extracted['effacement_pct']}%" if extracted['effacement_pct'] is not None else "Not found"
    sta_str = f"{extracted['station']}" if extracted['station'] is not None else "Not found"
    con_str = extracted['consistency'] if extracted['consistency'] else "Not found"
    pos_str = extracted['position'] if extracted['position'] else "Not found"

    print(f"  Dilation:     {dil_str:>12s}   → Score {d_score}")
    print(f"  Effacement:   {eff_str:>12s}   → Score {e_score}")
    print(f"  Station:      {sta_str:>12s}   → Score {s_score}")
    print(f"  Consistency:  {con_str:>12s}   → Score {c_score}")
    print(f"  Position:     {pos_str:>12s}   → Score {p_score}")
    print()
    print(f"Total Bishop Score: {total} / 13")
    print()
    print(f"Interpretation: {interpretation}")
    print()

    # JSON output for programmatic use
    output = {
        "calculator": "Bishop Score",
        "patient_id": patient_id,
        "inputs": {
            "dilation_cm": extracted["dilation_cm"],
            "effacement_pct": extracted["effacement_pct"],
            "station": extracted["station"],
            "consistency": extracted["consistency"],
            "position": extracted["position"],
        },
        "component_scores": {
            "dilation": d_score,
            "effacement": e_score,
            "station": s_score,
            "consistency": c_score,
            "position": p_score,
        },
        "bishop_score": total,
        "interpretation": interpretation,
    }
    print("JSON_OUTPUT:", json.dumps(output, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
