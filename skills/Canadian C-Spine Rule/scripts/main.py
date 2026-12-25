#!/usr/bin/env python3
"""
Canadian C-Spine Rule Calculator

Clinical decision rule to determine the need for radiography in alert, 
stable trauma patients with potential cervical spine injury.

3-Step Algorithm:
  Step 1: High-Risk Factors → If positive, mandate imaging
  Step 2: Low-Risk Factors → If positive, proceed to ROM assessment
  Step 3: Range of Motion → If able to rotate 45° bilaterally, no imaging needed
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def query_db(manager, sql):
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    return json.loads(result)


def assess_high_risk_factors(age, mechanism_text, symptoms_text, exam_text):
    """
    Step 1: Assess High-Risk Factors that mandate radiography.
    Returns (dict of factor results, bool if any positive).
    """
    high_risk = {}

    # 1. Age >= 65
    high_risk["age_ge_65"] = {
        "value": age >= 65 if age is not None else False,
        "detail": f"Patient age: {age}" if age is not None else "Age unknown"
    }

    # 2. Dangerous mechanism
    dangerous_mechanism_keywords = [
        r"rollover",
        r"ejection",
        r"high.speed",
        r">\s*100\s*km",
        r"axial load",
        r"diving",
        r"equestrian",
        r"motorized recreational",
        r"bicycle collision",
        r"fall.*(\d+)\s*(feet|ft|meter|m|stairs|steps)",
        r"fall.*elevation",
        r"fall.*height",
    ]
    combined_text = f"{mechanism_text} {symptoms_text}".lower()

    dangerous_mechanism_found = False
    matched_keywords = []
    for kw in dangerous_mechanism_keywords:
        if re.search(kw, combined_text):
            dangerous_mechanism_found = True
            matched_keywords.append(kw)

    # Also check for MVC with rollover or high-speed explicitly
    if "mvc" in combined_text and ("rollover" in combined_text or "high-speed" in combined_text or "high speed" in combined_text):
        dangerous_mechanism_found = True
        matched_keywords.append("MVC with rollover/high-speed")

    high_risk["dangerous_mechanism"] = {
        "value": dangerous_mechanism_found,
        "detail": f"Matched: {matched_keywords}" if matched_keywords else "No dangerous mechanism identified"
    }

    # 3. Paresthesias in extremities
    paresthesia_keywords = [r"paresthesia", r"tingling", r"numbness", r"pins and needles", r"paresthesias"]
    combined_all = f"{mechanism_text} {symptoms_text} {exam_text}".lower()
    paresthesia_found = False
    paresthesia_matches = []
    for kw in paresthesia_keywords:
        if re.search(kw, combined_all):
            paresthesia_found = True
            paresthesia_matches.append(kw)

    high_risk["paresthesias_in_extremities"] = {
        "value": paresthesia_found,
        "detail": f"Matched: {paresthesia_matches}" if paresthesia_matches else "No paresthesias identified"
    }

    any_positive = any(v["value"] for v in high_risk.values())
    return high_risk, any_positive


def assess_low_risk_factors(mechanism_text, exam_text, symptoms_text):
    """
    Step 2: Assess Low-Risk Factors that allow safe assessment of ROM.
    Returns (dict of factor results, bool if any positive).
    """
    low_risk = {}
    combined_text = f"{mechanism_text} {symptoms_text} {exam_text}".lower()

    # 1. Simple rear-end MVC (exclusions apply)
    rear_end_exclusions = ["pushed into oncoming", "hit by bus", "hit by large truck", "rollover", "high-speed"]
    simple_rear_end = False
    if "rear-end" in combined_text or "rear end" in combined_text:
        has_exclusion = any(excl in combined_text for excl in rear_end_exclusions)
        simple_rear_end = not has_exclusion
    low_risk["simple_rear_end_mvc"] = {
        "value": simple_rear_end,
        "detail": "Simple rear-end MVC without exclusions" if simple_rear_end else "Not a simple rear-end MVC or exclusions present"
    }

    # 2. Sitting position in ED
    sitting = "sitting" in combined_text
    low_risk["sitting_position_in_ed"] = {
        "value": sitting,
        "detail": "Patient sitting in ED" if sitting else "Not documented as sitting"
    }

    # 3. Ambulatory at any time since injury
    ambulatory = "ambulatory" in combined_text or "walking" in combined_text or "walked" in combined_text
    low_risk["ambulatory_since_injury"] = {
        "value": ambulatory,
        "detail": "Patient ambulatory at some point" if ambulatory else "Not documented as ambulatory"
    }

    # 4. Delayed onset neck pain (not immediate)
    delayed = "delayed" in combined_text and "neck pain" in combined_text
    low_risk["delayed_onset_neck_pain"] = {
        "value": delayed,
        "detail": "Delayed onset neck pain" if delayed else "Not documented as delayed onset"
    }

    # 5. Absence of midline C-spine tenderness
    midline_tenderness_present = (
        "midline tenderness" in combined_text or
        "midline c-spine tenderness" in combined_text or
        ("tenderness" in combined_text and ("cervical" in combined_text or "c-spine" in combined_text or "neck" in combined_text))
    )
    no_midline_tenderness = not midline_tenderness_present
    low_risk["absence_midline_c_spine_tenderness"] = {
        "value": no_midline_tenderness,
        "detail": "No midline C-spine tenderness documented" if no_midline_tenderness else "Midline tenderness present"
    }

    any_positive = any(v["value"] for v in low_risk.values())
    return low_risk, any_positive


def assess_rom(exam_text):
    """
    Step 3: Assess Range of Motion.
    Can the patient actively rotate the neck 45° to the left AND to the right?
    """
    combined = exam_text.lower()
    
    # Look for explicit ROM documentation
    if "able to rotate" in combined and ("45" in combined or "full rom" in combined or "full range" in combined):
        return True, "Patient able to rotate neck 45° bilaterally"
    if "full rom" in combined or "full range of motion" in combined:
        return True, "Full ROM documented"
    if "limited" in combined and "rotation" in combined:
        return False, "Limited rotation documented"
    if "unable to rotate" in combined:
        return False, "Unable to rotate neck"
    
    # Default: if midline tenderness and collar in place, ROM cannot be assessed
    if "collar" in combined or "tenderness" in combined:
        return False, "ROM assessment not performed or not documented; collar/tenderness present"
    
    return None, "ROM not documented"


async def main(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient demographics
        demo_result = await query_db(manager, f"""
            SELECT vi.patient_age, vi.patient_age_unit
            FROM visit_inpatient vi
            WHERE vi.patient_id = '{patient_id}'
            LIMIT 1
        """)

        age = None
        if demo_result and len(demo_result) > 0:
            row = demo_result[0]
            if "result" in row:
                data = row["result"]
                if data and len(data) > 0:
                    age_val = data[0].get("patient_age")
                    age_unit = data[0].get("patient_age_unit", "years")
                    if age_unit == "years":
                        age = age_val

        # Query admission record for clinical data
        admission_result = await query_db(manager, f"""
            SELECT chief_complaints, present_illness, physical_examination, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            LIMIT 1
        """)

        chief_complaints = ""
        present_illness = ""
        physical_examination = ""
        admission_diagnosis = ""

        if admission_result and len(admission_result) > 0:
            row = admission_result[0]
            if "result" in row:
                data = row["result"]
                if data and len(data) > 0:
                    chief_complaints = data[0].get("chief_complaints") or ""
                    present_illness = data[0].get("present_illness") or ""
                    physical_examination = data[0].get("physical_examination") or ""
                    admission_diagnosis = data[0].get("admission_diagnosis") or ""

        # Combine all text for analysis
        mechanism_text = f"{chief_complaints} {present_illness} {admission_diagnosis}"
        symptoms_text = chief_complaints
        exam_text = physical_examination

        # Step 1: High-Risk Factors
        high_risk, high_risk_positive = assess_high_risk_factors(age, mechanism_text, symptoms_text, exam_text)

        result = {
            "patient_id": patient_id,
            "age": age,
            "step_1_high_risk_factors": high_risk,
            "step_1_result": "POSITIVE - Imaging Required" if high_risk_positive else "NEGATIVE - Proceed to Step 2"
        }

        if high_risk_positive:
            positive_factors = [k for k, v in high_risk.items() if v["value"]]
            result["step_reached"] = 1
            result["recommendation"] = "Imaging Required"
            result["reason"] = f"High-risk factor(s) present: {', '.join(positive_factors)}. Radiography is mandatory."
            result["low_risk_factors"] = None
            result["rom_assessment"] = None
        else:
            # Step 2: Low-Risk Factors
            low_risk, low_risk_positive = assess_low_risk_factors(mechanism_text, exam_text, symptoms_text)
            result["step_2_low_risk_factors"] = low_risk

            if not low_risk_positive:
                result["step_2_result"] = "NO low-risk factors - Imaging Required"
                result["step_reached"] = 2
                result["recommendation"] = "Imaging Required"
                result["reason"] = "No low-risk factors identified. Cannot safely assess ROM. Imaging required."
                result["rom_assessment"] = None
            else:
                result["step_2_result"] = "Low-risk factor(s) present - Proceed to ROM assessment"
                # Step 3: Range of Motion
                rom_result, rom_detail = assess_rom(exam_text)
                result["step_3_rom_assessment"] = {
                    "able_to_rotate_45": rom_result,
                    "detail": rom_detail
                }
                result["step_reached"] = 3

                if rom_result is True:
                    result["recommendation"] = "No Imaging Required"
                    result["reason"] = "Patient able to rotate neck 45° bilaterally. Clinical clearance appropriate."
                elif rom_result is False:
                    result["recommendation"] = "Imaging Required"
                    result["reason"] = f"Patient unable to rotate neck 45° bilaterally. {rom_detail}"
                else:
                    result["recommendation"] = "Imaging Required"
                    result["reason"] = f"ROM assessment not documented. Cannot clear clinically. {rom_detail}"

        # Print formatted output
        print("=" * 60)
        print("CANADIAN C-SPINE RULE ASSESSMENT")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"Age: {age} years")
        print()

        print("STEP 1: HIGH-RISK FACTORS (Mandate Radiography)")
        print("-" * 50)
        for factor, info in high_risk.items():
            status = "✓ POSITIVE" if info["value"] else "✗ Negative"
            print(f"  {factor}: {status}")
            print(f"    → {info['detail']}")
        print()
        print(f"  Step 1 Result: {result['step_1_result']}")
        print()

        if result.get("step_2_low_risk_factors"):
            print("STEP 2: LOW-RISK FACTORS (Allow ROM Assessment)")
            print("-" * 50)
            for factor, info in result["step_2_low_risk_factors"].items():
                status = "✓ POSITIVE" if info["value"] else "✗ Negative"
                print(f"  {factor}: {status}")
                print(f"    → {info['detail']}")
            print()
            print(f"  Step 2 Result: {result['step_2_result']}")
            print()

        if result.get("step_3_rom_assessment"):
            print("STEP 3: RANGE OF MOTION ASSESSMENT")
            print("-" * 50)
            rom = result["step_3_rom_assessment"]
            print(f"  Able to rotate 45° bilaterally: {rom['able_to_rotate_45']}")
            print(f"  Detail: {rom['detail']}")
            print()

        print("=" * 60)
        print(f"RECOMMENDATION: {result['recommendation']}")
        print(f"Reason: {result['reason']}")
        print(f"Step Reached: {result['step_reached']}")
        print("=" * 60)

        # Also output JSON
        print("\nJSON_OUTPUT:")
        print(json.dumps(result, indent=2, default=str))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Canadian C-Spine Rule Calculator")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
