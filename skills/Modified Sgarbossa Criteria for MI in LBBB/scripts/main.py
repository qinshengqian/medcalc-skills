#!/usr/bin/env python3
"""
Modified Sgarbossa's Criteria for MI in Left Bundle Branch Block

Diagnoses acute MI in patients with prior LBBB using concordant and 
discordant ST-segment criteria.

Criteria (any positive = criteria met):
1. Concordant ST elevation >= 1 mm in leads with positive QRS
2. Concordant ST depression >= 1 mm in V1-V3
3. Excessively discordant ST elevation: ST elevation >= 1 mm AND ST/S ratio >= 25%
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_ecg_data(patient_id: str) -> dict:
    """Query ECG examination data from the database for the given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query ECG examination reports
    query = """
    SELECT exam_findings, exam_conclusion, intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_item_name ILIKE '%ECG%' 
           OR exam_item_name ILIKE '%electrocardiog%'
           OR exam_type ILIKE '%ECG%' 
           OR exam_type ILIKE '%electrocardiog%')
    ORDER BY exam_time DESC
    LIMIT 5
    """.format(patient_id=patient_id)

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    await manager.cleanup()
    return result


def parse_ecg_findings(ecg_text: str) -> dict:
    """Parse ECG findings text to extract relevant parameters for Modified Sgarbossa."""
    parsed = {
        "has_lbbb": None,
        "concordant_st_elevation_mm": None,
        "concordant_st_depression_v1_v3_mm": None,
        "discordant_st_elevation_mm": None,
        "preceding_s_wave_mm": None,
        "st_deviation_details": None
    }

    if not ecg_text:
        return parsed

    text = ecg_text.lower()

    # Check for LBBB
    if "no left bundle branch block" in text or "no lbbb" in text:
        parsed["has_lbbb"] = False
    elif "left bundle branch block" in text or "lbbb" in text:
        parsed["has_lbbb"] = True

    # Check for explicit statement that concordant ST depression is absent
    no_concordant_dep = bool(re.search(
        r"no concordant.{0,30}st.{0,20}depres", text
    ))

    # Check for explicit statement that concordant ST elevation is absent
    no_concordant_elev = bool(re.search(
        r"no concordant.{0,30}st.{0,20}elev", text
    ))

    # Check for explicit statement that concordant ST elevation is present
    # Must NOT be preceded by negation
    conc_st_elev_present = False
    for m in re.finditer(r"concordant.{0,30}st.{0,20}elev", text):
        start = m.start()
        # Check if preceded by "no " within 10 characters before the match
        prefix = text[max(0, start - 10):start]
        if not re.search(r"no\s+$", prefix):
            conc_st_elev_present = True
            break

    # Extract ST deviation measurements
    # Look for patterns like "ST deviation in V2-V4 (up to 0.8 mm)"
    st_dev_match = re.search(
        r"st.{0,20}deviat.{0,40}?([\d.]+)\s*mm", text
    )
    if st_dev_match:
        parsed["st_deviation_details"] = float(st_dev_match.group(1))

    # Look for concordant ST elevation patterns
    # Priority order for value extraction:
    # 1. Specific measured value (e.g., "approximately 2.0 mm elevation...in V3")
    # 2. "concordant ST elevation of X mm" or "concordant...elevation...X mm" (non-threshold)
    # 3. Threshold statement (e.g., "concordant ST elevation ≥1 mm")

    # Pattern A: Specific measured ST elevation value with context
    # "approximately X.0 mm elevation" or "X.0 mm elevation measured...in Vn"
    st_elev_measured = re.search(
        r"(?:approximately|about|of)\s+([\d.]+)\s*mm.{0,30}elev", text
    )
    # Also: "X.0 mm elevation measured...in Vn" (without approximately/about/of)
    st_elev_measured2 = re.search(
        r"([\d.]+)\s*mm\s+elevation.{0,40}(?:v[\d]|anterior|measured)", text
    )
    # Also: "elevation present with approximately X.0 mm" or "elevation...X.0 mm...in Vn"
    st_elev_measured3 = re.search(
        r"elev.{0,40}?(?:approximately|about|of)\s+([\d.]+)\s*mm", text
    )

    # Pattern B: Concordant ST elevation with a non-threshold numeric value
    # e.g., "concordant ST elevation of 2.0 mm"
    conc_st_elev_of_value = re.search(
        r"concordant.{0,40}st.{0,30}elev.{0,10}(?:of|with|=)?\s*([\d.]+)\s*mm", text
    )

    # Pattern C: Threshold statement (e.g., "concordant ST elevation ≥1 mm")
    conc_st_elev_statement = re.search(
        r"concordant.{0,30}st.{0,20}elev.{0,10}(≥|>=|≥|>\s*=)\s*([\d.]+)\s*mm", text
    )

    # Pattern D: Any ST elevation value after concordant statement
    conc_st_elev_any = re.search(
        r"concordant.{0,40}st.{0,30}elev.{0,40}?([\d.]+)\s*mm", text
    )

    # Pattern E: General anterior ST elevation value (when concordant is stated present)
    st_elev_anterior = re.search(
        r"anterior.{0,30}st.{0,20}elev.{0,40}?([\d.]+)\s*mm", text
    )
    st_elev_anterior2 = re.search(
        r"st.{0,20}elev.{0,40}?([\d.]+)\s*mm.{0,30}(?:v[\d]|anterior)", text
    )

    # Assign value with priority: measured > of-value > anterior > threshold > any
    best_conc_st_elev = None
    if conc_st_elev_present and st_elev_measured:
        best_conc_st_elev = float(st_elev_measured.group(1))
    elif conc_st_elev_present and st_elev_measured2:
        best_conc_st_elev = float(st_elev_measured2.group(1))
    elif conc_st_elev_present and st_elev_measured3:
        best_conc_st_elev = float(st_elev_measured3.group(1))
    elif conc_st_elev_of_value:
        best_conc_st_elev = float(conc_st_elev_of_value.group(1))
    elif conc_st_elev_present and st_elev_anterior:
        best_conc_st_elev = float(st_elev_anterior.group(1))
    elif conc_st_elev_present and st_elev_anterior2:
        best_conc_st_elev = float(st_elev_anterior2.group(1))
    elif conc_st_elev_statement:
        best_conc_st_elev = float(conc_st_elev_statement.group(2))
    elif conc_st_elev_any:
        best_conc_st_elev = float(conc_st_elev_any.group(1))

    # If explicitly stated no concordant ST elevation, override to 0.0
    if no_concordant_elev:
        best_conc_st_elev = 0.0
    parsed["concordant_st_elevation_mm"] = best_conc_st_elev

    # Look for discordant ST elevation in V1-V3 (in LBBB, these leads have
    # negative QRS, so ST elevation is discordant)
    # Pattern: "V3 shows 2.5 mm ST elevation" (lead shows value first)
    disc_st_elev_lead_first = re.search(
        r"v[1-6]\s+shows\s+([\d.]+)\s*mm\s*st\s*elev",
        text
    )
    # Pattern: "X.X mm ST elevation ... in V3" when concordant is denied
    disc_st_elev_v1v3 = re.search(
        r"(?:approximately|about|of)?\s*([\d.]+)\s*mm\s*st\s*elev.{0,60}(?:v[1-3]|in\s*v[1-3])",
        text
    )
    disc_st_elev_v1v3_alt = re.search(
        r"st\s*elev.{0,60}?([\d.]+)\s*mm.{0,30}(?:v[1-3])",
        text
    )
    disc_st_elev_v1v3_alt2 = re.search(
        r"(?:approximately|about)\s+([\d.]+)\s*mm\s*st\s*elev",
        text
    )
    # Pattern: "V3 2.5 mm" or "Vn X.X mm at ... after J-point"
    disc_st_elev_v_jpoint = re.search(
        r"v[1-6]\s+([\d.]+)\s*mm\s*(?:at|measured)",
        text
    )
    # Pattern: "X.X mm ST elevation measured 60 ms after the J-point"
    disc_st_elev_jpoint2 = re.search(
        r"([\d.]+)\s*mm\s*st\s*elev.{0,40}j.point",
        text
    )

    # Only assign to discordant if concordant elevation is explicitly denied
    # or if the text mentions "discordance" in context of the ST elevation
    # In LBBB, ST elevation in V1-V3 is always discordant
    mentions_discordance = bool(re.search(r"discordan", text))
    mentions_lbbb = parsed["has_lbbb"] is True
    has_anterior_st_elev = bool(re.search(r"anterior.{0,30}st.{0,20}elev", text))
    if parsed["discordant_st_elevation_mm"] is None:
        # Priority: lead-first pattern > j-point pattern > standard patterns
        if disc_st_elev_lead_first:
            parsed["discordant_st_elevation_mm"] = float(disc_st_elev_lead_first.group(1))
        elif disc_st_elev_v_jpoint:
            parsed["discordant_st_elevation_mm"] = float(disc_st_elev_v_jpoint.group(1))
        elif disc_st_elev_jpoint2:
            parsed["discordant_st_elevation_mm"] = float(disc_st_elev_jpoint2.group(1))
        elif disc_st_elev_v1v3 and (no_concordant_elev or mentions_discordance or mentions_lbbb):
            parsed["discordant_st_elevation_mm"] = float(disc_st_elev_v1v3.group(1))
        elif disc_st_elev_v1v3_alt2 and (no_concordant_elev or mentions_discordance or mentions_lbbb):
            parsed["discordant_st_elevation_mm"] = float(disc_st_elev_v1v3_alt2.group(1))

    # Look for concordant ST depression in V1-V3
    # Only run the regex if not explicitly negated, to avoid cross-sentence captures
    if no_concordant_dep:
        parsed["concordant_st_depression_v1_v3_mm"] = 0.0
    else:
        # Use sentence-boundary-aware regex: don't cross periods/semicolons
        conc_st_dep_match = re.search(
            r"concordant.{0,30}st.{0,20}depres[^.;]{0,30}?([\d.]+)\s*mm", text
        )
        if conc_st_dep_match:
            parsed["concordant_st_depression_v1_v3_mm"] = float(conc_st_dep_match.group(1))

    # Look for discordant ST elevation
    disc_st_elev_match = re.search(
        r"discordant.{0,30}st.{0,20}elev.{0,30}?([\d.]+)\s*mm", text
    )
    if disc_st_elev_match:
        parsed["discordant_st_elevation_mm"] = float(disc_st_elev_match.group(1))

    # Look for S-wave amplitude
    s_wave_match = re.search(
        r"s.wave.{0,30}?([\d.]+)\s*mm", text
    )
    if s_wave_match:
        parsed["preceding_s_wave_mm"] = float(s_wave_match.group(1))

    # Look for QRS amplitude in anterior leads (V1-V3) as S-wave proxy in LBBB
    # In LBBB, anterior leads V1-V3 have predominantly negative QRS (deep S-wave)
    # "QRS amplitude in V2 ~20 mm" means S-wave depth is ~20 mm
    qrs_v_match = re.search(
        r"qrs.{0,20}(?:amplitude|depth)?.{0,10}?v([1-3]).{0,10}?(?:~|=|approx)?\s*([\d.]+)\s*mm",
        text
    )
    if qrs_v_match and parsed["preceding_s_wave_mm"] is None:
        parsed["preceding_s_wave_mm"] = float(qrs_v_match.group(2))

    # Also: "V2 QRS amplitude 20 mm" or "V2 ~20 mm QRS"
    qrs_v_match2 = re.search(
        r"v([1-3]).{0,20}qrs.{0,10}?(?:~|=|approx)?\s*([\d.]+)\s*mm",
        text
    )
    if qrs_v_match2 and parsed["preceding_s_wave_mm"] is None:
        parsed["preceding_s_wave_mm"] = float(qrs_v_match2.group(2))

    # Also: "S-wave in V2 ~20 mm" or "S-wave V2 20 mm"
    s_v_match = re.search(
        r"s.wave.{0,20}v([1-6]).{0,10}?(?:~|=|approx)?\s*([\d.]+)\s*mm",
        text
    )
    if s_v_match and parsed["preceding_s_wave_mm"] is None:
        parsed["preceding_s_wave_mm"] = float(s_v_match.group(2))

    return parsed


def calculate_modified_sgarbossa(
    has_lbbb: bool,
    concordant_st_elevation_mm: float = None,
    concordant_st_depression_v1_v3_mm: float = None,
    discordant_st_elevation_mm: float = None,
    preceding_s_wave_mm: float = None
) -> dict:
    """
    Calculate Modified Sgarbossa's Criteria.
    
    Returns dict with:
    - criteria_met: bool (True if any criterion is positive)
    - criterion_1: bool (Concordant ST elevation >= 1mm)
    - criterion_2: bool (Concordant ST depression >= 1mm in V1-V3)
    - criterion_3: bool (Excessively discordant: ST elev >= 1mm AND ST/S >= 25%)
    - st_s_ratio: float or None
    - applicable: bool (whether criteria are applicable - requires LBBB)
    - interpretation: str
    """
    # Check if criteria are applicable
    if has_lbbb is None or has_lbbb is False:
        return {
            "applicable": False,
            "has_lbbb": has_lbbb,
            "criteria_met": None,
            "criterion_1_concordant_st_elevation": None,
            "criterion_2_concordant_st_depression": None,
            "criterion_3_excessive_discordance": None,
            "st_s_ratio": None,
            "interpretation": (
                "Modified Sgarbossa Criteria are NOT applicable - "
                "patient does not have Left Bundle Branch Block (LBBB). "
                "These criteria are specifically designed for diagnosing MI "
                "in the presence of LBBB. Consider other diagnostic approaches "
                "such as serial ECGs, troponin trending, and clinical assessment."
            )
        }

    # Evaluate Criterion 1: Concordant ST elevation >= 1 mm
    criterion_1 = False
    if concordant_st_elevation_mm is not None:
        criterion_1 = concordant_st_elevation_mm >= 1.0

    # Evaluate Criterion 2: Concordant ST depression >= 1 mm in V1-V3
    criterion_2 = False
    if concordant_st_depression_v1_v3_mm is not None:
        criterion_2 = concordant_st_depression_v1_v3_mm >= 1.0

    # Evaluate Criterion 3: Excessively discordant ST elevation
    # ST elevation >= 1 mm AND ST/S ratio >= 25%
    criterion_3 = False
    st_s_ratio = None
    if discordant_st_elevation_mm is not None and preceding_s_wave_mm is not None and preceding_s_wave_mm > 0:
        st_s_ratio = discordant_st_elevation_mm / preceding_s_wave_mm
        criterion_3 = discordant_st_elevation_mm >= 1.0 and st_s_ratio >= 0.25

    # Overall criteria met if any criterion is positive
    criteria_met = criterion_1 or criterion_2 or criterion_3

    # Build interpretation
    if criteria_met:
        interpretation = (
            "MODIFIED SGARBOSSA CRITERIA POSITIVE - At least one criterion is met. "
            "This strongly supports the diagnosis of acute MI in the setting of LBBB. "
            "Strongly consider initiating standard MI treatment, including immediate "
            "reperfusion therapy options (e.g., PCI), based on clinical context and "
            "in consultation with cardiology."
        )
    else:
        interpretation = (
            "Modified Sgarbossa Criteria are negative - No criterion is met. "
            "However, a negative result does NOT rule out MI. If MI suspicion remains, "
            "pursue further assessment with serial ECGs, cardiac biomarkers, and "
            "potentially imaging (e.g., echocardiography to evaluate wall motion abnormalities)."
        )

    return {
        "applicable": True,
        "has_lbbb": True,
        "criteria_met": criteria_met,
        "criterion_1_concordant_st_elevation": criterion_1,
        "criterion_2_concordant_st_depression": criterion_2,
        "criterion_3_excessive_discordance": criterion_3,
        "st_s_ratio": round(st_s_ratio, 3) if st_s_ratio is not None else None,
        "concordant_st_elevation_mm": concordant_st_elevation_mm,
        "concordant_st_depression_v1_v3_mm": concordant_st_depression_v1_v3_mm,
        "discordant_st_elevation_mm": discordant_st_elevation_mm,
        "preceding_s_wave_mm": preceding_s_wave_mm,
        "interpretation": interpretation
    }


async def main_async(patient_id: str):
    """Main async function."""
    # Get ECG data from database
    ecg_result = await get_ecg_data(patient_id)

    # Parse the result - handle nested MCP result format
    # Expected format: [{'sql_id': 0, 'result': [{'exam_findings': '...', ...}]}]
    ecg_records = []
    parsed_result = None

    if isinstance(ecg_result, str):
        try:
            parsed_result = json.loads(ecg_result)
        except json.JSONDecodeError:
            ecg_records = [{"raw": ecg_result}]
    else:
        parsed_result = ecg_result

    if parsed_result is not None:
        # Handle nested format: [{'sql_id': 0, 'result': [...]}]
        inner_records = None
        if isinstance(parsed_result, list) and len(parsed_result) > 0:
            first_item = parsed_result[0]
            if isinstance(first_item, dict) and "result" in first_item:
                inner_records = first_item["result"]
            else:
                inner_records = parsed_result
        elif isinstance(parsed_result, dict):
            if "result" in parsed_result:
                inner_records = parsed_result["result"]
            else:
                inner_records = [parsed_result]

        if inner_records:
            if isinstance(inner_records, list):
                ecg_records = inner_records
            elif isinstance(inner_records, dict):
                ecg_records = [inner_records]

    if not ecg_records:
        print(json.dumps({
            "error": "No ECG data found for patient",
            "patient_id": patient_id
        }, indent=2))
        return

    # Combine ALL ECG text from all records for parsing
    all_ecg_texts = []
    for rec in ecg_records:
        ecg_text = " ".join([
            str(rec.get("exam_findings", "") or ""),
            str(rec.get("exam_conclusion", "") or ""),
            str(rec.get("intact_exam_report", "") or "")
        ])
        all_ecg_texts.append(ecg_text)

    combined_ecg_text = " ".join(all_ecg_texts)

    # Parse ECG findings from combined text
    parsed = parse_ecg_findings(combined_ecg_text)

    # Calculate Modified Sgarbossa
    result = calculate_modified_sgarbossa(
        has_lbbb=parsed["has_lbbb"],
        concordant_st_elevation_mm=parsed.get("concordant_st_elevation_mm"),
        concordant_st_depression_v1_v3_mm=parsed.get("concordant_st_depression_v1_v3_mm"),
        discordant_st_elevation_mm=parsed.get("discordant_st_elevation_mm"),
        preceding_s_wave_mm=parsed.get("preceding_s_wave_mm")
    )

    # Add raw ECG data for reference (from most detailed record)
    result["patient_id"] = patient_id
    result["ecg_findings_summary"] = combined_ecg_text[:500] if combined_ecg_text else ""

    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Modified Sgarbossa's Criteria for MI in LBBB"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID to calculate Modified Sgarbossa Criteria for"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
