#!/usr/bin/env python3
"""
Vancouver Chest Pain Rule Calculator

Identifies chest pain patients who are at low risk for major adverse cardiac
events (MACE) and safe for early discharge from the emergency department.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager

# ---------------------------------------------------------------------------
# SQL queries
# ---------------------------------------------------------------------------

SQL_PATIENT_INFO = """
SELECT p.patient_id, p.gender, p.birth_date
FROM patient_information p
WHERE p.patient_id = %s;
"""

SQL_EXAMS = """
SELECT e.patient_id, e.visit_id, e.report_id, e.exam_type, e.exam_item_name,
       e.exam_findings, e.exam_conclusion, e.exam_time, e.report_time,
       e.medical_history, e.patient_age, e.patient_age_unit, e.exam_abnormal_flag
FROM examination_report e
WHERE e.patient_id = %s
ORDER BY e.exam_time ASC;
"""

SQL_LABS = """
SELECT l.patient_id, l.visit_id, l.report_id, l.report_item_id,
       l.test_item_name, l.test_result, l.unit, l.normal_low, l.normal_high,
       l.reference_range, l.abnormal_flag, l.critical_flag, l.report_time, l.comment
FROM laboratory_result l
WHERE l.patient_id = %s
ORDER BY l.report_time ASC;
"""

SQL_DIAGNOSES = """
SELECT d.patient_id, d.visit_id, d.diagnosis_name, d.diagnosis_code,
       d.diagnosis_class_name, d.diagnosis_source, d.main_flag, d.diagnosis_time
FROM diagnostic_record d
WHERE d.patient_id = %s
ORDER BY d.diagnosis_time ASC;
"""


# ---------------------------------------------------------------------------
# Data retrieval helpers
# ---------------------------------------------------------------------------

async def execute_sql(manager: MCPManager, query: str, patient_id: str) -> list:
    """Execute a read-only SQL query via MCP and return the rows."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query.replace("%s", f"'{patient_id}'")},
    )
    # The MCP tool returns a JSON string; parse it
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    # Extract rows from the result structure
    if isinstance(parsed, list) and len(parsed) > 0:
        if isinstance(parsed[0], dict) and "result" in parsed[0]:
            rows = parsed[0]["result"]
        else:
            rows = parsed
    else:
        rows = parsed if isinstance(parsed, list) else []
    return rows


# ---------------------------------------------------------------------------
# Vancouver Chest Pain Rule logic
# ---------------------------------------------------------------------------

def assess_ecg_abnormal(exam_rows: list) -> dict:
    """
    Determine if ANY ECG shows abnormal findings per Vancouver Rule criteria:
    ST elevation, ST depression >0.5mm, Q waves, LVH, paced rhythm, or LBBB.
    We assess the initial (earliest) ECG primarily, but flag any abnormal ECG.
    """
    ecg_reports = []
    for row in exam_rows:
        if isinstance(row, dict):
            exam_type = str(row.get("exam_type", "")).lower()
            exam_item = str(row.get("exam_item_name", "")).lower()
            if "ecg" in exam_type or "electrocardiogram" in exam_type or "ecg" in exam_item or "ekg" in exam_item:
                ecg_reports.append(row)

    if not ecg_reports:
        return {"ecg_available": False, "ecg_abnormal": None, "detail": "No ECG reports found"}

    # Sort by exam_time to get the initial ECG first
    ecg_reports.sort(key=lambda r: str(r.get("exam_time", "")))

    # Check the initial ECG findings
    initial_ecg = ecg_reports[0]
    findings = str(initial_ecg.get("exam_findings", "")).lower()
    conclusion = str(initial_ecg.get("exam_conclusion", "")).lower()
    combined_text = findings + " " + conclusion

    abnormal_keywords = [
        "st elevation",
        "st depression",
        "q waves",
        "q wave",
        "pathologic q",
        "lvh",
        "left ventricular hypertrophy",
        "paced rhythm",
        "paced",
        "lbbb",
        "left bundle branch block",
        "left bundle-branch block",
    ]

    abnormal_found = False
    matched_keywords = []
    for kw in abnormal_keywords:
        if kw in combined_text:
            abnormal_found = True
            matched_keywords.append(kw)

    # Also check all ECGs for any abnormal findings
    any_abnormal = False
    all_matched = []
    for ecg in ecg_reports:
        f = str(ecg.get("exam_findings", "")).lower()
        c = str(ecg.get("exam_conclusion", "")).lower()
        text = f + " " + c
        for kw in abnormal_keywords:
            if kw in text and kw not in all_matched:
                any_abnormal = True
                all_matched.append(kw)

    return {
        "ecg_available": True,
        "num_ecg_reports": len(ecg_reports),
        "initial_ecg_abnormal": abnormal_found,
        "initial_ecg_matched": matched_keywords,
        "any_ecg_abnormal": any_abnormal,
        "any_ecg_matched": all_matched,
        "ecg_abnormal": any_abnormal,  # Per rule: any ECG with these findings
        "detail": f"Initial ECG findings: {findings[:200]}",
    }


def assess_troponin_2h(lab_rows: list) -> dict:
    """
    Determine if the 2-hour troponin is positive (above the 99th percentile
    upper reference limit). Looks for high-sensitivity troponin T or I results.
    """
    troponin_results = []
    for row in lab_rows:
        if isinstance(row, dict):
            test_name = str(row.get("test_item_name", "")).lower()
            if "troponin" in test_name:
                troponin_results.append(row)

    if not troponin_results:
        return {"troponin_available": False, "troponin_positive_2h": None, "detail": "No troponin results found"}

    # Sort by report_time
    troponin_results.sort(key=lambda r: str(r.get("report_time", "")))

    initial_troponin = troponin_results[0] if len(troponin_results) >= 1 else None
    second_troponin = troponin_results[1] if len(troponin_results) >= 2 else None

    # Try to identify the 2-hour troponin
    troponin_2h = None
    troponin_2h_positive = None

    # Check for explicit "2-hour" comment
    for t in troponin_results:
        comment = str(t.get("comment", "")).lower()
        if "2-hour" in comment or "2 hour" in comment or "repeat" in comment:
            troponin_2h = t
            break

    # If no explicit 2-hour comment, use the second troponin result
    if troponin_2h is None and second_troponin is not None:
        troponin_2h = second_troponin

    if troponin_2h is not None:
        try:
            result_value = float(str(troponin_2h.get("test_result", "0")).strip())
        except (ValueError, TypeError):
            result_value = None

        normal_high = troponin_2h.get("normal_high")
        if normal_high is not None:
            try:
                upper_limit = float(normal_high)
            except (ValueError, TypeError):
                upper_limit = 19.0  # Default hs-TnT 99th percentile
        else:
            upper_limit = 19.0

        if result_value is not None:
            troponin_2h_positive = result_value > upper_limit

    # Also assess initial troponin
    initial_positive = None
    initial_value = None
    if initial_troponin is not None:
        try:
            initial_value = float(str(initial_troponin.get("test_result", "0")).strip())
            nh = initial_troponin.get("normal_high")
            if nh is not None:
                try:
                    ul = float(nh)
                except (ValueError, TypeError):
                    ul = 19.0
            else:
                ul = 19.0
            initial_positive = initial_value > ul
        except (ValueError, TypeError):
            pass

    return {
        "troponin_available": True,
        "num_troponin_results": len(troponin_results),
        "initial_troponin_value": initial_value,
        "initial_troponin_positive": initial_positive,
        "troponin_2h_value": float(troponin_2h.get("test_result", 0)) if troponin_2h else None,
        "troponin_positive_2h": troponin_2h_positive,
        "upper_reference_limit": 19.0,
        "detail": f"2-hour troponin: {troponin_2h.get('test_result', 'N/A') if troponin_2h else 'N/A'} ng/L",
    }


def assess_prior_acs_nitrate(diagnosis_rows: list, exam_rows: list) -> dict:
    """
    Determine if the patient has a history of prior ACS (MI, unstable angina)
    or nitrate use. Check diagnostic records and medical history in exam reports.
    """
    prior_acs = False
    nitrate_use = False
    acs_evidence = []

    # Check diagnostic records for prior ACS
    acs_keywords = [
        "myocardial infarction",
        "acute coronary",
        "unstable angina",
        "prior mi",
        "previous mi",
        "history of mi",
        "nstemi",
        "stemi",
        "st-elevation myocardial",
        "st elevation myocardial",
    ]

    for row in diagnosis_rows:
        if isinstance(row, dict):
            diag_name = str(row.get("diagnosis_name", "")).lower()
            diag_source = str(row.get("diagnosis_source", "")).lower()
            diag_class = str(row.get("diagnosis_class_name", "")).lower()
            # Only consider history/comorbidity diagnoses, not the current admission dx
            if diag_source in ["history", "comorbidity"] or diag_class in ["comorbidity", "past medical history"]:
                for kw in acs_keywords:
                    if kw in diag_name:
                        prior_acs = True
                        acs_evidence.append(f"Diagnosis: {row.get('diagnosis_name', '')}")

    # Check medical history in exam reports for prior ACS or nitrate use
    for row in exam_rows:
        if isinstance(row, dict):
            med_hist = str(row.get("medical_history", "")).lower()
            for kw in acs_keywords:
                if kw in med_hist and not prior_acs:
                    prior_acs = True
                    acs_evidence.append(f"Medical history mentions: {kw}")
            if "nitrate" in med_hist or "nitroglycerin" in med_hist or "ntg" in med_hist:
                nitrate_use = True
                acs_evidence.append("Medical history mentions nitrate use")

    return {
        "prior_acs": prior_acs,
        "nitrate_use": nitrate_use,
        "prior_acs_or_nitrate": prior_acs or nitrate_use,
        "evidence": acs_evidence if acs_evidence else ["No prior ACS or nitrate use documented"],
    }


def assess_age(exam_rows: list, patient_rows: list) -> dict:
    """
    Determine patient age. Check examination_report patient_age first,
    then fall back to patient_information birth_date.
    """
    age = None

    # Try exam reports for age
    for row in exam_rows:
        if isinstance(row, dict):
            pa = row.get("patient_age")
            pau = str(row.get("patient_age_unit", "")).lower()
            if pa is not None:
                if "year" in pau or pau == "":
                    age = int(pa)
                    break

    # Fall back to birth_date
    if age is None:
        for row in patient_rows:
            if isinstance(row, dict):
                bd = row.get("birth_date")
                if bd is not None:
                    try:
                        if isinstance(bd, str):
                            birth = datetime.strptime(bd, "%Y-%m-%d")
                        else:
                            birth = bd
                        age = (datetime.now() - birth).days // 365
                    except (ValueError, TypeError):
                        pass

    return {
        "age": age,
        "age_50_or_above": age >= 50 if age is not None else None,
        "detail": f"Patient age: {age} years" if age is not None else "Age not available",
    }


def assess_pain_characteristics(exam_rows: list) -> dict:
    """
    Assess pain reproducibility on palpation and pain radiation to neck,
    jaw, or left arm. These may not be explicitly documented in all records.
    """
    pain_reproducible = None
    pain_radiates = None
    evidence = []

    for row in exam_rows:
        if isinstance(row, dict):
            findings = str(row.get("exam_findings", "")).lower()
            conclusion = str(row.get("exam_conclusion", "")).lower()
            med_hist = str(row.get("medical_history", "")).lower()
            intact_report = str(row.get("intact_exam_report", "")).lower() if row.get("intact_exam_report") else ""
            combined = findings + " " + conclusion + " " + med_hist + " " + intact_report

            # Check for reproducibility on palpation
            if "reproduced by palpation" in combined or "reproducible" in combined or "palpation reproduces" in combined:
                pain_reproducible = True
                evidence.append("Pain reproducible on palpation documented")
            elif "not reproducible" in combined or "non-reproducible" in combined or "no reproduction" in combined:
                pain_reproducible = False
                evidence.append("Pain NOT reproducible on palpation documented")

            # Check for radiation to neck, jaw, or left arm
            radiation_keywords = ["radiates to neck", "radiation to neck", "radiates to jaw",
                                  "radiation to jaw", "radiates to left arm", "radiation to left arm",
                                  "radiating to neck", "radiating to jaw", "radiating to left arm"]
            for rk in radiation_keywords:
                if rk in combined:
                    pain_radiates = True
                    evidence.append(f"Pain radiation documented: {rk}")
                    break

            # Check for explicit no radiation
            if "no radiation" in combined or "does not radiate" in combined or "non-radiating" in combined:
                pain_radiates = False
                evidence.append("No pain radiation documented")

    return {
        "pain_reproducible": pain_reproducible,
        "pain_radiates_to_neck_jaw_left_arm": pain_radiates,
        "evidence": evidence if evidence else ["Pain characteristics not explicitly documented"],
    }


def calculate_vancouver_rule(
    ecg_result: dict,
    troponin_result: dict,
    acs_result: dict,
    age_result: dict,
    pain_result: dict,
) -> dict:
    """
    Apply the Vancouver Chest Pain Rule algorithm.

    Step 1: Exclusion criteria (must ALL be absent for low-risk pathway):
      - Abnormal ECG (ST elevation, ST depression >0.5mm, Q waves, LVH, paced, LBBB)
      - Positive troponin at 2 hours
      - Prior ACS or nitrate use

    Step 2: If all Step 1 criteria are negative:
      - Pain reproducible on palpation → LOW RISK

    Step 3: If pain NOT reproducible:
      - Age <50 AND pain does NOT radiate → LOW RISK
      - Otherwise → NOT LOW RISK
    """
    ecg_abnormal = ecg_result.get("ecg_abnormal")
    troponin_positive = troponin_result.get("troponin_positive_2h")
    prior_acs_nitrate = acs_result.get("prior_acs_or_nitrate")
    pain_reproducible = pain_result.get("pain_reproducible")
    pain_radiates = pain_result.get("pain_radiates_to_neck_jaw_left_arm")
    age_50_plus = age_result.get("age_50_or_above")
    age = age_result.get("age")

    # Step 1: Check exclusion criteria
    step1_fail = False
    step1_reasons = []

    if ecg_abnormal is True:
        step1_fail = True
        step1_reasons.append("Abnormal initial ECG (ST elevation, ST depression, Q waves, LVH, paced, or LBBB)")
    if troponin_positive is True:
        step1_fail = True
        step1_reasons.append("Positive 2-hour troponin (above 99th percentile URL)")
    if prior_acs_nitrate is True:
        step1_fail = True
        step1_reasons.append("Prior ACS or nitrate use")

    # Determine low risk
    low_risk = False
    disposition = ""
    pathway = ""

    if step1_fail:
        low_risk = False
        pathway = "Step 1 exclusion criteria met"
        disposition = ("Patient does NOT qualify for early discharge. "
                      "Manage per usual chest pain protocols (consider aspirin, "
                      "nitroglycerin, serial EKGs, and biomarkers).")
    else:
        # Step 2: Check pain reproducibility
        if pain_reproducible is True:
            low_risk = True
            pathway = "Step 2: Pain reproducible on palpation"
            disposition = ("Patient is LOW RISK and may be considered for early discharge "
                          "from the ED without further provocative testing.")
        elif pain_reproducible is False:
            # Step 3: Check age and radiation
            if age is not None and age < 50 and pain_radiates is False:
                low_risk = True
                pathway = "Step 3: Age <50 and no radiation to neck/jaw/left arm"
                disposition = ("Patient is LOW RISK and may be considered for early discharge "
                              "from the ED without further provocative testing.")
            else:
                low_risk = False
                pathway = "Step 3: Does not meet low-risk criteria"
                reasons = []
                if age is not None and age >= 50:
                    reasons.append(f"Age {age} >= 50")
                if pain_radiates is True:
                    reasons.append("Pain radiates to neck, jaw, or left arm")
                if pain_radiates is None:
                    reasons.append("Pain radiation status unknown (cannot confirm low risk)")
                disposition = ("Patient does NOT qualify for early discharge. "
                              f"Reasons: {'; '.join(reasons)}")
        else:
            # Pain reproducibility unknown
            low_risk = False
            pathway = "Cannot determine: Pain reproducibility unknown"
            disposition = ("Cannot fully assess Vancouver Rule: Pain reproducibility "
                          "not documented. Patient should NOT be discharged based "
                          "on this rule alone.")

    return {
        "low_risk": low_risk,
        "pathway": pathway,
        "disposition": disposition,
        "step1_exclusion_fail": step1_fail,
        "step1_exclusion_reasons": step1_reasons if step1_fail else ["None - all Step 1 criteria negative"],
        "ecg_abnormal": ecg_abnormal,
        "troponin_positive_2h": troponin_positive,
        "prior_acs_or_nitrate": prior_acs_nitrate,
        "age_50_or_above": age_50_plus,
        "pain_reproducible": pain_reproducible,
        "pain_radiates": pain_radiates,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main_async(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Retrieve data from EHR
        patient_rows = await execute_sql(manager, SQL_PATIENT_INFO, patient_id)
        exam_rows = await execute_sql(manager, SQL_EXAMS, patient_id)
        lab_rows = await execute_sql(manager, SQL_LABS, patient_id)
        diagnosis_rows = await execute_sql(manager, SQL_DIAGNOSES, patient_id)

        # Assess each component
        ecg_result = assess_ecg_abnormal(exam_rows)
        troponin_result = assess_troponin_2h(lab_rows)
        acs_result = assess_prior_acs_nitrate(diagnosis_rows, exam_rows)
        age_result = assess_age(exam_rows, patient_rows)
        pain_result = assess_pain_characteristics(exam_rows)

        # Calculate Vancouver Chest Pain Rule
        result = calculate_vancouver_rule(
            ecg_result, troponin_result, acs_result, age_result, pain_result
        )

        # Compile full output
        output = {
            "calculator": "Vancouver Chest Pain Rule",
            "patient_id": patient_id,
            "timestamp": datetime.now().isoformat(),
            "components": {
                "ecg_assessment": ecg_result,
                "troponin_assessment": troponin_result,
                "prior_acs_nitrate_assessment": acs_result,
                "age_assessment": age_result,
                "pain_characteristics": pain_result,
            },
            "result": result,
        }

        # Print results
        print("=" * 70)
        print("VANCOUVER CHEST PAIN RULE")
        print("=" * 70)
        print(f"Patient ID: {patient_id}")
        print()

        print("--- Step 1: Exclusion Criteria ---")
        print(f"  Abnormal ECG:              {ecg_result.get('ecg_abnormal')}")
        if ecg_result.get('any_ecg_matched'):
            print(f"    Matched findings:        {ecg_result.get('any_ecg_matched')}")
        print(f"  Positive 2-hour troponin:  {troponin_result.get('troponin_positive_2h')}")
        if troponin_result.get('troponin_2h_value') is not None:
            print(f"    2-hour troponin value:   {troponin_result.get('troponin_2h_value')} ng/L")
            print(f"    Upper reference limit:   {troponin_result.get('upper_reference_limit')} ng/L")
        print(f"  Prior ACS or nitrate use:  {acs_result.get('prior_acs_or_nitrate')}")
        print()

        print("--- Step 2/3: Additional Criteria (if Step 1 passed) ---")
        print(f"  Age:                       {age_result.get('age')} years (>=50: {age_result.get('age_50_or_above')})")
        print(f"  Pain reproducible:         {pain_result.get('pain_reproducible')}")
        print(f"  Pain radiates to neck/jaw/arm: {pain_result.get('pain_radiates_to_neck_jaw_left_arm')}")
        print()

        print("=" * 70)
        print(f"RESULT: {'LOW RISK - Candidate for early discharge' if result['low_risk'] else 'NOT LOW RISK - Does not qualify for early discharge'}")
        print(f"Pathway: {result['pathway']}")
        print(f"Disposition: {result['disposition']}")
        print("=" * 70)

        # Also output as JSON for programmatic use
        print()
        print("JSON_OUTPUT:")
        print(json.dumps(output, indent=2, default=str))

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Vancouver Chest Pain Rule Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database",
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
