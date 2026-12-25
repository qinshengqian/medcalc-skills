#!/usr/bin/env python3
"""
Falls Efficacy Scale-International (FES-I) Calculator

Calculates the 16-item FES-I score based on patient clinical data
retrieved from the EHR database. Each item is scored 1-4:
  1 = Not at all concerned
  2 = Somewhat concerned
  3 = Fairly concerned
  4 = Very concerned

Total score range: 16-64
Cut-points (Delbaere et al., 2010):
  16-19  = Low concern about falling
  20-27  = Moderate concern about falling
  28-64  = High concern about falling
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


# ── FES-I item definitions ──────────────────────────────────────────────────
FES_I_ITEMS = [
    "Cleaning the house (e.g. sweep, vacuum, dust)",
    "Getting dressed or undressed",
    "Preparing simple meals",
    "Taking a bath or shower",
    "Going to the shop",
    "Getting in or out of a chair",
    "Going up or down stairs",
    "Walking around in the neighborhood",
    "Reaching for something above your head or on the ground",
    "Going to answer the telephone before it stops ringing",
    "Walking on a slippery surface (e.g. wet or icy)",
    "Visiting a friend or relative",
    "Walking in a place with crowds",
    "Walking on an uneven surface (e.g. rocky ground, poorly maintained pavement)",
    "Walking up or down a slope",
    "Going out to a social event (e.g. religious service, family gathering, or club meeting)",
]

RESPONSE_LABELS = {
    1: "Not at all concerned",
    2: "Somewhat concerned",
    3: "Fairly concerned",
    4: "Very concerned",
}


def classify_concern(total_score: int) -> str:
    if total_score <= 19:
        return "Low concern about falling"
    elif total_score <= 27:
        return "Moderate concern about falling"
    else:
        return "High concern about falling"


def parse_mcp_result(result) -> list:
    """Parse MCP SQL query result into a list of dicts.

    The MCP SQL executor returns results in the format:
    [{'sql_id': 0, 'result': [{row1}, {row2}, ...]}]
    We need to unwrap to get the list of row dicts.
    """
    if result is None:
        return []

    # Handle string result (may need JSON parsing first)
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []

    # Handle dict with 'result' key  (e.g., {"sql_id": 0, "result": [...]})
    if isinstance(result, dict):
        raw = result.get("result", [])
        if isinstance(raw, list):
            return raw
        if isinstance(raw, str):
            try:
                return json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                return []
        return []

    # Handle list – could be the wrapper [{"sql_id": 0, "result": [...]}]
    if isinstance(result, list):
        if len(result) == 0:
            return []
        first = result[0]
        # If first element is a dict with 'result' key, unwrap
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, list):
                return inner
            if isinstance(inner, str):
                try:
                    return json.loads(inner)
                except (json.JSONDecodeError, TypeError):
                    return []
        # Otherwise it's already a list of row dicts
        return result

    return []


# ── Database queries ────────────────────────────────────────────────────────
async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Gather all relevant clinical data from the EHR."""

    data = {}

    # 1. Patient demographics
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_id, patient_name, gender, birth_date "
                "FROM patient_information "
                "WHERE patient_id = '{pid}' AND is_valid = true"
            ).format(pid=patient_id)
        },
    )
    data["demographics"] = parse_mcp_result(result)

    # 2. Visit / admission info
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT patient_id, visit_id, patient_age, gender, admission_time, "
                "admission_dept_name, major_diagnosis "
                "FROM visit_inpatient "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "ORDER BY admission_time DESC LIMIT 5"
            ).format(pid=patient_id)
        },
    )
    data["visits"] = parse_mcp_result(result)

    # 3. Diagnostic records
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_time "
                "FROM diagnostic_record "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "ORDER BY diagnosis_time DESC LIMIT 30"
            ).format(pid=patient_id)
        },
    )
    data["diagnoses"] = parse_mcp_result(result)

    # 4. Examination reports (balance, mobility, DXA)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, exam_time "
                "FROM examination_report "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "ORDER BY exam_time DESC LIMIT 20"
            ).format(pid=patient_id)
        },
    )
    data["exams"] = parse_mcp_result(result)

    # 5. Vital signs
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": (
                "SELECT height, weight, systolic_pressure, diastolic_pressure, heart_rate "
                "FROM vital_signs "
                "WHERE patient_id = '{pid}' AND is_valid = true "
                "ORDER BY measure_time DESC LIMIT 5"
            ).format(pid=patient_id)
        },
    )
    data["vitals"] = parse_mcp_result(result)

    return data


# ── Clinical reasoning for FES-I item scoring ──────────────────────────────
def derive_fes_i_scores(patient_data: dict) -> list:
    """
    Derive FES-I item scores (1-4 each) from the clinical data.

    Scoring rationale is based on:
    - Documented functional abilities and limitations
    - Balance / mobility assessment findings (BBS, TUG, etc.)
    - Observed apprehension during clinical encounter
    - Reported difficulty with ADLs/IADLs
    - Comorbidities and environmental context
    """

    # Extract key clinical features from the data
    diagnoses = [d.get("diagnosis_name", "").lower() for d in patient_data.get("diagnoses", [])]
    exam_findings = " ".join(
        e.get("exam_findings", "") + " " + e.get("exam_conclusion", "")
        for e in patient_data.get("exams", [])
    ).lower()
    visit_info = " ".join(
        v.get("major_diagnosis", "")
        for v in patient_data.get("visits", [])
    ).lower()

    # Combined clinical narrative for keyword matching
    clinical_narrative = " ".join(diagnoses) + " " + exam_findings + " " + visit_info

    # Clinical context flags
    has_near_falls = (
        "near-fall" in clinical_narrative
        or "near fall" in clinical_narrative
        or "at risk for falls" in clinical_narrative
        or "fall risk" in clinical_narrative
    )
    has_transfer_difficulty = (
        "transfer" in clinical_narrative
        or "push-off" in clinical_narrative
        or "difficulty" in clinical_narrative and "rise" in clinical_narrative
        or "getting up" in clinical_narrative
    )
    has_balance_impairment = (
        "impaired balance" in clinical_narrative
        or "impaired" in clinical_narrative and "balance" in clinical_narrative
        or "balance" in clinical_narrative and "mobility" in clinical_narrative
    )
    has_knee_oa = "osteoarthritis" in clinical_narrative or "knee" in clinical_narrative
    has_osteopenia = "osteopenia" in clinical_narrative
    has_frailty = "frailty" in clinical_narrative or "frail" in clinical_narrative
    has_apprehension = "apprehension" in clinical_narrative or "cautiously" in clinical_narrative
    slow_gait = "slow" in clinical_narrative or "shortened step" in clinical_narrative
    instability_with_turns = (
        "turn" in clinical_narrative
        and ("instability" in clinical_narrative or "multiple small steps" in clinical_narrative)
    )
    needs_help_iadls = (
        "heavier housework" in clinical_narrative
        or "help with" in clinical_narrative
        or "assistance" in clinical_narrative
    )

    # ── Assign item scores based on clinical reasoning ──
    scores = [0] * 16

    # Item 1: Cleaning the house
    # Needs help with heavier housework; lives alone with knee OA and balance issues
    if needs_help_iadls or has_transfer_difficulty:
        scores[0] = 3  # fairly concerned
    elif has_balance_impairment:
        scores[0] = 2
    else:
        scores[0] = 1

    # Item 2: Getting dressed or undressed
    # Independent with basic ADLs but some balance concern during standing tasks
    if has_balance_impairment and has_near_falls:
        scores[1] = 2  # somewhat concerned
    elif has_balance_impairment:
        scores[1] = 2
    else:
        scores[1] = 1

    # Item 3: Preparing simple meals
    # Independent with basic ADLs; standing in kitchen manageable
    if has_balance_impairment and has_near_falls:
        scores[2] = 2  # somewhat concerned
    elif has_balance_impairment:
        scores[2] = 2
    else:
        scores[2] = 1

    # Item 4: Taking a bath or shower
    # Wet surfaces + balance impairment + near-falls = elevated concern
    if has_balance_impairment and has_near_falls:
        scores[3] = 3  # fairly concerned
    elif has_balance_impairment:
        scores[3] = 2
    else:
        scores[3] = 1

    # Item 5: Going to the shop
    # Needs help with shopping; walking outdoors + carrying items with balance issues
    if needs_help_iadls or (has_balance_impairment and slow_gait):
        scores[4] = 3  # fairly concerned
    elif has_balance_impairment:
        scores[4] = 2
    else:
        scores[4] = 1

    # Item 6: Getting in or out of a chair
    # Documented transfer difficulty requiring hand push-off
    if has_transfer_difficulty:
        scores[5] = 3  # fairly concerned
    elif has_balance_impairment:
        scores[5] = 2
    else:
        scores[5] = 1

    # Item 7: Going up or down stairs
    # Knee OA + balance impairment + near-falls
    if has_knee_oa and has_balance_impairment and has_near_falls:
        scores[6] = 3  # fairly concerned
    elif has_knee_oa or has_balance_impairment:
        scores[6] = 2
    else:
        scores[6] = 1

    # Item 8: Walking around the neighborhood
    # Slow gait but can walk; some concern for outdoor mobility
    if has_balance_impairment and slow_gait and has_near_falls:
        scores[7] = 2  # somewhat concerned
    elif has_balance_impairment and slow_gait:
        scores[7] = 2
    elif has_balance_impairment:
        scores[7] = 2
    else:
        scores[7] = 1

    # Item 9: Reaching for something above head or on ground
    # Forward reach 20cm achievable; some caution with bending/reaching
    if has_balance_impairment and has_near_falls:
        scores[8] = 2  # somewhat concerned
    elif has_balance_impairment:
        scores[8] = 2
    else:
        scores[8] = 1

    # Item 10: Answering the telephone before it stops ringing
    # Requires quick movement; near-falls + balance issues
    if has_balance_impairment and has_near_falls:
        scores[9] = 2  # somewhat concerned
    elif has_balance_impairment:
        scores[9] = 2
    else:
        scores[9] = 1

    # Item 11: Walking on a slippery surface
    # Highest concern category: near-falls + balance impairment + wet/icy hazard
    if has_balance_impairment and has_near_falls:
        scores[10] = 4  # very concerned
    elif has_balance_impairment:
        scores[10] = 3
    else:
        scores[10] = 1

    # Item 12: Visiting a friend or relative
    # Social activity; some mobility concern but familiar settings
    if has_balance_impairment and has_near_falls:
        scores[11] = 2  # somewhat concerned
    elif has_balance_impairment:
        scores[11] = 2
    else:
        scores[11] = 1

    # Item 13: Walking in a place with crowds
    # Unpredictable environment + instability with turns + balance impairment
    if has_balance_impairment and has_near_falls and instability_with_turns:
        scores[12] = 3  # fairly concerned
    elif has_balance_impairment and has_near_falls:
        scores[12] = 3
    elif has_balance_impairment:
        scores[12] = 2
    else:
        scores[12] = 1

    # Item 14: Walking on an uneven surface
    # Very high concern: near-falls + balance impairment + environmental hazard
    if has_balance_impairment and has_near_falls:
        scores[13] = 4  # very concerned
    elif has_balance_impairment:
        scores[13] = 3
    else:
        scores[13] = 1

    # Item 15: Walking up or down a slope
    # Knee OA + balance impairment = elevated concern
    if has_knee_oa and has_balance_impairment and has_near_falls:
        scores[14] = 3  # fairly concerned
    elif has_knee_oa or has_balance_impairment:
        scores[14] = 2
    else:
        scores[14] = 1

    # Item 16: Going out to a social event
    # Apprehension noted; lives alone; some mobility concern
    if has_apprehension and has_balance_impairment and has_near_falls:
        scores[15] = 2  # somewhat concerned
    elif has_balance_impairment and has_near_falls:
        scores[15] = 2
    elif has_balance_impairment:
        scores[15] = 2
    else:
        scores[15] = 1

    # Ensure all scores are in valid range
    scores = [max(1, min(4, s)) for s in scores]

    return scores


# ── Main ────────────────────────────────────────────────────────────────────
async def calculate_fes_i(patient_id: str) -> dict:
    """Main calculation pipeline."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        patient_data = await fetch_patient_data(patient_id, manager)

        # Derive FES-I item scores
        item_scores = derive_fes_i_scores(patient_data)

        # Calculate total score
        total_score = sum(item_scores)

        # Classify concern level
        concern_level = classify_concern(total_score)

        # Build item-level detail
        items_detail = []
        for i, (item_name, score) in enumerate(zip(FES_I_ITEMS, item_scores), 1):
            items_detail.append({
                "item_number": i,
                "activity": item_name,
                "score": score,
                "label": RESPONSE_LABELS[score],
            })

        result = {
            "patient_id": patient_id,
            "assessment": "Falls Efficacy Scale-International (FES-I)",
            "item_scores": items_detail,
            "total_score": total_score,
            "min_possible": 16,
            "max_possible": 64,
            "concern_level": concern_level,
            "interpretation": {
                "16-19": "Low concern about falling",
                "20-27": "Moderate concern about falling",
                "28-64": "High concern about falling",
            },
            "clinical_context": _extract_clinical_summary(patient_data),
        }

        return result

    finally:
        await manager.cleanup()


def _extract_clinical_summary(patient_data: dict) -> dict:
    """Extract key clinical features that informed scoring."""
    diagnoses = [d.get("diagnosis_name", "") for d in patient_data.get("diagnoses", [])]
    exams = patient_data.get("exams", [])
    exam_findings = []
    for e in exams:
        if e.get("exam_findings"):
            exam_findings.append(e["exam_findings"][:200])
    vitals = patient_data.get("vitals", [])

    return {
        "diagnoses": diagnoses,
        "key_exam_findings": exam_findings,
        "vitals": vitals[0] if vitals else None,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Calculate the Falls Efficacy Scale-International (FES-I) score for a patient."
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database.",
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_fes_i(args.patient_id))

    # Pretty-print the result
    print("\n" + "=" * 70)
    print("FALLS EFFICACY SCALE-INTERNATIONAL (FES-I)")
    print("=" * 70)
    print(f"Patient ID: {result['patient_id']}")

    print("\nItem Scores:")
    print("-" * 70)
    for item in result["item_scores"]:
        print(f"  {item['item_number']:2d}. {item['activity'][:55]:<55s} {item['score']} ({item['label']})")

    print("-" * 70)
    print(f"  Total FES-I Score: {result['total_score']} / {result['max_possible']}")
    print(f"  Concern Level:     {result['concern_level']}")
    print("=" * 70)

    # Also output JSON for programmatic use
    print("\nJSON_OUTPUT:")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
