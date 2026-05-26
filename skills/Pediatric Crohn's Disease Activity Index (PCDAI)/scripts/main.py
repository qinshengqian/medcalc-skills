#!/usr/bin/env python3
"""
Pediatric Crohn's Disease Activity Index (PCDAI) Calculator

Calculates PCDAI score for pediatric Crohn's disease patients (≤19 years)
based on history, physical examination, and laboratory data from the EHR.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, date

from mymcp.manager import MCPManager


async def query_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Query all relevant patient data from EHR for PCDAI calculation."""

    # Query patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT p.patient_id, p.gender, p.birth_date,
                   vi.patient_age
            FROM patient_information p
            LEFT JOIN visit_inpatient vi ON p.patient_id = vi.patient_id
            WHERE p.patient_id = '{patient_id}'
            ORDER BY vi.admission_time DESC LIMIT 1
            """
        }
    )
    demographics = json.loads(demo_result) if isinstance(demo_result, str) else demo_result
    if isinstance(demographics, list) and len(demographics) > 0:
        demographics = demographics[0].get("result", demographics[0])
    if isinstance(demographics, str):
        demographics = json.loads(demographics)
    if isinstance(demographics, list) and len(demographics) > 0:
        demographics = demographics[0]

    # Query vital signs (weight, height, stool frequency)
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, measure_time, height, weight,
                   defecate_frequency, temperature
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC LIMIT 20
            """
        }
    )
    vitals = json.loads(vitals_result) if isinstance(vitals_result, str) else vitals_result
    if isinstance(vitals, list) and len(vitals) > 0:
        vitals = vitals[0].get("result", vitals)
    if isinstance(vitals, str):
        vitals = json.loads(vitals)

    # Query laboratory results (Hematocrit, ESR, Albumin)
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, test_item_name, test_result, unit,
                   normal_low, normal_high, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%hematocrit%'
                   OR test_item_name ILIKE '%HCT%'
                   OR test_item_name ILIKE '%ESR%'
                   OR test_item_name ILIKE '%erythrocyte sedimentation%'
                   OR test_item_name ILIKE '%albumin%'
                   OR test_item_name ILIKE '%ALB%')
            ORDER BY report_time DESC LIMIT 20
            """
        }
    )
    labs = json.loads(labs_result) if isinstance(labs_result, str) else labs_result
    if isinstance(labs, list) and len(labs) > 0:
        labs = labs[0].get("result", labs)
    if isinstance(labs, str):
        labs = json.loads(labs)

    # Query examination reports
    exams_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, exam_findings, exam_conclusion,
                   medical_history, exam_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY exam_time DESC LIMIT 5
            """
        }
    )
    exams = json.loads(exams_result) if isinstance(exams_result, str) else exams_result
    if isinstance(exams, list) and len(exams) > 0:
        exams = exams[0].get("result", exams)
    if isinstance(exams, str):
        exams = json.loads(exams)

    # Query diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, main_flag, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC LIMIT 10
            """
        }
    )
    diagnoses = json.loads(diag_result) if isinstance(diag_result, str) else diag_result
    if isinstance(diagnoses, list) and len(diagnoses) > 0:
        diagnoses = diagnoses[0].get("result", diagnoses)
    if isinstance(diagnoses, str):
        diagnoses = json.loads(diagnoses)

    return {
        "demographics": demographics,
        "vitals": vitals,
        "labs": labs,
        "exams": exams,
        "diagnoses": diagnoses
    }


def parse_labs(labs_data) -> dict:
    """Extract hematocrit, ESR, and albumin values from lab results."""
    result = {"hematocrit": None, "esr": None, "albumin": None}

    if isinstance(labs_data, list):
        for lab in labs_data:
            name = lab.get("test_item_name", "").lower()
            val = lab.get("test_result")
            if val is None:
                continue
            try:
                val_float = float(val)
            except (ValueError, TypeError):
                continue

            if "hematocrit" in name or name == "hct":
                result["hematocrit"] = val_float
            elif "sedimentation" in name or name == "esr":
                result["esr"] = val_float
            elif "albumin" in name and "urine" not in name:
                result["albumin"] = val_float

    return result


def parse_vitals(vitals_data) -> dict:
    """Extract weight, height, and stool frequency from vital signs."""
    result = {"weight": None, "height": None, "stool_freq": None}

    if isinstance(vitals_data, list) and len(vitals_data) > 0:
        latest = vitals_data[0]
        try:
            result["weight"] = float(latest.get("weight")) if latest.get("weight") else None
        except (ValueError, TypeError):
            pass
        try:
            result["height"] = float(latest.get("height")) if latest.get("height") else None
        except (ValueError, TypeError):
            pass

        # Parse stool frequency from text
        stool_text = latest.get("defecate_frequency", "")
        if stool_text:
            numbers = re.findall(r'(\d+)', str(stool_text))
            if numbers:
                result["stool_freq"] = int(numbers[0])

    return result


def _is_negated(text: str, term: str, window: int = 6) -> bool:
    """Check if a term is negated in the text by looking for negation words nearby."""
    negation_words = ["no ", "not ", "without ", "denies ", "denied ", "negative for ", "absent ", "absence of "]
    # Find all occurrences of the term
    for match in re.finditer(re.escape(term), text):
        start = max(0, match.start() - window * 5)
        prefix = text[start:match.start()]
        for neg in negation_words:
            if neg in prefix:
                return True
    return False


def parse_exam_findings(exams_data) -> dict:
    """Extract clinical findings from examination reports for PCDAI scoring."""
    result = {
        "abdominal_pain": "None",
        "well_being": "Well",
        "weight_change": "Stable",
        "abdominal_tenderness": False,
        "abdominal_mass": False,
        "guarding": False,
        "perirectal": "None or asymptomatic tags",
        "extraintestinal_count": 0,
        "has_fever": False,
        "has_arthritis": False,
        "has_uveitis": False,
        "has_erythema_nodosum": False,
        "has_pyoderma": False,
    }

    if not isinstance(exams_data, list) or len(exams_data) == 0:
        return result

    # Use the most recent exam
    exam = exams_data[0]
    findings = (exam.get("exam_findings", "") or "").lower()
    history = (exam.get("medical_history", "") or "").lower()
    conclusion = (exam.get("exam_conclusion", "") or "").lower()
    combined = f"{findings} {history} {conclusion}"

    # Abdominal pain - check for severity qualifiers
    if ("moderate" in combined or "severe" in combined) and "pain" in combined:
        result["abdominal_pain"] = "Moderate/Severe"
    elif "mild" in combined and "pain" in combined and not _is_negated(combined, "pain"):
        result["abdominal_pain"] = "Mild"
    elif "pain" in combined and not _is_negated(combined, "pain"):
        result["abdominal_pain"] = "Mild"

    # General well-being
    if "very poor" in combined or "frequent limitation" in combined:
        result["well_being"] = "Very poor"
    elif "below" in combined and ("par" in combined or "baseline" in combined or "well-being" in combined):
        result["well_being"] = "Below par"
    elif "fatigue" in combined or "decreased energy" in combined:
        result["well_being"] = "Below par"

    # Weight change
    if "weight loss" in combined and "10%" in combined:
        result["weight_change"] = "Loss >=10%"
    elif "1" in combined and "9%" in combined and "weight" in combined:
        result["weight_change"] = "Involuntarily stable or 1-9% loss"
    elif "involuntary" in combined and "weight" in combined:
        result["weight_change"] = "Involuntarily stable or 1-9% loss"
    elif "weight loss" in combined and not _is_negated(combined, "weight loss"):
        result["weight_change"] = "Involuntarily stable or 1-9% loss"

    # Abdominal exam - negation-aware
    has_tenderness = "tenderness" in combined and not _is_negated(combined, "tenderness")
    has_guarding = "guarding" in combined and not _is_negated(combined, "guarding")
    has_mass = "mass" in combined and not _is_negated(combined, "mass") and "no palpable mass" not in combined

    if has_tenderness and has_guarding:
        result["abdominal_tenderness"] = True
        result["guarding"] = True
    elif has_tenderness:
        result["abdominal_tenderness"] = True

    if has_mass:
        result["abdominal_mass"] = True

    # Peri-rectal disease - negation-aware, ordered from least to most severe
    if "active fistula" in combined and not _is_negated(combined, "active fistula"):
        result["perirectal"] = "Active fistula/abscess"
    elif "abscess" in combined and not _is_negated(combined, "abscess"):
        result["perirectal"] = "Active fistula/abscess"
    elif "fistula" in combined and not _is_negated(combined, "fistula"):
        result["perirectal"] = "Indolent fistulae"
    elif "skin tags" in combined or "asymptomatic tags" in combined:
        result["perirectal"] = "None or asymptomatic tags"

    # Extraintestinal manifestations - negation-aware
    eim_count = 0
    if ("arthritis" in combined or "arthralgia" in combined or "joint pain" in combined) and not _is_negated(combined, "arthralgia") and not _is_negated(combined, "arthritis") and not _is_negated(combined, "joint pain"):
        result["has_arthritis"] = True
        eim_count += 1
    # Also check for joint tenderness (physical finding of arthritis)
    if "tenderness" in combined and ("knee" in combined or "joint" in combined) and not _is_negated(combined, "tenderness"):
        if not result["has_arthritis"]:
            result["has_arthritis"] = True
            eim_count += 1

    if "uveitis" in combined and not _is_negated(combined, "uveitis"):
        result["has_uveitis"] = True
        eim_count += 1
    if "erythema nodosum" in combined and not _is_negated(combined, "erythema nodosum"):
        result["has_erythema_nodosum"] = True
        eim_count += 1
    if "pyoderma" in combined and not _is_negated(combined, "pyoderma"):
        result["has_pyoderma"] = True
        eim_count += 1
    if "fever" in combined and "38.5" in combined and not _is_negated(combined, "fever"):
        result["has_fever"] = True
        eim_count += 1

    result["extraintestinal_count"] = eim_count

    return result


def parse_diagnoses(diag_data) -> dict:
    """Extract extraintestinal manifestation diagnoses."""
    result = {
        "has_arthritis_diag": False,
        "has_uveitis_diag": False,
        "has_erythema_nodosum_diag": False,
        "has_pyoderma_diag": False,
    }

    if isinstance(diag_data, list):
        for d in diag_data:
            name = (d.get("diagnosis_name", "") or "").lower()
            if "arthralgia" in name or "arthritis" in name:
                result["has_arthritis_diag"] = True
            if "uveitis" in name:
                result["has_uveitis_diag"] = True
            if "erythema nodosum" in name:
                result["has_erythema_nodosum_diag"] = True
            if "pyoderma" in name:
                result["has_pyoderma_diag"] = True

    return result


def calculate_pcdai(
    age: int,
    sex: str,
    abdominal_pain: str,
    stool_freq: int,
    well_being: str,
    weight_change: str,
    height_available: bool,
    height_decrease_channels: int,
    abdominal_tenderness: bool,
    abdominal_mass: bool,
    guarding: bool,
    perirectal: str,
    extraintestinal_count: int,
    hematocrit: float,
    esr: float,
    albumin: float,
) -> dict:
    """
    Calculate PCDAI score based on all clinical parameters.

    Returns dict with total score, breakdown, and severity classification.
    """

    # === HISTORY COMPONENT (max 30) ===
    # Abdominal pain
    if abdominal_pain == "Moderate/Severe":
        pain_score = 10
    elif abdominal_pain == "Mild":
        pain_score = 5
    else:
        pain_score = 0

    # Stools per day
    if stool_freq is not None and stool_freq >= 6:
        stool_score = 10
    elif stool_freq is not None and 2 <= stool_freq <= 5:
        stool_score = 5
    else:
        stool_score = 0

    # General well-being
    if well_being == "Very poor":
        wellbeing_score = 10
    elif well_being == "Below par":
        wellbeing_score = 5
    else:
        wellbeing_score = 0

    history_total = pain_score + stool_score + wellbeing_score

    # === EXAMINATION COMPONENT (max 30) ===
    # Weight
    if weight_change == "Loss >=10%":
        weight_score = 10
    elif "1-9%" in weight_change or "Involuntarily" in weight_change:
        weight_score = 5
    else:
        weight_score = 0

    # Height/growth
    if not height_available:
        height_score = 0  # Default if no data
    elif height_decrease_channels >= 2:
        height_score = 10
    elif height_decrease_channels >= 1:
        height_score = 5
    else:
        height_score = 0

    # Abdomen
    if abdominal_tenderness and guarding:
        abdomen_score = 10
    elif abdominal_tenderness or abdominal_mass:
        abdomen_score = 5
    else:
        abdomen_score = 0

    # Peri-rectal disease
    if "Active" in perirectal or "abscess" in perirectal:
        perirectal_score = 10
    elif "Indolent" in perirectal or "fistula" in perirectal:
        perirectal_score = 5
    else:
        perirectal_score = 0

    # Extra-intestinal manifestations
    if extraintestinal_count >= 2:
        ext_score = 10
    elif extraintestinal_count == 1:
        ext_score = 5
    else:
        ext_score = 0

    exam_total = weight_score + height_score + abdomen_score + perirectal_score + ext_score

    # === LABORATORY COMPONENT (max 15) ===
    # Hematocrit (age- and sex-dependent)
    if sex == "Male" and age <= 10:
        hct_cutoffs = (33, 28)
    elif sex == "Male" and age >= 11:
        hct_cutoffs = (35, 30)
    else:  # Female or unknown, ages 1-18
        hct_cutoffs = (36, 31)

    if hematocrit is not None:
        if hematocrit >= hct_cutoffs[0]:
            hct_score = 0
        elif hematocrit >= hct_cutoffs[1]:
            hct_score = 5
        else:
            hct_score = 10
    else:
        hct_score = 0

    # ESR
    if esr is not None:
        if esr <= 20:
            esr_score = 0
        elif esr <= 49:
            esr_score = 5
        else:
            esr_score = 10
    else:
        esr_score = 0

    # Albumin
    if albumin is not None:
        if albumin >= 3.5:
            alb_score = 0
        elif albumin >= 3.0:
            alb_score = 5
        else:
            alb_score = 10
    else:
        alb_score = 0

    lab_total = hct_score + esr_score + alb_score

    # === TOTAL ===
    total = history_total + exam_total + lab_total

    # Interpretation
    if total <= 10:
        severity = "Inactive disease / Remission"
    elif total <= 30:
        severity = "Mild disease"
    elif total <= 40:
        severity = "Moderate disease"
    else:
        severity = "Severe disease"

    return {
        "pcdai_score": total,
        "severity": severity,
        "breakdown": {
            "history": {
                "abdominal_pain": {"value": abdominal_pain, "score": pain_score},
                "stools_per_day": {"value": stool_freq, "score": stool_score},
                "general_well_being": {"value": well_being, "score": wellbeing_score},
                "subtotal": history_total
            },
            "examination": {
                "weight": {"value": weight_change, "score": weight_score},
                "height": {"value": "No data" if not height_available else f"{height_decrease_channels} channel decrease", "score": height_score},
                "abdomen": {"tenderness": abdominal_tenderness, "mass": abdominal_mass, "guarding": guarding, "score": abdomen_score},
                "perirectal": {"value": perirectal, "score": perirectal_score},
                "extraintestinal": {"count": extraintestinal_count, "score": ext_score},
                "subtotal": exam_total
            },
            "laboratory": {
                "hematocrit": {"value": f"{hematocrit}%" if hematocrit else "N/A", "score": hct_score},
                "esr": {"value": f"{esr} mm/hr" if esr else "N/A", "score": esr_score},
                "albumin": {"value": f"{albumin} g/dL" if albumin else "N/A", "score": alb_score},
                "subtotal": lab_total
            }
        }
    }


async def main():
    parser = argparse.ArgumentParser(description="Calculate PCDAI score")
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    args = parser.parse_args()

    patient_id = args.patient_id

    # Initialize MCP manager
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query all patient data
        data = await query_patient_data(manager, patient_id)

        # Parse demographics
        demo = data.get("demographics", {})
        if isinstance(demo, list) and len(demo) > 0:
            demo = demo[0]
        sex = demo.get("gender", "Female")
        age = demo.get("patient_age", 16)
        if age is None:
            age = 16

        # Parse lab values
        lab_vals = parse_labs(data.get("labs", []))
        hematocrit = lab_vals["hematocrit"]
        esr = lab_vals["esr"]
        albumin = lab_vals["albumin"]

        # Parse vital signs
        vital_vals = parse_vitals(data.get("vitals", []))
        stool_freq = vital_vals["stool_freq"]

        # Parse examination findings
        exam_vals = parse_exam_findings(data.get("exams", []))

        # Parse diagnoses for extraintestinal manifestations
        diag_vals = parse_diagnoses(data.get("diagnoses", []))

        # Merge extraintestinal from exam and diagnoses
        eim_count = exam_vals["extraintestinal_count"]
        if diag_vals["has_arthritis_diag"] and not exam_vals["has_arthritis"]:
            eim_count += 1
        if diag_vals["has_uveitis_diag"] and not exam_vals["has_uveitis"] and eim_count < 4:
            eim_count += 1
        if diag_vals["has_erythema_nodosum_diag"] and not exam_vals["has_erythema_nodosum"] and eim_count < 4:
            eim_count += 1
        if diag_vals["has_pyoderma_diag"] and not exam_vals["has_pyoderma"] and eim_count < 4:
            eim_count += 1

        # Calculate PCDAI
        result = calculate_pcdai(
            age=int(age),
            sex=sex,
            abdominal_pain=exam_vals["abdominal_pain"],
            stool_freq=stool_freq if stool_freq is not None else 3,
            well_being=exam_vals["well_being"],
            weight_change=exam_vals["weight_change"],
            height_available=vital_vals["height"] is not None,
            height_decrease_channels=0,
            abdominal_tenderness=exam_vals["abdominal_tenderness"],
            abdominal_mass=exam_vals["abdominal_mass"],
            guarding=exam_vals["guarding"],
            perirectal=exam_vals["perirectal"],
            extraintestinal_count=eim_count,
            hematocrit=hematocrit,
            esr=esr,
            albumin=albumin,
        )

        # Output result
        print(json.dumps(result, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
