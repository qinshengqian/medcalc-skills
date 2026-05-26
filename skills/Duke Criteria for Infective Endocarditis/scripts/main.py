#!/usr/bin/env python3
"""
Duke Criteria for Infective Endocarditis - Classic (1994) Diagnostic Classification

Classifies patients as Definite, Possible, or Rejected IE based on major and minor criteria.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP SQL query result into a list of row dicts."""
    if result is None:
        return []
    # If result is a string, try to parse as JSON
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        parsed = result

    # Handle the [{"sql_id": 0, "result": [...]}] format
    if isinstance(parsed, list) and len(parsed) > 0:
        first = parsed[0]
        if isinstance(first, dict) and "result" in first:
            return first["result"]
        # Already a list of row dicts
        return parsed

    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all relevant clinical data from EHR for Duke Criteria assessment."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    data = {}

    # 1. Admission record - clinical findings, PMH, physical exam
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, past_medical_history,
                   physical_examination, admission_diagnosis, initial_diagnosis,
                   discharge_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            LIMIT 5
            """
        },
    )
    data["admission"] = parse_mcp_result(result)

    # 2. Blood culture results
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, sample_name, abnormal_flag, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%culture%' OR test_item_name ILIKE '%MRSA%'
                   OR test_item_name ILIKE '%staph%')
            ORDER BY report_time
            """
        },
    )
    data["blood_cultures"] = parse_mcp_result(result)

    # 3. Echocardiogram and imaging reports
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND (exam_item_name ILIKE '%echo%' OR exam_item_name ILIKE '%cardiac%'
                   OR exam_item_name ILIKE '%CT%' OR exam_item_name ILIKE '%abdomen%')
            ORDER BY report_time
            """
        },
    )
    data["imaging"] = parse_mcp_result(result)

    # 4. Vital signs (temperature)
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT temperature, measure_time
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND temperature IS NOT NULL
            ORDER BY measure_time
            LIMIT 10
            """
        },
    )
    data["vitals"] = parse_mcp_result(result)

    # 5. Diagnostic records
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time
            """
        },
    )
    data["diagnoses"] = parse_mcp_result(result)

    await manager.cleanup()
    return data


def assess_major_criterion_1_blood_culture(data: dict) -> dict:
    """
    Major Criterion 1: Positive Blood Culture for IE
    - Typical organism from >=2 separate blood cultures, OR
    - Persistently positive blood cultures (>12h apart), OR
    - All of 3 or majority of >=4 separate cultures
    """
    blood_cultures = data.get("blood_cultures", [])
    if not blood_cultures:
        return {"met": False, "details": "No blood culture data available"}

    # Collect positive blood cultures
    positive_cultures = []
    for bc in blood_cultures:
        test_result = str(bc.get("test_result", "")).lower()
        if "positive" in test_result or bc.get("abnormal_flag") == "A":
            positive_cultures.append(bc)

    if not positive_cultures:
        return {"met": False, "details": "No positive blood cultures found"}

    # Check for typical organisms
    typical_organisms = [
        "viridans", "streptococcus", "s. bovis", "staphylococcus aureus",
        "s. aureus", "mrsa", "haemophilus", "hacek", "enterococc"
    ]

    organism_found = None
    is_typical = False
    for pc in positive_cultures:
        test_result = str(pc.get("test_result", "")).lower()
        for org in typical_organisms:
            if org in test_result:
                is_typical = True
                organism_found = pc.get("test_result", "")
                break
        if is_typical:
            break

    # Check if >=2 separate blood cultures with typical organism
    if is_typical and len(positive_cultures) >= 2:
        # Check persistence - cultures drawn >12 hours apart
        times = []
        for pc in positive_cultures:
            rt = pc.get("report_time")
            if rt:
                try:
                    times.append(datetime.fromisoformat(str(rt).replace("Z", "+00:00")))
                except (ValueError, TypeError):
                    pass

        persistent = False
        if len(times) >= 2:
            times.sort()
            for i in range(1, len(times)):
                diff = (times[i] - times[i - 1]).total_seconds() / 3600
                if diff > 12:
                    persistent = True
                    break

        details = (
            f"Typical organism ({organism_found}) isolated from {len(positive_cultures)} "
            f"separate blood cultures"
        )
        if persistent:
            details += f"; cultures persistently positive (>12h apart)"

        return {"met": True, "details": details}

    # Check persistent positivity with non-typical organism
    if len(positive_cultures) >= 2:
        times = []
        for pc in positive_cultures:
            rt = pc.get("report_time")
            if rt:
                try:
                    times.append(datetime.fromisoformat(str(rt).replace("Z", "+00:00")))
                except (ValueError, TypeError):
                    pass
        if len(times) >= 2:
            times.sort()
            for i in range(1, len(times)):
                diff = (times[i] - times[i - 1]).total_seconds() / 3600
                if diff > 12:
                    return {
                        "met": True,
                        "details": f"Persistently positive blood cultures (>12h apart) with {organism_found or 'organism'}"
                    }

    # All 3 or majority of >=4
    if len(positive_cultures) >= 3:
        return {
            "met": True,
            "details": f"All 3 (or majority of >=4) blood cultures positive for {organism_found or 'organism'}"
        }

    return {"met": False, "details": f"Insufficient positive cultures for major criterion 1 ({len(positive_cultures)} cultures)"}


def assess_major_criterion_2_endocardial(data: dict) -> dict:
    """
    Major Criterion 2: Evidence of Endocardial Involvement
    - Oscillating intracardiac mass on valve/supporting structures, OR
    - Abscess, OR
    - New partial dehiscence of prosthetic valve, OR
    - New valvular regurgitation (not just murmur change)
    """
    imaging = data.get("imaging", [])

    vegetation_found = False
    abscess_found = False
    new_dehiscence = False
    new_regurgitation = False
    echo_details = []

    for img in imaging:
        findings = str(img.get("exam_findings", "")).lower()
        conclusion = str(img.get("exam_conclusion", "")).lower()
        exam_name = str(img.get("exam_item_name", "")).lower()
        combined = findings + " " + conclusion

        if "echo" in exam_name or "cardiac" in exam_name:
            # Check for vegetation / oscillating mass
            if any(kw in combined for kw in ["vegetation", "vegetations", "oscillating mass", "echodensity", "mobile mass"]):
                vegetation_found = True
                echo_details.append(f"Vegetation/mobile mass found on {img.get('exam_item_name', 'echo')}")

            # Check for abscess (but not negated mentions like 'no abscess')
            # Remove negated phrases first, then check for abscess
            negated = re.findall(r'no\s+\w*\s*abscess|without\s+\w*\s*abscess|absent\s+abscess', combined)
            abscess_mentions = re.findall(r'abscess', combined)
            if abscess_mentions and not negated:
                # Only count if there are abscess mentions beyond negated ones
                remaining = len(abscess_mentions) - len(negated)
                if remaining > 0:
                    abscess_found = True
                    echo_details.append("Abscess found")

            # Check for new dehiscence
            if "dehiscence" in combined:
                new_dehiscence = True
                echo_details.append("New prosthetic valve dehiscence")

            # Check for new valvular regurgitation
            if re.search(r'new.*(regurgit|insufficien)', combined):
                new_regurgitation = True
                echo_details.append("New valvular regurgitation on echo")
            elif "regurgit" in combined and "new" in combined:
                new_regurgitation = True
                echo_details.append("New valvular regurgitation on echo")

    any_criterion = vegetation_found or abscess_found or new_dehiscence or new_regurgitation

    if any_criterion:
        return {
            "met": True,
            "details": "; ".join(echo_details) if echo_details else "Echocardiographic evidence of endocardial involvement"
        }

    return {"met": False, "details": "No echocardiographic evidence of endocardial involvement found"}


def assess_minor_criteria(data: dict, major1_met: bool) -> list:
    """
    Assess all 5 minor criteria.
    Minor 5 (microbiological evidence) is NOT counted if major criterion 1 is already met
    (to avoid double-counting).
    """
    minors = []

    # Minor 1: Predisposition - predisposing heart condition or IV drug use
    predisposition = False
    predisposition_details = []

    # Check past medical history and diagnoses for predisposing conditions
    for adm in data.get("admission", []):
        pmh = str(adm.get("past_medical_history", "")).lower()
        if any(kw in pmh for kw in ["pacemaker", "pacer", "prosthetic valve", "valve replacement",
                                      "congenital", "rheumatic", "ivdu", "intravenous drug",
                                      "cied", "defibrillator"]):
            predisposition = True
            predisposition_details.append(f"PMH: {adm.get('past_medical_history', '')}")

    for dx in data.get("diagnoses", []):
        dx_name = str(dx.get("diagnosis_name", "")).lower()
        if any(kw in dx_name for kw in ["pacemaker", "prosthetic valve", "valve replacement",
                                          "cied", "defibrillator", "congenital"]):
            predisposition = True
            predisposition_details.append(f"Diagnosis: {dx.get('diagnosis_name', '')}")

    if predisposition:
        minors.append({
            "name": "Predisposition (predisposing heart condition or IV drug use)",
            "met": True,
            "details": "; ".join(predisposition_details)
        })
    else:
        minors.append({
            "name": "Predisposition (predisposing heart condition or IV drug use)",
            "met": False,
            "details": "No predisposing heart condition or IV drug use identified"
        })

    # Minor 2: Fever >= 38.0 degC
    fever = False
    max_temp = None
    # Check vital signs
    for vs in data.get("vitals", []):
        temp_str = str(vs.get("temperature", ""))
        try:
            temp = float(temp_str)
            if max_temp is None or temp > max_temp:
                max_temp = temp
            if temp >= 38.0:
                fever = True
        except (ValueError, TypeError):
            pass

    # Also check physical examination text
    for adm in data.get("admission", []):
        pe = str(adm.get("physical_examination", "")).lower()
        # Match patterns like "T 39.2 C", "T 39.2", "temp 39.2"
        match = re.search(r't\s*(\d+\.?\d*)\s*c', pe)
        if match:
            try:
                temp = float(match.group(1))
                if max_temp is None or temp > max_temp:
                    max_temp = temp
                if temp >= 38.0:
                    fever = True
            except ValueError:
                pass

    minors.append({
        "name": "Fever (temperature >= 38.0 C)",
        "met": fever,
        "details": f"Max temperature recorded: {max_temp} C" if max_temp else "No temperature data"
    })

    # Minor 3: Vascular phenomena
    vascular = False
    vascular_details = []
    vascular_keywords = [
        "janeway", "embol", "septic embol", "mycotic aneurysm",
        "intracranial hemorrhage", "conjunctival hemorrhage",
        "splenic infarct", "arterial embol", "pulmonary infarct"
    ]

    for adm in data.get("admission", []):
        pe = str(adm.get("physical_examination", "")).lower()
        for kw in vascular_keywords:
            if kw in pe:
                vascular = True
                vascular_details.append(f"Physical exam: {kw}")

    for img in data.get("imaging", []):
        findings = str(img.get("exam_findings", "")).lower()
        conclusion = str(img.get("exam_conclusion", "")).lower()
        combined = findings + " " + conclusion
        for kw in vascular_keywords:
            if kw in combined:
                vascular = True
                vascular_details.append(f"Imaging ({img.get('exam_item_name', '')}): {kw}")

    for dx in data.get("diagnoses", []):
        dx_name = str(dx.get("diagnosis_name", "")).lower()
        for kw in vascular_keywords:
            if kw in dx_name:
                vascular = True
                vascular_details.append(f"Diagnosis: {dx.get('diagnosis_name', '')}")

    minors.append({
        "name": "Vascular phenomena (emboli, Janeway lesions, mycotic aneurysm, etc.)",
        "met": vascular,
        "details": "; ".join(vascular_details) if vascular_details else "No vascular phenomena identified"
    })

    # Minor 4: Immunologic phenomena
    immune = False
    immune_details = []
    immune_keywords = [
        "osler", "roth spot", "glomerulonephritis", "rheumatoid factor",
        "positive rf"
    ]

    for adm in data.get("admission", []):
        pe = str(adm.get("physical_examination", "")).lower()
        for kw in immune_keywords:
            if kw in pe:
                immune = True
                immune_details.append(f"Physical exam: {kw}")

    for dx in data.get("diagnoses", []):
        dx_name = str(dx.get("diagnosis_name", "")).lower()
        for kw in immune_keywords:
            if kw in dx_name:
                immune = True
                immune_details.append(f"Diagnosis: {dx.get('diagnosis_name', '')}")

    minors.append({
        "name": "Immunologic phenomena (Osler nodes, Roth spots, GN, positive RF)",
        "met": immune,
        "details": "; ".join(immune_details) if immune_details else "No immunologic phenomena identified"
    })

    # Minor 5: Microbiological evidence not meeting major criterion
    # This is only counted if major criterion 1 is NOT met
    if major1_met:
        minors.append({
            "name": "Microbiological evidence (not meeting major criterion)",
            "met": False,
            "details": "Not counted - blood culture already satisfies Major Criterion 1 (avoid double-counting)"
        })
    else:
        # Check if there is positive blood culture that doesn't meet major criterion
        has_positive_bc = False
        for bc in data.get("blood_cultures", []):
            test_result = str(bc.get("test_result", "")).lower()
            if "positive" in test_result or bc.get("abnormal_flag") == "A":
                has_positive_bc = True
                break

        minors.append({
            "name": "Microbiological evidence (not meeting major criterion)",
            "met": has_positive_bc,
            "details": "Positive blood culture present but does not meet major criterion threshold" if has_positive_bc else "No positive blood culture"
        })

    return minors


def classify_duke(major_count: int, minor_count: int) -> str:
    """Apply Duke Criteria classification rules."""
    if major_count >= 2 or (major_count == 1 and minor_count >= 3) or minor_count >= 5:
        return "Definite"
    elif (major_count == 1 and minor_count >= 1) or minor_count >= 3:
        return "Possible"
    else:
        return "Rejected"


async def main(patient_id: str):
    """Main calculation function."""
    # Fetch data
    data = await fetch_patient_data(patient_id)

    # Assess Major Criterion 1: Positive Blood Culture
    major1 = assess_major_criterion_1_blood_culture(data)

    # Assess Major Criterion 2: Endocardial Involvement
    major2 = assess_major_criterion_2_endocardial(data)

    # Assess Minor Criteria
    minors = assess_minor_criteria(data, major1["met"])

    # Count criteria
    major_count = sum([major1["met"], major2["met"]])
    minor_count = sum(1 for m in minors if m["met"])

    # Classify
    classification = classify_duke(major_count, minor_count)

    # Build output
    output = {
        "patient_id": patient_id,
        "calculator": "Duke Criteria for Infective Endocarditis (Classic, 1994)",
        "classification": classification,
        "major_criteria": {
            "count": major_count,
            "criteria": [
                {
                    "name": "Major 1: Positive Blood Culture for IE",
                    "met": major1["met"],
                    "details": major1["details"]
                },
                {
                    "name": "Major 2: Evidence of Endocardial Involvement",
                    "met": major2["met"],
                    "details": major2["details"]
                }
            ]
        },
        "minor_criteria": {
            "count": minor_count,
            "criteria": minors
        },
        "classification_rules": {
            "Definite": "2 major criteria, OR 1 major + 3 minor, OR 5 minor",
            "Possible": "1 major + 1-2 minor, OR 3 minor",
            "Rejected": "Firm alternate diagnosis, resolution <=4d antibiotics, or no pathologic evidence"
        },
        "reasoning": f"With {major_count} major criterion/criteria and {minor_count} minor criterion/criteria met, "
                    f"this patient meets the classification for {classification} Infective Endocarditis "
                    f"by the classic Duke Criteria."
    }

    print(json.dumps(output, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Duke Criteria for Infective Endocarditis")
    parser.add_argument("--patient_id", required=True, help="Patient ID in EHR")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
