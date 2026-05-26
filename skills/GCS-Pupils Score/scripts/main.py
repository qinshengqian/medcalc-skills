#!/usr/bin/env python3
"""
GCS-Pupils Score (GCS-P) Calculator

Combines the Glasgow Coma Scale (GCS) with the Pupil Reactivity Score (PRS)
to provide an extended index of clinical severity in brain injury patients.

Formula: GCS-P = GCS Total - PRS
  PRS = 0 (both pupils reactive), 1 (one pupil unreactive), 2 (both pupils unreactive)

Reference: Brennan PM, Murray GD, Teasdale GM. J Neurotrauma. 2018;35(20):2403-2410.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch GCS and pupil data from the admission_record table."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission_record for physical examination data containing GCS and pupil info
    sql = f"""
    SELECT 
        physical_examination,
        intact_physical_examination,
        document_content
    FROM admission_record 
    WHERE patient_id = '{patient_id}' 
      AND is_valid = true
    ORDER BY create_time DESC
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    await manager.cleanup()
    return result


def parse_gcs(text: str) -> dict:
    """
    Parse GCS components from clinical text.
    
    Looks for patterns like:
    - GCS 11 (E3 V3 M5)
    - GCS = 11 (E3V3M5)
    - E3 V3 M5
    """
    gcs_info = {
        "gcs_total": None,
        "eye": None,
        "verbal": None, 
        "motor": None
    }

    if not text:
        return gcs_info

    # Try to find GCS total and component scores
    # Pattern: GCS <total> (E<e> V<v>[T] M<m>) - with optional T for intubated
    pattern1 = re.compile(
        r'GCS\s*(?:=\s*)?(\d+)\s*\(E(\d+)\s*V(\d+)T?\s*M(\d+)\)',
        re.IGNORECASE
    )
    match = pattern1.search(text)
    if match:
        gcs_info["gcs_total"] = int(match.group(1))
        gcs_info["eye"] = int(match.group(2))
        gcs_info["verbal"] = int(match.group(3))
        gcs_info["motor"] = int(match.group(4))
        return gcs_info

    # Pattern: GCS E<e> V<v>[T] M<m> [approx <total>] - common format without leading total
    pattern_gcs_prefix = re.compile(
        r'GCS\s+E(\d+)\s+V(\d+)T?\s+M(\d+)',
        re.IGNORECASE
    )
    match = pattern_gcs_prefix.search(text)
    if match:
        gcs_info["eye"] = int(match.group(1))
        gcs_info["verbal"] = int(match.group(2))
        gcs_info["motor"] = int(match.group(3))
        gcs_info["gcs_total"] = gcs_info["eye"] + gcs_info["verbal"] + gcs_info["motor"]
        return gcs_info

    # Pattern: E<e> V<v>[T] M<m> without GCS prefix
    pattern2 = re.compile(r'E(\d+)\s*V(\d+)T?\s*M(\d+)', re.IGNORECASE)
    match = pattern2.search(text)
    if match:
        gcs_info["eye"] = int(match.group(1))
        gcs_info["verbal"] = int(match.group(2))
        gcs_info["motor"] = int(match.group(3))
        gcs_info["gcs_total"] = gcs_info["eye"] + gcs_info["verbal"] + gcs_info["motor"]
        return gcs_info

    # Pattern: GCS <total> without components
    pattern3 = re.compile(r'GCS\s*(?:=\s*)?(\d+)', re.IGNORECASE)
    match = pattern3.search(text)
    if match:
        gcs_info["gcs_total"] = int(match.group(1))
        return gcs_info

    # Narrative GCS parsing - derive components from clinical descriptions
    text_lower = text.lower()

    # Eye opening (E)
    if re.search(r'eyes?\s+open(?:ing)?\s+spontaneously', text_lower):
        gcs_info["eye"] = 4
    elif re.search(r'\balert\b|\bawake\b', text_lower):
        gcs_info["eye"] = 4
    # E=3: eye opening to voice — but NOT if negated (e.g. "no eye opening to voice")
    elif re.search(r'(?<!no\s)eyes?\s+open(?:ing)?\s+to\s+(?:voice|sound|verbal)', text_lower) or \
         re.search(r'arousable', text_lower):
        # Also check that there's no negation within 20 chars before the match
        m = re.search(r'eyes?\s+open(?:ing)?\s+to\s+(?:voice|sound|verbal)', text_lower)
        if m:
            start = max(0, m.start() - 20)
            prefix = text_lower[start:m.start()]
            if re.search(r'\bno\b|not|doesn\'?t|does not', prefix):
                gcs_info["eye"] = None  # negated, skip
            else:
                gcs_info["eye"] = 3
        else:
            gcs_info["eye"] = 3  # 'arousable' matched
    # E=2: eye opening to pain/noxious stimulus
    elif re.search(r'eyes?\s+open(?:ing)?\s+to\s+(?:pain(?:ful)?|noxious|stimulus|stimuli|stimulation)|opens?\s+to\s+(?:pain(?:ful)?\s+)?stimul|opens?\s+eyes?\s+to\s+(?:pain(?:ful)?|noxious|stimul)', text_lower):
        gcs_info["eye"] = 2
    elif re.search(r'no\s+(?:\w+\s+)*eye\s+opening|eyes?\s+(?:do\s+not|don\'?t)\s+open|unresponsive\s+to\s+(?:voice|sound|verbal)|no\s+spontaneous\s+eye', text_lower):
        gcs_info["eye"] = 1

    # Verbal response (V)
    if re.search(r'oriented|alert\s+and\s+oriented', text_lower):
        gcs_info["verbal"] = 5
    elif re.search(r'confused|disoriented', text_lower):
        gcs_info["verbal"] = 4
    elif re.search(r'inappropriate\s+words|incoherent', text_lower):
        gcs_info["verbal"] = 3
    elif re.search(r'incomprehensible\s+(?:sounds|speech)|moaning|groaning', text_lower):
        gcs_info["verbal"] = 2
    elif re.search(r'no\s+verbal\s+response|intubated|nonverbal', text_lower):
        gcs_info["verbal"] = 1

    # Motor response (M)
    # Use a flag to track negation separately from unset state
    motor_negated = False
    # Check for negation of "follow commands" - allow intervening words
    # e.g. "does not answer questions or follow commands"
    if re.search(r"(?:does\s+not|doesn'?t|not)\s+(?:\w+\s+){0,5}follow\s+commands", text_lower):
        motor_negated = True
    if re.search(r'follows?\s+(?:\w+\s+)*commands|obeys\s+commands', text_lower):
        if not motor_negated:
            gcs_info["motor"] = 6
    if re.search(r'localizes?\s+(?:to\s+)?(?:pain|stimulus)', text_lower):
        if gcs_info["motor"] is None:
            gcs_info["motor"] = 5
    if re.search(r'withdraws?\s+(?:\w+\s+)*(?:to|from)\s+(?:\w+\s+)*(?:pain|noxious|stimulation|stimulus|stimuli)|flexion\s+withdrawal|withdrawal\s+(?:\w+\s+)*to\s+(?:\w+\s+)*(?:pain|noxious|stimulation|stimulus|stimuli)', text_lower):
        if gcs_info["motor"] is None:
            gcs_info["motor"] = 4
    # Check for limb-specific motor descriptions (use best response for GCS)
    # "hold without drift" = flexion/withdrawal = M4
    if re.search(r'hold\s+without\s+drift', text_lower):
        if gcs_info["motor"] is None or gcs_info["motor"] < 4:
            gcs_info["motor"] = 4
    if re.search(r'abnormal\s+flexion|decorticate|flex(?:es|ion)?\s+(?:to\s+)?(?:painful\s+)?(?:stimul|noxious)|upper\s+extremit\w+\s+(?:exhibit\s+)?flex|arms?\s+flex', text_lower):
        if gcs_info["motor"] is None:
            gcs_info["motor"] = 3
    if re.search(r'extension|decerebrate', text_lower):
        if gcs_info["motor"] is None:
            gcs_info["motor"] = 2
    # "no effort against gravity" = M2 (extension) or lower
    if re.search(r'no\s+effort\s+against\s+gravity', text_lower):
        if gcs_info["motor"] is None:
            gcs_info["motor"] = 2
    if re.search(r'no\s+(?:motor\s+)?response|flaccid', text_lower):
        if gcs_info["motor"] is None:
            gcs_info["motor"] = 1

    # Calculate GCS total from components if all are present
    if all(v is not None for v in [gcs_info["eye"], gcs_info["verbal"], gcs_info["motor"]]):
        gcs_info["gcs_total"] = gcs_info["eye"] + gcs_info["verbal"] + gcs_info["motor"]

    return gcs_info


def parse_pupil_reactivity(text: str) -> str:
    """
    Parse pupil reactivity from clinical text.
    
    Returns: 'both_reactive', 'one_unreactive', 'both_unreactive', or 'unknown'
    """
    if not text:
        return "unknown"

    text_lower = text.lower()

    # Check for both unreactive first (most specific)
    both_unreactive_patterns = [
        r'both\s+pupils?\s+(?:are\s+)?(?:unreactive|nonreactive|fixed)',
        r'two\s+(?:unreactive|nonreactive|fixed)\s+pupils',
        r'pupils?\s+(?:are\s+)?both\s+(?:unreactive|nonreactive|fixed)',
        r'bilateral\s+(?:pupil\s+)?(?:unreactive|nonreactive|fixed)',
        r'pupils\s+(?:fixed|nonreactive)',
        r'bilaterally\s+(?:unreactive|nonreactive|fixed)',
    ]
    for pattern in both_unreactive_patterns:
        if re.search(pattern, text_lower):
            return "both_unreactive"

    # Check for one unreactive/nonreactive
    one_unreactive_patterns = [
        r'one\s+pupil\s+(?:unreactive|nonreactive|fixed)',
        r'(?:unreactive|nonreactive|fixed)\s+pupil',
        r'single\s+(?:unreactive|nonreactive|fixed)',
        r'one\s+(?:unreactive|nonreactive|fixed)',
        r'pupil\s+(?:unreactive|nonreactive|fixed)',
        r'one.*?(?:unreactive|nonreactive|fixed).*?light',
        r'(?:unreactive|nonreactive|fixed).*?one.*?pupil',
        r'left.*?(?:unreactive|nonreactive|fixed)|right.*?(?:unreactive|nonreactive|fixed)',
        r'(?:nonreactive|fixed).*?pupil',
        r'pupil.*?(?:nonreactive|fixed)',
    ]
    for pattern in one_unreactive_patterns:
        if re.search(pattern, text_lower):
            return "one_unreactive"

    # Check for both reactive (normal)
    both_reactive_patterns = [
        r'both\s+pupils?\s+(?:are\s+)?(?:\w+\s+)?reactive',
        r'pupils?\s+(?:are\s+)?(?:\w+\s+)?reactive\s+to\s+light',
        r'pupils\s+equal\s+(?:and\s+)?(?:\w+\s+)?reactive',
        r'perrl',
        r'pupils\s+(?:\w+\s+)?reactive\s+bilaterally',
        r'pupils\s+reactive',
        r'bilateral\s+(?:\w+\s+)?reactive',
        r'pupils?\s+equal[/ ]reactive',
    ]
    for pattern in both_reactive_patterns:
        if re.search(pattern, text_lower):
            return "both_reactive"

    return "unknown"


def calculate_prs(pupil_status: str) -> int:
    """Calculate the Pupil Reactivity Score (PRS)."""
    prs_map = {
        "both_reactive": 0,
        "one_unreactive": 1,
        "both_unreactive": 2,
    }
    return prs_map.get(pupil_status, None)


def calculate_gcs_p(gcs_total: int, prs: int) -> int:
    """Calculate the GCS-Pupils Score."""
    return gcs_total - prs


async def main_async(patient_id: str):
    """Main async function to compute GCS-Pupils Score."""
    # Fetch patient data
    raw_result = await fetch_patient_data(patient_id)

    # Parse the SQL result
    if isinstance(raw_result, str):
        try:
            result_data = json.loads(raw_result)
        except json.JSONDecodeError:
            result_data = raw_result
    else:
        result_data = raw_result

    # Extract rows from the result
    rows = []
    if isinstance(result_data, list) and len(result_data) > 0:
        rows = result_data[0].get("result", result_data) if isinstance(result_data[0], dict) else result_data
    
    if not rows:
        print(f"ERROR: No admission record data found for patient {patient_id}")
        sys.exit(1)

    # Prioritize physical_examination for GCS and pupil parsing
    # It contains the most reliable current exam findings
    pe_text = ""
    doc_text = ""
    for row in rows:
        if isinstance(row, dict):
            for field in ["physical_examination", "intact_physical_examination"]:
                val = row.get(field, "")
                if val:
                    pe_text += " " + val
            val = row.get("document_content", "")
            if val:
                doc_text += " " + val

    if not pe_text.strip() and not doc_text.strip():
        print(f"ERROR: No physical examination text found for patient {patient_id}")
        sys.exit(1)

    # Parse GCS from physical_examination first (most reliable)
    gcs_info = parse_gcs(pe_text) if pe_text.strip() else parse_gcs(doc_text)

    # If GCS components are incomplete from PE, try document_content as fallback
    if gcs_info["eye"] is None or gcs_info["verbal"] is None or gcs_info["motor"] is None:
        doc_gcs = parse_gcs(doc_text)
        if gcs_info["eye"] is None:
            gcs_info["eye"] = doc_gcs["eye"]
        if gcs_info["verbal"] is None:
            gcs_info["verbal"] = doc_gcs["verbal"]
        if gcs_info["motor"] is None:
            gcs_info["motor"] = doc_gcs["motor"]

    # Parse pupil reactivity from physical_examination first
    pupil_status = parse_pupil_reactivity(pe_text) if pe_text.strip() else "unknown"
    if pupil_status == "unknown":
        pupil_status = parse_pupil_reactivity(doc_text)

    # Calculate PRS
    prs = calculate_prs(pupil_status)

    # Determine GCS total
    gcs_total = gcs_info["gcs_total"]
    if gcs_total is None and all(v is not None for v in [gcs_info["eye"], gcs_info["verbal"], gcs_info["motor"]]):
        gcs_total = gcs_info["eye"] + gcs_info["verbal"] + gcs_info["motor"]

    # Calculate GCS-P
    if gcs_total is not None and prs is not None:
        gcs_p = calculate_gcs_p(gcs_total, prs)
    else:
        gcs_p = None

    # Output results
    output = {
        "patient_id": patient_id,
        "gcs_components": {
            "eye": gcs_info["eye"],
            "verbal": gcs_info["verbal"],
            "motor": gcs_info["motor"]
        },
        "gcs_total": gcs_total,
        "pupil_status": pupil_status,
        "pupil_reactivity_score": prs,
        "gcs_pupils_score": gcs_p
    }

    print(json.dumps(output, indent=2))

    # Interpretation
    if gcs_p is not None:
        print(f"\n--- Interpretation ---")
        print(f"GCS Total: {gcs_total} (E{gcs_info['eye']} V{gcs_info['verbal']} M{gcs_info['motor']})")
        print(f"Pupil Reactivity: {pupil_status.replace('_', ' ').title()} (PRS = {prs})")
        print(f"GCS-Pupils Score: {gcs_p}")
        print(f"\nNote: The GCS-P score ranges from 1 (worst: GCS 3, both pupils unreactive) "
              f"to 15 (best: GCS 15, both pupils reactive).")
        print(f"A GCS-P of {gcs_p} indicates " + 
              ("severe" if gcs_p <= 7 else "moderate" if gcs_p <= 12 else "mild") +
              " neurologic impairment.")
    else:
        missing = []
        if gcs_total is None:
            missing.append("GCS score")
        if prs is None:
            missing.append("pupil reactivity")
        print(f"\nERROR: Could not calculate GCS-Pupils Score. Missing: {', '.join(missing)}")


def main():
    parser = argparse.ArgumentParser(description="Calculate GCS-Pupils Score")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()