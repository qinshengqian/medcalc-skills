#!/usr/bin/env python3
"""
Modified Bishop Score for Vaginal Delivery and Induction of Labor

Calculates the Modified Bishop Score based on cervical examination findings
retrieved from the patient's EHR admission record.
Uses cervical length (cm) instead of effacement (%).

Modified Bishop Score Scoring Table:
| Factor             | Score 0   | Score 1      | Score 2      | Score 3 |
|--------------------|-----------|--------------|--------------|---------|
| Dilation (cm)      | Closed    | 1-2          | 3-4          | 5-6     |
| Cervical Length(cm)| ≥4        | 3            | 2            | ≤1      |
| Station            | -3        | -2           | -1 to 0      | +1 to+2 |
| Consistency        | Firm      | Medium       | Soft         | --      |
| Position           | Posterior | Mid          | Anterior     | --      |

Total score 0-13. Score <= 6 = unfavorable (ripening needed); >= 7 = favorable.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# ── Modified Bishop Score component scoring functions ────────────────────────────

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


def score_cervical_length(cm: float) -> int:
    """Score cervical length (cm) — replaces effacement in the modified score.
    Shorter cervix = higher score (more favorable).
    Scoring: ≥4 cm → 0, 3 cm → 1, 2 cm → 2, ≤1 cm → 3."""
    if cm is None or cm >= 4:
        return 0
    elif cm >= 3:
        return 1  # 3 to <4 cm
    elif cm >= 2:
        return 2  # 2 to <3 cm
    else:
        return 3  # ≤1 cm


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


def interpret_modified_bishop(total: int) -> str:
    """Return clinical interpretation of the Modified Bishop Score."""
    if total <= 4:
        return (
            f"Modified Bishop Score {total}/13 — Unfavorable cervix. "
            f"Cervical ripening is recommended before oxytocin induction."
        )
    elif total <= 6:
        return (
            f"Modified Bishop Score {total}/13 — Moderately favorable cervix. "
            f"Cervical ripening may still be beneficial before oxytocin induction."
        )
    elif total <= 8:
        return (
            f"Modified Bishop Score {total}/13 — Favorable cervix. "
            f"Induction with oxytocin is likely to be successful; "
            f"cervical ripening may not be necessary."
        )
    else:
        return (
            f"Modified Bishop Score {total}/13 — Very favorable cervix. "
            f"High likelihood of successful vaginal delivery with induction."
        )


# ── Parsing helpers ─────────────────────────────────────────────────────────────

def parse_cervical_exam(physical_exam: str) -> dict:
    """
    Parse cervical examination findings from physical examination text.
    Handles both cervical length and effacement formats.

    Handles formats like:
    - 'Cervix: 1–2 cm dilation, cervical length ~2 cm, station -2, soft, mid-position'
    - 'Cervix: 1-2/40-50/-2/mid/medium'
    - 'Cervical exam: 3 cm dilated, cervical length 1.5 cm, station -1, mid, soft'
    """
    result = {
        "dilation_cm": None,
        "cervical_length_cm": None,
        "station": None,
        "consistency": None,
        "position": None,
    }

    if not physical_exam:
        return result

    # ── Try slash-separated shorthand first: "Cervix 1-2 cm/2 cm/-2" ──
    # This is a common obstetric notation: dilation/length/station
    slash_shorthand = re.search(
        r'cervi[xlc](?:al)?\s*'
        r'(\d+(?:\.\d+)?)\s*[–\-]\s*(\d+(?:\.\d+)?)\s*cm\s*/\s*'
        r'(\d+(?:\.\d+)?)\s*cm\s*/\s*'
        r'([\+\–\-\u2212]?\s*\d+)',
        physical_exam,
        re.IGNORECASE
    )
    if slash_shorthand:
        result["dilation_cm"] = float(slash_shorthand.group(2))  # use upper end of range
        result["cervical_length_cm"] = float(slash_shorthand.group(3))
        station_str = slash_shorthand.group(4).replace(' ', '')
        _NEGATIVE = {'-', '\u2013', '\u2212'}
        if station_str[0] in _NEGATIVE or station_str.lstrip()[0] in _NEGATIVE:
            result["station"] = -int(re.sub(r'[^0-9]', '', station_str))
        elif station_str[0] == '+':
            result["station"] = int(re.sub(r'[^0-9]', '', station_str))
        else:
            result["station"] = int(station_str)

    # ── Try two-part slash shorthand: "Cervix 3-4 cm/1 cm long" ──
    # This is dilation/length format without station
    if not slash_shorthand:
        slash_shorthand_2 = re.search(
            r'cervi[xlc](?:al)?\s*'
            r'(\d+(?:\.\d+)?)\s*[–\-]\s*(\d+(?:\.\d+)?)\s*cm\s*/\s*'
            r'(\d+(?:\.\d+)?)\s*cm\s*(?:long|length)',
            physical_exam,
            re.IGNORECASE
        )
        if slash_shorthand_2:
            result["dilation_cm"] = float(slash_shorthand_2.group(2))  # use upper end of range
            result["cervical_length_cm"] = float(slash_shorthand_2.group(3))

    # Extract the cervix/cervical section for remaining fields
    # Try format with colon first: "Cervix: ..." or "Cervical exam: ..."
    cervix_match = re.search(
        r'cervi[xlc](?:al\s*(?:exam)?)?\s*:\s*(.+?)(?:\.\s|$)',
        physical_exam,
        re.IGNORECASE
    )
    if cervix_match:
        cervix_text = cervix_match.group(1)
    else:
        # Try format without colon: "Cervix 1-2 cm dilated, ..."
        cervix_match = re.search(
            r'cervi[xlc]\s+(\d.+?)(?:\.\s|$)',
            physical_exam,
            re.IGNORECASE
        )
        cervix_text = cervix_match.group(1) if cervix_match else physical_exam

    # ── Parse dilation (skip if already set by slash shorthand) ──
    if result["dilation_cm"] is None:
        # Match patterns like "1–2 cm dilation" or "dilation 1-2 cm"
        # First try "dilation" keyword to disambiguate from cervical length
        dil_match = re.search(
            r'dilat(?:ation|ed)?\s*[:\s]*\s*(\d+(?:\.\d+)?)\s*[–\-]\s*(\d+(?:\.\d+)?)\s*cm',
            cervix_text, re.IGNORECASE
        )
        if dil_match:
            result["dilation_cm"] = float(dil_match.group(2))
        else:
            dil_match = re.search(
                r'dilat(?:ation|ed)?\s*[:\s]*\s*(\d+(?:\.\d+)?)\s*cm',
                cervix_text, re.IGNORECASE
            )
            if dil_match:
                result["dilation_cm"] = float(dil_match.group(1))
            else:
                # Try pattern: "1–2 cm" at the start or after colon
                dil_match = re.search(
                    r'(?:^|[:\s])\s*(\d+(?:\.\d+)?)\s*[–\-]\s*(\d+(?:\.\d+)?)\s*cm\s*(?:dilat)?',
                    cervix_text
                )
                if dil_match:
                    result["dilation_cm"] = float(dil_match.group(2))
                else:
                    dil_match = re.search(
                        r'(?:^|[:\s])\s*(\d+(?:\.\d+)?)\s*cm\s+dilat',
                        cervix_text, re.IGNORECASE
                    )
                    if dil_match:
                        result["dilation_cm"] = float(dil_match.group(1))

    # ── Parse cervical length (skip if already set by slash shorthand) ──
    if result["cervical_length_cm"] is None:
        # Match 'cervical length' or just 'length'/'long' in cervical exam context
        # Format 1: "length 2 cm" or "cervical length ~2 cm" or "2–3 cm long"
        cl_match = re.search(
            r'(?:cervical\s+)?(?:length|long)\s*[:\~\s]*\s*(\d+(?:\.\d+)?)\s*[–\-]\s*(\d+(?:\.\d+)?)\s*cm',
            cervix_text, re.IGNORECASE
        )
        if cl_match:
            # Range: use the lower value (shorter = more favorable)
            result["cervical_length_cm"] = float(cl_match.group(1))
        else:
            cl_match = re.search(
                r'(?:cervical\s+)?(?:length|long)\s*[:\~\s]*\s*(\d+(?:\.\d+)?)\s*cm',
                cervix_text, re.IGNORECASE
            )
            if cl_match:
                result["cervical_length_cm"] = float(cl_match.group(1))
            else:
                # Format 2: "1 cm length" or "1 cm long" (value before 'length'/'long')
                cl_match = re.search(
                    r'(\d+(?:\.\d+)?)\s*cm\s+(?:cervical\s+)?(?:length|long)',
                    cervix_text, re.IGNORECASE
                )
                if cl_match:
                    result["cervical_length_cm"] = float(cl_match.group(1))

    # ── Parse station (skip if already set by slash shorthand) ──
    if result["station"] is None:
        # Unicode dashes/hyphens: \u002D (HYPHEN-MINUS), \u2013 (EN DASH), \u2212 (MINUS SIGN)
        _DASH = r'[\u002D\u2013\u2212]'
        _SIGN = r'[\u002D\u2013\u2212+]'
        _NEGATIVE = {'-', '\u2013', '\u2212'}  # characters meaning negative

        # Format 1: "station -1" or "station is -1"
        sta_match = re.search(
            rf'station\s*(?:is\s*)?({_SIGN}?)(\d+)', cervix_text, re.IGNORECASE
        )
        if sta_match:
            sign = -1 if sta_match.group(1) in _NEGATIVE else 1
            val = int(sta_match.group(2))
            if val <= 5:
                result["station"] = sign * val
        else:
            # Format 2: "−1 station" (value before 'station')
            sta_match = re.search(
                rf'({_SIGN})(\d+)\s+station', cervix_text, re.IGNORECASE
            )
            if sta_match:
                sign = -1 if sta_match.group(1) in _NEGATIVE else 1
                val = int(sta_match.group(2))
                if val <= 5:
                    result["station"] = sign * val
            else:
                # Format 3: Look for -N or +N pattern after comma/slash
                sta_match = re.search(
                    rf'[,\s/]\s*({_SIGN})(\d+)\s*[,\s/]', cervix_text
                )
                if sta_match:
                    sign = -1 if sta_match.group(1) in _NEGATIVE else 1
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
        description="Modified Bishop Score Calculator"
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
            OR exam_findings ILIKE '%cervical length%'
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

    # ── Step 3: Calculate Modified Bishop Score ──
    d_score = score_dilation(extracted["dilation_cm"])
    cl_score = score_cervical_length(extracted["cervical_length_cm"])
    s_score = score_station(extracted["station"])
    c_score = score_consistency(extracted["consistency"])
    p_score = score_position(extracted["position"])

    total = d_score + cl_score + s_score + c_score + p_score
    interpretation = interpret_modified_bishop(total)

    # ── Output ──
    print("=" * 60)
    print("Modified Bishop Score for Vaginal Delivery and Induction of Labor")
    print("=" * 60)
    print()
    print(f"Patient ID: {patient_id}")
    print()
    print("Cervical Exam Findings:")
    dil_str = f"{extracted['dilation_cm']} cm" if extracted['dilation_cm'] is not None else "Not found"
    cl_str = f"{extracted['cervical_length_cm']} cm" if extracted['cervical_length_cm'] is not None else "Not found"
    sta_str = f"{extracted['station']}" if extracted['station'] is not None else "Not found"
    con_str = extracted['consistency'] if extracted['consistency'] else "Not found"
    pos_str = extracted['position'] if extracted['position'] else "Not found"

    print(f"  Dilation:        {dil_str:>12s}   → Score {d_score}")
    print(f"  Cervical Length: {cl_str:>12s}   → Score {cl_score}")
    print(f"  Station:         {sta_str:>12s}   → Score {s_score}")
    print(f"  Consistency:     {con_str:>12s}   → Score {c_score}")
    print(f"  Position:        {pos_str:>12s}   → Score {p_score}")
    print()
    print(f"Total Modified Bishop Score: {total} / 13")
    print()
    print(f"Interpretation: {interpretation}")
    print()

    # JSON output for programmatic use
    output = {
        "calculator": "Modified Bishop Score",
        "patient_id": patient_id,
        "inputs": {
            "dilation_cm": extracted["dilation_cm"],
            "cervical_length_cm": extracted["cervical_length_cm"],
            "station": extracted["station"],
            "consistency": extracted["consistency"],
            "position": extracted["position"],
        },
        "component_scores": {
            "dilation": d_score,
            "cervical_length": cl_score,
            "station": s_score,
            "consistency": c_score,
            "position": p_score,
        },
        "modified_bishop_score": total,
        "interpretation": interpretation,
    }
    print("JSON_OUTPUT:", json.dumps(output, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())