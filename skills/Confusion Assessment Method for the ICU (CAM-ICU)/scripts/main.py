#!/usr/bin/env python3
"""
Confusion Assessment Method for the ICU (CAM-ICU) Calculator

Screens for delirium using 4 features:
1. Acute Onset or Fluctuating Course
2. Inattention
3. Altered Level of Consciousness
4. Disorganized Thinking

CAM-ICU is positive if Feature 1 AND Feature 2 AND (Feature 3 OR Feature 4) are all positive.
If RASS is -4 or -5 (unrousable), CAM-ICU cannot be assessed (coma state precludes delirium testing).
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def query_patient_data(manager: MCPManager, patient_id: str) -> dict:
    """Query all relevant patient data from the EHR."""

    # Query admission record for mental status information
    admission_sql = f"""
    SELECT chief_complaints, present_illness, admission_diagnosis, initial_diagnosis,
           physical_examination, modified_diagnosis, supplementary_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY create_time DESC LIMIT 5
    """

    # Query diagnostic records for delirium-related diagnoses
    diagnosis_sql = f"""
    SELECT diagnosis_name, diagnosis_class_name, main_flag
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY diagnosis_time DESC LIMIT 20
    """

    # Query vital signs for consciousness-level indicators
    vitals_sql = f"""
    SELECT breathe, pulse, heart_rate, temperature, systolic_pressure, diastolic_pressure
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY measure_time DESC LIMIT 1
    """

    # Query medication orders for sedation medications
    sedation_sql = f"""
    SELECT order_name, once_dose, dose_unit, frequency, usage, order_class, order_type
    FROM order_inpatient
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY order_begin_time DESC LIMIT 30
    """

    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admission_sql}
    )

    diagnosis_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": diagnosis_sql}
    )

    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vitals_sql}
    )

    sedation_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sedation_sql}
    )

    # Parse results
    data = {
        "admission": [],
        "diagnoses": [],
        "vitals": [],
        "medications": []
    }

    if admission_result:
        result_text = admission_result.get("result", "") if isinstance(admission_result, dict) else str(admission_result)
        try:
            parsed = json.loads(result_text)
            if isinstance(parsed, list) and len(parsed) > 0:
                data["admission"] = parsed[0].get("result", []) if isinstance(parsed[0], dict) else []
                # Handle nested result structure
                if isinstance(data["admission"], list) and len(data["admission"]) > 0:
                    data["admission"] = data["admission"]
        except (json.JSONDecodeError, TypeError, KeyError):
            pass

    if diagnosis_result:
        result_text = diagnosis_result.get("result", "") if isinstance(diagnosis_result, dict) else str(diagnosis_result)
        try:
            parsed = json.loads(result_text)
            if isinstance(parsed, list) and len(parsed) > 0:
                data["diagnoses"] = parsed[0].get("result", []) if isinstance(parsed[0], dict) else []
        except (json.JSONDecodeError, TypeError, KeyError):
            pass

    if vitals_result:
        result_text = vitals_result.get("result", "") if isinstance(vitals_result, dict) else str(vitals_result)
        try:
            parsed = json.loads(result_text)
            if isinstance(parsed, list) and len(parsed) > 0:
                data["vitals"] = parsed[0].get("result", []) if isinstance(parsed[0], dict) else []
        except (json.JSONDecodeError, TypeError, KeyError):
            pass

    if sedation_result:
        result_text = sedation_result.get("result", "") if isinstance(sedation_result, dict) else str(sedation_result)
        try:
            parsed = json.loads(result_text)
            if isinstance(parsed, list) and len(parsed) > 0:
                data["medications"] = parsed[0].get("result", []) if isinstance(parsed[0], dict) else []
        except (json.JSONDecodeError, TypeError, KeyError):
            pass

    return data


def assess_feature_1(admission_data: list, diagnoses: list) -> dict:
    """
    Feature 1: Acute Onset or Fluctuating Course
    Check for acute change in mental status or fluctuating course documented in records.
    """
    evidence = []
    positive = False

    # Combine all text fields for analysis
    text_fields = []
    for record in admission_data:
        if isinstance(record, dict):
            for field in ["chief_complaints", "present_illness", "physical_examination",
                          "admission_diagnosis", "initial_diagnosis", "modified_diagnosis"]:
                val = record.get(field, "")
                if val:
                    text_fields.append(str(val))

    # Check diagnoses
    for diag in diagnoses:
        if isinstance(diag, dict):
            name = str(diag.get("diagnosis_name", ""))
            if name:
                text_fields.append(name)

    combined_text = " ".join(text_fields).lower()

    # Keywords for acute onset
    acute_keywords = ["acute onset", "acute change", "sudden onset", "sudden severe",
                      "sudden loss", "sudden deterioration", "sudden decline",
                      "acute confusion", "acute delirium", "new onset", "new confusion",
                      "acute respiratory failure", "acute illness", "acute admission",
                      "acute intoxication", "elevated blood alcohol",
                      "acute, fluctuating course", "altered mental status",
                      "positive blood alcohol", "acute condition",
                      "depressed consciousness", "depressed level of consciousness",
                      "acute hemorrhage", "acute stroke", "acute subdural",
                      "acute epidural", "acute subarachnoid", "ruptured aneurysm",
                      "traumatic brain injury", "intracranial hemorrhage"]
    # Keywords for fluctuating course
    fluctuating_keywords = ["fluctuat", "waxing and waning", "comes and goes",
                           "intermittent confusion", "altered mental status",
                           "fluctuating course",
                           "fluctuating inattention", "fluctuating confusion",
                           "fluctuating mental", "waxing", "waning"]

    for keyword in acute_keywords:
        if keyword in combined_text:
            evidence.append(f"Acute onset indicated by: '{keyword}'")
            positive = True
            break

    for keyword in fluctuating_keywords:
        if keyword in combined_text:
            evidence.append(f"Fluctuating course indicated by: '{keyword}'")
            positive = True
            break

    # Check for delirium diagnosis
    if "delirium" in combined_text:
        if not positive:
            evidence.append("Delirium diagnosis present, suggesting acute onset or fluctuating course")
            positive = True

    return {
        "feature": "Feature 1: Acute Onset or Fluctuating Course",
        "positive": positive,
        "evidence": evidence
    }


def assess_feature_2(admission_data: list) -> dict:
    """
    Feature 2: Inattention
    Check for documented inattention, difficulty focusing, or errors on attention testing.
    """
    evidence = []
    positive = False

    text_fields = []
    for record in admission_data:
        if isinstance(record, dict):
            for field in ["chief_complaints", "present_illness", "physical_examination"]:
                val = record.get(field, "")
                if val:
                    text_fields.append(str(val))

    combined_text = " ".join(text_fields).lower()

    # Keywords for inattention
    inattention_keywords = ["inattent", "cannot focus", "difficulty focusing",
                           "poor concentration", "unable to concentrate",
                           "distract", "lack of focus", "errors on",
                           "stops early", "stops halfway", "cannot complete",
                           "spelling errors", "serial sevens", "months backward",
                           "attention screening", "impaired attention",
                           "fluctuating attention", "poor attention",
                           "attention deficit", "unable to sustain attention",
                           "cannot sustain attention", "loss of attention",
                           "decreased attention", "attention difficult",
                           "sustain attention", "attention impairment",
                           "wanders in attention", "attention lapses",
                           "unresponsive to voice", "does not follow",
                           "command following inconsistent", "inconsistent command",
                           "cannot engage", "unable to engage",
                           "briefly engages", "when engaged",
                           "inconsistent responsiveness", "variable responsiveness"]
    # More specific clinical indicators
    inattention_specific = ["inattentive", "inattent", "errors on orientation",
                           "starts months backward but stops",
                           "cannot maintain attention", "difficulty maintaining focus",
                           "impaired attention", "fluctuating attention",
                           "unable to sustain attention", "cannot sustain attention",
                           "unable to perform backward", "cannot spell backward",
                           "backward spelling", "cannot spell backwards",
                           "attention impaired", "attention is impaired",
                           "attention difficulty", "attention deficit",
                           "does not follow commands",
                           "no command following", "cannot follow commands"]

    for keyword in inattention_specific:
        if keyword in combined_text:
            evidence.append(f"Inattention indicated by: '{keyword}'")
            positive = True
            break

    if not positive:
        for keyword in inattention_keywords:
            if keyword in combined_text:
                evidence.append(f"Inattention suggested by: '{keyword}'")
                positive = True
                break

    return {
        "feature": "Feature 2: Inattention",
        "positive": positive,
        "evidence": evidence
    }


def assess_sedation_and_consciousness(admission_data: list, medications: list) -> dict:
    """
    Assess RASS level and sedation status from clinical descriptions and medication orders.
    Returns RASS estimate, whether deeply sedated/unarousable, and evidence.
    """
    evidence = []
    rass = 0  # Default alert and calm
    deeply_sedated = False
    mechanically_ventilated = False

    text_fields = []
    for record in admission_data:
        if isinstance(record, dict):
            for field in ["present_illness", "physical_examination", "chief_complaints",
                          "admission_diagnosis", "initial_diagnosis"]:
                val = record.get(field, "")
                if val:
                    text_fields.append(str(val))

    combined_text = " ".join(text_fields).lower()

    # Check medication orders for sedation indicators
    med_names = []
    for med in medications:
        if isinstance(med, dict):
            name = str(med.get("order_name", "")).lower()
            mtype = str(med.get("order_type", "")).lower()
            med_names.append(name)
            # Check for mechanical ventilation
            if "ventilat" in name or "ventilat" in mtype:
                mechanically_ventilated = True
                evidence.append("Mechanical ventilation order present")
            # Check for sedation-related medications
            sedation_keywords = ["propofol", "fentanyl", "midazolam", "dexmedetomidine",
                                "versed", "diprivan", "precedex", "pentobarbital",
                                "thiopental", "ketamine"]
            for kw in sedation_keywords:
                if kw in name:
                    evidence.append(f"Sedation medication ordered: '{med.get('order_name', '')}'")

    # Check for deep sedation indicators in clinical text
    deep_sedation_keywords = [
        "deeply sedated", "deep sedation", "unarousable", "comatose", "coma",
        "not following commands", "does not follow commands",
        "ventilator-dependent", "ventilator dependent",
        "no spontaneous breaths", "without spontaneous breaths",
        "no spontaneous respirations", "no spontaneous breathing",
        "not initiating breaths", "unresponsive to stimuli",
        "no response to stimuli", "no purposeful movement",
        "no motor response", "gcs 3", "gcs3",
        "no eye opening", "no verbal response",
        "intubated and sedated", "intubated; deeply sedated"
    ]

    for keyword in deep_sedation_keywords:
        if keyword in combined_text:
            deeply_sedated = True
            evidence.append(f"Deep sedation/coma indicator: '{keyword}'")
            break

    # Also check for general unresponsiveness patterns
    if not deeply_sedated:
        unresponsive_patterns = [
            "unresponsiveness", "unresponsive", "no spontaneous breath",
            "ventilator-dependent", "no spontaneous",
            "deeply sedated"
        ]
        for pat in unresponsive_patterns:
            if pat in combined_text:
                deeply_sedated = True
                evidence.append(f"Deep sedation/coma indicator: '{pat}'")
                break

    # Determine RASS based on clinical description hierarchy
    # Check from most severe to least
    rass_keywords = {
        -5: ["no response to noxious stimuli", "no response to pain",
             "no motor response to pain", "unresponsive to all stimuli"],
        -4: ["stuporous", "comatose", "coma", "no response to voice",
             "no purposeful response", "not following commands",
             "does not follow commands",
             "ventilator-dependent without spontaneous breaths",
             "without spontaneous breaths",
             "no spontaneous breaths", "not initiating breaths"],
        -3: ["requires vigorous stimulation", "very difficult to arouse",
             "opens eyes to pain", "opens eyes to painful",
             "opens eyes to pain only", "eye opening to pain",
             "eye opening to painful stimulation",
             "opens eyes to noxious", "localizes to pain", "posturing"],
        -2: ["requires stimulation", "requires gentle stimulation",
             "difficult to arouse", "obtunded"],
        -1: ["mildly drowsy", "drowsy but arousable", "drowsy but easily arousable",
             "lethargic but arousable", "alert to voice",
             "briefly drowsy", "drowsy on arousal", "drowsy when aroused",
             "briefly drowsy on arousal", "drowsy upon arousal",
             "arousable to voice", "arousable with light sedation",
             "calm and arousable", "arouses to voice",
             "arousable to verbal stimulus", "moderately sedated",
             "lightly sedated", "light sedation", "somnolent"],
    }

    for rass_level, keywords in rass_keywords.items():
        for keyword in keywords:
            if keyword in combined_text:
                rass = rass_level
                evidence.append(f"RASS {rass_level} indicated by: '{keyword}'")
                break
        if rass != 0:
            break

    # If deeply sedated keywords found but RASS not yet set
    if deeply_sedated and rass == 0:
        rass = -4
        evidence.append("RASS estimated at -4 due to deep sedation indicators")

    # General consciousness alteration check
    if rass == 0:
        general_loc = ["altered consciousness", "altered mental status", "decreased consciousness",
                      "not alert", "fluctuating alertness", "fluctuating level of consciousness",
                      "confus", "deliri"]
        for keyword in general_loc:
            if keyword in combined_text:
                rass = -1
                evidence.append(f"Altered LOC suggested by: '{keyword}' → RASS -1")
                break

    return {
        "rass_estimate": rass,
        "deeply_sedated_unarousable": deeply_sedated,
        "mechanically_ventilated": mechanically_ventilated,
        "evidence": evidence
    }


def assess_feature_3(admission_data: list, sedation_assessment: dict = None) -> dict:
    """
    Feature 3: Altered Level of Consciousness
    Check for altered consciousness: drowsy, lethargic, stuporous, agitated (RASS ≠ 0).
    Uses sedation assessment if available for more accurate RASS estimation.
    """
    evidence = []
    positive = False

    if sedation_assessment:
        rass = sedation_assessment["rass_estimate"]
        evidence = sedation_assessment["evidence"]
    else:
        rass = 0

    # Feature 3 is positive if RASS ≠ 0
    if rass != 0:
        positive = True
    else:
        # Fallback: check clinical text for altered LOC indicators
        text_fields = []
        for record in admission_data:
            if isinstance(record, dict):
                for field in ["present_illness", "physical_examination"]:
                    val = record.get(field, "")
                    if val:
                        text_fields.append(str(val))

        combined_text = " ".join(text_fields).lower()

        loc_keywords = {
            "RASS -1": ["mildly drowsy", "drowsy but arousable", "lethargic",
                         "somnolent", "arousable to voice"],
            "RASS -2": ["requires stimulation", "obtunded", "difficult to arouse"],
            "RASS -3": ["requires vigorous stimulation", "opens eyes to pain"],
            "RASS -4": ["stuporous", "comatose", "coma", "unresponsive"],
            "RASS +1": ["restless", "mildly agitated"],
            "RASS +2": ["agitated", "frequently moving"],
        }

        for rass_level, keywords in loc_keywords.items():
            for keyword in keywords:
                if keyword in combined_text:
                    evidence.append(f"Altered LOC indicated by: '{keyword}' → {rass_level}")
                    positive = True
                    rass = int(rass_level.replace("RASS ", ""))
                    break
            if positive:
                break

        if not positive:
            general_loc = ["altered consciousness", "altered mental status", "decreased consciousness",
                          "not alert", "fluctuating alertness"]
            for keyword in general_loc:
                if keyword in combined_text:
                    evidence.append(f"Altered LOC suggested by: '{keyword}'")
                    positive = True
                    rass = -1
                    break

    return {
        "feature": "Feature 3: Altered Level of Consciousness",
        "positive": positive,
        "rass_estimate": rass,
        "evidence": evidence
    }


def assess_feature_4(admission_data: list, diagnoses: list = None) -> dict:
    """
    Feature 4: Disorganized Thinking
    Check for disorientation, illogical thinking, or inability to follow commands.
    Also checks diagnostic records for delirium diagnoses which imply disorganized thinking.
    """
    evidence = []
    positive = False

    text_fields = []
    for record in admission_data:
        if isinstance(record, dict):
            for field in ["chief_complaints", "present_illness", "physical_examination"]:
                val = record.get(field, "")
                if val:
                    text_fields.append(str(val))

    combined_text = " ".join(text_fields).lower()

    # Keywords for disorganized thinking
    disorganized_keywords = ["disorganiz", "disorient", "confus", "illogical", "incoherent",
                            "unable to follow commands",
                            "cannot follow", "errors on orientation",
                            "incorrect responses", "disoriented to",
                            "orientation errors",
                            "does not follow commands",
                            "no command following",
                            "gaze deviation cannot be overcome",
                            "no volitional", "no antigravity",
                            "inconsistent command following"]

    for keyword in disorganized_keywords:
        if keyword in combined_text:
            evidence.append(f"Disorganized thinking indicated by: '{keyword}'")
            positive = True
            break

    # Check for specific disorientation
    if not positive:
        disorientation_specific = ["disoriented to location", "disoriented to place",
                                  "disoriented to time", "disoriented to person",
                                  "disoriented to hospital", "does not know location",
                                  "does not know where"]
        for keyword in disorientation_specific:
            if keyword in combined_text:
                evidence.append(f"Specific disorientation: '{keyword}'")
                positive = True
                break

    # Check diagnostic records for delirium diagnoses
    if not positive and diagnoses:
        for diag in diagnoses:
            if isinstance(diag, dict):
                name = str(diag.get("diagnosis_name", "")).lower()
                if "delirium" in name:
                    evidence.append(f"Delirium diagnosis present ('{diag.get('diagnosis_name', '')}'), which implies disorganized thinking")
                    positive = True
                    break

    return {
        "feature": "Feature 4: Disorganized Thinking",
        "positive": positive,
        "evidence": evidence
    }


def calculate_cam_icu(feature1: dict, feature2: dict, feature3: dict, feature4: dict) -> dict:
    """
    Apply the CAM-ICU algorithm:
    Positive if Feature 1 AND Feature 2 AND (Feature 3 OR Feature 4)
    """
    f1_pos = feature1["positive"]
    f2_pos = feature2["positive"]
    f3_pos = feature3["positive"]
    f4_pos = feature4["positive"]

    cam_icu_positive = f1_pos and f2_pos and (f3_pos or f4_pos)

    return {
        "cam_icu_positive": cam_icu_positive,
        "cam_icu_result": "Positive" if cam_icu_positive else "Negative",
        "feature_1_acute_onset_fluctuating": "Positive" if f1_pos else "Negative",
        "feature_2_inattention": "Positive" if f2_pos else "Negative",
        "feature_3_altered_loc": "Positive" if f3_pos else "Negative",
        "feature_4_disorganized_thinking": "Positive" if f4_pos else "Negative",
        "algorithm": f"Feature 1 ({'Positive' if f1_pos else 'Negative'}) AND Feature 2 ({'Positive' if f2_pos else 'Negative'}) AND (Feature 3 ({'Positive' if f3_pos else 'Negative'}) OR Feature 4 ({'Positive' if f4_pos else 'Negative'})) = {'Positive' if cam_icu_positive else 'Negative'}"
    }


async def main(patient_id: str):
    """Main function to calculate CAM-ICU for a given patient."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(manager, patient_id)

        admission_data = data.get("admission", [])
        diagnoses = data.get("diagnoses", [])
        vitals = data.get("vitals", [])
        medications = data.get("medications", [])

        # Assess sedation and consciousness level first
        sedation_assessment = assess_sedation_and_consciousness(admission_data, medications)
        rass = sedation_assessment["rass_estimate"]
        deeply_sedated = sedation_assessment["deeply_sedated_unarousable"]

        # Assess Feature 1
        feature1 = assess_feature_1(admission_data, diagnoses)

        # Check if patient is unarousable (RASS -4 or -5)
        # Per CAM-ICU protocol: if RASS is -4 or -5, patient cannot be assessed for delirium
        if rass <= -4 and deeply_sedated:
            feature2 = {
                "feature": "Feature 2: Inattention",
                "positive": False,
                "evidence": ["CANNOT ASSESS: Patient unarousable (RASS ≤ -4); unable to test attention"],
                "unable_to_assess": True
            }
            feature3 = {
                "feature": "Feature 3: Altered Level of Consciousness",
                "positive": True,
                "rass_estimate": rass,
                "evidence": sedation_assessment["evidence"] + [f"RASS {rass}: Unarousable — Feature 3 is POSITIVE by definition"]
            }
            feature4 = {
                "feature": "Feature 4: Disorganized Thinking",
                "positive": False,
                "evidence": ["CANNOT ASSESS: Patient unarousable (RASS ≤ -4); unable to test thinking"],
                "unable_to_assess": True
            }

            # Output results for unarousable patient
            print("=" * 60)
            print("CONFUSION ASSESSMENT METHOD FOR THE ICU (CAM-ICU)")
            print("=" * 60)
            print(f"\nPatient ID: {patient_id}")
            print(f"\n--- Sedation & Consciousness Assessment ---")
            print(f"RASS Estimate: {rass}")
            print(f"Deeply Sedated/Unarousable: {deeply_sedated}")
            for ev in sedation_assessment.get('evidence', []):
                print(f"  - {ev}")

            print(f"\n--- Feature Assessment ---")
            print(f"\n{feature1['feature']}: {'POSITIVE' if feature1['positive'] else 'NEGATIVE'}")
            for ev in feature1.get('evidence', []):
                print(f"  - {ev}")

            print(f"\n{feature2['feature']}: CANNOT ASSESS")
            for ev in feature2.get('evidence', []):
                print(f"  - {ev}")

            print(f"\n{feature3['feature']}: POSITIVE")
            if feature3.get('rass_estimate') is not None:
                print(f"  RASS estimate: {feature3['rass_estimate']}")
            for ev in feature3.get('evidence', []):
                print(f"  - {ev}")

            print(f"\n{feature4['feature']}: CANNOT ASSESS")
            for ev in feature4.get('evidence', []):
                print(f"  - {ev}")

            print(f"\n--- CAM-ICU Result ---")
            print(f"\n⚠️  CAM-ICU: UNABLE TO ASSESS")
            print(f"\nReason: Patient is unarousable (RASS {rass}).")
            print("Per CAM-ICU protocol, delirium assessment requires the patient to be")
            print("arousable to at least mild stimulation (RASS ≥ -3). At RASS -4 or -5,")
            print("Features 2 (Inattention) and 4 (Disorganized Thinking) cannot be tested.")
            print("\nClinical Implication:")
            print("  - The patient is in a coma/deep sedation state, not delirium per se.")
            print("  - Lighten sedation to achieve RASS ≥ -3 before reassessing with CAM-ICU.")
            print("  - Continue serial RASS assessments to track arousal level.")
            print("  - Once arousable, reassess with full CAM-ICU at least every 8-12 hours.")

            # JSON output
            print(f"\n--- JSON Output ---")
            output = {
                "patient_id": patient_id,
                "cam_icu_result": "Unable to Assess",
                "reason": f"Patient unarousable (RASS {rass}); cannot test Features 2 and 4",
                "feature_1_acute_onset_fluctuating": "Positive" if feature1['positive'] else "Negative",
                "feature_2_inattention": "Unable to Assess",
                "feature_3_altered_loc": "Positive",
                "feature_4_disorganized_thinking": "Unable to Assess",
                "rass_estimate": rass,
                "deeply_sedated_unarousable": deeply_sedated,
                "recommendation": "Lighten sedation to RASS >= -3 before reassessing CAM-ICU",
                "feature_details": {
                    "feature1": feature1,
                    "feature2": feature2,
                    "feature3": feature3,
                    "feature4": feature4
                }
            }
            print(json.dumps(output, indent=2))

        else:
            # Patient is arousable enough for full CAM-ICU assessment
            feature2 = assess_feature_2(admission_data)
            feature3 = assess_feature_3(admission_data, sedation_assessment)
            feature4 = assess_feature_4(admission_data, diagnoses)

            # Calculate CAM-ICU
            result = calculate_cam_icu(feature1, feature2, feature3, feature4)

            # Output results
            print("=" * 60)
            print("CONFUSION ASSESSMENT METHOD FOR THE ICU (CAM-ICU)")
            print("=" * 60)
            print(f"\nPatient ID: {patient_id}")
            print(f"\n--- Sedation & Consciousness Assessment ---")
            print(f"RASS Estimate: {rass}")
            for ev in sedation_assessment.get('evidence', []):
                print(f"  - {ev}")

            print(f"\n--- Feature Assessment ---")
            print(f"\n{feature1['feature']}: {'POSITIVE' if feature1['positive'] else 'NEGATIVE'}")
            for ev in feature1.get('evidence', []):
                print(f"  - {ev}")

            print(f"\n{feature2['feature']}: {'POSITIVE' if feature2['positive'] else 'NEGATIVE'}")
            for ev in feature2.get('evidence', []):
                print(f"  - {ev}")

            print(f"\n{feature3['feature']}: {'POSITIVE' if feature3['positive'] else 'NEGATIVE'}")
            if feature3.get('rass_estimate') is not None:
                print(f"  RASS estimate: {feature3['rass_estimate']}")
            for ev in feature3.get('evidence', []):
                print(f"  - {ev}")

            print(f"\n{feature4['feature']}: {'POSITIVE' if feature4['positive'] else 'NEGATIVE'}")
            for ev in feature4.get('evidence', []):
                print(f"  - {ev}")

            print(f"\n--- CAM-ICU Result ---")
            print(f"\nAlgorithm: {result['algorithm']}")
            print(f"\nCAM-ICU: {result['cam_icu_result']}")

            if result['cam_icu_positive']:
                print("\n⚠️  DELIRIUM DETECTED - Enhanced monitoring and delirium workup required.")
                print("   Consider escalation to higher level of care, especially with elevated acuity scores.")
            else:
                print("\nNo delirium detected at this assessment. Continue routine monitoring.")

            # JSON output
            print(f"\n--- JSON Output ---")
            output = {
                "patient_id": patient_id,
                "cam_icu_result": result["cam_icu_result"],
                "feature_1_acute_onset_fluctuating": result["feature_1_acute_onset_fluctuating"],
                "feature_2_inattention": result["feature_2_inattention"],
                "feature_3_altered_loc": result["feature_3_altered_loc"],
                "feature_4_disorganized_thinking": result["feature_4_disorganized_thinking"],
                "rass_estimate": feature3.get("rass_estimate", 0),
                "deeply_sedated_unarousable": deeply_sedated,
                "feature_details": {
                    "feature1": feature1,
                    "feature2": feature2,
                    "feature3": feature3,
                    "feature4": feature4
                }
            }
            print(json.dumps(output, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CAM-ICU Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient ID in the EHR system")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
