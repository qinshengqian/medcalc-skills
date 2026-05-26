#!/usr/bin/env python3
"""
SEDAN Score for Post-tPA Hemorrhage Calculator

Predicts risk of symptomatic intracerebral hemorrhage (sICH)
after intravenous thrombolysis (tPA) for acute ischemic stroke.

Components:
1. Blood Sugar (glucose) on admission
2. Early infarct signs on initial CT
3. Hyperdense cerebral artery sign on initial CT
4. Age > 75 years
5. NIHSS >= 10
"""

import argparse
import asyncio
import json
import os
import sys
import re

from mymcp.manager import MCPManager


def parse_mcp_result(result_str):
    """Parse MCP SQL query result and return the rows list."""
    try:
        parsed = json.loads(result_str)
    except (json.JSONDecodeError, TypeError):
        return []
    if isinstance(parsed, list) and len(parsed) > 0:
        return parsed[0].get("result", [])
    if isinstance(parsed, dict):
        return parsed.get("result", [])
    return []


async def query_glucose(manager, patient_id):
    """Query admission glucose from laboratory_result table."""
    sql = """
    SELECT test_item_name, test_result, unit
    FROM laboratory_result
    WHERE patient_id = '%s'
      AND (test_item_name ILIKE '%%glucose%%'
        OR test_item_name ILIKE '%%血糖%%'
        OR test_item_name ILIKE '%%sugar%%')
      AND is_valid IS DISTINCT FROM FALSE
    ORDER BY report_time DESC
    LIMIT 5;
    """ % patient_id

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    rows = parse_mcp_result(result)
    for row in rows:
        try:
            glucose_val = float(row["test_result"])
            unit = row.get("unit", "")
            # Convert to mg/dL if in mmol/L
            if unit and "mmol" in unit.lower():
                glucose_val = glucose_val * 18.018
            return glucose_val
        except (ValueError, TypeError):
            continue
    return None


async def query_ct_findings(manager, patient_id):
    """Query CT head findings from examination_report table.
    Returns (early_infarct_signs, hyperdense_artery_sign).
    Identifies the initial (pre-tPA) CT as the one without acute hemorrhage."""
    sql = """
    SELECT exam_item_name, exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '%s'
      AND (exam_item_name ILIKE '%%CT%%'
        OR exam_item_name ILIKE '%%tomography%%'
        OR exam_item_name ILIKE '%%head%%'
        OR exam_item_name ILIKE '%%brain%%')
      AND is_valid IS DISTINCT FROM FALSE
    ORDER BY report_time ASC
    LIMIT 10;
    """ % patient_id

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    rows = parse_mcp_result(result)

    early_infarct = False
    hyperdense = False

    # Keywords for early infarct signs
    infarct_keywords = [
        'hypoatten', 'loss of gray-white', 'loss of grey-white',
        'insular ribbon', 'lentiform', 'sylvian fissure',
        'basal ganglion', 'cortical sulcal effacement',
        'early ischemic', 'early infarct', 'ischemic change',
        'hypodensit', '低密度', '缺血'
    ]

    # Keywords for hyperdense artery sign
    hyperdense_keywords = [
        'hyperdense', 'hyperattenuat', 'thrombus', 'clot',
        'hyperdense artery', 'hyperdense MCA', 'hyperattenuating artery',
        'hyperattenuating MCA', '高密度'
    ]

    # Identify the initial (pre-tPA) CT: the one that does NOT show acute hemorrhage
    # Search all reports; prefer the initial CT for SEDAN scoring
    initial_ct = None
    for row in rows:
        findings = (row.get("exam_findings") or "").lower()
        conclusion = (row.get("exam_conclusion") or "").lower()
        combined = findings + " " + conclusion
        # The initial CT should not report acute hemorrhage
        if 'no acute intracranial hemorrhage' in combined or 'no acute hemorrhage' in combined or 'without acute hemorrhage' in combined or 'no hemorrhage' in combined:
            initial_ct = row
            break

    # If no initial CT identified (no report mentioning no hemorrhage), check all reports
    reports_to_check = [initial_ct] if initial_ct else rows

    for ct_report in reports_to_check:
        if not ct_report:
            continue
        findings = (ct_report.get("exam_findings") or "").lower()
        conclusion = (ct_report.get("exam_conclusion") or "").lower()
        combined_text = findings + " " + conclusion

        for kw in infarct_keywords:
            if kw.lower() in combined_text:
                early_infarct = True
                break

        for kw in hyperdense_keywords:
            if kw.lower() in combined_text:
                hyperdense = True
                break

        # If both found, no need to check more reports
        if early_infarct and hyperdense:
            break

    return early_infarct, hyperdense


async def query_age(manager, patient_id):
    """Query patient age from examination_report or patient_information."""
    # First try examination_report for patient_age
    sql = """
    SELECT DISTINCT patient_age, patient_age_unit
    FROM examination_report
    WHERE patient_id = '%s'
      AND patient_age IS NOT NULL
      AND is_valid IS DISTINCT FROM FALSE
    LIMIT 1;
    """ % patient_id

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    rows = parse_mcp_result(result)
    if rows:
        try:
            age = rows[0].get("patient_age")
            age_unit = rows[0].get("patient_age_unit", "")
            if age is not None:
                age = int(float(str(age)))
                if age_unit and ("year" in str(age_unit).lower() or str(age_unit) == ""):
                    return age
                # If no unit or unknown unit, assume years if age > 0 and < 150
                if age > 0 and age < 150:
                    return age
        except (ValueError, TypeError, IndexError):
            pass

    # Fallback: try patient_information birth_date
    sql2 = """
    SELECT birth_date
    FROM patient_information
    WHERE patient_id = '%s'
      AND is_valid IS DISTINCT FROM FALSE;
    """ % patient_id

    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql2}
    )

    rows2 = parse_mcp_result(result2)
    if rows2 and rows2[0].get("birth_date"):
        from datetime import datetime, date
        birth = rows2[0]["birth_date"]
        if isinstance(birth, str):
            birth = datetime.strptime(birth, "%Y-%m-%d").date()
        today = date.today()
        return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))

    return None


def parse_strength_grade(text, side):
    """Parse numeric strength grades like 'right arm 2/5' from clinical text.
    Returns dict mapping limb to NIHSS motor score (0-4)."""
    limbs = {}
    # Pattern: 'right arm 2/5', 'left leg 3/5', etc.
    patterns = [
        rf'{side}\s+arm\s+(\d)/5',
        rf'{side}\s+leg\s+(\d)/5',
        rf'{side}\s+upper\s+extremity\s+(\d)/5',
        rf'{side}\s+lower\s+extremity\s+(\d)/5',
    ]
    for pattern in patterns:
        matches = re.finditer(pattern, text, re.IGNORECASE)
        for match in matches:
            grade = int(match.group(1))
            # Convert MRC grade to NIHSS motor score
            # MRC 0 = no movement = NIHSS 4
            # MRC 1 = minimal movement = NIHSS 4
            # MRC 2 = moves but not against gravity = NIHSS 3 (some effort, limb falls)
            # MRC 3 = moves against gravity = NIHSS 2 (drifts)
            # MRC 4 = moves against some resistance = NIHSS 1
            # MRC 5 = normal = NIHSS 0
            if grade == 0:
                nihss_motor = 4
            elif grade == 1:
                nihss_motor = 4
            elif grade == 2:
                nihss_motor = 3
            elif grade == 3:
                nihss_motor = 2
            elif grade == 4:
                nihss_motor = 1
            else:
                nihss_motor = 0
            # Determine which limb
            if 'arm' in match.group(0).lower() or 'upper' in match.group(0).lower():
                limbs[f'{side}_arm'] = nihss_motor
            elif 'leg' in match.group(0).lower() or 'lower' in match.group(0).lower():
                limbs[f'{side}_leg'] = nihss_motor
    return limbs


def estimate_nihss_from_clinical(text):
    """Estimate NIHSS score from clinical narrative text.
    Returns estimated NIHSS or None if insufficient data."""
    text_lower = text.lower()
    nihss = 0
    items_found = 0

    # Detect severe language impairment early for cross-cutting impact
    # Note: 'aphasia' without 'mild' qualifier is treated as severe in acute stroke context
    has_mild_aphasia = any(kw in text_lower for kw in ['mild aphasia', 'mild language impairment'])
    severe_lang = any(kw in text_lower for kw in [
        'severe aphasia', 'global aphasia', 'severe language impairment',
        'severe expressive and receptive language impairment',
        'severe expressive', 'severe receptive',
        'speech severely impaired', 'severely impaired speech',
        'unable to speak', 'no speech'
    ]) or ('aphasia' in text_lower and not has_mild_aphasia)
    moderate_lang = any(kw in text_lower for kw in [
        'moderate aphasia', 'moderate language impairment',
        'expressive and receptive language impairment',
        'language impairment'
    ]) or has_mild_aphasia

    # 1a. Level of Consciousness
    if any(kw in text_lower for kw in ['awake', 'alert', 'conscious']):
        if not any(kw in text_lower for kw in ['stupor', 'coma', 'unresponsive']):
            nihss += 0
            items_found += 1

    # 1b. LOC Questions
    if severe_lang:
        nihss += 2
        items_found += 1
    elif any(kw in text_lower for kw in [
        'unable to answer questions',
        'unable to answer orientation questions', 'cannot answer questions',
        'cannot answer orientation', 'unable to answer'
    ]):
        nihss += 2
        items_found += 1
    elif moderate_lang:
        nihss += 1
        items_found += 1
    elif any(kw in text_lower for kw in ['mild aphasia', 'mild language']):
        nihss += 1
        items_found += 1

    # 1c. LOC Commands
    if severe_lang:
        # Severe aphasia often impairs ability to follow commands
        # But patient is alert so may follow some - check for explicit mention
        if any(kw in text_lower for kw in ['unable to follow commands', "can't follow commands",
            'unable to follow simple commands', 'cannot follow commands',
            'cannot follow simple commands']):
            nihss += 2
        else:
            nihss += 1  # severe aphasia but alert = likely partial command following
        items_found += 1
    elif any(kw in text_lower for kw in [
        'unable to follow commands', "can't follow commands",
        'unable to follow simple commands', 'cannot follow commands',
        'cannot follow simple commands', 'follow simple commands'
    ]):
        nihss += 2
        items_found += 1
    elif 'partially follow' in text_lower:
        nihss += 1
        items_found += 1

    # 2. Best Gaze
    # Check forced gaze FIRST before partial/gaze preference, since text may contain both
    forced_gaze = any(kw in text_lower for kw in [
        'forced gaze', 'forced leftward gaze', 'forced rightward gaze',
        'forced gaze deviation', 'forced deviation', 'forced left gaze',
        'forced right gaze', 'forced eye deviation'
    ])
    if forced_gaze:
        nihss += 2
        items_found += 1
    elif any(kw in text_lower for kw in ['gaze deviation', 'gaze palsy', 'partial gaze', 'gaze preference']):
        nihss += 1
        items_found += 1

    # 3. Visual Fields
    if any(kw in text_lower for kw in ['complete hemianopia', 'complete homonymous hemianopia']):
        nihss += 2
        items_found += 1
    elif 'partial hemianopia' in text_lower:
        nihss += 1
        items_found += 1
    elif 'hemianopia' in text_lower:
        nihss += 2
        items_found += 1

    # 4. Facial Palsy
    if any(kw in text_lower for kw in ['complete facial', 'complete facial droop']):
        nihss += 3
        items_found += 1
    elif any(kw in text_lower for kw in [
        'facial droop', 'lower facial droop', 'lower facial weakness',
        'facial weakness', 'partial facial'
    ]):
        nihss += 2
        items_found += 1
    elif any(kw in text_lower for kw in ['minor facial', 'slight facial']):
        nihss += 1
        items_found += 1

    # 5/6. Motor Arm/Leg - first try numeric strength grades
    motor_limb_scores = {}  # Maps limb name to NIHSS motor score

    # Parse numeric grades (e.g., 'right arm 2/5', 'right leg 3/5')
    for side in ['right', 'left']:
        limb_scores = parse_strength_grade(text_lower, side)
        motor_limb_scores.update(limb_scores)

    if motor_limb_scores:
        for limb, motor_score in motor_limb_scores.items():
            nihss += motor_score
            items_found += 1
    else:
        # Fallback: keyword-based motor severity detection
        motor_severity = 0
        if any(kw in text_lower for kw in [
            'no antigravity', 'without antigravity', 'no antigravity movement',
            'without antigravity movement', 'without antigravity effort',
            'hemiplegia', 'paralysis', 'paralyzed', 'plegia',
            'no movement', 'flaccid'
        ]):
            motor_severity = 4
        elif any(kw in text_lower for kw in [
            'some effort against gravity', 'some movement against gravity'
        ]):
            motor_severity = 3
        elif any(kw in text_lower for kw in ['drift', 'pronator drift']) and 'no drift' not in text_lower:
            motor_severity = 2
        elif any(kw in text_lower for kw in [
            'mild weakness', 'slight weakness', 'mildly weak'
        ]):
            motor_severity = 1

        if motor_severity > 0:
            has_right_weakness = any(kw in text_lower for kw in [
                'right-sided weakness', 'right weakness', 'right arm', 'right leg',
                'right hemiplegia', 'right hemiparesis', 'right side'
            ])
            has_left_weakness = any(kw in text_lower for kw in [
                'left-sided weakness', 'left weakness', 'left arm', 'left leg',
                'left hemiplegia', 'left hemiparesis', 'left side'
            ])

            right_weak = has_right_weakness and not any(
                kw in text_lower for kw in ['right arm and leg strength full', 'right side full strength']
            )
            left_weak = has_left_weakness and not any(
                kw in text_lower for kw in ['left arm and leg strength full', 'left side full strength']
            )

            if 'hemiplegia' in text_lower or 'hemiparesis' in text_lower:
                if 'right hemiplegia' in text_lower or 'right hemiparesis' in text_lower:
                    right_weak = True
                elif 'left hemiplegia' in text_lower or 'left hemiparesis' in text_lower:
                    left_weak = True
                else:
                    right_weak = True

            limbs_affected = 0
            if right_weak:
                limbs_affected += 2
            if left_weak:
                limbs_affected += 2

            if limbs_affected == 0:
                limbs_affected = 2

            nihss += motor_severity * limbs_affected
            items_found += limbs_affected

    # 7. Limb Ataxia
    if 'no limb ataxia' in text_lower or 'no ataxia' in text_lower:
        nihss += 0
        items_found += 1

    # 8. Sensory
    if any(kw in text_lower for kw in [
        'severe sensory loss', 'total sensory loss', 'severe sensory', 'total sensory'
    ]):
        nihss += 2
        items_found += 1
    elif any(kw in text_lower for kw in [
        'mild sensory loss', 'mild sensory', 'mild-to-moderate sensory',
        'mild to moderate sensory', 'sensory loss', 'decreased sensation',
        'sensation decreased', 'sensory deficit', 'sensory impairment',
        'decreased to light touch', 'decreased sensation to'
    ]):
        nihss += 1
        items_found += 1

    # 9. Best Language
    if severe_lang:
        nihss += 3
        items_found += 1
    elif any(kw in text_lower for kw in [
        'unable to answer questions', 'unable to answer orientation questions',
        'unable to follow commands', 'unable to follow simple commands'
    ]):
        q_imp = any(kw in text_lower for kw in [
            'unable to answer', 'cannot answer', 'unable to answer orientation'
        ])
        c_imp = any(kw in text_lower for kw in [
            'unable to follow', 'cannot follow', 'follow simple commands'
        ])
        if q_imp and c_imp:
            nihss += 3
        else:
            nihss += 2
        items_found += 1
    elif any(kw in text_lower for kw in ['moderate aphasia', 'moderate language impairment']):
        nihss += 2
        items_found += 1
    elif any(kw in text_lower for kw in ['mild aphasia', 'mild language impairment']):
        nihss += 1
        items_found += 1

    # 10. Dysarthria
    if 'severe dysarthria' in text_lower:
        nihss += 2
        items_found += 1
    elif 'dysarthria' in text_lower and 'no dysarthria' not in text_lower:
        nihss += 1
        items_found += 1

    # 11. Extinction/Inattention
    if 'no neglect' in text_lower or 'no extinction' in text_lower:
        nihss += 0
        items_found += 1
    elif any(kw in text_lower for kw in ['neglect', 'extinction', 'inattention']):
        nihss += 1
        items_found += 1

    if items_found >= 5:
        return nihss
    return None


async def query_nihss(manager, patient_id):
    """Query NIHSS score from records or estimate from clinical findings."""
    # Try to find NIHSS in admission_record notes
    sql = """
    SELECT document_content, present_illness, physical_examination, accessory_examination
    FROM admission_record
    WHERE patient_id = '%s'
      AND is_valid IS DISTINCT FROM FALSE
    LIMIT 1;
    """ % patient_id

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )

    rows = parse_mcp_result(result)
    all_text = ""
    if rows:
        for row in rows:
            for field in ["document_content", "present_illness", "physical_examination", "accessory_examination"]:
                text = row.get(field, "") or ""
                all_text += " " + text
                # Look for NIHSS score patterns
                patterns = [
                    r'NIHSS[^0-9]*(\d+)',
                    r'NIH[^0-9]*score[^0-9]*(\d+)',
                ]
                for pattern in patterns:
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        return int(match.group(1))

    # Fallback: try examination_report for NIHSS
    sql2 = """
    SELECT exam_findings, exam_conclusion
    FROM examination_report
    WHERE patient_id = '%s'
      AND (exam_findings ILIKE '%%NIHSS%%' OR exam_conclusion ILIKE '%%NIHSS%%'
        OR exam_findings ILIKE '%%NIH%%' OR exam_conclusion ILIKE '%%NIH%%')
      AND is_valid IS DISTINCT FROM FALSE
    LIMIT 5;
    """ % patient_id

    result2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql2}
    )

    rows2 = parse_mcp_result(result2)
    if rows2:
        for row in rows2:
            if not isinstance(row, dict):
                continue
            for field in ["exam_findings", "exam_conclusion"]:
                text = row.get(field, "") or ""
                all_text += " " + text
                patterns = [
                    r'NIHSS[^0-9]*(\d+)',
                    r'NIH[^0-9]*score[^0-9]*(\d+)',
                ]
                for pattern in patterns:
                    match = re.search(pattern, text, re.IGNORECASE)
                    if match:
                        return int(match.group(1))

    # If no explicit NIHSS found, try to estimate from clinical findings
    if all_text.strip():
        estimated = estimate_nihss_from_clinical(all_text)
        if estimated is not None:
            return estimated

    return None


def calculate_sedan_score(glucose, early_infarct_signs, hyperdense_artery_sign, age, nihss):
    """Calculate the SEDAN score."""
    score = 0
    details = {}

    # 1. Blood Sugar (glucose)
    if glucose is not None:
        if glucose < 145:
            glucose_points = 0
        elif glucose <= 216:
            glucose_points = 1
        else:
            glucose_points = 2
        score += glucose_points
        details["glucose"] = {
            "value": glucose,
            "points": glucose_points,
            "criteria": "<145: 0; 145-216: 1; >216: 2"
        }
    else:
        details["glucose"] = {"value": None, "points": None, "note": "Glucose data not found"}

    # 2. Early infarct signs on initial CT
    if early_infarct_signs is not None:
        infarct_points = 1 if early_infarct_signs else 0
        score += infarct_points
        details["early_infarct_signs"] = {
            "value": early_infarct_signs,
            "points": infarct_points
        }
    else:
        details["early_infarct_signs"] = {"value": None, "points": None, "note": "CT data not found"}

    # 3. Hyperdense cerebral artery sign
    if hyperdense_artery_sign is not None:
        hyperdense_points = 1 if hyperdense_artery_sign else 0
        score += hyperdense_points
        details["hyperdense_artery_sign"] = {
            "value": hyperdense_artery_sign,
            "points": hyperdense_points
        }
    else:
        details["hyperdense_artery_sign"] = {"value": None, "points": None, "note": "CT data not found"}

    # 4. Age > 75
    if age is not None:
        age_points = 1 if age > 75 else 0
        score += age_points
        details["age"] = {
            "value": age,
            "points": age_points,
            "criteria": ">75: 1; <=75: 0"
        }
    else:
        details["age"] = {"value": None, "points": None, "note": "Age data not found"}

    # 5. NIHSS >= 10
    if nihss is not None:
        nihss_points = 1 if nihss >= 10 else 0
        details["nihss"] = {
            "value": nihss,
            "points": nihss_points,
            "criteria": ">=10: 1; <10: 0"
        }
        score += nihss_points
    else:
        details["nihss"] = {"value": None, "points": None, "note": "NIHSS data not found"}

    return score, details


def get_sich_risk(score):
    """Return estimated sICH risk based on SEDAN score."""
    risk_map = {
        0: "~1.6%",
        1: "~3-4%",
        2: "~6-8%",
        3: "~12-14%",
        4: "~20-25%",
        5: "~30-40%+",
        6: "~30-40%+"
    }
    return risk_map.get(score, "Unknown")


async def main(patient_id, nihss_override=None):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query all required data
        glucose = await query_glucose(manager, patient_id)
        early_infarct, hyperdense = await query_ct_findings(manager, patient_id)
        age = await query_age(manager, patient_id)
        nihss_source = "provided" if nihss_override is not None else None
        nihss = nihss_override if nihss_override is not None else await query_nihss(manager, patient_id)

        # Calculate SEDAN score
        total_score, details = calculate_sedan_score(
            glucose, early_infarct, hyperdense, age, nihss
        )

        # Determine risk
        sich_risk = get_sich_risk(total_score)

        # Output results
        print("=" * 60)
        print("SEDAN Score for Post-tPA Hemorrhage")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Component Breakdown:")
        g = details['glucose']
        print(f"  1. Glucose: {g['value']} mg/dL → {g['points']} point(s)" + (f" ({g['criteria']})" if 'criteria' in g else ""))
        ei = details['early_infarct_signs']
        print(f"  2. Early infarct signs on CT: {ei['value']} → {ei['points']} point(s)")
        ha = details['hyperdense_artery_sign']
        print(f"  3. Hyperdense artery sign on CT: {ha['value']} → {ha['points']} point(s)")
        a = details['age']
        print(f"  4. Age > 75: {a['value']} years → {a['points']} point(s)" + (f" ({a['criteria']})" if 'criteria' in a else ""))
        n = details['nihss']
        if nihss_source == "provided":
            nihss_note = " (provided externally)"
        elif n.get('note') is None and n['value'] is not None:
            nihss_note = " (estimated from clinical findings)"
        else:
            nihss_note = ""
        print(f"  5. NIHSS >= 10: {n['value']}{nihss_note} → {n['points']} point(s)" + (f" ({n['criteria']})" if 'criteria' in n else ""))
        print()
        print(f"SEDAN Total Score: {total_score} / 6")
        print(f"Estimated sICH Risk: {sich_risk}")
        print()
        print("Interpretation:")
        if total_score <= 1:
            print("  Low risk of post-tPA symptomatic intracerebral hemorrhage.")
        elif total_score == 2:
            print("  Moderate risk of post-tPA symptomatic intracerebral hemorrhage.")
        elif total_score == 3:
            print("  Moderately high risk of post-tPA symptomatic intracerebral hemorrhage.")
        elif total_score == 4:
            print("  High risk of post-tPA symptomatic intracerebral hemorrhage. Intensive ICU monitoring recommended.")
        else:
            print("  Very high risk of post-tPA symptomatic intracerebral hemorrhage. Intensive ICU monitoring and early follow-up imaging strongly recommended.")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SEDAN Score Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR database")
    parser.add_argument("--nihss", type=int, default=None, help="Override NIHSS score (if already calculated externally)")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id, nihss_override=args.nihss))