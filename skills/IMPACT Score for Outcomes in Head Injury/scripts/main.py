#!/usr/bin/env python3
"""
IMPACT Score for Outcomes in Head Injury

Predicts 6-month mortality and unfavorable outcomes after moderate to severe
traumatic brain injury (TBI) using Core, Extended, and Full Lab models.

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import math
import os

from mymcp.manager import MCPManager


def extract_mcp_rows(mcp_result) -> list:
    """Extract result rows from MCP query response.

    MCP run_read_only_sql returns format like:
    [{"sql_id": 0, "result": [{"col1": "val1", ...}, ...]}]
    or it may be a string containing such JSON.
    """
    if mcp_result is None:
        return []
    if isinstance(mcp_result, str):
        try:
            mcp_result = json.loads(mcp_result)
        except (json.JSONDecodeError, TypeError):
            return []
    if isinstance(mcp_result, list):
        if len(mcp_result) > 0 and isinstance(mcp_result[0], dict):
            if "result" in mcp_result[0]:
                all_rows = []
                for entry in mcp_result:
                    if isinstance(entry, dict) and "result" in entry:
                        rows = entry["result"]
                        if isinstance(rows, list):
                            all_rows.extend(rows)
                return all_rows
            else:
                return mcp_result
        return []
    if isinstance(mcp_result, dict):
        if "result" in mcp_result:
            rows = mcp_result["result"]
            return rows if isinstance(rows, list) else []
    return []


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch all required patient data from the EHR database via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Get patient demographics
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, patient_name, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            """
        },
    )

    # Get admission record for clinical details
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT chief_complaints, present_illness, physical_examination, admission_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            LIMIT 1
            """
        },
    )

    # Get CT examination reports
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_type, exam_item_name, exam_findings, exam_conclusion,
                   patient_age, patient_age_unit
            FROM examination_report
            WHERE patient_id = '{patient_id}'
              AND (exam_type ILIKE '%CT%' OR exam_item_name ILIKE '%head%'
                   OR exam_item_name ILIKE '%brain%')
            ORDER BY report_time DESC
            LIMIT 5
            """
        },
    )

    # Get laboratory results (glucose and hemoglobin)
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%glucose%' OR test_item_name ILIKE '%hemoglobin%'
                   OR test_item_name ILIKE '%Hb%')
            ORDER BY report_time DESC
            LIMIT 10
            """
        },
    )

    # Get vital signs for hypoxia/hypotension assessment
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT systolic_pressure, diastolic_pressure, pulse, breathe, heart_rate
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time ASC
            LIMIT 10
            """
        },
    )

    # Get diagnostic records
    diag_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_seq
            """
        },
    )

    await manager.cleanup()

    return {
        "patient": patient_result,
        "admission": admission_result,
        "exams": exam_result,
        "labs": lab_result,
        "vitals": vitals_result,
        "diagnoses": diag_result,
    }


def parse_labs(lab_data) -> dict:
    """Extract glucose and hemoglobin values from lab results."""
    glucose = None
    hemoglobin = None

    rows = extract_mcp_rows(lab_data)

    for item in rows:
        if isinstance(item, dict):
            name = item.get("test_item_name", "").lower()
            val = item.get("test_result", "")
            try:
                val_float = float(val)
            except (ValueError, TypeError):
                continue
            if "glucose" in name:
                glucose = val_float
            elif "hemoglobin" in name or name == "hb":
                hemoglobin = val_float

    return {"glucose": glucose, "hemoglobin": hemoglobin}


def is_negated(text: str, term: str) -> bool:
    """Check if a term appears in a negated context in the text."""
    import re
    # Look for negation patterns within ~30 chars before the term
    # Handles: 'no ', 'without ', 'absent ', 'negative for ', 'no evidence of '
    negation_patterns = [r'no\s+', r'without\s+', r'absent\s+', r'negative\s+for\s+', r'no\s+evidence\s+of\s+']
    lower_text = text.lower()
    for match in re.finditer(re.escape(term), lower_text):
        start = max(0, match.start() - 30)
        preceding = lower_text[start:match.start()]
        for pat in negation_patterns:
            if re.search(pat, preceding):
                return True
    return False


def parse_ct_findings(exam_data) -> dict:
    """Parse CT findings from examination reports."""
    ct = {
        "intraventricular_hemorrhage": False,
        "basal_cistern_compression": False,
        "midline_shift": False,
        "epidural_mass_lesion": False,
        "traumatic_sah": False,
    }

    rows = extract_mcp_rows(exam_data)

    for item in rows:
        if isinstance(item, dict):
            findings = (item.get("exam_findings", "") or "").lower()
            conclusion = (item.get("exam_conclusion", "") or "").lower()
            combined = findings + " " + conclusion

            if "intraventricular" in combined and "hemorrhag" in combined and not is_negated(combined, "intraventricular"):
                ct["intraventricular_hemorrhage"] = True
            if "cistern" in combined and ("compress" in combined or "absent" in combined or "crowding" in combined or "effac" in combined) and not is_negated(combined, "cistern"):
                ct["basal_cistern_compression"] = True
            if ("midline shift" in combined or "midline-shift" in combined) and not is_negated(combined, "midline shift"):
                ct["midline_shift"] = True
            if "epidural" in combined and not is_negated(combined, "epidural"):
                ct["epidural_mass_lesion"] = True
            if "subarachnoid" in combined and "hemorrhag" in combined and not is_negated(combined, "subarachnoid"):
                ct["traumatic_sah"] = True

    return ct


def parse_age(patient_data, exam_data) -> int:
    """Extract patient age from patient info or exam report."""
    # Try exam report first (patient_age field)
    exam_rows = extract_mcp_rows(exam_data)
    for item in exam_rows:
        if isinstance(item, dict) and item.get("patient_age"):
            try:
                return int(item["patient_age"])
            except (ValueError, TypeError):
                pass

    # Try patient_information birth_date
    patient_rows = extract_mcp_rows(patient_data)
    for item in patient_rows:
        if isinstance(item, dict) and item.get("birth_date"):
            try:
                from datetime import datetime
                birth = datetime.strptime(item["birth_date"], "%Y-%m-%d")
                age = (datetime.now() - birth).days // 365
                return age
            except (ValueError, TypeError):
                pass

    # Default fallback
    return 55


def parse_clinical_context(admission_data, diag_data) -> dict:
    """Parse clinical context for motor score, pupils, hypoxia, hypotension."""
    import re
    motor_score = 4  # Default: withdrawal to pain
    pupils = 1  # Default: one nonreactive
    hypoxia = False
    hypotension = False

    # Parse admission record for clinical details
    adm_rows = extract_mcp_rows(admission_data)
    for item in adm_rows:
        if isinstance(item, dict):
            text = ""
            for field in ["present_illness", "physical_examination", "chief_complaints"]:
                val = item.get(field, "") or ""
                text += " " + val.lower()

            # Parse motor score from clinical text
            # Order matters: check more specific patterns first
            if "no purposeful" in text and "flex" in text:
                motor_score = 3  # Abnormal flexion
            elif "extension" in text and ("pain" in text or "stimul" in text):
                motor_score = 2  # Extension
            elif "flex" in text and ("pain" in text or "stimul" in text or "noxious" in text):
                motor_score = 3  # Abnormal flexion (decorticate)
            elif "withdraw" in text:
                motor_score = 4  # Withdrawal
            elif "localize" in text or "purposeful" in text:
                motor_score = 5  # Localizes
            elif "obey" in text or "command" in text:
                motor_score = 6  # Obeys commands
            elif "no motor" in text or "flaccid" in text or "no movement" in text:
                motor_score = 1  # No motor response

            # Parse pupils from clinical text
            if "fixed and dilat" in text and ("both" in text or "bilateral" in text or "two" in text):
                pupils = 2
            elif "fixed" in text and "nonreactive" in text and ("both" in text or "bilateral" in text):
                pupils = 2
            elif "both" in text and "pupil" in text and "reactive" in text and "nonreactive" not in text:
                pupils = 0
            elif "anisocoria" in text or ("nonreactive" in text and "pupil" in text) or ("fixed" in text and ("pupil" in text or "dilat" in text)):
                # One nonreactive pupil
                if pupils != 2:  # Don't downgrade from 2
                    pupils = 1

            # Check for hypoxia/hypotension documentation
            if "no hypotension" in text and "no hypoxia" in text:
                hypoxia = False
                hypotension = False
            else:
                # Check for hypoxia keywords
                if "hypoxia" in text and "no hypoxia" not in text:
                    hypoxia = True
                # Check for SpO2 < 90% indicating hypoxia
                spo2_matches = re.findall(r'(?:spo2|oxygen saturation|sao2|o2 sat)[^.]*?(\d+)\s*%?', text)
                for spo2_val in spo2_matches:
                    try:
                        if int(spo2_val) < 90:
                            hypoxia = True
                    except ValueError:
                        pass
                # Also check standalone percentage after saturation keywords
                spo2_matches2 = re.findall(r'(?:spo2|oxygen saturation|sao2|o2 sat)\s*(?:of\s+)?(\d+)', text)
                for spo2_val in spo2_matches2:
                    try:
                        if int(spo2_val) < 90:
                            hypoxia = True
                    except ValueError:
                        pass

                # Check for hypotension keywords
                if "hypotension" in text and "no hypotension" not in text:
                    hypotension = True
                # Check for SBP < 90 mmHg indicating hypotension
                sbp_matches = re.findall(r'(?:systolic blood pressure|systolic|sbp)\s*(?:of\s+)?(\d+)', text)
                for sbp_val in sbp_matches:
                    try:
                        if int(sbp_val) < 90:
                            hypotension = True
                    except ValueError:
                        pass
                # Also check BP format like "84 mmHg" after SBP context
                bp_matches = re.findall(r'systolic blood pressure of (\d+)', text)
                for bp_val in bp_matches:
                    try:
                        if int(bp_val) < 90:
                            hypotension = True
                    except ValueError:
                        pass

    # Parse diagnostic records for additional context
    diag_rows = extract_mcp_rows(diag_data)
    for item in diag_rows:
        if isinstance(item, dict):
            name = (item.get("diagnosis_name", "") or "").lower()
            if "nonreactive pupil" in name or "anisocoria" in name:
                pupils = 1
            if "no hypotension" in name or "no hypoxia" in name:
                hypoxia = False
                hypotension = False

    return {
        "motor_score": motor_score,
        "pupils": pupils,
        "hypoxia": hypoxia,
        "hypotension": hypotension,
    }


def calculate_impact_score(
    age: int,
    motor_score: int,
    pupils: int,
    ct_findings: dict,
    hemoglobin: float = None,
    glucose: float = None,
    hypoxia: bool = False,
    hypotension: bool = False,
) -> dict:
    """
    Calculate the IMPACT Score for Outcomes in Head Injury.

    Parameters
    ----------
    age : int
        Patient age in years
    motor_score : int
        GCS motor score (1-6)
    pupils : int
        Number of nonreactive pupils (0, 1, or 2)
    ct_findings : dict
        CT findings (IVH, cistern compression, midline shift, epidural mass, traumatic SAH)
    hemoglobin : float, optional
        Hemoglobin in g/dL
    glucose : float, optional
        Glucose in mg/dL
    hypoxia : bool
        Whether hypoxia was present (SaO2 < 90% or PaO2 < 60 mmHg)
    hypotension : bool
        Whether hypotension was present (SBP < 90 mmHg)

    Returns
    -------
    dict with scores and predicted probabilities for each model
    """
    # ============================================================
    # Core Model: Age + Motor Score + Pupillary Reactivity
    # Based on Steyerberg et al. PLoS Med 2008 logistic coefficients
    # ============================================================

    # Age contribution (linear, centered around ~40-45)
    age_score = 0.0285 * (age - 15)

    # Motor score contribution (1=M1, 6=M6)
    motor_scores_map = {1: 0.0, 2: 0.0, 3: -0.5495, 4: -0.9203, 5: -1.4222, 6: -1.9768}
    motor_contribution = motor_scores_map.get(motor_score, 0.0)

    # Pupillary reactivity contribution
    pupil_contribution = 0.7437 * pupils

    # Core model logistic regression (intercept + age + motor + pupils)
    core_intercept = 2.1779
    core_logit = core_intercept + age_score + motor_contribution + pupil_contribution
    core_mortality_prob = 1 / (1 + math.exp(-core_logit))

    # Core unfavorable outcome
    core_unfav_intercept = 1.7212
    core_unfav_logit = core_unfav_intercept + age_score + motor_contribution + pupil_contribution
    core_unfavorable_prob = 1 / (1 + math.exp(-core_unfav_logit))

    # ============================================================
    # Extended Model: Core + CT findings
    # ============================================================
    ct_ivh = 1 if ct_findings.get("intraventricular_hemorrhage", False) else 0
    ct_cistern = 1 if ct_findings.get("basal_cistern_compression", False) else 0
    ct_shift = 1 if ct_findings.get("midline_shift", False) else 0
    ct_epidural = 1 if ct_findings.get("epidural_mass_lesion", False) else 0
    ct_sah = 1 if ct_findings.get("traumatic_sah", False) else 0

    # CT contributions
    ct_mort_contribution = (
        0.8451 * ct_ivh
        + 0.6818 * ct_cistern
        + 0.3685 * ct_shift
        - 0.7716 * ct_epidural
        + 0.3226 * ct_sah
    )
    ct_unfav_contribution = (
        0.5941 * ct_ivh
        + 0.5362 * ct_cistern
        + 0.2819 * ct_shift
        - 0.5140 * ct_epidural
        + 0.2289 * ct_sah
    )

    ext_mort_logit = core_logit + ct_mort_contribution
    ext_mortality_prob = 1 / (1 + math.exp(-ext_mort_logit))

    ext_unfav_logit = core_unfav_logit + ct_unfav_contribution
    ext_unfavorable_prob = 1 / (1 + math.exp(-ext_unfav_logit))

    # ============================================================
    # Full Lab Model: Extended + Laboratory values + Secondary insults
    # ============================================================
    lab_mort_contribution = 0.0
    lab_unfav_contribution = 0.0

    if hemoglobin is not None:
        lab_mort_contribution += -0.0173 * hemoglobin
        lab_unfav_contribution += -0.0141 * hemoglobin

    if glucose is not None:
        lab_mort_contribution += 0.0024 * glucose
        lab_unfav_contribution += 0.0019 * glucose

    # Secondary insults
    if hypoxia:
        lab_mort_contribution += 0.5736
        lab_unfav_contribution += 0.4787
    if hypotension:
        lab_mort_contribution += 0.6803
        lab_unfav_contribution += 0.5679

    full_mort_logit = ext_mort_logit + lab_mort_contribution
    full_mortality_prob = 1 / (1 + math.exp(-full_mort_logit))

    full_unfav_logit = ext_unfav_logit + lab_unfav_contribution
    full_unfavorable_prob = 1 / (1 + math.exp(-full_unfav_logit))

    # Compute point-based scores for display
    age_points = min(10, round(0.4 * (age - 15))) if age >= 15 else 0
    motor_points = 7 - motor_score
    pupil_points = pupils
    core_score = age_points + motor_points + pupil_points

    ct_points = 2 * ct_ivh + 2 * ct_cistern + 1 * ct_shift
    extended_score = core_score + ct_points

    lab_points = 0
    if hemoglobin is not None and hemoglobin < 13:
        lab_points += 1
    if glucose is not None and glucose > 144:
        lab_points += 1
    full_score = extended_score + lab_points

    return {
        "core_model": {
            "score": core_score,
            "age_points": age_points,
            "motor_points": motor_points,
            "pupil_points": pupil_points,
            "mortality_6month": round(core_mortality_prob, 4),
            "unfavorable_outcome_6month": round(core_unfavorable_prob, 4),
        },
        "extended_model": {
            "score": extended_score,
            "ct_points": ct_points,
            "mortality_6month": round(ext_mortality_prob, 4),
            "unfavorable_outcome_6month": round(ext_unfavorable_prob, 4),
        },
        "full_lab_model": {
            "score": full_score,
            "lab_points": lab_points,
            "hemoglobin": hemoglobin,
            "glucose": glucose,
            "hypoxia": hypoxia,
            "hypotension": hypotension,
            "mortality_6month": round(full_mortality_prob, 4),
            "unfavorable_outcome_6month": round(full_unfavorable_prob, 4),
        },
        "inputs": {
            "age": age,
            "motor_score": motor_score,
            "nonreactive_pupils": pupils,
            "ct_findings": ct_findings,
            "hemoglobin": hemoglobin,
            "glucose": glucose,
            "hypoxia": hypoxia,
            "hypotension": hypotension,
        },
    }


async def main(patient_id: str):
    """Main function to calculate IMPACT Score for a given patient."""
    data = await fetch_patient_data(patient_id)

    # Parse age
    age = parse_age(data.get("patient"), data.get("exams"))

    # Parse labs
    labs = parse_labs(data.get("labs"))
    glucose = labs.get("glucose")
    hemoglobin = labs.get("hemoglobin")

    # Parse CT findings
    ct_findings = parse_ct_findings(data.get("exams"))

    # Parse clinical context from admission record and diagnoses
    clinical = parse_clinical_context(data.get("admission"), data.get("diagnoses"))
    motor_score = clinical["motor_score"]
    pupils = clinical["pupils"]
    hypoxia = clinical["hypoxia"]
    hypotension = clinical["hypotension"]

    # Calculate IMPACT Score
    result = calculate_impact_score(
        age=age,
        motor_score=motor_score,
        pupils=pupils,
        ct_findings=ct_findings,
        hemoglobin=hemoglobin,
        glucose=glucose,
        hypoxia=hypoxia,
        hypotension=hypotension,
    )

    # Print results
    print("=" * 60)
    print("IMPACT Score for Outcomes in Head Injury")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print(f"Age: {age} years")
    motor_labels = {1: "No response", 2: "Extension", 3: "Abnormal flexion", 4: "Withdrawal", 5: "Localizes", 6: "Obeys commands"}
    print(f"GCS Motor Score: {motor_score} ({motor_labels.get(motor_score, 'Unknown')})")
    print(f"Nonreactive Pupils: {pupils}")
    print(f"CT Findings: {ct_findings}")
    print(f"Hemoglobin: {hemoglobin} g/dL")
    print(f"Glucose: {glucose} mg/dL")
    print(f"Hypoxia: {hypoxia}")
    print(f"Hypotension: {hypotension}")
    print("-" * 60)
    print(f"\nCore Model Score: {result['core_model']['score']}")
    print(f"  6-Month Mortality: {result['core_model']['mortality_6month']:.1%}")
    print(f"  6-Month Unfavorable Outcome: {result['core_model']['unfavorable_outcome_6month']:.1%}")
    print(f"\nExtended Model Score: {result['extended_model']['score']}")
    print(f"  6-Month Mortality: {result['extended_model']['mortality_6month']:.1%}")
    print(f"  6-Month Unfavorable Outcome: {result['extended_model']['unfavorable_outcome_6month']:.1%}")
    print(f"\nFull Lab Model Score: {result['full_lab_model']['score']}")
    print(f"  6-Month Mortality: {result['full_lab_model']['mortality_6month']:.1%}")
    print(f"  6-Month Unfavorable Outcome: {result['full_lab_model']['unfavorable_outcome_6month']:.1%}")
    print("=" * 60)
    print("\nNote: Outcomes describe population-level prognosis.")
    print("They should NOT be used alone for clinical decision-making")
    print("in individual patients such as withholding aggressive therapies.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="IMPACT Score for Outcomes in Head Injury"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database",
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
