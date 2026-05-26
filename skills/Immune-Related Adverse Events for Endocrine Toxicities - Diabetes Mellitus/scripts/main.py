#!/usr/bin/env python3
"""
Immune-Related Adverse Events for Endocrine Toxicities - Diabetes Mellitus
Grades severity of hyperglycemia secondary to immune checkpoint inhibitor therapy.

Grading Criteria (CTCAE v5 / ASCO irAE guidelines):
  Grade 1: Asymptomatic or mild symptoms; fasting glucose >160 mg/dL; no ketosis, no T1DM evidence
  Grade 2: Moderate symptoms, able to perform ADLs, fasting glucose >160-250 mg/dL; OR ketosis or T1DM evidence at any glucose
  Grade 3: Severe symptoms, medically significant, unable to perform ADLs; fasting glucose >250-500 mg/dL
  Grade 4: Severe symptoms, life-threatening; fasting glucose >500 mg/dL
"""

import argparse
import asyncio
import json
import os
import sys

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result):
    """Parse MCP execution result into a list of row dicts."""
    if raw_result is None:
        return []

    parsed = raw_result

    if isinstance(parsed, str):
        try:
            parsed = json.loads(parsed)
        except (json.JSONDecodeError, TypeError):
            return []

    if isinstance(parsed, dict) and "result" in parsed:
        inner = parsed["result"]
        if isinstance(inner, str):
            try:
                parsed = json.loads(inner)
            except (json.JSONDecodeError, TypeError):
                return []
        else:
            parsed = inner

    def flatten_rows(obj):
        if isinstance(obj, list):
            all_rows = []
            for item in obj:
                if isinstance(item, dict) and "result" in item:
                    inner_result = item["result"]
                    if isinstance(inner_result, list):
                        all_rows.extend(flatten_rows(inner_result))
                    else:
                        all_rows.append(item)
                else:
                    all_rows.append(item)
            return all_rows
        return [obj] if isinstance(obj, dict) else []

    if isinstance(parsed, list):
        return flatten_rows(parsed)
    return []


def determine_t1dm_evidence(labs: dict) -> bool:
    """Determine if there is laboratory evidence of type 1 diabetes mellitus."""
    # Check for positive autoantibodies
    gad65 = labs.get('gad65_antibody', '')
    if isinstance(gad65, str) and gad65.lower() not in ('negative', 'neg', 'normal', ''):
        return True

    islet = labs.get('islet_cell_antibody', '')
    if isinstance(islet, str) and islet.lower() not in ('negative', 'neg', 'normal', ''):
        return True

    insulin_ab = labs.get('insulin_antibody', '')
    if isinstance(insulin_ab, str) and insulin_ab.lower() not in ('negative', 'neg', 'normal', ''):
        return True

    # Check for low C-peptide suggesting insulin deficiency
    c_peptide = labs.get('c_peptide')
    c_peptide_low = labs.get('c_peptide_normal_low')
    if c_peptide is not None and c_peptide_low is not None and c_peptide < c_peptide_low:
        return True
    if c_peptide is not None and c_peptide < 0.8:
        return True

    return False


def determine_ketosis(labs: dict) -> bool:
    """Determine if ketosis is present."""
    ketones = labs.get('urine_ketones', '')
    if isinstance(ketones, str):
        k_lower = ketones.lower().strip()
        if k_lower in ('negative', 'neg', 'none', 'trace', ''):
            return False
        # Any positive result (1+, 2+, 3+, 4+, small, moderate, large)
        return True
    return False


def grade_diabetes_mellitus(
    fasting_glucose: float,
    ketosis: bool,
    t1dm_evidence: bool,
    symptom_severity: str = 'asymptomatic/mild',
    unable_to_perform_adls: bool = False
) -> tuple:
    """
    Grade immune-related diabetes mellitus based on CTCAE/ASCO irAE criteria.

    The grading is primarily glucose-driven, with ketosis/T1DM as additional Grade 2 triggers.

    CTCAE Hyperglycemia Grading:
      Grade 1: Fasting glucose >ULN to 160 mg/dL
      Grade 2: Fasting glucose >160 to 250 mg/dL
      Grade 3: Fasting glucose >250 to 500 mg/dL
      Grade 4: Fasting glucose >500 mg/dL

    IRAE modification: Ketosis or T1DM evidence at any glucose level → Grade 2 minimum.

    Returns (grade, grade_description)
    """
    # Grade 4: glucose >500 mg/dL
    if fasting_glucose > 500:
        return (4, "Grade 4: Severe, life-threatening; fasting glucose >500 mg/dL (>27.8 mmol/L). Hold ICPi, urgent endocrine consultation, initiate insulin, admit for DKA risk.")

    # Grade 3: glucose >250-500 mg/dL
    if fasting_glucose > 250:
        return (3, "Grade 3: Severe, medically significant; fasting glucose >250-500 mg/dL (>13.9-27.8 mmol/L). Hold ICPi until ≤grade 1, urgent endocrine consultation, initiate insulin.")

    # Grade 2: glucose >160-250 mg/dL (regardless of symptom severity),
    # OR ketosis or T1DM evidence at any glucose level
    if 160 < fasting_glucose <= 250:
        if ketosis or t1dm_evidence:
            return (2, "Grade 2: Fasting glucose >160-250 mg/dL with ketosis or T1DM evidence. Hold ICPi until glucose controlled, initiate insulin, obtain endocrine consultation.")
        if symptom_severity == 'moderate':
            return (2, "Grade 2: Moderate symptoms, fasting glucose >160-250 mg/dL (>8.9-13.9 mmol/L). Hold ICPi until glucose controlled, consider insulin, titrate oral therapy for T2DM.")
        return (2, "Grade 2: Asymptomatic or mild symptoms; fasting glucose >160-250 mg/dL (>8.9-13.9 mmol/L); no ketosis or T1DM evidence. Hold ICPi until glucose controlled, consider oral medications or insulin.")

    # Ketosis or T1DM at glucose ≤160 → still Grade 2
    if ketosis or t1dm_evidence:
        return (2, "Grade 2: Ketosis or laboratory evidence of T1DM present at glucose ≤160 mg/dL. Hold ICPi until glucose controlled, initiate insulin, obtain endocrine consultation.")

    # Grade 1: glucose >ULN to 160 mg/dL, no ketosis, no T1DM
    if fasting_glucose > 100:  # ULN for fasting glucose is typically 99-100 mg/dL
        return (1, "Grade 1: Asymptomatic or mild symptoms; fasting glucose >ULN to 160 mg/dL; no ketosis or T1DM evidence. May continue ICPi with close monitoring, consider oral medications.")

    return (0, "No immune-related diabetes mellitus: Fasting glucose within normal limits.")


async def main():
    parser = argparse.ArgumentParser(
        description='Grade immune-related diabetes mellitus adverse events'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID in the EHR database'
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Fetch relevant lab results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": f"""
            SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag, report_time
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (
                test_item_name ILIKE '%glucose%'
                OR test_item_name ILIKE '%ketone%'
                OR test_item_name ILIKE '%GAD%'
                OR test_item_name ILIKE '%C-Peptide%'
                OR test_item_name ILIKE '%C peptide%'
                OR test_item_name ILIKE '%A1c%'
                OR test_item_name ILIKE '%hemoglobin A1%'
                OR test_item_name ILIKE '%glycohemoglobin%'
                OR test_item_name ILIKE '%islet cell%'
                OR test_item_name ILIKE '%insulin antibody%'
              )
            ORDER BY report_time DESC
        """}
    )

    rows = parse_mcp_result(lab_result)

    # Parse lab results into structured data
    labs = {}
    fasting_glucose = None
    for row in rows:
        name = row.get('test_item_name', '')
        result_str = row.get('test_result', '')
        name_lower = name.lower()

        # Fasting glucose - prefer explicitly labeled fasting
        if 'fasting' in name_lower and 'glucose' in name_lower:
            try:
                fasting_glucose = float(result_str)
                labs['fasting_glucose'] = fasting_glucose
                labs['fasting_glucose_unit'] = row.get('unit', 'mg/dL')
            except (ValueError, TypeError):
                pass
        elif 'glucose' in name_lower and fasting_glucose is None:
            try:
                fasting_glucose = float(result_str)
                labs['fasting_glucose'] = fasting_glucose
                labs['fasting_glucose_unit'] = row.get('unit', 'mg/dL')
            except (ValueError, TypeError):
                pass
        elif 'ketone' in name_lower:
            labs['urine_ketones'] = str(result_str)
        elif 'gad' in name_lower:
            labs['gad65_antibody'] = str(result_str)
        elif 'c-peptide' in name_lower or 'c peptide' in name_lower:
            try:
                labs['c_peptide'] = float(result_str)
                labs['c_peptide_unit'] = row.get('unit', 'ng/mL')
                labs['c_peptide_normal_low'] = row.get('normal_low')
            except (ValueError, TypeError):
                pass
        elif 'a1c' in name_lower or 'glycohemoglobin' in name_lower:
            try:
                labs['hba1c'] = float(result_str)
                labs['hba1c_unit'] = row.get('unit', '%')
            except (ValueError, TypeError):
                pass
        elif 'islet cell' in name_lower:
            labs['islet_cell_antibody'] = str(result_str)
        elif 'insulin antibody' in name_lower:
            labs['insulin_antibody'] = str(result_str)

    # Print lab data
    print("=== Patient Laboratory Data ===")
    for key, value in labs.items():
        print(f"  {key}: {value}")
    print()

    if fasting_glucose is None:
        print("ERROR: Fasting glucose not found in patient data.")
        await manager.cleanup()
        sys.exit(1)

    # Determine ketosis and T1DM evidence
    ketosis = determine_ketosis(labs)
    t1dm_evidence = determine_t1dm_evidence(labs)

    print("=== Assessment ===")
    print(f"  Fasting Glucose: {fasting_glucose} mg/dL")
    print(f"  Ketosis Present: {ketosis}")
    print(f"  T1DM Evidence: {t1dm_evidence}")
    if labs.get('hba1c'):
        print(f"  HbA1c: {labs['hba1c']}%")
    if labs.get('c_peptide'):
        print(f"  C-Peptide: {labs['c_peptide']} ng/mL")
    if labs.get('gad65_antibody'):
        print(f"  GAD65 Antibody: {labs['gad65_antibody']}")
    if labs.get('urine_ketones'):
        print(f"  Urine Ketones: {labs['urine_ketones']}")
    print()

    # Determine grade
    # Patient has no specific diabetic symptoms described; asymptomatic/mild
    symptom_severity = 'asymptomatic/mild'
    unable_to_perform_adls = False

    grade, description = grade_diabetes_mellitus(
        fasting_glucose=fasting_glucose,
        ketosis=ketosis,
        t1dm_evidence=t1dm_evidence,
        symptom_severity=symptom_severity,
        unable_to_perform_adls=unable_to_perform_adls
    )

    print("=== IRAE Diabetes Mellitus Grading Result ===")
    print(f"  Grade: {grade}")
    print(f"  Description: {description}")
    print()
    print("=== Management Recommendations ===")
    if grade == 1:
        print("  - May continue ICPi with close clinical follow-up and laboratory evaluation")
        print("  - Consider oral medications for new-onset T2DM")
        print("  - Screen for T1DM if appropriate (acute onset with prior normal values or concern for ketosis)")
    elif grade == 2:
        print("  - Hold ICPi until serum glucose is controlled")
        print("  - For T2DM: titrate oral therapy, consider insulin")
        print("  - Administer insulin for T1DM or if diagnosis is in question")
        print("  - Obtain urgent endocrine consultation for T1DM")
        print("  - Admit if ketoacidosis signs present")
    elif grade >= 3:
        print("  - Hold ICPi until toxicity recovers to grade ≤1")
        print("  - Obtain urgent endocrine consultation")
        print("  - Initiate insulin therapy")
        print("  - Admit if concern for developing DKA")

    await manager.cleanup()


if __name__ == '__main__':
    asyncio.run(main())