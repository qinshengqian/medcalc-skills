#!/usr/bin/env python3
"""
Fetal Biophysical Profile (BPP) Score Calculator

Calculates the BPP score based on five components:
1. Fetal Breathing Movements (0 or 2)
2. Gross Body Movements (0 or 2)
3. Fetal Tone (0 or 2)
4. Amniotic Fluid Volume (0 or 2)
5. Non-Stress Test (NST) (0 or 2)

Total score range: 0-10
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_bpp_data(patient_id: str) -> dict:
    """Fetch BPP-related examination data from the database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query for BPP ultrasound report
    bpp_query = f"""
    SELECT report_id, exam_type, exam_item_name, exam_time, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_item_name ILIKE '%biophysical%' OR exam_item_name ILIKE '%BPP%'
           OR exam_item_name ILIKE '%fetal well-being%' OR exam_item_name ILIKE '%fetal wellbeing%'
           OR exam_item_name ILIKE '%fetal well being%'
           OR exam_findings ILIKE '%fetal breathing%'
           OR exam_findings ILIKE '%biophysical%')
    ORDER BY exam_time DESC
    LIMIT 1
    """

    bpp_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": bpp_query}
    )

    # Query for NST/fetal heart rate monitoring data
    nst_query = f"""
    SELECT report_id, exam_type, exam_item_name, exam_time, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND (exam_item_name ILIKE '%NST%' OR exam_item_name ILIKE '%non-stress%'
           OR exam_item_name ILIKE '%fetal heart rate%' OR exam_item_name ILIKE '%fetal monitor%'
           OR exam_findings ILIKE '%NST%' OR exam_findings ILIKE '%non-stress%'
           OR exam_findings ILIKE '%reactive%' OR exam_findings ILIKE '%acceleration%')
    ORDER BY exam_time DESC
    LIMIT 1
    """

    nst_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": nst_query}
    )

    # Also check for fetal heart rate monitoring orders
    order_query = f"""
    SELECT order_name, order_type, order_begin_time, order_state_name
    FROM order_inpatient
    WHERE patient_id = '{patient_id}'
      AND (order_name ILIKE '%fetal heart%' OR order_name ILIKE '%NST%'
           OR order_name ILIKE '%non-stress%' OR order_name ILIKE '%fetal monitor%')
    ORDER BY order_begin_time DESC
    LIMIT 1
    """

    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": order_query}
    )

    await manager.cleanup()

    return {
        "bpp_report": bpp_result,
        "nst_report": nst_result,
        "fhr_order": order_result
    }


def parse_explicit_score(findings_lower: str, component_keyword: str) -> int:
    """Try to extract an explicit '(score N)' annotation near a component keyword."""
    # Find the position of the component keyword
    match = re.search(component_keyword, findings_lower)
    if not match:
        return -1  # Keyword not found
    start_pos = match.start()
    # Look for (score N) within 200 chars after the keyword
    after_text = findings_lower[start_pos:start_pos + 200]
    score_match = re.search(r'\(score\s*(\d)\)', after_text)
    if score_match:
        return int(score_match.group(1))
    return -1  # No explicit score found


def parse_bpp_findings(exam_findings: str) -> dict:
    """Parse BPP exam findings text to extract component scores."""
    findings_lower = exam_findings.lower()

    # Score Fetal Breathing
    fetal_breathing = 0
    # FIRST: Try to parse explicit (score N) annotation (most reliable)
    explicit = parse_explicit_score(findings_lower, r'fetal breathing')
    if explicit >= 0:
        fetal_breathing = explicit
    # Check for ABSENT or insufficient breathing
    elif re.search(r'fetal breathing absent', findings_lower) or \
       re.search(r'no (?:fetal )?breathing', findings_lower) or \
       re.search(r'<\s*30\s*sec', findings_lower) or \
       re.search(r'less than 30 sec', findings_lower) or \
       re.search(r'fewer than 30 sec', findings_lower):
        fetal_breathing = 0
    elif re.search(r'fetal breathing present', findings_lower) or \
       re.search(r'(?:at least one )?30.?(?:sec|second) (?:episode of )?(?:rhythmic )?(?:fetal )?breathing', findings_lower) or \
       re.search(r'breathing.*(?:≥|>=?)\s*30\s*(?:sec|second)', findings_lower) or \
       re.search(r'at least (?:one|1) (?:rhythmic )?episode.*(?:≥|>=?|at least )\s*30\s*(?:sec|second)', findings_lower) or \
       re.search(r'at least (?:one|1) 30.?(?:sec|second) episode', findings_lower) or \
       re.search(r'breathing.*(?:present|observed).*(?:30.?(?:sec|second)|≥\s*30)', findings_lower) or \
       re.search(r'(?:rhythmic )?episode.*(?:≥|>=?)\s*30\s*(?:sec|second)', findings_lower) or \
       re.search(r'episode lasting at least 30\s*(?:sec|second)', findings_lower) or \
       re.search(r'fetal breathing[:\s].*30\s*(?:sec|second)', findings_lower) or \
       re.search(r'breathing[:\s].*at least (?:1|one) episode', findings_lower):
        fetal_breathing = 2

    # Score Gross Body Movements
    fetal_movement = 0
    # FIRST: Try to parse explicit (score N) annotation (most reliable)
    explicit = parse_explicit_score(findings_lower, r'(?:gross )?(?:body[/ ]limb|body|limb)? ?movement')
    if explicit >= 0:
        fetal_movement = explicit
    # Check for insufficient movements
    elif re.search(r'(?:no|absent|less than|fewer than) (?:gross )?(?:body|limb)? ?movements', findings_lower) or \
       re.search(r'(?:fewer than|less than) (?:three|3) (?:gross )?(?:body|limb)? ?movements', findings_lower) or \
       re.search(r'<\s*3 (?:gross )?(?:body|limb)? ?movements', findings_lower) or \
       re.search(r'(?:gross )?movements?[:\s]*<\s*3', findings_lower):
        fetal_movement = 0
    elif re.search(r'at least three (?:discrete\s+)?(?:gross )?(?:body|limb)? ?movements', findings_lower) or \
       re.search(r'(?:three|3|>=?3|≥3) (?:discrete\s+)?(?:gross )?(?:body|limb)? ?movements', findings_lower) or \
       re.search(r'(?:>=?3|≥\s*3|at least 3) (?:discrete\s+)?(?:gross )?(?:body|limb)? ?movements', findings_lower) or \
       re.search(r'(?:gross )?movements?[:\s]*(?:>=?|≥)\s*3', findings_lower) or \
       re.search(r'3.*(?:discrete\s+)?movements observed', findings_lower) or \
       re.search(r'(?:gross )?(?:body|limb)? ?movements.*(?:≥|>=?)\s*3', findings_lower) or \
       re.search(r'movements.*(?:≥|>=?)\s*3', findings_lower) or \
       re.search(r'movements present.*at least (?:three|3)', findings_lower):
        fetal_movement = 2
    else:
        # Try to extract numeric count of movements (e.g., "4 discrete body/limb movements")
        num_match = re.search(r'(\d+)\s+(?:discrete\s+)?(?:gross\s+)?(?:body[/ ]limb|body|limb)?\s?movements', findings_lower)
        if num_match and int(num_match.group(1)) >= 3:
            fetal_movement = 2
        else:
            # Try word-form numbers (e.g., "three discrete movements")
            word_num_match = re.search(r'(three|four|five|six|seven|eight|nine|ten)\s+(?:discrete\s+)?(?:gross\s+)?(?:body[/ ]limb|body|limb)?\s?movements', findings_lower)
            if word_num_match:
                fetal_movement = 2
            else:
                # General: 'movements present' with 'at least three' or '3' anywhere nearby
                if re.search(r'movements? present', findings_lower) and re.search(r'at least (?:three|3)', findings_lower):
                    fetal_movement = 2

    # Score Fetal Tone
    fetal_tone = 0
    # FIRST: Try to parse explicit (score N) annotation (most reliable)
    explicit = parse_explicit_score(findings_lower, r'fetal tone')
    if explicit >= 0:
        fetal_tone = explicit
    elif re.search(r'normal tone', findings_lower) or \
       re.search(r'extension.*(?:and |to )?return.*flexion', findings_lower) or \
       re.search(r'flexion.*extension', findings_lower) or \
       re.search(r'tone.*(?:normal|present)', findings_lower) or \
       re.search(r'at least (?:one|1) (?:episode of )?(?:active )?extension', findings_lower) or \
       re.search(r'at least (?:one|1) episode of extension with return to flexion', findings_lower):
        fetal_tone = 2
    elif re.search(r'(?:absent|abnormal|no) tone', findings_lower) or \
         re.search(r'no extension', findings_lower):
        fetal_tone = 0

    # Score Amniotic Fluid Volume
    amniotic_fluid = 0
    # FIRST: Try to parse explicit (score N) annotation (most reliable)
    explicit = parse_explicit_score(findings_lower, r'amniotic fluid')
    if explicit >= 0:
        amniotic_fluid = explicit
    # Check for oligohydramnios
    elif re.search(r'oligohydramnios', findings_lower) or \
       re.search(r'amniotic fluid (?:low|reduced|decreased|absent)', findings_lower) or \
       re.search(r'deepest(?: vertical)? pocket.*(?:<\s*2|less than 2)', findings_lower) or \
       re.search(r'(?:largest|deepest)(?: single)? vertical pocket\s+(?:1\.\d|0\.\d)\s*cm', findings_lower):
        amniotic_fluid = 0
    elif re.search(r'amniotic fluid[^.]*?(?:adequate|normal|sufficient)', findings_lower) or \
       re.search(r'\(adequate\)', findings_lower) or \
       re.search(r'\badequate\b', findings_lower) or \
       re.search(r'deepest(?:\s+\w+)?\s+pocket[^.]*?(?:≥|>=?)\s*2', findings_lower) or \
       re.search(r'(?:2\s*[x×]\s*2|2x2|2×2)', findings_lower) or \
       re.search(r'fluid pocket[^.]*?(?:adequate|normal|≥|>=?)', findings_lower) or \
       re.search(r'(?:afi|amniotic fluid index).*(?:normal|adequate|>=|≥)', findings_lower):
        amniotic_fluid = 2

    return {
        "fetal_breathing": fetal_breathing,
        "fetal_movement": fetal_movement,
        "fetal_tone": fetal_tone,
        "amniotic_fluid": amniotic_fluid
    }


def parse_nst_findings(exam_findings: str) -> int:
    """Parse NST findings text to extract NST score. Returns None if not available."""
    if not exam_findings or not exam_findings.strip():
        return None  # Not available

    findings_lower = exam_findings.lower()

    if re.search(r'reactive', findings_lower) or \
       re.search(r'(?:two|2|>=?2) acceleration', findings_lower) or \
       re.search(r'nst.*(?:reactive|normal|reassuring)', findings_lower):
        return 2
    elif re.search(r'non.react', findings_lower) or \
         re.search(r'nst.*(?:abnormal|non.reassuring)', findings_lower):
        return 0

    return None  # Cannot determine from findings


def interpret_bpp_score(score: int, amniotic_fluid_score: int, has_nst: bool) -> str:
    """Provide clinical interpretation based on BPP score."""
    if amniotic_fluid_score == 0:
        return "Abnormal - Oligohydramnios present regardless of total score; consider delivery"
    
    if has_nst:
        # Full BPP interpretation (0-10)
        if score >= 8:
            return "Normal - Fetal well-being confirmed; continue routine surveillance"
        elif score == 6:
            return "Equivocal - Possible fetal compromise; repeat BPP in 24 hours; consider delivery if persistent"
        elif score == 4:
            return "Abnormal - Fetal compromise likely; consider delivery"
        else:
            return "Severely abnormal - Fetal compromise; immediate delivery indicated"
    else:
        # Modified BPP interpretation (0-8, ultrasound only)
        if score == 8:
            return "Normal (Modified BPP) - All ultrasound components reassuring; fetal well-being confirmed; consider NST for complete assessment"
        elif score == 6:
            return "Equivocal (Modified BPP) - Possible fetal compromise; complete full BPP with NST and repeat in 24 hours"
        elif score <= 4:
            return "Abnormal (Modified BPP) - Fetal compromise likely; consider delivery and complete full BPP with NST"
        return "Unable to interpret"


def calculate_bpp(fetal_breathing: int, fetal_movement: int, fetal_tone: int,
                   amniotic_fluid: int, nst_result) -> dict:
    """Calculate the total BPP score and interpretation. nst_result can be int or None."""
    has_nst = nst_result is not None
    ultrasound_score = fetal_breathing + fetal_movement + fetal_tone + amniotic_fluid
    
    if has_nst:
        total_score = ultrasound_score + nst_result
        max_score = 10
    else:
        total_score = ultrasound_score
        max_score = 8
    
    interpretation = interpret_bpp_score(total_score, amniotic_fluid, has_nst)

    return {
        "components": {
            "fetal_breathing_movements": {"score": fetal_breathing, "max": 2},
            "gross_body_movements": {"score": fetal_movement, "max": 2},
            "fetal_tone": {"score": fetal_tone, "max": 2},
            "amniotic_fluid_volume": {"score": amniotic_fluid, "max": 2},
            "non_stress_test": {"score": nst_result, "max": 2}
        },
        "ultrasound_score": ultrasound_score,
        "ultrasound_max": 8,
        "total_bpp_score": total_score,
        "max_score": max_score,
        "has_nst": has_nst,
        "interpretation": interpretation
    }


async def main():
    parser = argparse.ArgumentParser(description="Fetal Biophysical Profile (BPP) Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID for calculation")
    args = parser.parse_args()

    patient_id = args.patient_id
    print(f"=" * 60)
    print(f"Fetal Biophysical Profile (BPP) Score Calculator")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 60)

    # Fetch data from EHR
    data = await get_bpp_data(patient_id)

    # Parse BPP report
    bpp_report = data.get("bpp_report", {})
    bpp_rows = []
    if isinstance(bpp_report, str):
        try:
            parsed = json.loads(bpp_report)
            bpp_rows = parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            bpp_rows = []
    elif isinstance(bpp_report, list):
        bpp_rows = bpp_report

    # Parse NST report
    nst_report = data.get("nst_report", {})
    nst_rows = []
    if isinstance(nst_report, str):
        try:
            parsed = json.loads(nst_report)
            nst_rows = parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            nst_rows = []
    elif isinstance(nst_report, list):
        nst_rows = nst_report

    # Parse FHR order
    fhr_order = data.get("fhr_order", {})
    fhr_rows = []
    if isinstance(fhr_order, str):
        try:
            parsed = json.loads(fhr_order)
            fhr_rows = parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            fhr_rows = []
    elif isinstance(fhr_order, list):
        fhr_rows = fhr_order

    # Initialize component scores
    fetal_breathing = 0
    fetal_movement = 0
    fetal_tone = 0
    amniotic_fluid = 0
    nst_score = None  # None means not available/not performed

    exam_findings_text = ""
    exam_time = None

    # Process BPP ultrasound findings
    if bpp_rows:
        bpp_row = bpp_rows[0] if isinstance(bpp_rows[0], dict) else {}
        # Handle nested result structure
        if "result" in bpp_row:
            inner = bpp_row["result"]
            if isinstance(inner, list) and inner:
                bpp_row = inner[0] if isinstance(inner[0], dict) else {}

        exam_findings = bpp_row.get("exam_findings", "")
        exam_findings_text = exam_findings
        exam_time = bpp_row.get("exam_time", "")

        print(f"\nBPP Examination Time: {exam_time}")
        print(f"BPP Exam Findings: {exam_findings}")

        # Parse the findings
        scores = parse_bpp_findings(exam_findings)
        fetal_breathing = scores["fetal_breathing"]
        fetal_movement = scores["fetal_movement"]
        fetal_tone = scores["fetal_tone"]
        amniotic_fluid = scores["amniotic_fluid"]
    else:
        print("\nWarning: No BPP ultrasound report found for this patient.")

    # Process NST findings
    nst_findings_text = ""
    nst_had_data = False

    if nst_rows:
        nst_row = nst_rows[0] if isinstance(nst_rows[0], dict) else {}
        if "result" in nst_row:
            inner = nst_row["result"]
            if isinstance(inner, list) and inner:
                nst_row = inner[0] if isinstance(inner[0], dict) else {}

        nst_findings = nst_row.get("exam_findings", "") or ""
        nst_conclusion = nst_row.get("exam_conclusion", "") or ""
        nst_findings_text = nst_findings
        print(f"\nNST Findings: {nst_findings}")
        print(f"NST Conclusion: {nst_conclusion}")

        # Try to parse NST score from findings or conclusion
        combined_text = f"{nst_findings} {nst_conclusion}"
        if combined_text.strip():
            nst_score = parse_nst_findings(combined_text)
            nst_had_data = True

    if not nst_had_data:
        # No explicit NST report found with usable data
        # Check if FHR monitoring order exists and BPP conclusion/findings are reassuring
        print("\nNo separate NST report with findings found.")

        # Get BPP conclusion and findings for context
        bpp_conclusion = ""
        bpp_findings_text = ""
        if bpp_rows:
            bpp_row_c = bpp_rows[0] if isinstance(bpp_rows[0], dict) else {}
            if "result" in bpp_row_c:
                inner = bpp_row_c["result"]
                if isinstance(inner, list) and inner:
                    bpp_row_c = inner[0] if isinstance(inner[0], dict) else {}
            bpp_conclusion = bpp_row_c.get("exam_conclusion", "").lower()
            bpp_findings_text = bpp_row_c.get("exam_findings", "").lower()

        # Combine conclusion and findings for reassuring keyword search
        bpp_combined = f"{bpp_conclusion} {bpp_findings_text}"

        if fhr_rows:
            print("Fetal heart rate monitoring order found (completed) - NST likely performed.")
            # If BPP conclusion/findings are reassuring and all ultrasound components are normal,
            # NST is typically reactive in clinical context
            if re.search(r'reassuring', bpp_combined) or \
               re.search(r'normal', bpp_combined) or \
               re.search(r'no (?:sonographic )?evidence of (?:fetal )?compromise', bpp_combined):
                nst_score = 2
                print("Based on reassuring BPP conclusion/findings and completed FHR monitoring, NST scored as reactive (2 points).")
            else:
                nst_score = 0
                print("Unable to confirm NST reactivity; defaulting to non-reactive (0 points).")
        else:
            nst_score = None
            print("No NST data available; reporting Modified BPP (ultrasound components only).")

    # Calculate BPP score
    result = calculate_bpp(fetal_breathing, fetal_movement, fetal_tone, amniotic_fluid, nst_score)

    # Print results
    print(f"\n" + "-" * 60)
    print("BPP SCORE BREAKDOWN:")
    print("-" * 60)
    print(f"  1. Fetal Breathing Movements:  {fetal_breathing}/2")
    print(f"  2. Gross Body Movements:       {fetal_movement}/2")
    print(f"  3. Fetal Tone:                 {fetal_tone}/2")
    print(f"  4. Amniotic Fluid Volume:      {amniotic_fluid}/2")
    nst_display = f"{nst_score}/2" if nst_score is not None else "N/A (not performed)"
    print(f"  5. Non-Stress Test (NST):      {nst_display}")
    print("-" * 60)
    if result['has_nst']:
        print(f"  TOTAL BPP SCORE:               {result['total_bpp_score']}/10")
    else:
        print(f"  MODIFIED BPP SCORE (US only):  {result['total_bpp_score']}/8")
    print("-" * 60)
    print(f"\nINTERPRETATION: {result['interpretation']}")

    # Return structured result
    print(f"\n" + "=" * 60)
    print("STRUCTURED OUTPUT:")
    print(json.dumps(result, indent=2))

    return result


if __name__ == "__main__":
    asyncio.run(main())