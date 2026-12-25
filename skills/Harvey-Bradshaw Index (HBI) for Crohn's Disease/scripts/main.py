#!/usr/bin/env python3
"""
Harvey-Bradshaw Index (HBI) Calculator for Crohn's Disease

Calculates the HBI score based on clinical data retrieved from the EHR database.

HBI Components:
1. General Well-being (0-4)
2. Abdominal Pain (0-3)
3. Number of Liquid Stools per Day
4. Abdominal Mass (0-3)
5. Complications (sum of present items, each = 1)

Interpretation:
- 0-4: Remission
- 5-7: Mild disease
- 8-16: Moderate disease
- >16: Severe disease
"""

import argparse
import asyncio
import json
import os
import re
import sys
from mymcp.manager import MCPManager


def parse_mcp_result(data) -> list:
    """Parse MCP result: a JSON string like [{"sql_id": 0, "result": [...]}]."""
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(data, list) and len(data) > 0:
        first = data[0]
        if isinstance(first, dict) and "result" in first:
            rows = first["result"]
            if isinstance(rows, list):
                return rows
    return []


def extract_number(text):
    """Extract the first numeric value from a text string."""
    if text is None:
        return None
    match = re.search(r'[\d.]+', str(text))
    if match:
        try:
            return float(match.group())
        except ValueError:
            return None
    return None


async def fetch_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Fetch clinical data for the patient from EHR."""

    # Query vital signs for stool frequency
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, measure_time, defecate_frequency, weight, temperature
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = TRUE
            ORDER BY measure_time DESC
            LIMIT 5
            """
        }
    )

    # Query examination reports for clinical findings (including medical_history)
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, exam_findings, exam_conclusion, medical_history, exam_time
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = TRUE
            ORDER BY exam_time DESC
            LIMIT 5
            """
        }
    )

    # Query admission records for clinical context
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, chief_complaints, present_illness, physical_examination
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY create_time DESC
            LIMIT 5
            """
        }
    )

    # Query laboratory results (Hct, ESR for context)
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = TRUE
            AND (test_item_name ILIKE '%hematocrit%' OR test_item_name ILIKE '%HCT%' OR test_item_name ILIKE '%Hct%'
                 OR test_item_name ILIKE '%ESR%' OR test_item_name ILIKE '%erythrocyte sedimentation%')
            ORDER BY report_time DESC
            LIMIT 5
            """
        }
    )

    return {
        "vitals": vitals_result,
        "exam": exam_result,
        "admission": admission_result,
        "labs": labs_result
    }


def parse_vitals(vitals_data) -> dict:
    """Parse vital signs to extract stool frequency."""
    stool_freq = None
    weight = None
    temperature = None

    rows = parse_mcp_result(vitals_data)
    if rows:
        row = rows[0]  # Most recent

        # Parse stool frequency
        defecate_freq = row.get("defecate_frequency", "")
        if defecate_freq:
            match = re.search(r'(\d+)', str(defecate_freq))
            if match:
                stool_freq = int(match.group(1))

        # Parse weight
        w = row.get("weight")
        if w:
            try:
                weight = float(w)
            except (ValueError, TypeError):
                weight = None

        # Parse temperature
        t = row.get("temperature")
        if t:
            try:
                temperature = float(t)
            except (ValueError, TypeError):
                temperature = None

    return {
        "stool_frequency": stool_freq,
        "weight": weight,
        "temperature": temperature
    }


def parse_exam_findings(exam_data) -> dict:
    """Parse examination report to extract exam findings and medical history text."""
    rows = parse_mcp_result(exam_data)
    if rows:
        return {
            "exam_findings": rows[0].get("exam_findings", "") or "",
            "medical_history": rows[0].get("medical_history", "") or "",
            "exam_conclusion": rows[0].get("exam_conclusion", "") or ""
        }
    return {"exam_findings": "", "medical_history": "", "exam_conclusion": ""}


def parse_admission(admission_data) -> dict:
    """Parse admission records for clinical text."""
    present_illness = ""
    chief_complaints = ""
    physical_examination = ""

    rows = parse_mcp_result(admission_data)
    if rows:
        row = rows[0]
        present_illness = row.get("present_illness", "") or ""
        chief_complaints = row.get("chief_complaints", "") or ""
        physical_examination = row.get("physical_examination", "") or ""

    return {
        "present_illness": present_illness,
        "chief_complaints": chief_complaints,
        "physical_examination": physical_examination
    }


def parse_labs(labs_data) -> dict:
    """Parse laboratory results."""
    results = {}
    rows = parse_mcp_result(labs_data)
    if rows:
        for row in rows:
            name = row.get("test_item_name", "")
            value = row.get("test_result", "")
            unit = row.get("unit", "")
            normal_low = row.get("normal_low", "")
            normal_high = row.get("normal_high", "")
            results[name] = {
                "value": value,
                "unit": unit,
                "normal_low": normal_low,
                "normal_high": normal_high
            }
    return results


def assess_general_wellbeing(clinical_text: str) -> tuple:
    """
    Assess general well-being score (0-4) from clinical notes.
    0 = Very well, 1 = Slightly below par, 2 = Poor, 3 = Very poor, 4 = Terrible
    Returns (score, description)

    Key clinical distinction:
    - "Slightly below par" (score 1): patient feels slightly off but still mostly functional;
      includes phrases like "slightly below", "slightly decreased"
    - "Poor" (score 2): patient feels notably unwell with functional impairment;
      includes "poor", significant fatigue, "below baseline" (implies meaningful decline),
      "decreased energy", "fatigued appearance"
    """
    text = clinical_text.lower()

    # Score 4: Terrible
    if any(kw in text for kw in ["terrible", "moribund"]):
        return (4, "Terrible")

    # Score 3: Very poor
    if any(kw in text for kw in ["very poor", "severely impaired", "extremely fatigued"]):
        return (3, "Very poor")

    # Score 2: Poor - notable functional impairment
    # "below baseline" indicates a meaningful decline from normal, consistent with "Poor"
    # Combined with fatigue or other impairment indicators, this is clearly Poor (not just slightly below)
    if any(kw in text for kw in ["poor well-being", "poor energy", "feeling poor",
                                  "markedly decreased", "significantly impaired",
                                  "below baseline", "below par",
                                  "fatigued appearance", "fatigued", "fatigue",
                                  "decreased energy", "poor",
                                  "well-being below", "energy below",
                                  "dropped below"]):
        # If only "slightly below" indicators without other impairment, score 1
        has_slight_only = any(kw in text for kw in ["slightly below", "slightly decreased", "mildly fatigued"])
        has_poor_indicators = any(kw in text for kw in ["below baseline", "below par", "poor",
                                                         "fatigued appearance", "fatigued", "fatigue",
                                                         "decreased energy", "dropped below",
                                                         "well-being below", "energy below"])
        if has_slight_only and not has_poor_indicators:
            return (1, "Slightly below par")
        return (2, "Poor")

    # Score 1: Slightly below par - only mild indicators
    if any(kw in text for kw in ["slightly below", "slightly decreased", "mildly fatigued"]):
        return (1, "Slightly below par")

    # Score 0: Very well
    return (0, "Very well")


def assess_abdominal_pain(clinical_text: str) -> tuple:
    """
    Assess abdominal pain score (0-3) from clinical notes.
    0 = None, 1 = Mild, 2 = Moderate, 3 = Severe
    Returns (score, description)
    """
    text = clinical_text.lower()

    # Check for severe pain indicators first ("moderate to severe" = severe)
    if any(kw in text for kw in ["severe pain", "moderate to severe", "severe abdominal"]):
        return (3, "Severe")
    elif any(kw in text for kw in ["moderate pain", "moderate abdominal"]):
        return (2, "Moderate")
    elif any(kw in text for kw in ["mild pain", "mild tenderness", "mild abdominal"]):
        return (1, "Mild")
    # Tenderness alone suggests at least mild pain
    elif "tenderness" in text and "no" not in text.split("tenderness")[0][-30:]:
        return (1, "Mild")

    return (0, "None")


def assess_abdominal_mass(clinical_text: str) -> tuple:
    """
    Assess abdominal mass score (0-3) from clinical notes.
    0 = None, 1 = Dubious, 2 = Definite, 3 = Definite and tender
    Returns (score, description)
    """
    text = clinical_text.lower()

    # Check for mass with tenderness
    if "mass" in text and "tender" in text:
        context_before_mass = text.split("mass")[0][-30:]
        if "no" not in context_before_mass:
            return (3, "Definite and tender")

    # Check for definite/palpable mass
    if any(kw in text for kw in ["palpable mass", "definite mass"]):
        context_before = text.split("mass")[0][-30:]
        if "no" not in context_before:
            return (2, "Definite")

    # Check for dubious mass
    if "dubious" in text and "mass" in text:
        return (1, "Dubious")

    # No mass found
    return (0, "None")


def is_negated(text: str, term: str) -> bool:
    """
    Check if a term is negated in the clinical text.
    Handles patterns like:
    - 'no <term>'
    - 'no <X> or <term>' (shared negation via 'or')
    - 'no <X>, <term>' (shared negation via comma)
    - 'without <term>'
    - 'denies <term>'
    """
    text_lower = text.lower()
    term_lower = term.lower()

    if term_lower not in text_lower:
        return False

    # Direct negation: 'no <term>'
    if f"no {term_lower}" in text_lower:
        return True

    # Check for shared negation patterns: 'no <X> or <term>'
    # Find all occurrences of the term and check preceding context
    idx = 0
    while True:
        pos = text_lower.find(term_lower, idx)
        if pos == -1:
            break
        # Get the preceding 60 characters for context
        preceding = text_lower[max(0, pos - 60):pos]
        # Check if 'no' or 'without' appears before this term in the same phrase
        # A phrase typically ends at a period, semicolon, or newline
        phrase_start = max(
            preceding.rfind("."),
            preceding.rfind(";"),
            preceding.rfind("\n"),
            0
        )
        phrase_context = preceding[phrase_start:]
        if "no " in phrase_context or "without " in phrase_context or "denies " in phrase_context:
            return True
        idx = pos + 1

    # Also check 'without <term>'
    if f"without {term_lower}" in text_lower:
        return True

    return False


def assess_complications(clinical_text: str) -> tuple:
    """
    Assess complications score from clinical notes.
    Each present complication = 1 point.
    Returns (score, list_of_complications_found)
    """
    text = clinical_text.lower()
    score = 0
    complications = []

    # Arthralgia/arthritis - broadened detection including proximity-based matching
    arthralgia_keywords = ["arthralgia", "joint pain", "joint tenderness",
                           "knee tenderness", "knee pain", "arthritis",
                           "tenderness at knee", "tenderness at knees"]
    arthralgia_found = any(kw in text for kw in arthralgia_keywords)
    # Also detect joint tenderness via proximity (e.g., "tenderness at knees", "tenderness of knee")
    if not arthralgia_found:
        for joint_name in ["knee", "knees", "ankle", "ankles", "wrist", "wrists",
                           "elbow", "elbows", "hip", "hips", "shoulder", "shoulders"]:
            if joint_name in text and "tenderness" in text:
                joint_idx = text.find(joint_name)
                tend_idx = text.find("tenderness")
                if abs(joint_idx - tend_idx) < 50:
                    arthralgia_found = True
                    break
    if arthralgia_found:
        if not is_negated(text, "arthralgia") and not is_negated(text, "joint pain") and not is_negated(text, "tenderness"):
            score += 1
            complications.append("Arthralgia")

    # Uveitis/eye inflammation
    uveitis_found = False
    if any(kw in text for kw in ["uveitis", "episcleritis"]):
        if not is_negated(text, "uveitis") and not is_negated(text, "episcleritis"):
            uveitis_found = True
    if "scleral injection" in text and not is_negated(text, "scleral injection"):
        uveitis_found = True
    if uveitis_found:
        score += 1
        complications.append("Uveitis/episcleritis")

    # Erythema nodosum
    if "erythema nodosum" in text and not is_negated(text, "erythema nodosum"):
        score += 1
        complications.append("Erythema nodosum")

    # Aphthous ulcers
    if any(kw in text for kw in ["aphthous ulcer", "oral ulcer"]):
        if not is_negated(text, "aphthous ulcer") and not is_negated(text, "oral ulcer"):
            score += 1
            complications.append("Aphthous ulcers")

    # Pyoderma gangrenosum
    if "pyoderma gangrenosum" in text and not is_negated(text, "pyoderma gangrenosum"):
        score += 1
        complications.append("Pyoderma gangrenosum")

    # Anal fissure
    if "fissure" in text and not is_negated(text, "fissure") and not is_negated(text, "active fissure"):
        score += 1
        complications.append("Anal fissure")

    # New fistula
    if "fistula" in text and not is_negated(text, "fistula") and not is_negated(text, "active fistula"):
        score += 1
        complications.append("New fistula")

    # Abscess
    if "abscess" in text and not is_negated(text, "abscess"):
        score += 1
        complications.append("Abscess")

    # Fever requiring treatment
    if any(kw in text for kw in ["fever requiring treatment", "treated fever"]):
        score += 1
        complications.append("Fever requiring treatment")

    return (score, complications)


def interpret_hbi(score: int) -> str:
    """Interpret the HBI score."""
    if score <= 4:
        return "Remission"
    elif score <= 7:
        return "Mild disease"
    elif score <= 16:
        return "Moderate disease"
    else:
        return "Severe disease"


def calculate_hbi(wellbeing_score, wellbeing_desc, pain_score, pain_desc,
                  stool_freq, mass_score, mass_desc, complication_score, complications) -> dict:
    """Calculate the HBI score from components."""
    total = wellbeing_score + pain_score + stool_freq + mass_score + complication_score

    return {
        "hbi_score": total,
        "disease_activity": interpret_hbi(total),
        "component_breakdown": {
            "general_wellbeing": {
                "score": wellbeing_score,
                "description": wellbeing_desc
            },
            "abdominal_pain": {
                "score": pain_score,
                "description": pain_desc
            },
            "liquid_stools_per_day": {
                "score": stool_freq,
                "description": f"{stool_freq} liquid stools/day"
            },
            "abdominal_mass": {
                "score": mass_score,
                "description": mass_desc
            },
            "complications": {
                "score": complication_score,
                "description": f"Complications: {', '.join(complications) if complications else 'None'}"
            }
        }
    }


async def main(patient_id: str):
    """Main function to compute HBI for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Fetch patient data
        data = await fetch_patient_data(patient_id, manager)

        # Parse vitals
        vitals = parse_vitals(data.get("vitals"))
        stool_freq = vitals["stool_frequency"] or 0

        # Parse exam findings (including medical_history)
        exam = parse_exam_findings(data.get("exam"))
        exam_findings = exam["exam_findings"]
        medical_history = exam["medical_history"]
        exam_conclusion = exam["exam_conclusion"]

        # Parse admission data
        admission = parse_admission(data.get("admission"))

        # Parse labs
        labs = parse_labs(data.get("labs"))

        # Combine all clinical text for assessment
        # Include medical_history from examination_report as it contains symptom descriptions
        all_clinical_text = " ".join([
            exam_findings,
            medical_history,
            admission.get("present_illness", ""),
            admission.get("chief_complaints", ""),
            admission.get("physical_examination", "")
        ])

        # If no clinical text from EHR, report error
        if not all_clinical_text.strip():
            print(f"ERROR: No clinical text found for patient {patient_id}")
            print("Cannot calculate HBI without clinical notes.")
            return

        # Calculate each HBI component
        wellbeing_score, wellbeing_desc = assess_general_wellbeing(all_clinical_text)
        pain_score, pain_desc = assess_abdominal_pain(all_clinical_text)
        mass_score, mass_desc = assess_abdominal_mass(all_clinical_text)
        complication_score, complications = assess_complications(all_clinical_text)

        # Calculate total HBI
        result = calculate_hbi(
            wellbeing_score, wellbeing_desc,
            pain_score, pain_desc,
            stool_freq,
            mass_score, mass_desc,
            complication_score, complications
        )

        # Output results
        print("=" * 60)
        print("Harvey-Bradshaw Index (HBI) for Crohn's Disease")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print()
        print("Input Data:")
        print(f"  Stool Frequency:     {vitals['stool_frequency'] or 'N/A'} (from vital signs)")
        print(f"  Weight:              {vitals['weight'] or 'N/A'} kg")
        print(f"  Temperature:         {vitals['temperature'] or 'N/A'} C")
        if labs:
            print("  Laboratory Results:")
            for name, info in labs.items():
                print(f"    {name}: {info['value']} {info['unit']} (ref: {info['normal_low']}-{info['normal_high']})")
        print()
        print("Score Components:")
        for component, details in result["component_breakdown"].items():
            label = component.replace("_", " ").title()
            print(f"  {label:25s}: {details['score']} - {details['description']}")
        print()
        print(f"HBI Score: {result['hbi_score']}")
        print(f"Disease Activity: {result['disease_activity']}")
        print()
        print("Interpretation:")
        print("  0-4: Remission | 5-7: Mild | 8-16: Moderate | >16: Severe")
        if result['hbi_score'] >= 8:
            print("  RECOMMENDATION: Consider treatment escalation for moderate-to-severe disease.")
        elif result['hbi_score'] >= 5:
            print("  RECOMMENDATION: Consider treatment optimization for mild disease activity.")
        else:
            print("  RECOMMENDATION: Disease in remission. Continue current maintenance therapy.")
        print("=" * 60)

        # JSON output
        result["supporting_data"] = {
            "vital_signs": vitals,
            "laboratory_results": labs,
            "exam_findings_summary": exam_findings[:200] if exam_findings else "N/A",
            "medical_history_summary": medical_history[:200] if medical_history else "N/A"
        }
        print("\nJSON_OUTPUT:")
        print(json.dumps(result, indent=2, default=str))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate Harvey-Bradshaw Index (HBI) for Crohn's Disease")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
