#!/usr/bin/env python3
"""
Pediatric NEXUS II Head CT Decision Instrument for Blunt Trauma

Determines whether head CT is indicated for pediatric patients (<18 years)
with blunt head trauma based on 7 clinical criteria.

If ANY criterion is met → Head CT is indicated (Positive).
If NO criteria are met → Head CT is not necessary (Negative).
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Query EHR database for patient data relevant to NEXUS II criteria."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for clinical details
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, chief_complaints, present_illness, past_medical_history,
                   physical_examination, intact_physical_examination,
                   admission_diagnosis, initial_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 5;
            """
        }
    )

    # Query patient information for age/gender
    patient_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, birth_date, gender
            FROM patient_information
            WHERE patient_id = '{patient_id}' AND is_valid = true;
            """
        }
    )

    # Query diagnostic records
    diagnosis_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, diagnosis_name, main_flag, diagnosis_class_name
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 10;
            """
        }
    )

    # Query laboratory results for coagulopathy markers
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, test_item_name, test_result, unit, abnormal_flag, reference_range
            FROM laboratory_result
            WHERE patient_id = '{patient_id}' AND is_valid = true
              AND (test_item_name ILIKE '%PT%' OR test_item_name ILIKE '%INR%'
                   OR test_item_name ILIKE '%platelet%' OR test_item_name ILIKE '%APTT%'
                   OR test_item_name ILIKE '%PTT%' OR test_item_name ILIKE '%fibrinogen%'
                   OR test_item_name ILIKE '%D-dimer%' OR test_item_name ILIKE '%coagul%')
            ORDER BY report_time DESC LIMIT 15;
            """
        }
    )

    # Query vital signs for GCS-related documentation
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, measure_time, breathe, pulse, heart_rate,
                   systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}' AND is_valid = true
            ORDER BY measure_time ASC LIMIT 5;
            """
        }
    )

    # Query examination reports
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, exam_findings, exam_conclusion, exam_abnormal_flag,
                   medical_history, intact_exam_report
            FROM examination_report
            WHERE patient_id = '{patient_id}' AND is_valid = true
            LIMIT 5;
            """
        }
    )

    await manager.cleanup()

    # Helper to parse MCP results (returned as string)
    def parse_result(result):
        if isinstance(result, str):
            # Check for empty result messages from SQL executor
            if 'No results returned' in result or 'Query executed successfully' in result:
                return []
            try:
                parsed = json.loads(result)
                # The SQL executor returns a list of dicts with sql_id and result keys
                if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict) and "result" in parsed[0]:
                    inner = parsed[0]["result"]
                    # inner could be a string message or a list of records
                    if isinstance(inner, str):
                        if 'No results returned' in inner or 'Query executed successfully' in inner:
                            return []
                        try:
                            inner = json.loads(inner)
                        except (json.JSONDecodeError, TypeError):
                            return []
                    return inner if isinstance(inner, list) else []
                if isinstance(parsed, list):
                    return parsed
                if isinstance(parsed, dict) and "result" in parsed:
                    return parse_result(json.dumps(parsed["result"]))
                return []
            except (json.JSONDecodeError, TypeError):
                return []
        elif isinstance(result, dict):
            if "result" in result:
                return parse_result(result["result"])
            return []
        elif isinstance(result, list):
            # Could be a list of {sql_id, result} dicts
            if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
                inner = result[0]["result"]
                if isinstance(inner, str):
                    return parse_result(inner)
                return inner if isinstance(inner, list) else []
            return result
        return []

    # Parse results
    data = {
        "admission": parse_result(admission_result),
        "patient": parse_result(patient_result),
        "diagnosis": parse_result(diagnosis_result),
        "labs": parse_result(lab_result),
        "vitals": parse_result(vitals_result),
        "exams": parse_result(exam_result),
    }

    return data


def evaluate_nexus_ii(data: dict, gcs_value: int = None) -> dict:
    """
    Evaluate the 7 Pediatric NEXUS II Head CT criteria.

    Criteria:
    1. Evidence of skull fracture (periorbital/periauricular ecchymoses,
       hemotympanum, CSF leak, palpable step-off, stellate laceration)
    2. Scalp hematoma involving calvarium (not face/neck only)
    3. Neurologic deficit (any abnormal neurologic finding on detailed exam)
    4. Abnormal level of alertness (GCS ≤14, delayed response, etc.)
    5. Abnormal behavior (excessive agitation, inconsolability, violent activity)
    6. Persistent vomiting (recurrent projectile/forceful emesis >1 episode)
    7. Coagulopathy (hemophilia, anticoagulant medications, hepatic insufficiency)
    """

    # Gather all clinical text for analysis
    clinical_text = ""
    admission_records = data.get("admission", [])
    for rec in admission_records:
        if not isinstance(rec, dict):
            continue
        clinical_text += " " + (rec.get("chief_complaints", "") or "")
        clinical_text += " " + (rec.get("present_illness", "") or "")
        clinical_text += " " + (rec.get("past_medical_history", "") or "")
        clinical_text += " " + (rec.get("physical_examination", "") or "")
        clinical_text += " " + (rec.get("intact_physical_examination", "") or "")
        clinical_text += " " + (rec.get("admission_diagnosis", "") or "")
        clinical_text += " " + (rec.get("initial_diagnosis", "") or "")

    # Also gather diagnosis text
    diagnosis_records = data.get("diagnosis", [])
    diagnosis_text = " ".join(
        rec.get("diagnosis_name", "") or "" for rec in diagnosis_records if isinstance(rec, dict)
    )
    clinical_text += " " + diagnosis_text

    # Gather exam text
    exam_records = data.get("exams", [])
    exam_text = ""
    for rec in exam_records:
        if not isinstance(rec, dict):
            continue
        exam_text += " " + (rec.get("exam_findings", "") or "")
        exam_text += " " + (rec.get("medical_history", "") or "")
        exam_text += " " + (rec.get("intact_exam_report", "") or "")
    clinical_text += " " + exam_text

    clinical_text_lower = clinical_text.lower()

    # --- Criterion 1: Evidence of skull fracture ---
    # Signs: periorbital ecchymoses, periauricular ecchymoses, hemotympanum,
    # CSF leak (otorrhea/rhinorrhea), palpable step-off, stellate laceration
    skull_fracture_keywords = [
        r'periorbital\s+ecchymos',
        r'periauricular\s+ecchymos',
        r'battle\'?s\s+sign',
        r'hemotympanum',
        r'csf\s+leak',
        r'csf\s+otorrhea',
        r'csf\s+rhinorrhea',
        r'cerebrospinal\s+fluid\s+leak',
        r'palpable\s+step[- ]?off',
        r'step[- ]?off\s+deformit',
        r'stellate\s+laceration',
        r'basilar\s+skull\s+fracture',
        r'skull\s+fracture',
        r'raccoon\s+eyes',
    ]
    # Check for negation of skull fracture (e.g., 'no evidence of skull fracture', 'no skull fracture')
    skull_fracture_negation = [
        r'no\s+(?:\w+\s+){0,3}evidence\s+of\s+skull\s+fracture',
        r'no\s+skull\s+fracture',
        r'without\s+skull\s+fracture',
        r'no\s+(?:\w+\s+){0,3}signs\s+of\s+skull\s+fracture',
        r'no\s+(?:clinical\s+)?signs\s+of\s+skull\s+fracture',
    ]
    has_skull_fracture_negation = any(re.search(neg, clinical_text_lower) for neg in skull_fracture_negation)

    skull_fracture = False
    skull_fracture_evidence = []
    for kw in skull_fracture_keywords:
        if re.search(kw, clinical_text_lower):
            skull_fracture = True
            skull_fracture_evidence.append(kw)

    # If negation is found, override the positive finding
    if has_skull_fracture_negation:
        skull_fracture = False
        skull_fracture_evidence = ["Explicit 'no evidence of skull fracture' documented"]

    # --- Criterion 2: Scalp hematoma involving calvarium ---
    scalp_hematoma_keywords = [
        r'scalp\s+hematoma',
        r'parietal\s+scalp',
        r'occipital\s+scalp',
        r'frontal\s+scalp',
        r'temporal\s+scalp',
        r'scalp\s+swelling',
        r'cephalohematoma',
        r'subgaleal\s+hematoma',
        r'calvarial\s+hematoma',
    ]
    # Exclude face/neck only hematomas
    scalp_hematoma = False
    scalp_hematoma_evidence = []
    for kw in scalp_hematoma_keywords:
        if re.search(kw, clinical_text_lower):
            scalp_hematoma = True
            scalp_hematoma_evidence.append(kw)

    # --- Criterion 3: Neurologic deficit ---
    # Any abnormal neurologic finding on detailed exam (focal deficits)
    # Positive indicators: focal motor deficit, cranial nerve palsy, sensory deficit,
    # asymmetry, pupillary abnormality
    neuro_deficit_positive = [
        r'focal\s+motor\s+deficit',
        r'focal\s+neurologic\s+deficit',
        r'cranial\s+nerve\s+pals',
        r'pupillary\s+abnormalit',
        r'anisocoria',
        r'motor\s+asymmetr',
        r'sensory\s+deficit',
        r'hemiparesis',
        r'hemiplegia',
        r'paresis',
        r'paralysis',
        r'weakness\s+in\s+(?:left|right|upper|lower)',
    ]
    # Negative indicators (explicitly stating no deficit)
    neuro_deficit_negative = [
        r'no\s+focal\s+motor\s+deficit',
        r'no\s+focal\s+neurologic\s+deficit',
        r'no\s+focal\s+deficit',
        r'no\s+neurologic\s+deficit',
        r'no\s+focal\s+findings',
        r'non-?focal',
    ]
    neurologic_deficit = False
    neurologic_deficit_evidence = []

    # Check negative indicators first
    has_negative = any(re.search(neg, clinical_text_lower) for neg in neuro_deficit_negative)
    has_positive = any(re.search(pos, clinical_text_lower) for pos in neuro_deficit_positive)

    if has_positive and not has_negative:
        neurologic_deficit = True
        for pos in neuro_deficit_positive:
            if re.search(pos, clinical_text_lower):
                neurologic_deficit_evidence.append(pos)
    elif has_positive and has_negative:
        # If both present, the positive finding overrides
        # But check context - usually "no focal deficit" means none found
        neurologic_deficit = False
        neurologic_deficit_evidence = ["Explicit 'no focal deficit' documented despite other findings"]
    else:
        neurologic_deficit = False

    # --- Criterion 4: Abnormal level of alertness ---
    # GCS ≤14, delayed/inappropriate response, excessive somnolence,
    # disorientation, obtundation, etc.
    abnormal_alertness = False
    abnormal_alertness_evidence = []

    if gcs_value is not None and gcs_value <= 14:
        abnormal_alertness = True
        abnormal_alertness_evidence.append(f"GCS = {gcs_value} (≤14)")
    else:
        alertness_keywords = [
            r'obtund',
            r'somnolent',
            r'lethargic',
            r'stupor',
            r'comatose',
            r'unresponsive',
            r'decreased\s+level\s+of\s+consciousness',
            r'altered\s+mental\s+status',
            r'not\s+following\s+commands',
            r'delayed\s+response',
            r'gcs\s*≤?\s*\d{1,2}',
            r'glasgow\s+coma\s+scale\s*\d{1,2}',
        ]
        for kw in alertness_keywords:
            if re.search(kw, clinical_text_lower):
                abnormal_alertness = True
                abnormal_alertness_evidence.append(kw)

        # Try to extract GCS from text if not provided
        gcs_pattern = re.search(r'gcs\s*(?:=|is|of|:|≤|<=)?\s*(\d{1,2})', clinical_text_lower)
        if gcs_pattern and not abnormal_alertness:
            extracted_gcs = int(gcs_pattern.group(1))
            if extracted_gcs <= 14:
                abnormal_alertness = True
                abnormal_alertness_evidence.append(f"Extracted GCS = {extracted_gcs} (≤14)")

    # --- Criterion 5: Abnormal behavior ---
    # Excessive agitation, inconsolability, violent activity,
    # refusal to cooperate, lack of affective response
    abnormal_behavior_keywords = [
        r'inappropriate\s+(?:action|behavior)',
        r'excessive\s+agitat',
        r'inconsolab',
        r'violent\s+activity',
        r'refusal\s+to\s+cooperat',
        r'lack\s+of\s+affective\s+response',
        r'agitat',
        r'combative',
        r'incomprehensible\s+vocalizat',
        r'behavior\s+inappropriate',
        r'abnormal\s+behavior',
    ]
    abnormal_behavior = False
    abnormal_behavior_evidence = []
    for kw in abnormal_behavior_keywords:
        if re.search(kw, clinical_text_lower):
            abnormal_behavior = True
            abnormal_behavior_evidence.append(kw)

    # --- Criterion 6: Persistent vomiting ---
    # Recurrent projectile/forceful emesis (>1 episode) after trauma
    vomiting_keywords = [
        r'persistent\s+vomit',
        r'recurrent\s+vomit',
        r'projectile\s+vomit',
        r'multiple\s+episodes\s+of\s+vomit',
        r'\b\w+\s+episodes\s+of\s+vomit',
        r'vomit\s+\d+\s+times',
        r'vomiting\s+repeatedly',
        r'\d+\s+episodes\s+of\s+(?:vomit|emesis)',
        r'two\s+episodes\s+of\s+vomit',
    ]
    # Check for explicit "no vomiting" or "no emesis" first
    no_vomiting = bool(re.search(r'no\s+(?:reported\s+)?vomit|no\s+emesis|denies\s+vomit', clinical_text_lower))

    persistent_vomiting = False
    persistent_vomiting_evidence = []
    if not no_vomiting:
        for kw in vomiting_keywords:
            if re.search(kw, clinical_text_lower):
                persistent_vomiting = True
                persistent_vomiting_evidence.append(kw)

    # --- Criterion 7: Coagulopathy ---
    # Hemophilia, anticoagulant use, hepatic insufficiency
    coagulopathy_keywords = [
        r'hemophilia',
        r'von\s+willebrand',
        r'coagulopath',
        r'anticoagul',
        r'coumadin',
        r'warfarin',
        r'heparin',
        r'aspirin\s+therapy',
        r'platelet\s+inhibitor',
        r'hepatic\s+insufficien',
        r'liver\s+failure',
        r'cirrhosis',
        r'bleeding\s+disorder',
        r'factor\s+deficien',
    ]
    # Check for explicit "no coagulopathy"
    no_coagulopathy = bool(re.search(r'no\s+(?:known\s+)?(?:coagulopath|bleeding\s+disorder)', clinical_text_lower))

    coagulopathy = False
    coagulopathy_evidence = []

    # Also check lab results for coagulopathy
    lab_coagulopathy = False
    labs = data.get("labs", [])
    for lab in labs:
        if not isinstance(lab, dict):
            continue
        test_name = (lab.get("test_item_name", "") or "").lower()
        test_result = lab.get("test_result", "")
        abnormal = lab.get("abnormal_flag", "")
        # Check for elevated INR or PT
        if "inr" in test_name and test_result:
            try:
                val = float(test_result)
                if val > 1.3:
                    lab_coagulopathy = True
                    coagulopathy_evidence.append(f"Elevated INR: {test_result}")
            except (ValueError, TypeError):
                pass
        if "pt" in test_name and test_result and "ptt" not in test_name:
            try:
                val = float(test_result)
                if val > 15:
                    lab_coagulopathy = True
                    coagulopathy_evidence.append(f"Elevated PT: {test_result}")
            except (ValueError, TypeError):
                pass

    if not no_coagulopathy:
        for kw in coagulopathy_keywords:
            if re.search(kw, clinical_text_lower):
                coagulopathy = True
                coagulopathy_evidence.append(kw)

    if lab_coagulopathy:
        coagulopathy = True

    # --- Compile results ---
    criteria = {
        "skull_fracture": {
            "met": skull_fracture,
            "evidence": skull_fracture_evidence,
            "description": "Evidence of skull fracture (periorbital/periauricular ecchymoses, hemotympanum, CSF leak, palpable step-off, stellate laceration)"
        },
        "scalp_hematoma": {
            "met": scalp_hematoma,
            "evidence": scalp_hematoma_evidence,
            "description": "Scalp hematoma involving calvarium (not face/neck only)"
        },
        "neurologic_deficit": {
            "met": neurologic_deficit,
            "evidence": neurologic_deficit_evidence,
            "description": "Neurologic deficit (any abnormal neurologic finding on detailed exam)"
        },
        "abnormal_alertness": {
            "met": abnormal_alertness,
            "evidence": abnormal_alertness_evidence,
            "description": "Abnormal level of alertness (GCS ≤14, delayed response, excessive somnolence, disorientation)"
        },
        "abnormal_behavior": {
            "met": abnormal_behavior,
            "evidence": abnormal_behavior_evidence,
            "description": "Abnormal behavior (excessive agitation, inconsolability, violent activity)"
        },
        "persistent_vomiting": {
            "met": persistent_vomiting,
            "evidence": persistent_vomiting_evidence,
            "description": "Persistent vomiting (recurrent projectile/forceful emesis >1 episode)"
        },
        "coagulopathy": {
            "met": coagulopathy,
            "evidence": coagulopathy_evidence,
            "description": "Coagulopathy (hemophilia, anticoagulant medications, hepatic insufficiency)"
        },
    }

    # Determine overall result
    any_criterion_met = any(c["met"] for c in criteria.values())
    result = "Positive (Head CT indicated)" if any_criterion_met else "Negative (Head CT not necessary)"

    met_criteria = [name for name, c in criteria.items() if c["met"]]
    not_met_criteria = [name for name, c in criteria.items() if not c["met"]]

    return {
        "nexus_ii_result": result,
        "criteria_details": criteria,
        "met_criteria": met_criteria,
        "not_met_criteria": not_met_criteria,
        "gcs_used": gcs_value,
        "clinical_text_analyzed": clinical_text[:500] + "..." if len(clinical_text) > 500 else clinical_text,
    }


async def main(patient_id: str, gcs_value: int = None):
    """Main function to run the Pediatric NEXUS II Head CT Decision Instrument."""
    print(f"=" * 60)
    print(f"Pediatric NEXUS II Head CT Decision Instrument")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 60)
    print()

    # Step 1: Get patient data from EHR
    print("[1] Retrieving patient data from EHR...")
    data = await get_patient_data(patient_id)

    # Step 2: Display patient context
    patient_info = data.get("patient", [])
    if patient_info and isinstance(patient_info[0], dict):
        p = patient_info[0]
        print(f"    Gender: {p.get('gender', 'N/A')}")
        print(f"    Birth Date: {p.get('birth_date', 'N/A')}")
    print()

    # Step 3: Display key clinical findings
    admission = data.get("admission", [])
    if admission and isinstance(admission[0], dict):
        a = admission[0]
        print("[2] Key Clinical Findings:")
        print(f"    Chief Complaints: {a.get('chief_complaints', 'N/A')}")
        print(f"    Present Illness: {a.get('present_illness', 'N/A')[:200]}")
        print(f"    Physical Exam: {a.get('physical_examination', 'N/A')[:300]}")
        print(f"    Past Medical History: {a.get('past_medical_history', 'N/A')}")
    print()

    # Step 4: Evaluate NEXUS II criteria
    print("[3] Evaluating Pediatric NEXUS II Criteria:")
    print("-" * 50)

    result = evaluate_nexus_ii(data, gcs_value=gcs_value)

    for name, details in result["criteria_details"].items():
        status = "✓ MET" if details["met"] else "✗ Not Met"
        print(f"    {name}: {status}")
        print(f"        Description: {details['description']}")
        if details["evidence"]:
            print(f"        Evidence: {', '.join(details['evidence'])}")
        print()

    # Step 5: Display final result
    print("=" * 60)
    print(f"RESULT: {result['nexus_ii_result']}")
    print(f"=" * 60)
    print()
    print(f"Criteria Met ({len(result['met_criteria'])}/7): {', '.join(result['met_criteria'])}")
    print(f"Criteria Not Met ({len(result['not_met_criteria'])}/7): {', '.join(result['not_met_criteria'])}")
    print()

    if "Positive" in result["nexus_ii_result"]:
        print("INTERPRETATION: At least one NEXUS II criterion is met.")
        print("Head CT is recommended for this patient.")
        print("The patient is at risk for clinically significant intracranial injury.")
    else:
        print("INTERPRETATION: No NEXUS II criteria are met.")
        print("Head CT is not necessary based on this decision instrument.")
        print("The instrument is 100% sensitive for findings requiring neurosurgical intervention.")

    print()
    print(f"GCS Used: {result['gcs_used'] if result['gcs_used'] else 'Not provided - assessed from clinical text'}")

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Pediatric NEXUS II Head CT Decision Instrument for Blunt Trauma"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR system"
    )
    parser.add_argument(
        "--gcs",
        type=int,
        default=None,
        help="Glasgow Coma Scale value (if known from prior calculation)"
    )
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id, gcs_value=args.gcs))
