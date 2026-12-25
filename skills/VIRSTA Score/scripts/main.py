#!/usr/bin/env python3
"""
VIRSTA Score Calculator

Estimates risk of infective endocarditis (IE) and determines priority for
echocardiography in patients with Staphylococcus aureus bacteremia.

Reference:
  Tubiana S, et al. The VIRSTA score, a prediction score to estimate
  risk of infective endocarditis and determine priority for echocardiography
  in patients with Staphylococcus aureus bacteremia.
  J Infect. 2016;72(5):544-553.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


VIRSTA_SCORING = {
    "cerebral_or_peripheral_emboli": {"points": 5, "label": "Cerebral or peripheral emboli"},
    "meningitis": {"points": 5, "label": "Meningitis"},
    "permanent_device_or_previous_ie": {"points": 4, "label": "Permanent intracardiac device or previous IE"},
    "pre_existing_valve_disease": {"points": 3, "label": "Pre-existing native valve disease"},
    "iv_drug_use": {"points": 4, "label": "Intravenous drug use"},
    "persistent_bacteremia": {"points": 3, "label": "Persistent bacteremia"},
    "vertebral_osteomyelitis": {"points": 2, "label": "Vertebral osteomyelitis"},
    "community_acquisition": {"points": 2, "label": "Community or non-nosocomial health care associated acquisition"},
    "severe_sepsis_or_shock": {"points": 1, "label": "Severe sepsis or shock"},
    "crp_gt_190": {"points": 1, "label": "C-reactive protein > 190 mg/L"},
}


def extract_virsta_components(patient_data: dict) -> dict:
    """
    Extract VIRSTA Score components from aggregated patient EHR data.
    """
    components = {k: False for k in VIRSTA_SCORING}

    # Collect text fields for keyword searching
    diag_names = []
    for d in patient_data.get("diagnoses", []) or []:
        name = (d.get("diagnosis_name") or "").lower()
        if name:
            diag_names.append(name)

    admissions = patient_data.get("admissions", []) or []
    adm = admissions[0] if admissions else {}
    past_history = (adm.get("past_medical_history") or "").lower()
    personal_history = (adm.get("personal_history") or "").lower()
    present_illness = (adm.get("present_illness") or "").lower()
    document_content = (adm.get("document_content") or "").lower()
    physical_exam = (adm.get("physical_examination") or "").lower()
    accessory_exam = (adm.get("accessory_examination") or "").lower()
    admission_diag = (adm.get("admission_diagnosis") or "").lower()
    initial_diag = (adm.get("initial_diagnosis") or "").lower()
    chief_complaints = (adm.get("chief_complaints") or "").lower()

    exam_texts = []
    for e in patient_data.get("exams", []) or []:
        for field in ["exam_conclusion", "exam_findings", "summary_note",
                      "medical_history", "clinic_diag_name", "intact_exam_report"]:
            val = (e.get(field) or "").lower()
            if val:
                exam_texts.append(val)

    lab_comments = []
    for l in patient_data.get("labs", []) or []:
        for field in ["test_result", "comment"]:
            val = (l.get(field) or "").lower()
            if val:
                lab_comments.append(val)

    all_text = " ".join(diag_names + exam_texts + lab_comments + [
        past_history, personal_history, present_illness,
        document_content, physical_exam, accessory_exam,
        admission_diag, initial_diag, chief_complaints
    ])

    # 1. Cerebral or peripheral emboli (+5)
    emboli_kw = ["embol", "infarct", "infarction", "septic embol",
                 "splenic infarct", "cerebral infarct", "brain infarct",
                 "stroke", "cerebral embol", "pulmonary embol",
                 "renal infarct", "mesenteric infarct"]
    components["cerebral_or_peripheral_emboli"] = any(kw in all_text for kw in emboli_kw)

    # 2. Meningitis (+5)
    meningitis_kw = ["meningitis", "meningeal"]
    components["meningitis"] = any(kw in all_text for kw in meningitis_kw)

    # 3. Permanent intracardiac device or previous IE (+4)
    device_kw = ["prosthetic valve", "mechanical valve", "bioprosthetic valve",
                 "intracardiac device", "pacemaker", "icd", "defibrillator",
                 "prior endocarditis", "previous endocarditis", "prior ie",
                 "previous ie", "history of endocarditis", "cardiac device",
                 "artificial valve"]
    no_device_kw = ["no prosthetic valve", "no prosthetic", "no prior cardiac",
                    "no prior endocarditis", "no previous endocarditis",
                    "no cardiac device", "no pacemaker", "no defibrillator",
                    "no artificial valve", "no mechanical valve"]
    has_device = any(kw in all_text for kw in device_kw)
    denies_device = any(kw in all_text for kw in no_device_kw)
    components["permanent_device_or_previous_ie"] = has_device and not denies_device

    # 4. Pre-existing native valve disease (+3)
    pre_existing_kw = ["pre-existing", "preexisting", "prior native valve",
                       "history of valve", "known valve", "chronic valve"]
    no_prior = ("no prior native valve" in all_text or
                "no prior valve" in all_text or
                "no previous valve" in all_text or
                "no prosthetic" in all_text or
                "no prior cardiac" in all_text)
    if no_prior:
        components["pre_existing_valve_disease"] = False
    else:
        components["pre_existing_valve_disease"] = any(kw in all_text for kw in pre_existing_kw)

    # 5. Intravenous drug use (+4)
    ivdu_kw = ["intravenous drug", "iv drug", "ivdu", "injection drug",
               "injecting drug", "recreational drug use", "substance abuse",
               "drug use"]
    no_ivdu = ("no intravenous drug" in all_text or
               "no iv drug" in all_text or
               "denies drug use" in all_text or
               "no injection drug" in all_text)
    if no_ivdu:
        components["iv_drug_use"] = False
    else:
        components["iv_drug_use"] = any(kw in all_text for kw in ivdu_kw)

    # 6. Persistent bacteremia (+3)
    persistent_kw = ["persistent bacteremia", "persistent positive",
                     "persistent positivity", "persistent bacteraemia",
                     "continued bacteremia", "ongoing bacteremia",
                     "repeat culture positive", "serial blood culture positive"]
    components["persistent_bacteremia"] = any(kw in all_text for kw in persistent_kw)

    # 7. Vertebral osteomyelitis (+2)
    vertebral_kw = ["vertebral osteomyelitis", "vertebral osteo",
                    "spinal osteomyelitis", "spondylodiscitis",
                    "discitis", "vertebral disc", "osteomyelitis of spine",
                    "epidural abscess"]
    components["vertebral_osteomyelitis"] = any(kw in all_text for kw in vertebral_kw)

    # 8. Community or non-nosocomial health care associated acquisition (+2)
    community_kw = ["community-onset", "community onset", "community-acquired",
                    "community acquired", "began in the community",
                    "symptoms began in the community", "non-nosocomial",
                    "health care associated"]
    nosocomial_kw = ["nosocomial", "hospital-acquired", "hospital acquired",
                     "healthcare-onset", "healthcare onset"]
    has_community = any(kw in all_text for kw in community_kw)
    has_nosocomial = any(kw in all_text for kw in nosocomial_kw)
    if has_nosocomial and not has_community:
        components["community_acquisition"] = False
    else:
        components["community_acquisition"] = has_community

    # 9. Severe sepsis or shock (+1)
    shock_kw = ["shock", "severe sepsis", "septic shock", "cardiogenic shock",
                "hypotension", "vasopressor", "norepinephrine", "vasopressin",
                "epinephrine", "dopamine", "pressors", "low output state"]
    components["severe_sepsis_or_shock"] = any(kw in all_text for kw in shock_kw)

    # 10. CRP > 190 mg/L (+1)
    for lab in patient_data.get("labs", []) or []:
        item_name = (lab.get("test_item_name") or "").lower()
        if "c-reactive protein" in item_name or "crp" in item_name or "c reactive" in item_name:
            try:
                result_val = float(re.sub(r'[^0-9.]', '', str(lab.get("test_result", "0"))))
                if result_val > 190:
                    components["crp_gt_190"] = True
                    break
            except (ValueError, TypeError):
                pass

    return components


def calculate_virsta_score(components: dict) -> tuple:
    """Calculate the VIRSTA Score from extracted components."""
    total = 0
    details = []
    for var, info in VIRSTA_SCORING.items():
        present = components.get(var, False)
        earned = info["points"] if present else 0
        total += earned
        details.append({
            "variable": var,
            "label": info["label"],
            "present": present,
            "points_earned": earned,
            "max_points": info["points"],
        })
    return total, details


async def main_async(patient_id: str):
    """Main async function to query EHR and calculate VIRSTA score."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    sql_query = f"""
    SELECT jsonb_build_object(
      'patient', row_to_json(p),
      'vitals', (
        SELECT jsonb_agg(row_to_json(v.*) ORDER BY v.measure_time DESC NULLS LAST)
        FROM (
          SELECT patient_id, visit_id, vs_id, patient_name, dept_name, ward_name,
                 bed_no, plan_time, measure_time, breathe, pulse, heart_rate,
                 temperature, systolic_pressure, diastolic_pressure, height, weight
          FROM vital_signs
          WHERE patient_id = '{patient_id}'
        ) v
      ),
      'labs', (
        SELECT jsonb_agg(row_to_json(l.*) ORDER BY l.report_time DESC NULLS LAST)
        FROM (
          SELECT patient_id, visit_id, report_id, report_item_id, visit_type,
                 test_report_name, test_method, test_item_name, test_result,
                 unit, sample_name, normal_low, normal_high, reference_range,
                 abnormal_flag, critical_flag, report_time, comment
          FROM laboratory_result
          WHERE patient_id = '{patient_id}'
        ) l
      ),
      'exams', (
        SELECT jsonb_agg(row_to_json(e.*) ORDER BY e.report_time DESC NULLS LAST)
        FROM (
          SELECT patient_id, visit_id, report_id, visit_type, patient_name, gender,
                 patient_age, bed_no, clinic_diag_name, medical_history,
                 exam_type, exam_item_name, exam_site, exam_method, exam_tech,
                 report_name, exam_time, exam_abnormal_flag, exam_findings,
                 exam_conclusion, summary_note, intact_exam_report, comment,
                 review_note, report_time
          FROM examination_report
          WHERE patient_id = '{patient_id}'
        ) e
      ),
      'diagnoses', (
        SELECT jsonb_agg(row_to_json(d.*) ORDER BY d.diagnosis_time DESC NULLS LAST)
        FROM (
          SELECT patient_id, visit_id, report_id, report_item_id,
                 diagnosis_class_name, diagnosis_code, diagnosis_seq,
                 diagnosis_name, main_flag, diagnosis_source, diagnosis_time
          FROM diagnostic_record
          WHERE patient_id = '{patient_id}'
        ) d
      ),
      'admissions', (
        SELECT jsonb_agg(row_to_json(a.*) ORDER BY a.record_time DESC NULLS LAST)
        FROM (
          SELECT patient_id, visit_id, report_id, inpatient_no, patient_name, gender,
                 admission_time, admission_dept_name, admission_ward_name,
                 record_title, document_content, chief_complaints, present_illness,
                 past_medical_history, personal_history, physical_examination,
                 accessory_examination, admission_diagnosis, initial_diagnosis,
                 modified_diagnosis, supplementary_diagnosis, discharge_diagnosis,
                 record_time
          FROM admission_record
          WHERE patient_id = '{patient_id}'
        ) a
      )
    )
    FROM (
      SELECT patient_id, patient_name, gender, birth_date,
             abo_blood_type, rh_blood_type
      FROM patient_information
      WHERE patient_id = '{patient_id}'
    ) p;
    """

    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_query}
    )

    # Parse the result
    # Structure: [{"sql_id": N, "result": [{"jsonb_build_object": "<JSON string>"}]}]
    if isinstance(result, str):
        result_data = json.loads(result)
    else:
        result_data = result

    patient_data = None
    try:
        if isinstance(result_data, list) and len(result_data) > 0:
            top = result_data[0]
            if isinstance(top, dict) and "result" in top:
                rows = top["result"]
                if isinstance(rows, list) and len(rows) > 0:
                    inner = rows[0].get("jsonb_build_object", rows[0])
                    if isinstance(inner, str):
                        patient_data = json.loads(inner)
                    else:
                        patient_data = inner
            elif isinstance(top, dict) and "jsonb_build_object" in top:
                inner = top["jsonb_build_object"]
                if isinstance(inner, str):
                    patient_data = json.loads(inner)
                else:
                    patient_data = inner
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as e:
        print(f"ERROR parsing query result: {e}")

    if patient_data is None:
        print(f"ERROR: Could not retrieve data for patient_id: {patient_id}")
        await manager.cleanup()
        sys.exit(1)

    # Extract VIRSTA components
    components = extract_virsta_components(patient_data)

    # Calculate the score
    total_score, details = calculate_virsta_score(components)

    # Determine risk category
    risk_category = "High risk" if total_score >= 3 else "Low risk"

    # Output results
    print("=" * 60)
    print("VIRSTA SCORE CALCULATION")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Component Breakdown:")
    print("-" * 60)
    for d in details:
        status = f"YES (+{d['points_earned']} pts)" if d['present'] else "No (+0 pts)"
        print(f"  {d['label']:<55} {status}")
    print("-" * 60)
    print(f"  {'TOTAL VIRSTA SCORE':<55} {total_score}")
    print()
    print(f"Risk Category: {risk_category}")
    print()
    if risk_category == "High risk":
        print("RECOMMENDATION: Urgent transesophageal echocardiography (TEE)")
        print("is indicated to evaluate for infective endocarditis.")
    else:
        print("RECOMMENDATION: It may be appropriate to forgo TEE.")
        print("Continue appropriate management for bacteremia and closely")
        print("monitor. Recalculate if complications arise or repeat")
        print("blood cultures are positive.")
    print("=" * 60)

    # Structured JSON output
    json_result = {
        "patient_id": patient_id,
        "virsta_score": total_score,
        "risk_category": risk_category,
        "components": {k: v for k, v in components.items()},
    }
    print()
    print("JSON_OUTPUT:", json.dumps(json_result, indent=2))

    await manager.cleanup()
    return json_result


def main():
    parser = argparse.ArgumentParser(
        description="Calculate VIRSTA Score for a patient with S. aureus bacteremia"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
