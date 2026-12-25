#!/usr/bin/env python3
"""
Spinal Instability Neoplastic Scale (SINS) Score Calculator

Assesses mechanical stability of spine in patients with metastatic spinal disease.
Retrieves imaging data from the EHR database and calculates the SINS score.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


# SINS scoring definitions
LOCATION_SCORES = {
    "junctional": 3,
    "mobile": 2,
    "semi_rigid": 1,
    "rigid": 0,
}

LOCATION_LABELS = {
    "junctional": "Junctional spine (occiput-C2, C7-T2, T11-L1, L5-S1)",
    "mobile": "Mobile spine (C3-C6, L2-L4)",
    "semi_rigid": "Semi-rigid spine (T3-T10)",
    "rigid": "Rigid spine (S2-S5)",
}

PAIN_SCORES = {
    "mechanical": 3,
    "biological": 1,
    "pain_free": 0,
}

PAIN_LABELS = {
    "mechanical": "Mechanical pain (worse with loading/movement, better at rest)",
    "biological": "Biological pain (non-mechanical, night pain)",
    "pain_free": "Pain-free",
}

BONE_LESION_SCORES = {
    "lytic": 2,
    "mixed": 1,
    "sclerotic": 0,
}

BONE_LESION_LABELS = {
    "lytic": "Lytic lesion",
    "mixed": "Mixed (lytic and sclerotic) lesion",
    "sclerotic": "Sclerotic lesion",
}

ALIGNMENT_SCORES = {
    "subluxation": 4,
    "kyphotic_deformity": 2,
    "normal": 0,
}

ALIGNMENT_LABELS = {
    "subluxation": "Subluxation/translation present",
    "kyphotic_deformity": "De novo kyphotic deformity",
    "normal": "Normal alignment",
}

COLLAPSE_SCORES = {
    "greater_50_percent_collapse": 3,
    "less_50_percent_collapse": 2,
    "no_collapse_greater_50_percent_body": 1,
    "none": 0,
}

COLLAPSE_LABELS = {
    "greater_50_percent_collapse": ">50% vertebral body collapse",
    "less_50_percent_collapse": "<50% vertebral body collapse",
    "no_collapse_greater_50_percent_body": "No collapse with >50% vertebral body involved",
    "none": "None of the above",
}

POSTEROLATERAL_SCORES = {
    "bilateral": 3,
    "unilateral": 1,
    "none": 0,
}

POSTEROLATERAL_LABELS = {
    "bilateral": "Bilateral posterolateral involvement",
    "unilateral": "Unilateral posterolateral involvement",
    "none": "No posterolateral involvement",
}


def classify_spinal_region(vertebral_level):
    level = vertebral_level.upper().strip()
    match = re.match(r'([A-Z])(\d+)', level)
    if not match:
        return None
    letter = match.group(1)
    number = int(match.group(2))
    if letter == 'C' and number <= 2: return "junctional"
    if letter == 'C' and number >= 7: return "junctional"
    if letter == 'T' and number <= 2: return "junctional"
    if letter == 'T' and number >= 11: return "junctional"
    if letter == 'L' and number == 1: return "junctional"
    if letter == 'L' and number >= 5: return "junctional"
    if letter == 'S' and number == 1: return "junctional"
    if letter == 'C' and 3 <= number <= 6: return "mobile"
    if letter == 'L' and 2 <= number <= 4: return "mobile"
    if letter == 'T' and 3 <= number <= 10: return "semi_rigid"
    if letter == 'S' and 2 <= number <= 5: return "rigid"
    return None


def extract_vertebral_levels(text):
    """Extract all vertebral levels mentioned in text."""
    findings = text.upper()
    # Match patterns like L2, L2-L4, L2–L4, T12, C3, etc.
    levels = re.findall(r'([CTL])(\d+)', findings)
    return [f"{l}{n}" for l, n in levels]


def determine_primary_level(text):
    """Determine the primary vertebral level from clinical text."""
    levels = extract_vertebral_levels(text)
    if not levels:
        return None
    # Return the first level mentioned as the primary one
    return levels[0]


def assess_pain_type(text):
    findings = text.lower()
    mechanical_kw = ['mechanical', 'worse with movement', 'worse with loading',
                     'better at rest', 'worse with ambulation', 'pain with weight-bearing',
                     'better when lying', 'better when recumbent', 'worsens with activity',
                     'improved when recumbent', 'axial loading', 'worse with axial',
                     'pain worsened with axial']
    for kw in mechanical_kw:
        if kw in findings:
            return "mechanical"
    biological_kw = ['night pain', 'non-mechanical', 'biological', 'nocturnal pain']
    for kw in biological_kw:
        if kw in findings:
            return "biological"
    return "pain_free"


def assess_bone_lesion(text):
    findings = text.lower()
    if 'lytic' in findings and ('sclerotic' in findings or 'blastic' in findings):
        return "mixed"
    if 'lytic' in findings:
        return "lytic"
    if 'sclerotic' in findings or 'blastic' in findings:
        return "sclerotic"
    if 'mixed' in findings:
        return "mixed"
    return None


def assess_alignment(text):
    findings = text.lower()
    if 'subluxation' in findings or 'translation' in findings or 'spondylolisthesis' in findings:
        return "subluxation"
    if 'kyphotic deformity' in findings or 'kyphosis' in findings or 'kyphotic' in findings:
        return "kyphotic_deformity"
    if ('alignment preserved' in findings or 'normal alignment' in findings or
        'alignment maintained' in findings or 'preserved alignment' in findings):
        return "normal"
    return "normal"


def assess_collapse(text):
    findings = text.lower()
    if ('>50% collapse' in findings or 'greater than 50% collapse' in findings or
        'more than 50% collapse' in findings or 'severe collapse' in findings or
        '>50% height loss' in findings or 'greater than 50% height loss' in findings or
        '> 50% height loss' in findings or '>50% vertebral height loss' in findings):
        return "greater_50_percent_collapse"
    if ('<50% collapse' in findings or 'less than 50% collapse' in findings or
        'mild collapse' in findings or 'minimal collapse' in findings or
        'partial collapse' in findings or
        '<50% height loss' in findings or 'less than 50% height loss' in findings or
        '< 50% height loss' in findings or '<50% vertebral height loss' in findings or
        'less than 50% vertebral body height loss' in findings):
        return "less_50_percent_collapse"
    has_body_involvement = ('>50% of vertebral body' in findings or
                           'greater than 50% of vertebral body' in findings or
                           '>50% of the body' in findings or
                           'involving >50%' in findings or
                           'involvement >50%' in findings or
                           '>50% of vertebral body volume' in findings)
    no_collapse = ('no collapse' in findings or 'no vertebral height loss' in findings or
                   'no height loss' in findings or 'preserved height' in findings)
    if no_collapse and has_body_involvement:
        return "no_collapse_greater_50_percent_body"
    if no_collapse:
        return "none"
    return "none"


def assess_posterolateral(text):
    findings = text.lower()
    posterior_terms = ['posterolateral', 'pedicle', 'facet']

    # Check for co-occurrence within the same sentence for bilateral/unilateral
    sentences = re.split(r'[.;!?\n]', findings)
    for sent in sentences:
        has_bilateral = 'bilateral' in sent
        has_unilateral = 'unilateral' in sent
        has_posterior = any(term in sent for term in posterior_terms)
        if has_bilateral and has_posterior:
            return "bilateral"
        if has_unilateral and has_posterior:
            return "unilateral"

    # Fallback: check for multiple pedicle/facet mentions across sentences
    if findings.count('pedicle') >= 2 or findings.count('facet') >= 2:
        return "bilateral"
    if 'posterolateral' in findings:
        return "unilateral"
    if 'pedicle' in findings or 'facet' in findings:
        return "unilateral"
    return "none"


def interpret_sins(score):
    if score <= 6:
        return "Stable"
    elif score <= 12:
        return "Potentially Unstable"
    else:
        return "Unstable"


def extract_rows(mcp_result):
    """Robustly extract list of row dicts from MCP SQL result."""
    obj = mcp_result

    # Handle if obj is a string (JSON)
    if isinstance(obj, str):
        try:
            obj = json.loads(obj)
        except json.JSONDecodeError:
            return []

    # The MCP SQL result structure is typically:
    # [{'sql_id': 0, 'result': [row1_dict, row2_dict, ...]}]
    if isinstance(obj, list) and len(obj) > 0:
        first = obj[0]
        if isinstance(first, dict):
            # Check for 'result' key containing the actual rows
            if 'result' in first:
                inner = first['result']
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except json.JSONDecodeError:
                        return []
                if isinstance(inner, list):
                    return inner
            # If it looks like a data row itself (has exam_findings etc), return as is
            if any(k in first for k in ('exam_findings', 'chief_complaints', 'diagnosis_name')):
                return obj

    # Handle if obj is a dict with 'result' key
    if isinstance(obj, dict):
        if 'result' in obj:
            inner = obj['result']
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            if isinstance(inner, list):
                return inner

    # If we got here and obj is a list, it might already be the rows
    if isinstance(obj, list):
        return obj

    return []


async def calculate_sins(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query imaging reports - broad search for any spine-related findings
        imaging_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT exam_type, exam_item_name, exam_site, exam_findings, exam_conclusion
                FROM examination_report
                WHERE patient_id = '{patient_id}'
                AND (exam_findings ILIKE '%spine%'
                     OR exam_findings ILIKE '%vertebr%'
                     OR exam_findings ILIKE '%thoracolumbar%'
                     OR exam_findings ILIKE '%lumbar%'
                     OR exam_findings ILIKE '%thoracic%'
                     OR exam_findings ILIKE '%cervical%'
                     OR exam_findings ILIKE '%sacral%'
                     OR exam_findings ILIKE '%metast%'
                     OR exam_conclusion ILIKE '%spine%'
                     OR exam_conclusion ILIKE '%vertebr%'
                     OR exam_conclusion ILIKE '%lumbar%'
                     OR exam_conclusion ILIKE '%thoracic%'
                     OR exam_conclusion ILIKE '%cervical%'
                     OR exam_conclusion ILIKE '%sacral%'
                     OR exam_conclusion ILIKE '%metast%')
                ORDER BY exam_time DESC
                LIMIT 10
                """
            }
        )

        imaging_rows = extract_rows(imaging_result)

        findings_text = ""
        conclusion_text = ""
        for row in imaging_rows:
            if isinstance(row, dict):
                if row.get('exam_findings'):
                    findings_text += " " + str(row['exam_findings'])
                if row.get('exam_conclusion'):
                    conclusion_text += " " + str(row['exam_conclusion'])

        combined_imaging = (findings_text + " " + conclusion_text).strip()

        # Query admission records for clinical pain descriptions
        admit_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT chief_complaints, present_illness
                FROM admission_record
                WHERE patient_id = '{patient_id}'
                ORDER BY admission_time DESC
                LIMIT 5
                """
            }
        )

        admit_rows = extract_rows(admit_result)

        clinical_text = ""
        for row in admit_rows:
            if isinstance(row, dict):
                if row.get('chief_complaints'):
                    clinical_text += " " + str(row['chief_complaints'])
                if row.get('present_illness'):
                    clinical_text += " " + str(row['present_illness'])

        clinical_text = clinical_text.strip()

        all_text = (combined_imaging + " " + clinical_text).strip()

        # Determine vertebral level - search for both T and L levels
        vertebral_level = determine_primary_level(all_text)
        if vertebral_level is None:
            vertebral_level = "T12"  # default fallback

        # 1. Location
        region = classify_spinal_region(vertebral_level)
        location_score = LOCATION_SCORES.get(region, 0)
        location_rationale = f"{vertebral_level} classified as {LOCATION_LABELS.get(region, region)}"

        # 2. Pain type
        pain_type = assess_pain_type(all_text)
        pain_score = PAIN_SCORES.get(pain_type, 0)
        pain_rationale = PAIN_LABELS.get(pain_type, pain_type)

        # 3. Bone lesion
        bone_lesion = assess_bone_lesion(combined_imaging)
        if bone_lesion is None:
            bone_lesion = assess_bone_lesion(all_text)
        bone_lesion_score = BONE_LESION_SCORES.get(bone_lesion, 0) if bone_lesion else 0
        bone_lesion_rationale = BONE_LESION_LABELS.get(bone_lesion, "No lesion character identified") if bone_lesion else "No lesion character identified on imaging"

        # 4. Alignment
        alignment = assess_alignment(combined_imaging)
        if alignment == "normal" and combined_imaging.strip() == "":
            alignment = assess_alignment(all_text)
        alignment_score = ALIGNMENT_SCORES.get(alignment, 0)
        alignment_rationale = ALIGNMENT_LABELS.get(alignment, alignment)

        # 5. Vertebral collapse
        collapse = assess_collapse(combined_imaging)
        if collapse == "none" and combined_imaging.strip() == "":
            collapse = assess_collapse(all_text)
        collapse_score = COLLAPSE_SCORES.get(collapse, 0)
        collapse_rationale = COLLAPSE_LABELS.get(collapse, collapse)

        # 6. Posterolateral involvement
        posterolateral = assess_posterolateral(combined_imaging)
        if posterolateral == "none":
            posterolateral = assess_posterolateral(all_text)
        posterolateral_score = POSTEROLATERAL_SCORES.get(posterolateral, 0)
        posterolateral_rationale = POSTEROLATERAL_LABELS.get(posterolateral, posterolateral)

        # Total
        total_sins = (location_score + pain_score + bone_lesion_score +
                     alignment_score + collapse_score + posterolateral_score)
        stability = interpret_sins(total_sins)

        result = {
            "patient_id": patient_id,
            "vertebral_level": vertebral_level,
            "components": {
                "location": {
                    "value": region,
                    "score": location_score,
                    "rationale": location_rationale
                },
                "pain": {
                    "value": pain_type,
                    "score": pain_score,
                    "rationale": pain_rationale
                },
                "bone_lesion": {
                    "value": bone_lesion,
                    "score": bone_lesion_score,
                    "rationale": bone_lesion_rationale
                },
                "alignment": {
                    "value": alignment,
                    "score": alignment_score,
                    "rationale": alignment_rationale
                },
                "vertebral_collapse": {
                    "value": collapse,
                    "score": collapse_score,
                    "rationale": collapse_rationale
                },
                "posterolateral_involvement": {
                    "value": posterolateral,
                    "score": posterolateral_score,
                    "rationale": posterolateral_rationale
                }
            },
            "total_sins_score": total_sins,
            "stability_category": stability
        }

        print(json.dumps(result, indent=2))
        return result

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate SINS Score for a patient")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(calculate_sins(args.patient_id))
