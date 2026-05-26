#!/usr/bin/env python3
"""
ICANS Consensus Grading for Adults

Immune Effector Cell-Associated Neurotoxicity Syndrome (ICANS) grading
based on ASTCT consensus criteria (Lee et al., 2019).

ICE Score Components (0-10 total):
  - Orientation: 0-4 (year, month, city, hospital)
  - Naming: 0-3 (3 objects)
  - Following Commands: 0-1
  - Writing: 0-1
  - Attention: 0-1 (count backwards from 100 by 10)

ICANS Domains:
  - ICE Score: Gr0=10, Gr1=7-9, Gr2=3-6, Gr3=0-2, Gr4=0 (unarousable)
  - Depressed LOC: Gr2=awakens to voice, Gr3=awakens to tactile, Gr4=unarousable
  - Seizure: Gr3=any clinical/NCSE resolving, Gr4=life-threatening prolonged
  - Motor: Gr4=deep focal motor weakness only
  - Elevated ICP: Gr3=focal edema, Gr4=diffuse edema/posturing/CN VI palsy/papilledema/Cushing's

Overall ICANS grade = highest grade across all domains.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def query_sql(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via MCP and return result rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result

    if isinstance(parsed, list) and len(parsed) > 0:
        unwrapped = []
        for item in parsed:
            if isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, list):
                    unwrapped.extend(inner)
                elif isinstance(inner, dict):
                    unwrapped.append(inner)
            else:
                unwrapped.append(item)
        return unwrapped

    return parsed if isinstance(parsed, list) else []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    data = {}

    # --- Admission records with neuro exam ---
    data["admission_records"] = await query_sql(manager, f"""
        SELECT patient_id, visit_id, chief_complaints, present_illness,
               physical_examination, intact_physical_examination,
               document_content, admission_diagnosis
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        ORDER BY admission_time DESC LIMIT 5
    """)

    # --- Neurotoxicity-related diagnoses ---
    data["neuro_diagnoses"] = await query_sql(manager, f"""
        SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_time
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}'
          AND (diagnosis_name ILIKE '%ICANS%'
               OR diagnosis_name ILIKE '%neurotoxicity%'
               OR diagnosis_name ILIKE '%encephalopath%'
               OR diagnosis_name ILIKE '%CAR T%'
               OR diagnosis_name ILIKE '%immune effector%'
               OR diagnosis_name ILIKE '%seizure%'
               OR diagnosis_name ILIKE '%epilep%'
               OR diagnosis_name ILIKE '%cerebral%'
               OR diagnosis_name ILIKE '%intracranial%'
               OR diagnosis_name ILIKE '%CNS%'
               OR diagnosis_name ILIKE '%paresis%'
               OR diagnosis_name ILIKE '%coma%'
               OR diagnosis_name ILIKE '%confusion%'
               OR diagnosis_name ILIKE '%delirium%')
        ORDER BY diagnosis_time DESC LIMIT 10
    """)

    # --- All diagnoses for context ---
    data["all_diagnoses"] = await query_sql(manager, f"""
        SELECT diagnosis_name, diagnosis_class_name, main_flag
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}'
        ORDER BY diagnosis_time DESC LIMIT 20
    """)

    # --- Brain neuroimaging ---
    data["neuro_exams"] = await query_sql(manager, f"""
        SELECT exam_type, exam_item_name, exam_findings, exam_conclusion, report_time
        FROM examination_report
        WHERE patient_id = '{patient_id}'
          AND (exam_item_name ILIKE '%brain%'
               OR exam_item_name ILIKE '%head%'
               OR exam_item_name ILIKE '%neuro%'
               OR exam_type ILIKE '%MRI%brain%'
               OR exam_type ILIKE '%CT%head%'
               OR exam_findings ILIKE '%edema%'
               OR exam_findings ILIKE '%cerebral%'
               OR exam_conclusion ILIKE '%edema%'
               OR exam_conclusion ILIKE '%cerebral%')
        ORDER BY report_time DESC LIMIT 10
    """)

    return data


def _get_clinical_text(data: dict) -> str:
    """Extract all clinical text from admission records, exams, and diagnoses."""
    texts = []

    for rec in data.get("admission_records", []):
        if not isinstance(rec, dict):
            continue
        for field in ["document_content", "physical_examination",
                      "intact_physical_examination", "present_illness",
                      "admission_diagnosis", "chief_complaints"]:
            val = rec.get(field, "") or ""
            if val and val != "See structured fields.":
                texts.append(val)

    for exam in data.get("neuro_exams", []):
        if not isinstance(exam, dict):
            continue
        for field in ["exam_findings", "exam_conclusion"]:
            val = exam.get(field, "") or ""
            if val:
                texts.append(val)

    for diag in data.get("neuro_diagnoses", []):
        if not isinstance(diag, dict):
            continue
        name = diag.get("diagnosis_name", "") or ""
        if name:
            texts.append(name)

    for diag in data.get("all_diagnoses", []):
        if not isinstance(diag, dict):
            continue
        name = diag.get("diagnosis_name", "") or ""
        if name and any(kw in name.lower() for kw in ["icans", "neurotox", "encephalopath", "car t"]):
            texts.append(name)

    return " ".join(texts).lower()


def parse_neuro_findings(clinical_text: str, neuro_exams_data: list = None) -> dict:
    """
    Parse neurological findings from clinical text for ICE scoring.
    """
    findings = {
        "orientation": None,
        "naming": None,
        "following_commands": None,
        "writing": None,
        "attention": None,
        "loc": "alert",
        "seizure": None,
        "motor_strength": None,
        "cranial_nerves": None,
        "focal_deficits": None,
        "icp_edema": None,
        "ice_score_mentioned": None,
    }

    # Detect overall cognitive status indicators
    conversant = bool(re.search(r'\bconversant\b', clinical_text))
    fluent_speech = bool(re.search(r'fluent\s+speech|speech\s+fluent|fluent\s+language', clinical_text))
    alert_status = bool(re.search(r'\balert\b', clinical_text) and not re.search(r'not\s+alert|unarousable|stupor|coma', clinical_text))
    follows_cmds = bool(re.search(r'follows?\s+(?:simple\s+)?commands?|able\s+to\s+follow', clinical_text))
    no_focal = bool(re.search(r'no\s+focal\s+(?:motor\s+)?deficits?|no\s+focal\s+neurologic|no\s+focal\s+weakness', clinical_text))

    # Check for explicit ICE score mention
    ice_match = re.search(r'ice\s+score\s*(?:of|is|=|:)?\s*(\d+)', clinical_text)
    if ice_match:
        findings["ice_score_mentioned"] = int(ice_match.group(1))

    # Orientation (0-4)
    if re.search(r'oriented\s+x\s*3|alert\s+and\s+oriented|fully\s+oriented|oriented\s+to\s+person.*place.*time|a&o\s*x\s*3', clinical_text):
        findings["orientation"] = 4
    elif conversant and alert_status:
        findings["orientation"] = 4
    elif re.search(r'oriented', clinical_text):
        findings["orientation"] = 3
    elif re.search(r'disoriented|confused|confusion', clinical_text):
        findings["orientation"] = 1
    elif alert_status:
        findings["orientation"] = 4  # Alert implies orientation

    # Naming (0-3)
    if re.search(r'naming\s+intact|naming\s+normal|able\s+to\s+name', clinical_text):
        findings["naming"] = 3
    elif fluent_speech and conversant:
        findings["naming"] = 3
    elif fluent_speech:
        findings["naming"] = 3
    elif re.search(r'anomia|difficulty\s+naming|word.?finding|naming\s+impaired', clinical_text):
        findings["naming"] = 1
    elif conversant:
        findings["naming"] = 3  # Conversant implies naming intact

    # Following commands (0-1)
    if follows_cmds or re.search(r'follows?\s+commands|intact\s+command|able\s+to\s+follow', clinical_text):
        findings["following_commands"] = 1
    elif re.search(r'unable\s+to\s+follow\s+commands|command\s+following\s+impaired', clinical_text):
        findings["following_commands"] = 0
    elif conversant and alert_status:
        findings["following_commands"] = 1

    # Writing (0-1)
    if re.search(r'writing\s+intact|able\s+to\s+write|writing\s+normal', clinical_text):
        findings["writing"] = 1
    elif re.search(r'unable\s+to\s+write|writing\s+impaired|agraphia', clinical_text):
        findings["writing"] = 0
    elif conversant and fluent_speech and no_focal:
        findings["writing"] = 1
    elif alert_status and no_focal:
        findings["writing"] = 1  # Alert with no motor deficits → writing likely intact

    # Attention (0-1)
    if re.search(r'normal\s+attention|intact\s+attention|attention\s+intact', clinical_text):
        findings["attention"] = 1
    elif re.search(r'impaired\s+attention|inattentive|distractible', clinical_text):
        findings["attention"] = 0
    elif conversant and alert_status:
        findings["attention"] = 1

    # Level of consciousness
    if re.search(r'unarousable|\bcoma\b|comatose', clinical_text):
        findings["loc"] = "unarousable"
    elif re.search(r'awakens?\s+(?:only\s+)?to\s+tactile|obtunded', clinical_text):
        findings["loc"] = "awakens_to_tactile"
    elif re.search(r'awakens?\s+to\s+voice|somnolent|lethargic|drowsy', clinical_text):
        findings["loc"] = "awakens_to_voice"
    elif re.search(r'awakens?\s+spontaneously', clinical_text):
        findings["loc"] = "awakens_spontaneously"
    elif alert_status:
        findings["loc"] = "alert"

    # Seizure
    if re.search(r'no\s+seizure|without\s+seizure', clinical_text):
        findings["seizure"] = "none"
    elif re.search(r'status\s+epilepticus|prolonged.*seizure|seizure.*>.*5.*min', clinical_text):
        findings["seizure"] = "life_threatening"
    elif re.search(r'\bseizure\b|convulsion|epileptic', clinical_text):
        findings["seizure"] = "clinical_resolving"
    else:
        findings["seizure"] = "none_likely"

    # Motor strength
    if no_focal:
        findings["motor_strength"] = "5/5"
    elif re.search(r'hemiparesis|paraparesis|deep\s+focal\s+motor\s+weakness', clinical_text):
        findings["motor_strength"] = "focal_weakness"
    elif re.search(r'normal\s+motor|motor\s+intact|normal\s+strength', clinical_text):
        findings["motor_strength"] = "5/5"
    else:
        findings["motor_strength"] = "no_focal"

    # Elevated ICP / cerebral edema
    if re.search(r'no\s+signs?\s+of\s+increased\s+intracranial|no\s+elevated\s+icp|no\s+cerebral\s+edema', clinical_text):
        findings["icp_edema"] = "none"
    elif re.search(r'diffuse\s+cerebral\s+edema|diffuse\s+edema', clinical_text):
        findings["icp_edema"] = "diffuse"
    elif re.search(r'focal.*edema|local.*edema|cerebral\s+edema', clinical_text):
        findings["icp_edema"] = "focal"
    else:
        findings["icp_edema"] = "none"

    # Also check neuroimaging reports
    for exam in (neuro_exams_data or []):
        if not isinstance(exam, dict):
            continue
        combined = ((exam.get("exam_findings", "") or "") + " " + (exam.get("exam_conclusion", "") or "")).lower()
        if re.search(r'diffuse\s+cerebral\s+edema|diffuse\s+edema', combined):
            findings["icp_edema"] = "diffuse"
        elif re.search(r'focal.*edema|local.*edema|cerebral\s+edema', combined) and findings["icp_edema"] != "diffuse":
            findings["icp_edema"] = "focal"

    return findings


def calculate_ice_score(findings: dict) -> dict:
    """
    Calculate the ICE score based on parsed neurological findings.

    ICE Score Components (0-10 total):
    - Orientation: 0-4 (year, month, city, hospital)
    - Naming: 0-3 (3 objects)
    - Following Commands: 0-1
    - Writing: 0-1
    - Attention: 0-1
    """
    ice = {
        "orientation_score": findings.get("orientation", 0) or 0,
        "naming_score": findings.get("naming", 0) or 0,
        "commands_score": findings.get("following_commands", 0) or 0,
        "writing_score": findings.get("writing", 0) or 0,
        "attention_score": findings.get("attention", 0) or 0,
        "total": 0,
        "details": []
    }

    # If explicit ICE score is documented, use it
    if findings.get("ice_score_mentioned") is not None:
        ice["total"] = findings["ice_score_mentioned"]
        ice["details"].append(f"Explicit ICE score documented: {findings['ice_score_mentioned']}")
    else:
        ice["total"] = (ice["orientation_score"] + ice["naming_score"] +
                        ice["commands_score"] + ice["writing_score"] +
                        ice["attention_score"])

    # Add details
    ice["details"].append(f"Orientation: {ice['orientation_score']}/4")
    ice["details"].append(f"Naming: {ice['naming_score']}/3")
    ice["details"].append(f"Following Commands: {ice['commands_score']}/1")
    ice["details"].append(f"Writing: {ice['writing_score']}/1")
    ice["details"].append(f"Attention: {ice['attention_score']}/1")

    return ice


def determine_icans_grade(
    ice_score: int,
    loc: str,
    seizure: str,
    motor_strength: str,
    icp_edema: str,
    unarousable: bool = False
) -> dict:
    """
    Determine ICANS grade based on ASTCT consensus criteria.
    Overall grade = highest grade across all domains.
    """
    domain_grades = {}

    # ICE Score domain
    if unarousable:
        domain_grades["ice_score"] = {"grade": 4, "reason": "Patient unarousable, unable to perform ICE (score = 0)"}
    elif ice_score == 10:
        domain_grades["ice_score"] = {"grade": 0, "reason": f"ICE score {ice_score} (fully intact)"}
    elif ice_score >= 7:
        domain_grades["ice_score"] = {"grade": 1, "reason": f"ICE score {ice_score} (7-9 range)"}
    elif ice_score >= 3:
        domain_grades["ice_score"] = {"grade": 2, "reason": f"ICE score {ice_score} (3-6 range)"}
    elif ice_score >= 0:
        domain_grades["ice_score"] = {"grade": 3, "reason": f"ICE score {ice_score} (0-2 range)"}

    # Level of Consciousness domain
    loc_grades = {
        "alert": (0, "Patient alert (no depressed consciousness)"),
        "awakens_spontaneously": (1, "Awakens spontaneously"),
        "awakens_to_voice": (2, "Awakens to voice"),
        "awakens_to_tactile": (3, "Awakens only to tactile stimulus"),
        "unarousable": (4, "Unarousable; stupor or coma"),
    }
    loc_grade, loc_reason = loc_grades.get(loc, (0, "Level of consciousness not documented; assumed alert"))
    domain_grades["depressed_loc"] = {"grade": loc_grade, "reason": loc_reason}

    # Seizure domain
    seizure_grades = {
        "none": (0, "No seizure"),
        "none_likely": (0, "No seizure documented"),
        "clinical_resolving": (3, "Clinical seizure resolving rapidly or NCSE resolving with intervention"),
        "life_threatening": (4, "Life-threatening prolonged seizure (>5 min) or repetitive without return to baseline"),
    }
    sz_grade, sz_reason = seizure_grades.get(seizure, (0, "No seizure"))
    domain_grades["seizure"] = {"grade": sz_grade, "reason": sz_reason}

    # Motor findings domain
    if motor_strength in ["5/5", "no_focal", None]:
        domain_grades["motor_findings"] = {"grade": 0, "reason": "No deep focal motor weakness"}
    elif motor_strength == "focal_weakness":
        domain_grades["motor_findings"] = {"grade": 4, "reason": "Deep focal motor weakness (hemiparesis/paraparesis)"}
    else:
        domain_grades["motor_findings"] = {"grade": 0, "reason": "No deep focal motor weakness documented"}

    # Elevated ICP / Cerebral edema domain
    edema_grades = {
        "none": (0, "No evidence of elevated ICP/cerebral edema"),
        "focal": (3, "Focal/local edema on neuroimaging"),
        "diffuse": (4, "Diffuse cerebral edema, decerebrate/decorticate posturing, CN VI palsy, papilledema, or Cushing's triad"),
    }
    ed_grade, ed_reason = edema_grades.get(icp_edema, (0, "No evidence of elevated ICP/cerebral edema"))
    domain_grades["elevated_icp_edema"] = {"grade": ed_grade, "reason": ed_reason}

    # Overall grade = max across all domains
    all_grades = [d["grade"] for d in domain_grades.values()]
    overall_grade = max(all_grades)

    # Special: ICE score 0 in an awake patient with global aphasia = Grade 3
    if ice_score == 0 and not unarousable and loc == "alert":
        overall_grade = max(overall_grade, 3)

    return {
        "overall_grade": overall_grade,
        "domain_grades": domain_grades
    }


def get_management(grade: int) -> str:
    """Return management recommendation based on ICANS grade."""
    recommendations = {
        0: (
            "No neurotoxicity (Grade 0). Baseline assessment complete. "
            "Continue routine monitoring per institutional protocol. "
            "Perform ICE assessment before therapy and daily while hospitalized thereafter. "
            "Re-assess after CAR T infusion (typically q6-12h during peak risk window, days 0-14)."
        ),
        1: (
            "Mild ICANS (Grade 1). Supportive care. "
            "Consider 1 dose of dexamethasone 10 mg IV. "
            "Monitor neuro status closely. Continue ICE assessments q6-12h."
        ),
        2: (
            "Moderate ICANS (Grade 2). Supportive care + dexamethasone 10 mg IV. "
            "Reassess and repeat dexamethasone q6-12h if no improvement. "
            "Monitor for concurrent CRS. Increase assessment frequency."
        ),
        3: (
            "Severe ICANS (Grade 3). ICU care recommended. "
            "Dexamethasone 10 mg IV q6h or methylprednisolone 1 mg/kg q12h. "
            "Consider anakinra if not responsive to steroids. "
            "Repeat CT head or MR brain q2-3 days. Neurology consultation. "
            "Evaluate for papilledema. Consider diagnostic LP if elevated ICP excluded."
        ),
        4: (
            "Life-threatening ICANS (Grade 4). ICU care mandatory. "
            "Consider mechanical ventilation for airway protection. "
            "High-dose corticosteroids. Consider anakinra. "
            "Treat status epilepticus per institutional guidelines. "
            "Repeat neuroimaging q2-3 days. Neurosurgery consultation."
        ),
    }
    return recommendations.get(grade, "Unknown grade")


def format_output(result: dict) -> str:
    """Format the calculation results for display."""
    lines = []
    lines.append("=" * 70)
    lines.append("ICANS CONSENSUS GRADING FOR ADULTS")
    lines.append("=" * 70)
    lines.append(f"Patient ID: {result['patient_id']}")
    lines.append("")

    # ICE Score
    lines.append("─" * 40)
    lines.append("ICE SCORE (Immune Effector Cell Encephalopathy)")
    lines.append("─" * 40)
    ice = result["ice_score"]
    lines.append(f"  Orientation:          {ice['orientation_score']}/4")
    lines.append(f"  Naming:               {ice['naming_score']}/3")
    lines.append(f"  Following Commands:   {ice['commands_score']}/1")
    lines.append(f"  Writing:              {ice['writing_score']}/1")
    lines.append(f"  Attention:            {ice['attention_score']}/1")
    lines.append(f"  ─────────────────────────────")
    lines.append(f"  TOTAL ICE SCORE:      {ice['total']}/10")
    lines.append("")
    if ice.get("details"):
        lines.append("  Score Details:")
        for detail in ice["details"]:
            lines.append(f"    • {detail}")
    lines.append("")

    # Domain Grades
    lines.append("─" * 40)
    lines.append("DOMAIN ASSESSMENT")
    lines.append("─" * 40)
    domains = result["domains"]
    for domain_name, domain_data in domains.items():
        label = domain_name.replace("_", " ").title()
        lines.append(f"  {label}:")
        lines.append(f"    Value: {domain_data['value']}")
        lines.append(f"    Grade: {domain_data['grade']}")
        lines.append(f"    Reason: {domain_data['reason']}")
        lines.append("")

    # Overall Grade
    lines.append("=" * 70)
    grade = result["overall_icans_grade"]
    grade_descriptions = {
        0: "No ICANS",
        1: "Mild ICANS",
        2: "Moderate ICANS",
        3: "Severe ICANS",
        4: "Life-threatening ICANS"
    }
    lines.append(f"OVERALL ICANS GRADE: {grade} ({grade_descriptions.get(grade, 'Unknown')})")
    lines.append("=" * 70)
    lines.append("")

    # Management
    lines.append("─" * 40)
    lines.append("MANAGEMENT RECOMMENDATIONS")
    lines.append("─" * 40)
    lines.append(f"  {result['management_recommendation']}")
    lines.append("")

    lines.append("IMPORTANT: Non-neurological factors (sedation, infection, metabolic")
    lines.append("derangements) can confound grading; evaluate and treat alternative causes.")
    lines.append("ICANS and CRS often co-occur; higher CRS grades correlate with increased ICANS risk.")

    return "\n".join(lines)


async def calculate_icans(patient_id: str) -> dict:
    """Main function to calculate ICANS grade for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Get patient data
        data = await query_patient_data(patient_id, manager)

        # Step 2: Parse neurological findings
        clinical_text = _get_clinical_text(data)
        neuro_findings = parse_neuro_findings(clinical_text, data.get("neuro_exams", []))

        # Step 3: Calculate ICE score
        ice_result = calculate_ice_score(neuro_findings)

        # Step 4: Determine ICANS grade
        icans_result = determine_icans_grade(
            ice_score=ice_result["total"],
            loc=neuro_findings.get("loc", "alert"),
            seizure=neuro_findings.get("seizure", "none_likely"),
            motor_strength=neuro_findings.get("motor_strength"),
            icp_edema=neuro_findings.get("icp_edema", "none"),
            unarousable=neuro_findings.get("loc") == "unarousable"
        )

        # Step 5: Compile results
        result = {
            "patient_id": patient_id,
            "ice_score": {
                "orientation_score": ice_result["orientation_score"],
                "naming_score": ice_result["naming_score"],
                "commands_score": ice_result["commands_score"],
                "writing_score": ice_result["writing_score"],
                "attention_score": ice_result["attention_score"],
                "total": ice_result["total"],
                "details": ice_result.get("details", []),
            },
            "domains": {
                "ice_score_domain": {
                    "value": ice_result["total"],
                    "grade": icans_result["domain_grades"]["ice_score"]["grade"],
                    "reason": icans_result["domain_grades"]["ice_score"]["reason"]
                },
                "depressed_loc": {
                    "value": neuro_findings.get("loc", "alert"),
                    "grade": icans_result["domain_grades"]["depressed_loc"]["grade"],
                    "reason": icans_result["domain_grades"]["depressed_loc"]["reason"]
                },
                "seizure": {
                    "value": neuro_findings.get("seizure", "none_likely"),
                    "grade": icans_result["domain_grades"]["seizure"]["grade"],
                    "reason": icans_result["domain_grades"]["seizure"]["reason"]
                },
                "motor_findings": {
                    "value": neuro_findings.get("motor_strength", "not assessed"),
                    "grade": icans_result["domain_grades"]["motor_findings"]["grade"],
                    "reason": icans_result["domain_grades"]["motor_findings"]["reason"]
                },
                "elevated_icp_edema": {
                    "value": neuro_findings.get("icp_edema", "none"),
                    "grade": icans_result["domain_grades"]["elevated_icp_edema"]["grade"],
                    "reason": icans_result["domain_grades"]["elevated_icp_edema"]["reason"]
                }
            },
            "overall_icans_grade": icans_result["overall_grade"],
            "clinical_findings_summary": {
                "orientation": neuro_findings.get("orientation"),
                "naming": neuro_findings.get("naming"),
                "following_commands": neuro_findings.get("following_commands"),
                "writing": neuro_findings.get("writing"),
                "attention": neuro_findings.get("attention"),
                "level_of_consciousness": neuro_findings.get("loc"),
                "seizure": neuro_findings.get("seizure"),
                "motor_strength": neuro_findings.get("motor_strength"),
                "elevated_icp_edema": neuro_findings.get("icp_edema"),
            },
            "management_recommendation": get_management(icans_result["overall_grade"]),
        }

        return result

    finally:
        await manager.cleanup()


async def main_async():
    parser = argparse.ArgumentParser(
        description="ICANS Consensus Grading Calculator for Adults"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to calculate ICANS grade for"
    )
    args = parser.parse_args()

    result = await calculate_icans(args.patient_id)
    output = format_output(result)
    print(output)


def main():
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
