#!/usr/bin/env python3
"""
Focused Assessment with Sonography for Trauma (FAST) Calculator

Evaluates bedside ultrasound findings in trauma patients to determine
the FAST result (positive/negative), identify positive windows,
and provide clinical interpretation.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys

# Database query helper via MCP
async def execute_sql(manager, query):
    """Execute a SQL query via the MCP postgres executor."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    return result


def unwrap_sql_rows(data):
    """
    Unwrap SQL result rows from the MCP executor format.
    The MCP postgres executor returns: [{"sql_id": 0, "result": [actual_row_dicts]}]
    We need to extract the actual row dicts from the nested 'result' key.
    """
    if isinstance(data, list):
        unwrapped = []
        for item in data:
            if isinstance(item, dict) and "result" in item and "sql_id" in item:
                # This is a wrapper: {"sql_id": N, "result": [...]}
                inner = item["result"]
                if isinstance(inner, list):
                    unwrapped.extend(inner)
                elif isinstance(inner, str):
                    try:
                        parsed = json.loads(inner)
                        if isinstance(parsed, list):
                            unwrapped.extend(parsed)
                    except (json.JSONDecodeError, TypeError):
                        unwrapped.append(item)
                else:
                    unwrapped.append(item)
            else:
                unwrapped.append(item)
        return unwrapped
    return data


def parse_mcp_result(result):
    """
    Parse MCP tool result into a list of row dicts.
    Handles various response formats from the MCP executor.
    """
    rows = []

    # If it's a string, try to parse as JSON
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return rows

    # If it's a dict with content (MCP CallToolResult format)
    if isinstance(result, dict):
        # Format: {"content": [{"type": "text", "text": "..."}]}
        if "content" in result:
            for item in result["content"]:
                if isinstance(item, dict) and item.get("type") == "text":
                    text = item.get("text", "")
                    try:
                        parsed = json.loads(text)
                        if isinstance(parsed, list):
                            rows.extend(parsed)
                        elif isinstance(parsed, dict) and "result" in parsed:
                            inner = parsed["result"]
                            if isinstance(inner, str):
                                rows.extend(json.loads(inner))
                            elif isinstance(inner, list):
                                rows.extend(inner)
                    except (json.JSONDecodeError, TypeError):
                        pass
        # Format: {"result": "[...]"} or {"result": [...]}
        elif "result" in result:
            inner = result["result"]
            if isinstance(inner, str):
                try:
                    parsed = json.loads(inner)
                    if isinstance(parsed, list):
                        rows.extend(parsed)
                except (json.JSONDecodeError, TypeError):
                    pass
            elif isinstance(inner, list):
                rows.extend(inner)
    # If it's already a list
    elif isinstance(result, list):
        rows = result

    # Unwrap any sql_id/result wrappers
    rows = unwrap_sql_rows(rows)

    return rows


def _extract_section(full_text, start_pos):
    """
    Extract a section of text from start_pos to the next window marker.
    Window markers include keywords for other FAST views.
    """
    # Pattern to match the start of any FAST window section
    next_section_pattern = re.compile(
        r'(?:pericardial|ruq|luq|right upper quadrant|left upper quadrant|'
        r'suprapubic|pelvic|subxiphoid|cardiac|morr?ison|splenorenal|'
        r'subphrenic|right thorax|left thorax|right hemithorax|left hemithorax|'
        r'right pneumothorax|left pneumothorax|impression|conclusion)',
        re.IGNORECASE
    )
    # Search for next section marker after start_pos
    match = next_section_pattern.search(full_text, start_pos + 1)
    if match:
        return full_text[start_pos:match.start()]
    return full_text[start_pos:]


def parse_fast_findings(exam_findings, exam_conclusion, intact_report):
    """
    Parse the eFAST examination findings to determine which windows are positive.
    Uses a section-based approach to isolate each window's findings and avoid
    cross-contamination of negation from adjacent sections.
    """
    # Combine all text fields for comprehensive search
    full_text = " ".join([
        exam_findings or "",
        exam_conclusion or "",
        intact_report or ""
    ]).lower()

    # Normalize Unicode smart quotes to ASCII apostrophes for reliable regex matching
    full_text = full_text.replace("\u2018", "'").replace("\u2019", "'")  # single quotes
    full_text = full_text.replace("\u201c", '"').replace("\u201d", '"')  # double quotes

    windows = {
        "pericardial_effusion": False,
        "ruq_fluid": False,
        "luq_fluid": False,
        "suprapubic_fluid": False,
        "right_thorax_fluid": False,
        "left_thorax_fluid": False,
        "right_pneumothorax": False,
        "left_pneumothorax": False
    }

    # Helper: check if a section has positive fluid or is explicitly negative
    def check_section_fluid(section):
        """Return True if section has positive fluid, False if negative, None if unclear."""
        has_positive = bool(re.search(
            r'free fluid present|fluid present|demonstrates free fluid|'
            r'fluid visualized|fluid seen|anechoic fluid|'
            r'positive.*fluid|fluid collection|hemoperitoneum',
            section
        ))
        has_negation = bool(re.search(
            r'no\s+(free\s+)?fluid|without\s+(free\s+)?fluid|negative\s+(for\s+)?(free\s+)?fluid|'
            r'no\s+anechoic|without effusion',
            section
        ))
        if has_positive and not has_negation:
            return True
        if has_negation and not has_positive:
            return False
        # If both or neither, try broader patterns
        has_fluid_broad = bool(re.search(
            r'free fluid|fluid.*in|fluid.*present', section
        ))
        no_fluid_broad = bool(re.search(
            r'no\s+(free\s+)?fluid', section
        ))
        if has_fluid_broad and not no_fluid_broad:
            return True
        if no_fluid_broad:
            return False
        return None

    # Pericardial effusion - check entire text with targeted approach
    pericardial_keywords = ['pericardial', 'subxiphoid', 'cardiac view', 'cardiac window']
    for kw in pericardial_keywords:
        for match in re.finditer(kw, full_text):
            section = _extract_section(full_text, match.start())
            has_effusion = bool(re.search(r'effusion', section))
            no_effusion = bool(re.search(r'no effusion|without effusion|negative.*effusion', section))
            if has_effusion and not no_effusion:
                windows["pericardial_effusion"] = True
            break  # Only check first occurrence of each keyword

    # RUQ / Morison's pouch
    ruq_keywords = [r"morr?ison\'?s?\s*pouch", r'\bruq\b', r'right upper quadrant']
    for kw in ruq_keywords:
        match = re.search(kw, full_text)
        if match:
            section = _extract_section(full_text, match.start())
            result = check_section_fluid(section)
            if result is True:
                windows["ruq_fluid"] = True
            break

    # LUQ / Splenorenal recess
    luq_keywords = [r'splenorenal', r'\bluq\b', r'left upper quadrant', r'subphrenic']
    for kw in luq_keywords:
        match = re.search(kw, full_text)
        if match:
            section = _extract_section(full_text, match.start())
            result = check_section_fluid(section)
            if result is True:
                windows["luq_fluid"] = True
            break

    # Suprapubic / Pelvic
    suprapubic_keywords = [r'suprapubic', r'pelvic window', r'\bpelvis\b']
    for kw in suprapubic_keywords:
        match = re.search(kw, full_text)
        if match:
            section = _extract_section(full_text, match.start())
            result = check_section_fluid(section)
            if result is True:
                windows["suprapubic_fluid"] = True
            break

    # Thorax fluid (hemothorax)
    if re.search(r'hemothorax|pleural effusion|fluid.*above.*diaphragm|fluid.*thorax', full_text):
        if not re.search(r'no\s+hemothorax|no\s+(large|significant)?\s*hemothorax|without hemothorax', full_text):
            if re.search(r'right.*(hemothorax|pleural)', full_text):
                windows["right_thorax_fluid"] = True
            if re.search(r'left.*(hemothorax|pleural)', full_text):
                windows["left_thorax_fluid"] = True

    # Pneumothorax
    if re.search(r'pneumothorax', full_text):
        if not re.search(r'no\s+pneumothorax|no\s+(large|significant)?\s*pneumothorax|without pneumothorax', full_text):
            if re.search(r'right.*pneumothorax', full_text):
                windows["right_pneumothorax"] = True
            if re.search(r'left.*pneumothorax', full_text):
                windows["left_pneumothorax"] = True

    # Fallback: Check the conclusion/intact_report for explicit positive statements
    # that might not have been caught by section-based parsing
    conclusion_text = " ".join([
        exam_conclusion or "",
        intact_report or ""
    ]).lower()

    if not windows["luq_fluid"] and re.search(r'luq.*positive|luq.*fluid|splenorenal.*fluid|left upper.*fluid|positive.*luq', conclusion_text):
        if not re.search(r'luq.*no.*fluid|luq.*without.*fluid|luq.*negative', conclusion_text):
            windows["luq_fluid"] = True
    if not windows["ruq_fluid"] and re.search(r'ruq.*positive|ruq.*fluid|morr?ison.*fluid|right upper.*fluid|positive.*ruq', conclusion_text):
        if not re.search(r'ruq.*no.*fluid|ruq.*without.*fluid|ruq.*negative', conclusion_text):
            windows["ruq_fluid"] = True
    if not windows["suprapubic_fluid"] and re.search(r'suprapubic.*positive|suprapubic.*fluid|pelvic.*fluid|pelvis.*fluid|positive.*suprapubic', conclusion_text):
        if not re.search(r'suprapubic.*no.*fluid|suprapubic.*without.*fluid|suprapubic.*negative|pelvic.*no.*fluid', conclusion_text):
            windows["suprapubic_fluid"] = True

    return windows


def determine_fast_result(windows):
    """Determine if FAST is positive based on any positive window."""
    core_positive = any([
        windows["pericardial_effusion"],
        windows["ruq_fluid"],
        windows["luq_fluid"],
        windows["suprapubic_fluid"]
    ])

    extended_positive = any([
        windows["right_thorax_fluid"],
        windows["left_thorax_fluid"],
        windows["right_pneumothorax"],
        windows["left_pneumothorax"]
    ])

    if core_positive:
        return "Positive"
    elif extended_positive:
        return "Positive (extended windows only)"
    else:
        return "Negative"


def get_positive_windows(windows):
    """Get list of positive window names."""
    window_labels = {
        "pericardial_effusion": "Pericardial/Cardiac (pericardial effusion)",
        "ruq_fluid": "RUQ / Morison's pouch (free fluid)",
        "luq_fluid": "LUQ / Splenorenal recess (free fluid)",
        "suprapubic_fluid": "Suprapubic/Pelvic (free fluid)",
        "right_thorax_fluid": "Right thorax (hemothorax)",
        "left_thorax_fluid": "Left thorax (hemothorax)",
        "right_pneumothorax": "Right pneumothorax",
        "left_pneumothorax": "Left pneumothorax"
    }
    return [label for key, label in window_labels.items() if windows[key]]


def get_clinical_interpretation(fast_result, windows, vitals):
    """
    Provide clinical interpretation based on FAST result,
    specific positive windows, and hemodynamic status.
    """
    systolic = vitals.get("systolic_pressure")
    heart_rate = vitals.get("heart_rate")

    # Determine hemodynamic instability
    unstable = False
    if systolic is not None:
        try:
            if float(systolic) < 90:
                unstable = True
        except (ValueError, TypeError):
            pass
    if heart_rate is not None:
        try:
            if float(heart_rate) > 120:
                unstable = True
        except (ValueError, TypeError):
            pass

    interpretations = []

    if fast_result == "Positive":
        if windows["pericardial_effusion"]:
            interpretations.append(
                "CRITICAL: Pericardial effusion detected - consider hemopericardium/cardiac tamponade. "
                "This is a surgical emergency requiring immediate intervention "
                "(pericardiocentesis, thoracotomy, or operative exploration)."
            )

        abdominal_positive = windows["ruq_fluid"] or windows["luq_fluid"] or windows["suprapubic_fluid"]
        if abdominal_positive:
            positive_sites = []
            if windows["ruq_fluid"]:
                positive_sites.append("RUQ/Morison's pouch")
            if windows["luq_fluid"]:
                positive_sites.append("LUQ/splenorenal recess")
            if windows["suprapubic_fluid"]:
                positive_sites.append("suprapubic/pelvis")

            if unstable:
                interpretations.append(
                    f"Positive FAST with hemoperitoneum ({', '.join(positive_sites)}) in a hemodynamically UNSTABLE patient - "
                    "this is a classic indication for emergent laparotomy. "
                    "The combination of hypotension, tachycardia, and free intra-abdominal fluid "
                    "strongly suggests significant hemorrhage requiring operative control."
                )
            else:
                interpretations.append(
                    f"Positive FAST with hemoperitoneum ({', '.join(positive_sites)}) in a currently stable patient - "
                    "proceed to contrast-enhanced CT for injury characterization if the patient remains stable. "
                    "Maintain close monitoring as clinical status can change rapidly."
                )

        if windows["right_thorax_fluid"] or windows["left_thorax_fluid"]:
            interpretations.append(
                "Thoracic fluid detected (hemothorax) - requires tube thoracostomy and monitoring for ongoing output."
            )

        if windows["right_pneumothorax"] or windows["left_pneumothorax"]:
            interpretations.append(
                "Pneumothorax detected - requires tube thoracostomy, especially in the ventilated patient."
            )

    elif fast_result == "Negative":
        if unstable:
            interpretations.append(
                "Negative FAST in an UNSTABLE patient - hemoperitoneum is not excluded. "
                "Consider other sources of instability: thoracic hemorrhage, retroperitoneal bleed, "
                "pelvic fracture hemorrhage, spinal shock, or cardiogenic shock. "
                "Consider serial FAST exam, diagnostic peritoneal aspiration (DPA), or CT if stabilized."
            )
        else:
            interpretations.append(
                "Negative FAST in a stable patient - low suspicion for significant hemoperitoneum at this time. "
                "Serial FAST exams are recommended as sensitivity increases over time."
            )

    # Add caveats
    interpretations.append(
        "Important: FAST detects free fluid, not specific organ injury. "
        "It may miss retroperitoneal bleeding, hollow viscus injury, diaphragmatic injuries, "
        "and small volumes of fluid (<200 mL). Clinical correlation is essential."
    )

    return " ".join(interpretations)


async def main(patient_id):
    from mymcp.manager import MCPManager

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Query for eFAST examination reports
        query = f"""
        SELECT report_id, exam_item_name, exam_findings, exam_conclusion,
               intact_exam_report, summary_note, exam_abnormal_flag
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND (exam_item_name ILIKE '%FAST%'
               OR exam_item_name ILIKE '%focused assessment%'
               OR exam_item_name ILIKE '%sonography%trauma%'
               OR exam_item_name ILIKE '%ultrasound%'
               OR exam_item_name ILIKE '%bedside%')
          AND is_valid = true
        ORDER BY create_time DESC
        """
        result = await execute_sql(manager, query)
        rows = parse_mcp_result(result)

        # Get the most recent FAST/eFAST report
        fast_report = None
        for row in rows:
            if not isinstance(row, dict):
                continue
            exam_name = (row.get("exam_item_name") or "").lower()
            if "fast" in exam_name or "focused assessment" in exam_name or "sonography" in exam_name:
                fast_report = row
                break

        # Fall back to any ultrasound report if no explicit FAST found
        if fast_report is None and rows:
            for row in rows:
                if isinstance(row, dict):
                    fast_report = row
                    break

        # Step 2: Query vital signs for hemodynamic context
        vitals_query = f"""
        SELECT systolic_pressure, heart_rate, pulse, breathe
        FROM vital_signs
        WHERE patient_id = '{patient_id}'
          AND is_valid = true
        ORDER BY create_time DESC
        LIMIT 1
        """
        vitals_result = await execute_sql(manager, vitals_query)
        vitals_rows = parse_mcp_result(vitals_result)

        vitals = {}
        if vitals_rows and isinstance(vitals_rows[0], dict):
            v = vitals_rows[0]
            vitals = {
                "systolic_pressure": v.get("systolic_pressure"),
                "heart_rate": v.get("heart_rate"),
                "pulse": v.get("pulse"),
                "respiratory_rate": v.get("breathe")
            }

        # Step 3: Parse FAST findings and compute result
        if fast_report:
            exam_findings = fast_report.get("exam_findings", "") or ""
            exam_conclusion = fast_report.get("exam_conclusion", "") or ""
            intact_report = fast_report.get("intact_exam_report", "") or ""

            windows = parse_fast_findings(exam_findings, exam_conclusion, intact_report)
        else:
            windows = {
                "pericardial_effusion": False,
                "ruq_fluid": False,
                "luq_fluid": False,
                "suprapubic_fluid": False,
                "right_thorax_fluid": False,
                "left_thorax_fluid": False,
                "right_pneumothorax": False,
                "left_pneumothorax": False
            }

        # Step 4: Determine FAST result
        fast_result = determine_fast_result(windows)
        positive_windows = get_positive_windows(windows)
        clinical_interpretation = get_clinical_interpretation(fast_result, windows, vitals)

        # Step 5: Output results
        output = {
            "patient_id": patient_id,
            "exam_found": fast_report is not None,
            "exam_name": fast_report.get("exam_item_name") if fast_report else "No FAST/eFAST report found",
            "fast_result": fast_result,
            "windows": windows,
            "positive_windows": positive_windows,
            "vitals_context": vitals,
            "clinical_interpretation": clinical_interpretation
        }

        print(json.dumps(output, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Focused Assessment with Sonography for Trauma (FAST) Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for the assessment"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
