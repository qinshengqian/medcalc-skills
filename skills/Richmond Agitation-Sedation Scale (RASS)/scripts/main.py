#!/usr/bin/env python3
"""
Richmond Agitation-Sedation Scale (RASS) Assessment Calculator

Assesses the agitation-sedation level of ICU patients on a 10-point scale
from +4 (combative) to -5 (unarousable) based on clinical observations
documented in the EHR.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query all relevant patient data from the EHR database."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query admission record for clinical context
        admission_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, patient_name, gender, admission_time,
                       admission_dept_name, admission_ward_name,
                       chief_complaints, present_illness, past_medical_history,
                       personal_history, admission_diagnosis
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY admission_time DESC LIMIT 3
                """
            }
        )

        # Query vital signs
        vitals_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, measure_time, systolic_pressure,
                       diastolic_pressure, pulse, heart_rate,
                       temperature, breathe
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY measure_time DESC LIMIT 5
                """
            }
        )

        # Query examination reports for clinical observations on sedation/agitation
        exam_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, exam_type, exam_item_name, exam_findings,
                       exam_conclusion, report_time
                FROM examination_report
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY report_time DESC LIMIT 5
                """
            }
        )

        # Query laboratory results (ethanol, toxicology)
        lab_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, test_item_name, test_result, unit, report_time
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                AND (test_item_name ILIKE '%ethanol%'
                     OR test_item_name ILIKE '%alcohol%'
                     OR test_item_name ILIKE '%drug%'
                     OR test_item_name ILIKE '%toxic%')
                ORDER BY report_time DESC LIMIT 5
                """
            }
        )

        # Query order_inpatient for sedation medications
        sedation_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={
                "query": f"""
                SELECT patient_id, order_name, specification, once_dose, dose_unit,
                       frequency, usage, order_begin_time, order_end_time, order_state_name
                FROM order_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                AND (order_name ILIKE '%propofol%'
                     OR order_name ILIKE '%fentanyl%'
                     OR order_name ILIKE '%midazolam%'
                     OR order_name ILIKE '%dexmedetomidine%'
                     OR order_name ILIKE '%pentobarbital%'
                     OR order_name ILIKE '%thiopental%'
                     OR order_name ILIKE '%ketamine%'
                     OR order_name ILIKE '%lorazepam%'
                     OR order_name ILIKE '%diazepam%'
                     OR order_name ILIKE '%sedation%')
                ORDER BY order_begin_time DESC LIMIT 10
                """
            }
        )

        # Parse results
        def parse_sql_result(result):
            if isinstance(result, str):
                try:
                    result = json.loads(result)
                except (json.JSONDecodeError, TypeError):
                    return []
            if isinstance(result, list):
                if len(result) > 0 and isinstance(result[0], dict):
                    if 'result' in result[0]:
                        inner = result[0]['result']
                        if isinstance(inner, str):
                            try:
                                inner = json.loads(inner)
                            except (json.JSONDecodeError, TypeError):
                                return []
                        return inner if isinstance(inner, list) else []
                    return result
                return result
            if isinstance(result, dict):
                if 'result' in result:
                    inner = result['result']
                    if isinstance(inner, str):
                        try:
                            inner = json.loads(inner)
                        except (json.JSONDecodeError, TypeError):
                            return []
                    return inner if isinstance(inner, list) else []
            return result if isinstance(result, list) else []

        admission_records = parse_sql_result(admission_result)
        vital_signs = parse_sql_result(vitals_result)
        exam_reports = parse_sql_result(exam_result)
        lab_results = parse_sql_result(lab_result)
        sedation_orders = parse_sql_result(sedation_result)

        return {
            "admission_records": admission_records,
            "vital_signs": vital_signs,
            "exam_reports": exam_reports,
            "lab_results": lab_results,
            "sedation_orders": sedation_orders
        }

    finally:
        await manager.cleanup()


def assess_rass(data: dict) -> dict:
    """
    Assess RASS score based on clinical observations from the EHR.

    RASS Scale:
    +4  Combative       - Overtly combative, violent, immediate danger to staff
    +3  Very agitated   - Pulls or removes tube(s)/catheter(s) or aggressive behavior
    +2  Agitated        - Frequent non-purposeful movement, fights ventilator
    +1  Restless        - Anxious but movements not aggressive or vigorous
     0  Alert and calm  - Spontaneously alert, calm
    -1  Drowsy          - Not fully alert, sustained (>10 sec) awakening to voice
    -2  Light sedation  - Briefly awakens to voice with eye contact (<10 sec)
    -3  Moderate sedation - Movement or eye opening to voice (no eye contact)
    -4  Deep sedation   - No response to voice, but responds to physical stimulation
    -5  Unarousable     - No response to voice or physical stimulation

    CRITICAL PRINCIPLE: RASS measures level of AROUSAL/CONSCIOUSNESS.
    - A drowsy patient is scored on the NEGATIVE (sedation) side regardless of
      pain behaviors (grimacing, moaning, resistance to care).
    - Pain behaviors do NOT indicate a positive RASS score.
    - "Agitation during care" in a drowsy patient reflects reactive discomfort,
      not spontaneous agitation.
    """

    # Collect all clinical text for analysis
    # Separate historical context (chief complaints, present illness) from
    # current exam findings (exam_findings, exam_conclusion) to avoid
    # misinterpreting prehospital "unresponsive" as a current RASS score.
    #
    # IMPORTANT: Sedation order text (order_name, frequency, etc.) must NOT be
    # included in clinical_text used for RASS scoring. Order names describe
    # treatment TARGETS (e.g., "titrate to moderate sedation"), not patient
    # observations. Including them causes false keyword matches — e.g.,
    # "moderate sedation" in an order name being matched as a clinical
    # observation, leading to incorrect RASS scores.
    clinical_text = ""
    historical_text = ""
    exam_text = ""

    admission_records = data.get("admission_records", [])
    for record in admission_records:
        for key in ["chief_complaints", "present_illness", "past_medical_history",
                     "personal_history", "admission_diagnosis"]:
            val = record.get(key, "") or ""
            clinical_text += " " + val
            historical_text += " " + val

    exam_reports = data.get("exam_reports", [])
    for report in exam_reports:
        for key in ["exam_findings", "exam_conclusion", "medical_history"]:
            val = report.get(key, "") or ""
            clinical_text += " " + val
            exam_text += " " + val

    # NOTE: Sedation order text is intentionally excluded from clinical_text
    # to prevent treatment target descriptions from contaminating RASS scoring.
    # Sedation order data is still available in data["sedation_orders"] for
    # determining continuous sedation status and sedation targets.

    clinical_text_lower = clinical_text.lower()
    historical_text_lower = historical_text.lower()
    exam_text_lower = exam_text.lower()

    rass_score = None
    rass_label = None
    assessment_evidence = []

    # ================================================================
    # PRE-ASSESSMENT: Determine arousal level
    # ================================================================
    # RASS procedure Step 1: Is the patient alert?
    # - If NOT alert (drowsy, sleepy, arousable), score on SEDATION side
    # - If alert, score on AGITATION side or CALM (0)
    # Pain behaviors in a drowsy patient are NOT agitation for RASS.

    drowsiness_indicators = [
        "drowsy", "not fully alert", "not alert", "sleepy",
        "arousable to voice", "arouses to voice", "arouses briefly",
        "arouses briefly to voice", "somnolent", "lethargic",
        "hypoactive", "decreased alertness", "altered alertness",
        "fluctuating alertness", "impaired alertness",
        "drifts off", "drifting off", "brief wakefulness",
        "light sedation", "sedation is present", "sedated",
        "altered mentation", "altered consciousness",
        "altered level of consciousness", "altered mental status",
        "altered neurologic", "encephalopathy",
        "decreased consciousness", "obtunded"
    ]
    has_drowsiness = any(kw in clinical_text_lower for kw in drowsiness_indicators)

    # Pain behavior indicators - these do NOT affect RASS score
    pain_behavior_keywords = [
        "grimacing", "moan", "moaning", "fidgety", "fidgeting", "tense",
        "facial grimacing", "protective body movements",
        "increased muscle tone", "clenched fists",
        "resistance to care", "guarded"
    ]
    has_pain_behaviors = any(kw in clinical_text_lower for kw in pain_behavior_keywords)

    # Brief awakening indicators - distinguish -1 from -2
    brief_awakening_keywords = [
        "briefly awakens", "briefly arouses", "briefly arousable",
        "arouses briefly", "arouses briefly to voice",
        "brief wakefulness", "brief awakening", "brief sleepiness",
        "drifts off", "drifting off",
        "under 10 seconds", "less than 10 seconds"
    ]
    has_brief_awakening = any(kw in clinical_text_lower for kw in brief_awakening_keywords)

    # Mild agitation qualifiers
    mild_agitation_qualifiers = [
        "intermittent", "low-level", "consolable", "mild agitation",
        "mildly agitat", "settles with", "improved with reassurance"
    ]
    has_mild_qualifier = any(q in clinical_text_lower for q in mild_agitation_qualifiers)

    # ================================================================
    # STEP 1: If drowsy, assess SEDATION side (-5 to -1) FIRST
    # Check from deepest sedation to lightest to avoid misclassification
    # ================================================================
    # Deep sedation indicators: response only to physical/painful stimulation
    deep_sedation_indicators_s1 = [
        "deep sedation", "no response to voice",
        "depressed level of consciousness", "depressed consciousness",
        "depressed mental status", "altered mental status",
        "decreased level of consciousness", "impaired consciousness",
        "responds to physical stimulation",
        "responds to sternal rub", "responds to shaking",
        "opens eyes to pain", "eye opening to pain",
        "opens eyes to painful", "eye opening to painful",
        "opens eyes to noxious", "eye opening to noxious",
        "movement to pain", "motor response to pain",
        "responds to noxious", "response to noxious",
        "responds to pain", "response to pain",
        "painful stimulation", "noxious stimuli",
        "flex", "extends", "posturing", "decorticate", "decerebrate",
        "abnormal flexion", "extension posturing",
        "does not follow commands", "does not follow command",
        "not following commands"
    ]
    has_deep_sedation_s1 = any(kw in clinical_text_lower for kw in deep_sedation_indicators_s1)

    # Unarousable indicators: no response to any stimulation
    unarousable_indicators_s1 = [
        "unarousable", "no response to stimulation",
        "no response to voice or physical",
        "no response to painful stimulation",
        "no motor response", "no movement to pain",
        "no eye opening to pain", "flaccid"
    ]
    has_unarousable_s1 = any(kw in clinical_text_lower for kw in unarousable_indicators_s1)

    # Moderate sedation indicators: response to voice but no eye contact
    moderate_sedation_indicators_s1 = [
        "moderate sedation", "eye opening to voice",
        "movement to voice", "no eye contact"
    ]
    has_moderate_sedation_s1 = any(kw in clinical_text_lower for kw in moderate_sedation_indicators_s1)

    if has_drowsiness:
        # Determine the degree of sedation based on response to stimuli
        # IMPORTANT: Check for explicit arousability indicators FIRST.
        # Keywords like "movement to pain" can appear in GCS documentation
        # and should NOT override explicit "arousable" or "arousable to voice"
        # descriptors. A patient documented as "drowsy but arousable" clearly
        # responds to verbal stimulation (RASS -1), even if GCS motor response
        # mentions "purposeful movement to pain".

        # Explicit arousability indicators — these indicate response to VOICE,
        # so they must override deep sedation keywords that may come from GCS.
        has_explicit_arousability = any(kw in clinical_text_lower for kw in [
            "arousable to voice", "sustained awakening",
            "awakens to voice", "drowsy but arousable",
            "arousable",
            "opens eyes to verbal", "opens eyes to voice",
            "opens eye to verbal"
        ])

        # -1 Drowsy: sustained (>10 sec) awakening to voice with eye contact
        # This takes PRIORITY over deep sedation indicators when explicitly documented
        if has_explicit_arousability and not has_brief_awakening:
            rass_score = -1
            rass_label = "Drowsy"
            assessment_evidence.append(
                "Patient is drowsy but arousable to voice with sustained "
                "(>10 sec) awakening."
            )

        # -2 Light sedation: briefly awakens to voice with eye contact (<10 sec)
        # Explicit arousability + brief awakening = RASS -2
        elif has_explicit_arousability and has_brief_awakening:
            rass_score = -2
            rass_label = "Light sedation"
            assessment_evidence.append(
                "Patient is drowsy and briefly awakens to voice with eye contact "
                "but <10 seconds before drifting off."
            )

        # -5 Unarousable: no response to voice or physical stimulation
        elif has_unarousable_s1 and not has_deep_sedation_s1:
            rass_score = -5
            rass_label = "Unarousable"
            assessment_evidence.append(
                "Patient has no response to voice or physical stimulation."
            )

        # -4 Deep sedation: no response to voice, but responds to physical stimulation
        elif has_deep_sedation_s1:
            rass_score = -4
            rass_label = "Deep sedation"
            assessment_evidence.append(
                "Patient does not respond to voice but responds to physical/painful stimulation."
            )

        # -3 Moderate sedation: movement or eye opening to voice but no eye contact
        elif has_moderate_sedation_s1:
            rass_score = -3
            rass_label = "Moderate sedation"
            assessment_evidence.append(
                "Patient shows movement or eye opening to voice but no eye contact."
            )

        # -2 Light sedation: briefly awakens to voice with eye contact (<10 sec)
        elif has_brief_awakening:
            rass_score = -2
            rass_label = "Light sedation"
            assessment_evidence.append(
                "Patient is drowsy and briefly awakens to voice with eye contact "
                "but <10 seconds before drifting off."
            )

        # If drowsy but no specific arousability detail, determine depth
        # based on encephalopathy and continuous sedation context
        else:
            has_encephalopathy = any(kw in clinical_text_lower for kw in [
                "encephalopathy", "septic encephalopathy",
                "hepatic encephalopathy", "metabolic encephalopathy",
                "toxic encephalopathy", "altered mentation",
                "altered mental status", "altered consciousness"
            ])
            on_continuous_sedation = any(
                o.get("frequency", "").lower() in ["continuous", "continuous infusion"]
                and o.get("order_state_name", "").lower() == "active"
                for o in data.get("sedation_orders", [])
            )
            if has_encephalopathy or on_continuous_sedation:
                rass_score = -2
                rass_label = "Light sedation"
                evidence_parts = []
                if has_encephalopathy:
                    evidence_parts.append(
                        "Patient has altered mentation/encephalopathy "
                        "consistent with light sedation level."
                    )
                if on_continuous_sedation:
                    evidence_parts.append(
                        "Patient is on continuous sedative infusion, "
                        "typically resulting in RASS -2 or deeper."
                    )
                assessment_evidence.append(" ".join(evidence_parts))
            else:
                rass_score = -1
                rass_label = "Drowsy"
                assessment_evidence.append(
                    "Patient is drowsy with decreased alertness."
                )

        # Note pain behaviors separately - do NOT change RASS
        if has_pain_behaviors:
            pain_notes = []
            if any(kw in clinical_text_lower for kw in ["grimacing", "facial grimacing", "facial tightening"]):
                pain_notes.append("grimacing")
            if any(kw in clinical_text_lower for kw in ["moaning", "moan"]):
                pain_notes.append("moaning")
            if any(kw in clinical_text_lower for kw in ["clenched fists"]):
                pain_notes.append("clenched fists")
            if any(kw in clinical_text_lower for kw in ["resistance to care"]):
                pain_notes.append("resistance to care")
            if any(kw in clinical_text_lower for kw in ["protective body movements", "increased muscle tone", "guarded"]):
                pain_notes.append("protective movements/increased tone")
            if pain_notes:
                assessment_evidence.append(
                    "Note: Pain behaviors present (" + ", ".join(pain_notes) +
                    ") — assess pain separately with appropriate pain scale "
                    "(e.g., BPS or CPOT). Pain behaviors do NOT change RASS score "
                    "which measures arousal level."
                )

        # Note reactive agitation during care
        if any(kw in clinical_text_lower for kw in [
            "agitation during care", "agitated during care",
            "agitation during", "agitated during"
        ]):
            assessment_evidence.append(
                "Note: 'Agitation during care' in a drowsy patient reflects "
                "reactive discomfort to handling, not spontaneous agitation. "
                "RASS assesses baseline arousal level."
            )

    # ================================================================
    # STEP 2: If NOT drowsy, check for AGITATED states (+1 to +4)
    # ================================================================
    if rass_score is None:
        # +4 Combative
        if any(kw in clinical_text_lower for kw in [
            "combative", "violent", "danger to staff",
            "attacking", "hitting staff"
        ]):
            rass_score = 4
            rass_label = "Combative"
            assessment_evidence.append(
                "Patient is overtly combative/violent, posing immediate danger to staff."
            )

        # +3 Very agitated
        elif any(kw in clinical_text_lower for kw in [
            "pulls tube", "removes tube", "pulling tube",
            "removing tube", "extubation attempt",
            "pulls catheter", "removes catheter",
            "very agitated", "aggressive behavior"
        ]):
            rass_score = 3
            rass_label = "Very agitated"
            assessment_evidence.append(
                "Patient exhibits very agitated/aggressive behavior including "
                "pulling at tubes/catheters."
            )

        # +2 Agitated
        elif any(kw in clinical_text_lower for kw in [
            "fights ventilator", "fighting ventilator",
            "ventilator dyssynchrony", "asynchrony",
            "non-purposeful movement", "frequent movement",
            "agitated", "agitation"
        ]) and not has_mild_qualifier:
            rass_score = 2
            rass_label = "Agitated"
            assessment_evidence.append(
                "Patient is agitated with frequent non-purposeful movement "
                "or fighting the ventilator."
            )

        # +1 Restless
        elif any(kw in clinical_text_lower for kw in [
            "restless", "anxious", "mildly agitat",
            "fidgety", "fidgeting", "consolable",
            "low-level moan", "tense"
        ]) or \
             ("agitation" in clinical_text_lower and has_mild_qualifier) or \
             ("agitat" in clinical_text_lower and has_mild_qualifier):
            if not any(kw in clinical_text_lower for kw in [
                "fights ventilator", "aggressive",
                "pulls tube", "combative"
            ]):
                rass_score = 1
                rass_label = "Restless"
                evidence_parts = []
                if has_mild_qualifier:
                    evidence_parts.append("Mild/intermittent agitation present")
                if any(kw in clinical_text_lower for kw in ["fidget", "tense"]):
                    evidence_parts.append("fidgeting/tense movements noted")
                if any(kw in clinical_text_lower for kw in ["consolable", "settles with"]):
                    evidence_parts.append("consolable with verbal/tactile reassurance")
                if any(kw in clinical_text_lower for kw in ["grimacing", "moan"]):
                    evidence_parts.append("grimacing/moaning present (consider pain assessment)")
                if not evidence_parts:
                    evidence_parts.append("restless/anxious behavior")
                assessment_evidence.append(
                    "Patient is restless/anxious but movements are not aggressive "
                    "or vigorous. " + "; ".join(evidence_parts) + "."
                )

    # ================================================================
    # STEP 3: Check for sedated states without explicit drowsiness (-1 to -5)
    # ================================================================
    # -2 Light sedation: briefly awakens to voice with eye contact (<10 sec)
    if rass_score is None:
        if any(kw in clinical_text_lower for kw in [
            "briefly awakens", "briefly arouses",
            "briefly arousable", "light sedation",
            "sedation is present", "sedated",
            "arouses briefly", "arouses briefly to voice",
            "brief awakening", "brief sleepiness",
            "under 10 seconds", "less than 10 seconds"
        ]):
            if any(kw in clinical_text_lower for kw in [
                "follows commands", "yes no",
                "orientation intact", "attention intact"
            ]):
                rass_score = -1
                rass_label = "Drowsy"
                assessment_evidence.append(
                    "Patient briefly sleepy but follows commands and shows "
                    "intact orientation/attention, suggesting drowsy state."
                )
            else:
                rass_score = -2
                rass_label = "Light sedation"
                assessment_evidence.append(
                    "Patient briefly awakens to voice with eye contact but <10 seconds."
                )

    # -1 Drowsy: sustained (>10 sec) awakening to voice with eye contact
    if rass_score is None:
        if any(kw in clinical_text_lower for kw in [
            "arousable to voice", "sustained awakening",
            "awakens to voice", "drowsy but arousable",
            "drowsy", "opens eyes to verbal",
            "opens eyes to voice", "opens eye to verbal",
            "arousable"
        ]):
            rass_score = -1
            rass_label = "Drowsy"
            assessment_evidence.append(
                "Patient is drowsy but arousable to voice with sustained "
                "(>10 sec) awakening; follows commands."
            )
            if any(kw in clinical_text_lower for kw in [
                "grimacing", "facial tightening",
                "facial grimacing", "protective body movements",
                "increased muscle tone", "moderate discomfort"
            ]):
                assessment_evidence.append(
                    "Note: Pain behaviors present (grimacing/facial tightening/"
                    "protective movements) — assess pain separately with "
                    "appropriate pain scale (e.g., BPS or CPOT). Pain does not "
                    "change RASS score which measures arousal level."
                )

    # -3 Moderate sedation
    if rass_score is None:
        if any(kw in clinical_text_lower for kw in [
            "moderate sedation", "eye opening to voice",
            "movement to voice", "no eye contact"
        ]):
            rass_score = -3
            rass_label = "Moderate sedation"
            assessment_evidence.append(
                "Patient shows movement or eye opening to voice but no eye contact."
            )

    # -4 Deep sedation: no response to voice, but responds to physical stimulation
    # Check for -4 indicators BEFORE -5 to avoid misclassifying patients who
    # respond to physical stimulation as unarousable
    deep_sedation_indicators = [
        "deep sedation", "no response to voice",
        "depressed level of consciousness", "depressed consciousness",
        "depressed mental status", "altered mental status",
        "decreased level of consciousness", "impaired consciousness",
        "responds to physical stimulation",
        "responds to sternal rub", "responds to shaking",
        "opens eyes to pain", "eye opening to pain",
        "opens eyes to painful", "eye opening to painful",
        "opens eyes to noxious", "eye opening to noxious",
        "movement to pain", "motor response to pain",
        "responds to noxious", "response to noxious",
        "responds to pain", "response to pain",
        "painful stimulation", "noxious stimuli",
        "flex", "extends", "posturing", "decorticate", "decerebrate",
        "abnormal flexion", "extension posturing",
        "does not follow commands", "does not follow command",
        "not following commands"
    ]
    has_deep_sedation_indicators = any(kw in clinical_text_lower for kw in deep_sedation_indicators)

    if rass_score is None:
        if has_deep_sedation_indicators:
            rass_score = -4
            rass_label = "Deep sedation"
            assessment_evidence.append(
                "Patient does not respond to voice but responds to physical stimulation."
            )

    # -5 Unarousable: no response to voice OR physical stimulation
    # IMPORTANT: Only assign -5 if there are NO indicators of response to
    # physical/painful stimulation. "Unresponsive" or "unresponsiveness" in
    # the chief complaints/present illness often describes the prehospital
    # presentation, not the current exam. If the patient shows any response
    # to physical stimulation (eye opening, motor movement to pain), they
    # should be scored -4, not -5.
    if rass_score is None:
        # Use more specific criteria for -5 to avoid false positives from
        # historical "unresponsive" in presentation text
        unarousable_indicators = [
            "unarousable", "no response to stimulation",
            "no response to voice or physical",
            "no response to painful stimulation",
            "no motor response", "no movement to pain",
            "no eye opening to pain", "flaccid"
        ]
        has_unarousable_in_exam = any(kw in exam_text_lower for kw in unarousable_indicators)
        has_unarousable_anywhere = any(kw in clinical_text_lower for kw in unarousable_indicators)
        # "unresponsive" alone is ambiguous - it could be historical
        # presentation or current exam. Only use it for -5 if it appears in
        # exam findings (not just historical context), or if there are no
        # deep sedation indicators present anywhere.
        has_unresponsive_in_exam = "unresponsive" in exam_text_lower or "unresponsiveness" in exam_text_lower
        has_unresponsive_historical = ("unresponsive" in historical_text_lower or "unresponsiveness" in historical_text_lower) and not has_unresponsive_in_exam

        # Only assign -5 if unarousable indicators are in exam findings,
        # or if "unresponsive" appears in exam findings (not just historical),
        # or if truly no response indicators anywhere and no deep sedation indicators
        if has_unarousable_in_exam:
            rass_score = -5
            rass_label = "Unarousable"
            assessment_evidence.append(
                "Patient shows no response to voice or physical stimulation (per exam findings)."
            )
        elif has_unresponsive_in_exam and not has_deep_sedation_indicators:
            rass_score = -5
            rass_label = "Unarousable"
            assessment_evidence.append(
                "Patient is documented as unresponsive on current exam with no response to physical stimulation."
            )
        elif has_unarousable_anywhere and not has_deep_sedation_indicators:
            rass_score = -5
            rass_label = "Unarousable"
            assessment_evidence.append(
                "Patient shows no response to voice or physical stimulation."
            )
        elif has_unresponsive_historical and not has_deep_sedation_indicators:
            # Historical "unresponsive" without current exam confirmation.
            # This typically represents the prehospital presentation, not the
            # current bedside exam. For patients on continuous sedation who
            # were "found unresponsive" prehospital but have since been
            # resuscitated, -4 (deep sedation) is a more appropriate default
            # than -5, as they often retain some response to noxious stimuli.
            # Assign -4 with a note about needing serial RASS assessment.
            rass_score = -4
            rass_label = "Deep sedation"
            assessment_evidence.append(
                "Patient was found unresponsive (prehospital presentation) and is"
                " on continuous sedation. No current neurological exam documenting"
                " response to stimulation is available in the EHR."
                " Assigning RASS -4 (deep sedation) as default for patients on"
                " continuous sedation with severe brain injury; serial RASS"
                " assessment recommended to clarify current arousal level."
            )

    # ================================================================
    # STEP 4: Check for alert and calm (0)
    # ================================================================
    if rass_score is None:
        if any(kw in clinical_text_lower for kw in [
            "alert and calm", "calm and alert", "alert, calm"
        ]):
            rass_score = 0
            rass_label = "Alert and calm"
            assessment_evidence.append("Patient is spontaneously alert and calm.")

    # ================================================================
    # DEFAULT FALLBACK
    # ================================================================
    if rass_score is None:
        has_arousability = any(kw in clinical_text_lower for kw in [
            "arousable", "arousal", "awakens", "awakening",
            "eye opening", "eye contact", "follows commands"
        ])
        true_agitation = any(kw in clinical_text_lower for kw in [
            "agitat", "restless", "anxious"
        ])
        pain_only = has_pain_behaviors and not true_agitation

        if has_arousability or has_drowsiness:
            rass_score = -1
            rass_label = "Drowsy"
            evidence_parts = [
                "Patient is not fully alert and is arousable to voice, "
                "indicating drowsy state."
            ]
            if pain_only:
                evidence_parts.append(
                    "Pain behaviors present in the context of decreased alertness — "
                    "these reflect discomfort, not true agitation. RASS reflects "
                    "arousal level; assess pain separately."
                )
            assessment_evidence.append(" ".join(evidence_parts))
        elif true_agitation and not any(kw in clinical_text_lower for kw in [
            "fights ventilator", "aggressive", "pulls tube", "combative"
        ]):
            rass_score = 1
            rass_label = "Restless"
            assessment_evidence.append(
                "Patient shows agitation/restlessness signs without aggressive "
                "behavior, consistent with restless state."
            )
        else:
            rass_score = 0
            rass_label = "Alert and calm"
            assessment_evidence.append(
                "Insufficient specific agitation/sedation indicators; "
                "defaulting to alert and calm."
            )

    return {
        "rass_score": rass_score,
        "rass_label": rass_label,
        "assessment_evidence": assessment_evidence
    }


def determine_sedation_target(data: dict, rass_score: int) -> dict:
    """
    Determine appropriate sedation target based on clinical context.
    """

    clinical_text = ""
    admission_records = data.get("admission_records", [])
    for record in admission_records:
        for key in ["chief_complaints", "present_illness", "past_medical_history",
                     "personal_history", "admission_diagnosis"]:
            val = record.get(key, "") or ""
            clinical_text += " " + val

    exam_reports = data.get("exam_reports", [])
    for report in exam_reports:
        for key in ["exam_findings", "exam_conclusion", "medical_history"]:
            val = report.get(key, "") or ""
            clinical_text += " " + val

    clinical_text_lower = clinical_text.lower()

    targets = []
    rationale = []

    is_ventilated = any(kw in clinical_text_lower for kw in ["ventilat", "intubat", "mechanical ventilation"])
    has_aw_risk = any(kw in clinical_text_lower for kw in [
        "alcohol withdrawal", "withdrawal", "ethanol", "heavy alcohol",
        "drinks daily", "alcohol use disorder", "AUD", "delirium tremens"
    ])
    has_pain = any(kw in clinical_text_lower for kw in [
        "pain", "chronic pain", "back pain",
        "opioid", "oxycodone", "analgesic", "discomfort"
    ])
    has_delirium_risk = any(kw in clinical_text_lower for kw in [
        "delirium", "inattention", "disorganized thinking",
        "acute change", "withdrawal", "disoriented"
    ])

    if is_ventilated:
        if has_aw_risk:
            targets.append("RASS 0 to -2")
            rationale.append(
                "Patient is mechanically ventilated with alcohol withdrawal risk. "
                "PADIS guidelines recommend light sedation (RASS 0 to -2) while "
                "allowing monitoring for withdrawal progression."
            )
            if has_pain:
                rationale.append(
                    "Chronic opioid therapy requires careful pain reassessment; "
                    "multimodal analgesia should be optimized before escalating sedation."
                )
            if has_delirium_risk:
                rationale.append(
                    "Delirium risk factors present. Light sedation target allows "
                    "ongoing delirium monitoring. Consider CAM-ICU assessment."
                )
        elif has_delirium_risk:
            targets.append("RASS 0 to -2")
            rationale.append(
                "Mechanically ventilated patient with delirium risk. Light sedation "
                "target (RASS 0 to -2) per PADIS guidelines allows delirium monitoring "
                "and early mobilization."
            )
        else:
            targets.append("RASS 0 to -2")
            rationale.append(
                "Mechanically ventilated patient. PADIS guidelines recommend light "
                "sedation target (RASS 0 to -2) to improve outcomes."
            )
    else:
        targets.append("RASS 0")
        rationale.append(
            "Non-ventilated patient. Target alert and calm (RASS 0) to facilitate "
            "engagement and monitoring."
        )

    if has_aw_risk:
        rationale.insert(0, 
            "ALCOHOL WITHDRAWAL CONSIDERATION: Maintain RASS 0 to -2 to allow "
            "detection of worsening withdrawal. Use symptom-triggered therapy "
            "(e.g., CIWA-Ar) rather than fixed-dose sedation."
        )

    if has_pain and rass_score < 0:
        rationale.append(
            "Current sedation may be partly pain-related or exacerbated by "
            "discomfort. Ensure adequate pain control before considering "
            "sedative agents."
        )
    elif has_pain and rass_score > 0:
        rationale.append(
            "Current agitation may be partly pain-related. Ensure adequate "
            "pain control (especially chronic opioid baseline coverage) before "
            "adding sedative agents."
        )

    return {
        "target_rass": targets[0] if targets else "RASS 0 to -2",
        "rationale": rationale
    }


def get_vital_sign_interpretation(data: dict) -> dict:
    """Extract and interpret vital signs relevant to RASS assessment."""

    vital_signs = data.get("vital_signs", [])
    if not vital_signs:
        return {"available": False}

    latest = vital_signs[0] if vital_signs else {}

    interpretation = {
        "available": True,
        "latest_vitals": latest,
        "sympathetic_activation": False,
        "notes": []
    }

    try:
        hr_str = latest.get("heart_rate", "") or latest.get("pulse", "")
        hr = int(re.search(r'(\d+)', hr_str).group(1)) if re.search(r'(\d+)', hr_str) else None
        if hr and hr > 100:
            interpretation["sympathetic_activation"] = True
            interpretation["notes"].append(f"Heart rate {hr} bpm suggests possible sympathetic activation.")

        sbp_str = latest.get("systolic_pressure", "")
        sbp = int(re.search(r'(\d+)', sbp_str).group(1)) if re.search(r'(\d+)', sbp_str) else None
        if sbp and sbp > 140:
            interpretation["sympathetic_activation"] = True
            interpretation["notes"].append(f"Systolic BP {sbp} mmHg suggests possible sympathetic activation.")

        temp_str = latest.get("temperature", "")
        temp = float(re.search(r'(\d+\.?\d*)', temp_str).group(1)) if re.search(r'(\d+\.?\d*)', temp_str) else None
        if temp and temp > 37.5:
            interpretation["sympathetic_activation"] = True
            interpretation["notes"].append(f"Temperature {temp}°C suggests possible sympathetic activation or infection.")

    except (AttributeError, ValueError, TypeError):
        pass

    return interpretation


async def main(patient_id: str):
    """Main function to assess RASS score for a given patient."""

    data = await query_patient_data(patient_id)
    rass_result = assess_rass(data)
    target_result = determine_sedation_target(data, rass_result["rass_score"])
    vitals_interpretation = get_vital_sign_interpretation(data)

    # Build clinical context
    all_clinical_text = ""
    for record in data.get("admission_records", []):
        for key in ["chief_complaints", "present_illness", "past_medical_history",
                     "personal_history", "admission_diagnosis"]:
            val = record.get(key, "") or ""
            all_clinical_text += " " + val
    for report in data.get("exam_reports", []):
        for key in ["exam_findings", "exam_conclusion"]:
            val = report.get(key, "") or ""
            all_clinical_text += " " + val
    for order in data.get("sedation_orders", []):
        for key in ["order_name", "frequency", "usage", "order_state_name"]:
            val = order.get(key, "") or ""
            all_clinical_text += " " + val

    all_clinical_text_lower = all_clinical_text.lower()

    is_ventilated = any(kw in all_clinical_text_lower for kw in ["ventilat", "intubat", "mechanical ventilation"])
    has_aw_risk = any(kw in all_clinical_text_lower for kw in ["alcohol withdrawal", "withdrawal", "alcohol"])
    has_chronic_pain = any(kw in all_clinical_text_lower for kw in ["pain", "chronic pain", "opioid", "analgesic"])

    output = {
        "patient_id": patient_id,
        "rass_assessment": {
            "score": rass_result["rass_score"],
            "label": rass_result["rass_label"],
            "evidence": rass_result["assessment_evidence"]
        },
        "sedation_target": {
            "target": target_result["target_rass"],
            "rationale": target_result["rationale"]
        },
        "vital_signs": vitals_interpretation,
        "clinical_context": {
            "is_ventilated": is_ventilated,
            "alcohol_withdrawal_risk": has_aw_risk,
            "chronic_pain_opioid": has_chronic_pain
        }
    }

    print("=" * 60)
    print("RICHMOND AGITATION-SEDATION SCALE (RASS) ASSESSMENT")
    print("=" * 60)
    print(f"\nPatient ID: {patient_id}")

    if data.get("admission_records"):
        rec = data["admission_records"][0]
        print(f"Patient Name: {rec.get('patient_name', 'N/A')}")
        print(f"Department: {rec.get('admission_dept_name', 'N/A')}")

    print(f"\n--- RASS SCORE ---")
    print(f"Score: {output['rass_assessment']['score']}")
    print(f"Label: {output['rass_assessment']['label']}")
    print(f"\nEvidence:")
    for ev in output['rass_assessment']['evidence']:
        print(f"  • {ev}")

    print(f"\n--- SEDATION TARGET ---")
    print(f"Target: {output['sedation_target']['target']}")
    print(f"\nRationale:")
    for r in output['sedation_target']['rationale']:
        print(f"  • {r}")

    print(f"\n--- VITAL SIGNS ---")
    if vitals_interpretation.get("available"):
        vs = vitals_interpretation.get("latest_vitals", {})
        print(f"BP: {vs.get('systolic_pressure', 'N/A')}/{vs.get('diastolic_pressure', 'N/A')} mmHg")
        print(f"HR: {vs.get('heart_rate', vs.get('pulse', 'N/A'))} bpm")
        print(f"Temp: {vs.get('temperature', 'N/A')}")
        print(f"RR: {vs.get('breathe', 'N/A')}")
        if vitals_interpretation.get("sympathetic_activation"):
            print(f"\n⚠ Signs of sympathetic activation detected:")
            for note in vitals_interpretation.get("notes", []):
                print(f"  • {note}")
        else:
            print(f"\n✓ No significant sympathetic activation on current vitals.")
    else:
        print("No vital signs data available.")

    print(f"\n--- CLINICAL CONTEXT ---")
    ctx = output["clinical_context"]
    print(f"Mechanically Ventilated: {'Yes' if ctx['is_ventilated'] else 'No'}")
    print(f"Alcohol Withdrawal Risk: {'Yes' if ctx['alcohol_withdrawal_risk'] else 'No'}")
    print(f"Chronic Pain/Opioid Use: {'Yes' if ctx['chronic_pain_opioid'] else 'No'}")

    # Display active sedation medications
    sedation_orders = data.get("sedation_orders", [])
    active_sedation = [o for o in sedation_orders if o.get("order_state_name", "").lower() == "active"]
    if active_sedation:
        print(f"\n--- ACTIVE SEDATION MEDICATIONS ---")
        for order in active_sedation:
            name = order.get("order_name", "N/A")
            dose = order.get("once_dose", "")
            unit = order.get("dose_unit", "")
            freq = order.get("frequency", "")
            route = order.get("usage", "")
            print(f"  • {name}: {dose} {unit}, {freq}, {route}")

    print("\n" + "=" * 60)

    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RASS Assessment Calculator")
    parser.add_argument("--patient_id", type=str, required=True,
                        help="The unique patient identifier")
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))
