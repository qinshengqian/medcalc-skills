#!/usr/bin/env python3
"""
Immune-Related Adverse Events for Lung Toxicity - Pneumonitis Grading

Grades severity of pneumonitis secondary to immune checkpoint inhibitor
therapy using CTCAE v5.0 criteria as adapted by ASCO/NCCN guidelines.

Grading:
  Grade 1: Asymptomatic; confined to one lobe or <25% of lung parenchyma;
           clinical or diagnostic observations only
  Grade 2: Symptomatic; involves more than one lobe or 25-50% of lung
           parenchyma; medical intervention indicated; limiting instrumental ADL
  Grade 3: Severe symptoms; hospitalization required; involves all lung lobes
           or >50% of lung parenchyma; limiting self-care ADL; oxygen indicated
  Grade 4: Life-threatening respiratory compromise; urgent intervention
           indicated (intubation)
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(result) -> list:
    """Parse MCP SQL result into a list of row dicts."""
    rows = []
    try:
        if isinstance(result, str):
            parsed = json.loads(result)
        else:
            parsed = result

        # Handle [{"sql_id": 0, "result": [{...}]}] format
        if isinstance(parsed, list) and len(parsed) > 0:
            first = parsed[0]
            if isinstance(first, dict) and "result" in first:
                rows = first["result"]
            else:
                rows = parsed
        elif isinstance(parsed, dict) and "result" in parsed:
            rows = parsed["result"]
        else:
            rows = parsed if isinstance(parsed, list) else []
    except (json.JSONDecodeError, TypeError, IndexError):
        rows = []

    return rows


async def get_admission_context(patient_id: str, manager: MCPManager) -> dict:
    """Query admission record for clinical context."""
    query = f"""
    SELECT chief_complaints, present_illness, physical_examination,
           accessory_examination, admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = TRUE
    ORDER BY admission_time DESC
    LIMIT 1
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    rows = parse_mcp_result(result)

    context = {
        "chief_complaints": "",
        "present_illness": "",
        "physical_examination": "",
        "accessory_examination": "",
        "admission_diagnosis": ""
    }

    if rows:
        context["chief_complaints"] = rows[0].get("chief_complaints", "") or ""
        context["present_illness"] = rows[0].get("present_illness", "") or ""
        context["physical_examination"] = rows[0].get("physical_examination", "") or ""
        context["accessory_examination"] = rows[0].get("accessory_examination", "") or ""
        context["admission_diagnosis"] = rows[0].get("admission_diagnosis", "") or ""

    return context


async def get_ct_chest_findings(patient_id: str, manager: MCPManager) -> dict:
    """Query CT chest examination reports for pneumonitis imaging findings."""
    query = f"""
    SELECT exam_findings, exam_conclusion, intact_exam_report, report_name
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid = TRUE
      AND (exam_type ILIKE '%CT%' OR exam_item_name ILIKE '%CT%'
           OR exam_item_name ILIKE '%chest%' OR exam_item_name ILIKE '%lung%'
           OR exam_item_name ILIKE '%thorax%')
    ORDER BY report_time DESC
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    rows = parse_mcp_result(result)

    findings = {
        "exam_findings": "",
        "exam_conclusion": "",
        "intact_exam_report": ""
    }

    if rows:
        findings["exam_findings"] = rows[0].get("exam_findings", "") or ""
        findings["exam_conclusion"] = rows[0].get("exam_conclusion", "") or ""
        findings["intact_exam_report"] = rows[0].get("intact_exam_report", "") or ""

    return findings


async def get_vital_signs(patient_id: str, manager: MCPManager) -> dict:
    """Query vital signs for respiratory rate and other relevant data."""
    query = f"""
    SELECT breathe, pulse, heart_rate, temperature,
           systolic_pressure, diastolic_pressure, measure_time
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
      AND is_valid = TRUE
    ORDER BY measure_time DESC
    LIMIT 5
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )

    rows = parse_mcp_result(result)

    vitals = {
        "respiratory_rate": None,
        "heart_rate": None,
        "temperature": None,
        "systolic": None,
        "diastolic": None
    }

    if rows:
        try:
            rr = rows[0].get("breathe", None)
            vitals["respiratory_rate"] = float(rr) if rr else None
            hr = rows[0].get("heart_rate") or rows[0].get("pulse")
            vitals["heart_rate"] = float(hr) if hr else None
            temp = rows[0].get("temperature")
            vitals["temperature"] = float(temp) if temp else None
            systolic = rows[0].get("systolic_pressure")
            vitals["systolic"] = float(systolic) if systolic else None
            diastolic = rows[0].get("diastolic_pressure")
            vitals["diastolic"] = float(diastolic) if diastolic else None
        except (ValueError, TypeError):
            pass

    return vitals


def assess_symptoms(clinical_text: str) -> dict:
    """Assess symptom severity from clinical text for pneumonitis grading."""
    text = clinical_text.lower()

    symptoms = {
        "asymptomatic": False,
        "symptomatic": False,
        "severe_symptoms": False,
        "life_threatening": False,
        "dyspnea": False,
        "cough": False,
        "dry_cough": False,
        "dyspnea_on_exertion": False,
        "dyspnea_at_rest": False,
        "hypoxemia": False,
        "oxygen_required": False,
        "intubation": False,
        "limiting_instrumental_adl": False,
        "limiting_self_care_adl": False,
        "hospitalized": False
    }

    # Asymptomatic check
    if any(term in text for term in ["asymptomatic", "no symptoms", "no respiratory symptoms"]):
        symptoms["asymptomatic"] = True
        return symptoms

    # Life-threatening / intubation
    if any(term in text for term in ["intubat", "mechanical ventilation", "ventilator",
                                      "life-threatening", "respiratory failure",
                                      "respiratory arrest", "icu"]):
        symptoms["life_threatening"] = True
        symptoms["intubation"] = True
        return symptoms

    # Severe symptoms
    if any(term in text for term in ["dyspnea at rest", "shortness of breath at rest",
                                      "severe dyspnea", "severe shortness of breath",
                                      "respiratory distress"]):
        symptoms["severe_symptoms"] = True
        symptoms["dyspnea_at_rest"] = True

    # Check if patient is on room air (no supplemental oxygen)
    on_room_air = any(term in text for term in ["on room air", "room air", "ra ",
                                                   "without oxygen", "no supplemental oxygen",
                                                   "not on oxygen"])

    # Oxygen requirement - only flag if explicitly requiring supplemental O2
    if not on_room_air:
        if any(term in text for term in ["supplemental o2", "o2 required", "on oxygen",
                                          "requires oxygen", "oxygen therapy", "oxygen supplementation"]):
            symptoms["oxygen_required"] = True
            symptoms["hypoxemia"] = True
        # Also check for low SpO2 with supplemental O2 mention
        if any(term in text for term in ["on o2", "with o2", "o2 by", "nasal cannula",
                                          "non-rebreather", "high-flow", "bilevel",
                                          "venturi", "simple mask"]):
            symptoms["oxygen_required"] = True
            symptoms["hypoxemia"] = True

    # SpO2 value check - only flag hypoxemia for low values
    spo2_match = re.search(r'spo?2\s*(\d+)', text)
    if spo2_match:
        spo2_val = int(spo2_match.group(1))
        if spo2_val < 88:
            symptoms["severe_symptoms"] = True
            symptoms["oxygen_required"] = True
            symptoms["hypoxemia"] = True
        elif spo2_val < 90:
            symptoms["hypoxemia"] = True
            if not on_room_air:
                symptoms["oxygen_required"] = True
        # SpO2 90-94% on room air is mild desaturation but not oxygen-requiring
        # Only flag hypoxemia if NOT on room air and SpO2 <= 94%
        elif spo2_val <= 94 and not on_room_air:
            symptoms["hypoxemia"] = True

    # Symptomatic - dyspnea
    if any(term in text for term in ["dyspnea", "shortness of breath", "sob",
                                      "breathless", "difficulty breathing"]):
        symptoms["dyspnea"] = True
        symptoms["symptomatic"] = True

    if any(term in text for term in ["dyspnea on exertion", "exertional dyspnea",
                                      "shortness of breath on exertion"]):
        symptoms["dyspnea_on_exertion"] = True

    # Cough
    if any(term in text for term in ["cough"]):
        symptoms["cough"] = True
        symptoms["symptomatic"] = True

    if any(term in text for term in ["dry cough"]):
        symptoms["dry_cough"] = True

    # ADL limitation
    if any(term in text for term in ["limiting instrumental adl", "limiting iadl"]):
        symptoms["limiting_instrumental_adl"] = True
    if any(term in text for term in ["limiting self-care adl", "limiting adl",
                                      "unable to perform", "bedbound"]):
        symptoms["limiting_self_care_adl"] = True

    # Hospitalization
    if any(term in text for term in ["hospitaliz", "admitted", "hospital admission"]):
        symptoms["hospitalized"] = True

    # If no specific symptoms found but has respiratory complaints, mark as symptomatic
    if not symptoms["symptomatic"] and not symptoms["asymptomatic"]:
        if any(term in text for term in ["respiratory", "lung", "pneumonitis", "chest"]):
            symptoms["symptomatic"] = True

    return symptoms


def parse_imaging_findings(exam_findings: str, exam_conclusion: str, intact_report: str) -> dict:
    """Parse CT chest imaging findings for pneumonitis grading."""
    text = (exam_findings + " " + exam_conclusion + " " + intact_report).lower()

    imaging = {
        "lobes_involved": None,
        "parenchymal_percentage": None,
        "ground_glass_opacities": False,
        "consolidation": False,
        "pattern_description": "",
        "pneumonitis_indicated": False
    }

    # Check for pneumonitis indication
    if any(term in text for term in ["pneumonitis", "treatment-related", "immune-related",
                                      "drug-induced", "interstitial lung disease"]):
        imaging["pneumonitis_indicated"] = True

    # Parse number of lobes involved
    lobe_patterns = [
        (r'(\d+)\s*lobe', 1),
        (r'one lobe', 1),
        (r'two lobe', 2),
        (r'three lobe', 3),
        (r'four lobe', 4),
        (r'five lobe', 5),
        (r'all lobe', 5),
        (r'bilateral', 2),
        (r'multifocal', 2),
        (r'diffuse', 5),
    ]

    for pattern, default_lobe in lobe_patterns:
        match = re.search(pattern, text)
        if match:
            if pattern == r'(\d+)\s*lobe':
                imaging["lobes_involved"] = int(match.group(1))
            else:
                imaging["lobes_involved"] = default_lobe
            break

    # Parse parenchymal percentage
    pct_patterns = [
        r'(\d+)%\s*(?:of|of the)?\s*lung\s*parenchyma',
        r'(?:involving|affecting)\s*(?:approximately|approx\.?)?\s*(\d+)%',
        r'parenchymal (?:involvement|extent)\s*(?:of|is|:)\s*(\d+)%',
        r'(\d+)%\s*parenchyma',
        r'~(\d+)%',
    ]

    for pattern in pct_patterns:
        match = re.search(pattern, text)
        if match:
            imaging["parenchymal_percentage"] = int(match.group(1))
            break

    # Check for ground-glass opacities
    if any(term in text for term in ["ground-glass", "ground glass", "ggo"]):
        imaging["ground_glass_opacities"] = True
        imaging["pattern_description"] = "Ground-glass opacities"

    # Check for consolidation (with negation handling)
    # Look for negation before consolidation
    consolidation_negated = False
    neg_consolidation = re.search(r'no\s+(?:\w+\s+)?consolidation', text)
    if neg_consolidation:
        consolidation_negated = True
    without_consolidation = re.search(r'without\s+(?:\w+\s+)?consolidation', text)
    if without_consolidation:
        consolidation_negated = True

    if not consolidation_negated and any(term in text for term in ["consolidation", "consolidative"]):
        imaging["consolidation"] = True
        if imaging["pattern_description"]:
            imaging["pattern_description"] += " and consolidation"
        else:
            imaging["pattern_description"] = "Consolidation"

    return imaging


def grade_pneumonitis(symptoms: dict, imaging: dict, vitals: dict) -> dict:
    """
    Grade immune-related pneumonitis based on CTCAE v5.0 / ASCO criteria.

    Parameters:
        symptoms: Dictionary of symptom flags
        imaging: Dictionary of imaging findings
        vitals: Dictionary of vital sign values

    Returns:
        Dictionary with grade, description, and management recommendations
    """
    findings = []
    grade = 1
    description = ""
    management = ""

    # Document findings
    if symptoms.get("asymptomatic"):
        findings.append("Symptom status: Asymptomatic")
    elif symptoms.get("life_threatening"):
        findings.append("Symptom status: Life-threatening respiratory compromise")
    elif symptoms.get("severe_symptoms"):
        findings.append("Symptom status: Severe symptoms")
    elif symptoms.get("symptomatic"):
        findings.append("Symptom status: Symptomatic")
        if symptoms.get("dyspnea_on_exertion"):
            findings.append("  - Dyspnea on exertion present")
        if symptoms.get("dry_cough"):
            findings.append("  - Dry cough present")
        elif symptoms.get("cough"):
            findings.append("  - Cough present")
        if symptoms.get("dyspnea"):
            findings.append("  - Dyspnea/shortness of breath present")

    # Imaging findings
    lobes = imaging.get("lobes_involved")
    pct = imaging.get("parenchymal_percentage")

    if lobes is not None:
        lobe_desc = f"{lobes} lobe(s)"
    else:
        lobe_desc = "unknown number of lobes"
    findings.append(f"Lobe involvement: {lobe_desc}")

    if pct is not None:
        findings.append(f"Parenchymal involvement: ~{pct}%")
    else:
        findings.append("Parenchymal involvement: not specified")

    if imaging.get("ground_glass_opacities"):
        findings.append("Imaging pattern: Ground-glass opacities")
    if imaging.get("consolidation"):
        findings.append("Imaging pattern: Consolidation present")

    if symptoms.get("hypoxemia") or symptoms.get("oxygen_required"):
        findings.append("Hypoxemia/oxygen requirement: Present")

    if vitals.get("respiratory_rate") and vitals["respiratory_rate"] >= 30:
        findings.append(f"Respiratory rate: {vitals['respiratory_rate']}/min (elevated)")

    # Apply grading hierarchy (worst feature determines grade)

    # Grade 4: Life-threatening respiratory compromise; intubation
    if symptoms.get("life_threatening") or symptoms.get("intubation"):
        grade = 4
        description = ("Life-threatening respiratory compromise; urgent intervention "
                      "indicated (intubation)")
        management = ("Permanently discontinue ICPi; IV methylprednisolone 2 mg/kg/day; "
                    "add infliximab 5 mg/kg or mycophenolate mofetil 1g IV BID or IVIG "
                    "for 5 days; ICU care; bronchoscopy with BAL +/- transbronchial biopsy; "
                    "taper corticosteroids over 4-6 weeks")
        return {"grade": grade, "grade_description": description,
                "management": management, "findings": findings}

    # Grade 3: Severe symptoms; hospitalization; all lobes or >50%; oxygen indicated
    # Determine imaging severity
    imaging_severe = False
    if lobes is not None and lobes >= 5:
        imaging_severe = True
    if pct is not None and pct > 50:
        imaging_severe = True

    # Severe clinical status
    clinical_severe = False
    if symptoms.get("severe_symptoms") or symptoms.get("hospitalized"):
        clinical_severe = True
    if symptoms.get("oxygen_required"):
        clinical_severe = True
    if symptoms.get("limiting_self_care_adl"):
        clinical_severe = True
    # SpO2 < 90% indicates severe hypoxemia
    if symptoms.get("hypoxemia") and symptoms.get("severe_symptoms"):
        clinical_severe = True

    if imaging_severe or clinical_severe:
        grade = 3
        description = ("Severe symptoms; hospitalization required; involves all lung "
                      "lobes or >50% of lung parenchyma; limiting self-care ADL; "
                      "oxygen indicated")
        management = ("Permanently discontinue ICPi; IV methylprednisolone 1-2 mg/kg/day; "
                    "if no improvement after 48h, add infliximab 5 mg/kg or "
                    "mycophenolate mofetil 1g IV BID or IVIG; pulmonary and ID consult; "
                    "bronchoscopy with BAL; taper corticosteroids over 4-6 weeks")
        return {"grade": grade, "grade_description": description,
                "management": management, "findings": findings}

    # Grade 2: Symptomatic; >1 lobe or 25-50% parenchyma; limiting instrumental ADL
    imaging_moderate = False
    if lobes is not None and lobes > 1:
        imaging_moderate = True
    if pct is not None and 25 <= pct <= 50:
        imaging_moderate = True
    # If both lobes and percentage available, either criterion suffices
    if lobes is None and pct is None:
        # Default to moderate if symptomatic (conservative approach)
        imaging_moderate = True

    clinical_moderate = False
    if symptoms.get("symptomatic"):
        clinical_moderate = True
    if symptoms.get("limiting_instrumental_adl"):
        clinical_moderate = True
    if symptoms.get("hypoxemia") and not symptoms.get("severe_symptoms"):
        # Mild hypoxemia without severe symptoms still Grade 2
        clinical_moderate = True

    if clinical_moderate and (imaging_moderate or imaging.get("pneumonitis_indicated")):
        grade = 2
        description = ("Symptomatic; involves more than one lobe or 25-50% of lung "
                      "parenchyma; medical intervention indicated; limiting "
                      "instrumental ADL")
        management = ("Hold ICPi until resolution to <=Grade 1; prednisone 1-2 mg/kg/day "
                    "with taper over 4-6 weeks; consider bronchoscopy with BAL; "
                    "consider empirical antibiotics; monitor every 3 days with H&P, "
                    "pulse oximetry, consider CXR; if no improvement in 48-72h, "
                    "treat as Grade 3")
        return {"grade": grade, "grade_description": description,
                "management": management, "findings": findings}

    # Grade 1: Asymptomatic; one lobe or <25% parenchyma
    grade = 1
    description = ("Asymptomatic; confined to one lobe or <25% of lung parenchyma; "
                  "clinical or diagnostic observations only")
    management = ("Hold ICPi if radiologic evidence of pneumonitis progression; "
                "repeat CT in 3-4 weeks; monitor weekly with H&P, pulse oximetry, "
                "optional CXR; may resume ICPi if improved or resolved radiographically; "
                "if no improvement, treat as Grade 2")
    return {"grade": grade, "grade_description": description,
            "management": management, "findings": findings}


async def main(patient_id: str):
    """Main function to grade immune-related pneumonitis for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Step 1: Get admission clinical context
        context = await get_admission_context(patient_id, manager)

        # Step 2: Get CT chest findings
        ct_findings = await get_ct_chest_findings(patient_id, manager)

        # Step 3: Get vital signs
        vitals = await get_vital_signs(patient_id, manager)

        # Step 4: Assess symptoms from clinical text
        clinical_text = " ".join([
            context["chief_complaints"],
            context["present_illness"],
            context["physical_examination"],
            context["accessory_examination"]
        ])
        symptoms = assess_symptoms(clinical_text)

        # Step 5: Parse imaging findings
        imaging = parse_imaging_findings(
            ct_findings["exam_findings"],
            ct_findings["exam_conclusion"],
            ct_findings["intact_exam_report"]
        )

        # Step 6: Grade the pneumonitis
        result = grade_pneumonitis(symptoms, imaging, vitals)

        # Output results
        print("=" * 60)
        print("Immune-Related Pneumonitis Grading (CTCAE v5.0 / ASCO)")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Symptom Assessment:")
        for key, value in symptoms.items():
            if value:
                print(f"  - {key.replace('_', ' ').title()}: PRESENT")
        if not any(symptoms.values()):
            print("  - No respiratory symptoms identified")
        print()
        print("Imaging Findings:")
        if imaging.get("lobes_involved"):
            print(f"  - Lobes involved: {imaging['lobes_involved']}")
        if imaging.get("parenchymal_percentage") is not None:
            print(f"  - Parenchymal involvement: ~{imaging['parenchymal_percentage']}%")
        if imaging.get("ground_glass_opacities"):
            print("  - Pattern: Ground-glass opacities")
        if imaging.get("consolidation"):
            print("  - Pattern: Consolidation")
        if imaging.get("pneumonitis_indicated"):
            print("  - Impression: Consistent with pneumonitis")
        print()
        if vitals.get("respiratory_rate"):
            print(f"Respiratory Rate: {vitals['respiratory_rate']}/min")
        if vitals.get("heart_rate"):
            print(f"Heart Rate: {vitals['heart_rate']} bpm")
        print()
        print(f"Grade: {result['grade']}")
        print(f"Description: {result['grade_description']}")
        print(f"Management: {result['management']}")
        print()
        print("Key Findings:")
        for finding in result["findings"]:
            print(f"  - {finding}")
        print("=" * 60)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Grade immune-related pneumonitis")
    parser.add_argument("--patient_id", type=str, required=True,
                        help="Patient ID in the EHR database")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))