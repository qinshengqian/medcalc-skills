#!/usr/bin/env python3
"""
Karnofsky Performance Status (KPS) Scale Calculator

Assesses a patient's functional status using the Karnofsky Performance
Status scale (0-100) based on clinical documentation in the EHR.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient clinical data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission records for clinical notes
    sql_admission = f"""
    SELECT
        patient_id,
        visit_id,
        chief_complaints,
        present_illness,
        document_content,
        physical_examination,
        admission_diagnosis
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY admission_time DESC
    LIMIT 5
    """

    result_admission = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_admission}
    )

    # Query examination reports for additional clinical context
    sql_exam = f"""
    SELECT
        patient_id,
        visit_id,
        exam_findings,
        exam_conclusion,
        medical_history,
        intact_exam_report
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY report_time DESC
    LIMIT 10
    """

    result_exam = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_exam}
    )

    # Query diagnostic records for comorbidities
    sql_diag = f"""
    SELECT
        patient_id,
        diagnosis_name,
        diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND is_valid = true
    ORDER BY diagnosis_seq NULLS LAST
    """

    result_diag = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_diag}
    )

    await manager.cleanup()
    return {
        "admission": result_admission,
        "examination": result_exam,
        "diagnosis": result_diag
    }


def extract_direct_kps(clinical_text: str) -> int:
    """Extract directly documented KPS score from clinical text."""
    text = clinical_text.lower() if clinical_text else ""
    if not text:
        return -1

    # Pattern 1: KPS followed by number (e.g., KPS 70, KPS 70%)
    match = re.search(r"\bkps\s*(?:score)?\s*(?:=|:)?\s*(\d{1,3})%?\b", text)
    if match:
        score = int(match.group(1))
        if 0 <= score <= 100 and score % 10 == 0:
            return score

    # Pattern 2: Karnofsky followed by number (e.g., Karnofsky 70, Karnofsky 70%)
    match = re.search(r"\bkarnofsky\s*(?:score)?\s*(?:=|:)?\s*(\d{1,3})%?\b", text)
    if match:
        score = int(match.group(1))
        if 0 <= score <= 100 and score % 10 == 0:
            return score

    # Pattern 3: ECOG/KPS combined notation (e.g., ECOG 2/KPS 70)
    match = re.search(r"ecog\s*\d+\s*/\s*kps\s*(\d{1,3})%?\b", text)
    if match:
        score = int(match.group(1))
        if 0 <= score <= 100 and score % 10 == 0:
            return score

    # Pattern 4: Number followed by % with KPS context nearby
    match = re.search(r"(karnofsky|kps).{0,30}(\d{1,3})%\b", text)
    if match:
        score = int(match.group(2))
        if 0 <= score <= 100 and score % 10 == 0:
            return score

    # Pattern 5: Number followed by % with KPS context after
    match = re.search(r"(\d{1,3})%\s*\(?(karnofsky|kps)\)?\b", text)
    if match:
        score = int(match.group(1))
        if 0 <= score <= 100 and score % 10 == 0:
            return score

    # Pattern 6: 'performance status X%' (e.g., 'performance status approximately 60%')
    match = re.search(r"performance status.{0,20}?(\d{1,3})%", text)
    if match:
        score = int(match.group(1))
        if 0 <= score <= 100 and score % 10 == 0:
            return score

    return -1


def extract_explicit_kps(clinical_text: str) -> int:
    """Extract an explicitly documented KPS score from clinical text."""
    text = clinical_text.lower() if clinical_text else ""
    if not text:
        return -1

    # Pattern 1: "KPS 70%", "KPS 70", "Karnofsky 70%", "Karnofsky 70"
    kps_explicit = re.search(
        r'(?:kps|karnofsky)\s*(?:status|score|performance)?\s*(?::|=|is|of)?\s*(\d{2,3})\s*%?',
        text
    )
    if kps_explicit:
        score = int(kps_explicit.group(1))
        if 0 <= score <= 100 and score % 10 == 0:
            return score

    # Pattern 2: "KPS 70/100" or "Karnofsky 70/100"
    kps_fraction = re.search(
        r'(?:kps|karnofsky)\s*(?:status|score|performance)?\s*(?::|=|is|of)?\s*(\d{2,3})\s*/\s*100',
        text
    )
    if kps_fraction:
        score = int(kps_fraction.group(1))
        if 0 <= score <= 100 and score % 10 == 0:
            return score

    return -1


def extract_ecog_score(clinical_text: str) -> int:
    """Extract an explicitly documented ECOG score from clinical text."""
    text = clinical_text.lower() if clinical_text else ""
    if not text:
        return -1

    ecog_match = re.search(
        r'ecog\s*(?:status|score|performance)?\s*(?::|=|is|of)?\s*(\d)',
        text
    )
    if ecog_match:
        score = int(ecog_match.group(1))
        if 0 <= score <= 5:
            return score

    return -1


def ecog_to_kps(ecog_score: int) -> list:
    """Map ECOG score to possible KPS score range."""
    mapping = {
        0: [100],
        1: [80, 90],
        2: [60, 70],
        3: [40, 50],
        4: [20, 30],
        5: [0]
    }
    return mapping.get(ecog_score, [])


def extract_functional_indicators(clinical_text: str) -> dict:
    """Extract key functional status indicators from clinical text."""
    text = clinical_text.lower() if clinical_text else ""

    indicators = {
        # Ambulation
        "ambulatory_independent": False,       # Walks independently
        "ambulatory_with_device": False,       # Walks with cane/walker
        "ambulatory_distance_significant": False,  # Walks >50 yards or significant distance
        "needs_assistance_walking": False,      # Needs person to assist walking
        "bed_bound": False,                     # Confined to bed
        "wheelchair_bound": False,              # Confined to wheelchair

        # ADL independence
        "independent_feeding": False,
        "independent_bathing": False,
        "independent_grooming": False,
        "independent_dressing": False,
        "independent_toileting": False,
        "needs_help_dressing": False,
        "needs_help_toileting": False,
        "needs_help_transfers": False,
        "needs_help_stairs": False,
        "fully_independent_adl": False,        # All ADLs independent
        "occasional_assistance": False,         # Needs occasional help
        "considerable_assistance": False,       # Needs considerable help
        "special_care": False,                  # Requires special care

        # Activity level
        "normal_activity": False,               # Can do normal activities
        "normal_activity_with_effort": False,   # Normal activity but with effort
        "unable_normal_activity": False,        # Cannot do normal activity
        "unable_active_work": False,            # Cannot do active work
        "decreased_social_activity": False,     # Social activity decreased
        "restricted_activity": False,           # Activity restricted

        # Symptoms and disease burden
        "no_complaints": False,
        "minor_signs_symptoms": False,
        "some_signs_symptoms": False,
        "symptomatic": False,
        "severely_disabled": False,
        "very_sick": False,
        "moribund": False,
        "dead": False,

        # Medical care needs
        "frequent_medical_care": False,
        "hospitalization_indicated": False,
        "active_supportive_treatment": False,

        # Continence
        "bowel_continent": False,
        "bladder_continent": False,
        "occasional_incontinence": False,

        # Cognitive
        "alert_oriented": False,
        "cognitive_impairment": False,

        # IADL / functional nuance
        "iadl_assistance": False,             # Needs help with IADLs (medications, shopping, etc.)
        "fall_history": False,                # History of recent fall(s)

        # Acute illness / functional decline
        "oxygen_support": False,               # Requires supplemental oxygen
        "ill_appearing": False,                 # Ill-appearing on exam
        "weight_loss": False,                   # Unintentional weight loss
        "decreased_appetite": False,            # Decreased appetite
        "decreased_activity": False,            # Decreased activity level
        "functional_decline": False,            # General functional decline
    }

    if not text:
        return indicators

    # --- Ambulation ---
    if re.search(r"ambulat.{0,20}independent\b|walks?.{0,20}independent\b|independent\b.{0,20}(ambulat|walk|gait)|gait independent|ambulates|gait (slow|steady|stable|normal)|steady gait", text):
        indicators["ambulatory_independent"] = True

    # "ambulatory with (some) effort" indicates effort-required ambulation, NOT independent
    if re.search(r"ambulatory with (some |)effort|walks? with (some |)effort|ambulat.{0,10}effort", text):
        indicators["ambulatory_independent"] = False
        indicators["normal_activity_with_effort"] = True

    if re.search(r"cane|walker|assistive device|walking aid|with (a |)(cane|walker|rollator)", text):
        indicators["ambulatory_with_device"] = True

    if re.search(r"> ?50 ?yards?|significant distance|long distance|more than 50 ?yards?|able to walk.{0,20}(significant|long|considerable)", text):
        indicators["ambulatory_distance_significant"] = True

    if re.search(r"needs?.{0,20}(assistance|help).{0,20}(walk|ambulat|mobility)|unable to walk without assistance", text):
        indicators["needs_assistance_walking"] = True

    # Check for negation before bed-bound keywords (e.g., "not bedridden", "not bed-bound")
    bed_bound_match = re.search(r"bed[- ]bound|bedridden|confined to bed|unable to (get out of |)bed", text)
    if bed_bound_match:
        # Look for negation in the 20 characters preceding the match
        preceding = text[max(0, bed_bound_match.start() - 20):bed_bound_match.start()]
        if not re.search(r"\b(not|no|without|denies|never)\s*$", preceding):
            indicators["bed_bound"] = True

    if re.search(r"wheelchair|chair[- ]bound|confined to (a |)chair", text):
        indicators["wheelchair_bound"] = True

    # --- ADL Independence ---
    if re.search(r"independent.{0,30}feed|feeds? self|self.feeding|feed(ing)?.{0,20}independent", text):
        indicators["independent_feeding"] = True

    if re.search(r"independent.{0,30}bath|bathes? self|self.bathing|bath(ing)?.{0,20}independent", text):
        indicators["independent_bathing"] = True

    if re.search(r"independent.{0,30}groom|grooms? self|self.grooming|groom(ing)?.{0,20}independent", text):
        indicators["independent_grooming"] = True

    if re.search(r"independent.{0,30}dress|dresses? self|self.dressing|dress(ing)?.{0,20}independent", text):
        indicators["independent_dressing"] = True

    if re.search(r"independent.{0,30}toilet|toilets? self|self.toileting|toilet(ing)?.{0,20}independent", text):
        indicators["independent_toileting"] = True

    if re.search(r"needs?.{0,10}(help|assistance).{0,20}dress|dress(ing)?.{0,20}needs?.{0,10}(help|assistance)", text):
        indicators["needs_help_dressing"] = True

    if re.search(r"needs?.{0,10}(help|assistance).{0,20}toilet|toilet(ing)?.{0,20}needs?.{0,10}(help|assistance)|toilet use needs", text):
        indicators["needs_help_toileting"] = True

    if re.search(r"(minor |)assistance.{0,20}transfer|needs?.{0,10}(help|assistance).{0,20}transfer|assistance.{0,5}(for|with).{0,10}transfer|transfer.{0,20}(minor |)(assistance|help)", text):
        indicators["needs_help_transfers"] = True

    if re.search(r"needs?.{0,10}(help|assistance).{0,30}stair|assistance.{0,30}stair|on stairs|with stairs|up stairs|down stairs|uses?.{0,10}handrail.{0,10}stair", text):
        indicators["needs_help_stairs"] = True

    # Check if independent ADL is qualified by needing assistance
    adl_independent_match = re.search(r"fully independent|independent.{0,20}(all |)adl|independent.{0,20}(all |)activit|all (self.care|adl)|independent in adls|independent.{0,5}adl|independent in self[- ]care|self[- ]care independent|independent.{0,20}self[- ]care", text)
    adl_with_assistance = re.search(r"independent.{0,30}(adl|self.care|activit).{0,30}(with|requir).{0,20}(assistance|help|minor|some)", text)
    if adl_independent_match and not adl_with_assistance:
        indicators["fully_independent_adl"] = True
        indicators["independent_feeding"] = True
        indicators["independent_bathing"] = True
        indicators["independent_grooming"] = True
        indicators["independent_dressing"] = True
        indicators["independent_toileting"] = True

    if re.search(r"occasional.{0,20}(assistance|help)|minor.{0,20}(assistance|help)", text):
        indicators["occasional_assistance"] = True

    # IADL assistance (e.g., medication management, shopping, cooking) - distinct from basic ADL help
    indicators["iadl_assistance"] = bool(re.search(r"needs?.{0,20}help.{0,30}(medication|medicine|managing medication|shopping|cooking|finance|transportation)|requires?.{0,20}(assistance|help).{0,30}(medication|medicine)|unable to manage.{0,20}(medication|medicine)", text))

    if re.search(r"considerable.{0,20}(assistance|help)|significant.{0,20}(assistance|help)", text):
        indicators["considerable_assistance"] = True

    if re.search(r"special.{0,20}care|requires.{0,20}special care", text):
        indicators["special_care"] = True

    # --- Activity Level ---
    if re.search(r"normal activity|full activity|pre.disease (performance|activity|level)", text):
        indicators["normal_activity"] = True

    if re.search(r"normal activity with effort|active with effort|able to carry on normal activity with effort|ambulatory with (some |)effort", text):
        indicators["normal_activity_with_effort"] = True

    if re.search(r"unable.{0,20}(carry on |perform |do )(normal |)activity|cannot.{0,20}(carry on |perform |do )(normal |)activity|unable to carry on normal activity|limited mobility|mobility (limited|restricted|severely impaired)", text):
        indicators["unable_normal_activity"] = True

    if re.search(r"unable.{0,20}(active |)work|cannot.{0,20}(active |)work|unable to do active work", text):
        indicators["unable_active_work"] = True

    if re.search(r"decreased.{0,20}social|reduced.{0,20}social|social activity (decreased|reduced|declined)", text):
        indicators["decreased_social_activity"] = True

    if re.search(r"restricted.{0,20}activity|activity restricted|limited activity|limited.{0,20}(mobility|vigorous|strenuous|physical).{0,20}(activity|ambulat|walk)?|mobility (limited|restricted|decreased|reduced)|symptoms?.{0,20}limit.{0,20}(strenuous|vigorous|physical).{0,20}activity", text):
        indicators["restricted_activity"] = True


    # --- Symptoms and Disease Burden ---
    if re.search(r"no complaints|no symptoms|asymptomatic", text):
        indicators["no_complaints"] = True

    if re.search(r"minor (signs?|symptoms?)", text):
        indicators["minor_signs_symptoms"] = True

    if re.search(r"some (signs?|symptoms?)", text):
        indicators["some_signs_symptoms"] = True

    if re.search(r"symptomatic|pain|fatigue|nausea|headache|back pain|dyspnea", text):
        indicators["symptomatic"] = True

    if re.search(r"severely disabled|severe disability", text):
        indicators["severely_disabled"] = True

    if re.search(r"very sick|critically ill", text):
        indicators["very_sick"] = True

    if re.search(r"moribund|imminent death|actively dying", text):
        indicators["moribund"] = True

    if re.search(r"\bdead\b|deceased|expired|pronounced", text):
        indicators["dead"] = True

    # --- Medical Care Needs ---
    if re.search(r"frequent.{0,20}(medical |)care|frequent.{0,20}(hospital|clinic|doctor)", text):
        indicators["frequent_medical_care"] = True

    if re.search(r"hospitalization.{0,20}indicated|requires? hospitalization due to|needs? hospitalization|hospitalization warranted|hospitalization recommended", text):
        indicators["hospitalization_indicated"] = True

    if re.search(r"active supportive treatment|active treatment|life.support|icu", text):
        indicators["active_supportive_treatment"] = True

    # --- Continence ---
    if re.search(r"bowel continent|continent of bowel|no bowel incontinence", text):
        indicators["bowel_continent"] = True

    if re.search(r"bladder continent|continent of bladder|no bladder incontinence|no urinary incontinence", text):
        indicators["bladder_continent"] = True

    if re.search(r"occasional.{0,20}(incontinence|accident|incontinent)|urinary accident", text):
        indicators["occasional_incontinence"] = True

    # --- Cognitive ---
    if re.search(r"alert.{0,20}oriented|oriented x[1234]|awake.{0,20}alert|cooperative|conscious and alert|\\balert\\b|alert and|alert,", text):
        indicators["alert_oriented"] = True

    # --- No acute distress → implies near-normal function ---
    # IMPORTANT: "no acute respiratory distress" is NOT the same as "no distress";
    # a patient on oxygen with "no acute respiratory distress" can still be quite ill.
    # Only match "no acute distress" when NOT qualified by "respiratory" or similar.
    no_acute_distress_match = re.search(r"no acute distress|no distress|well.appearing|well appearing|appears? well|in no distress", text)
    # Exclude matches that are actually "no acute respiratory distress" or similar qualifiers
    if no_acute_distress_match and not re.search(r"no acute (respiratory|cardiac|cardiopulmonary|pulmonary) distress", text):
        indicators["normal_activity"] = True
        indicators["fully_independent_adl"] = True
        indicators["independent_feeding"] = True
        indicators["independent_bathing"] = True
        indicators["independent_grooming"] = True
        indicators["independent_dressing"] = True
        indicators["independent_toileting"] = True
        indicators["ambulatory_independent"] = True

    # --- Managing independently ---
    # "Lives independently" or "cares for self" indicates independent ADLs, but does NOT
    # necessarily mean independent ambulation if a more specific ambulation descriptor exists.
    if re.search(r"managing independently|independent at home|lives independently|fully independent|functions independently|independently at home|cares? for self|self.care independent", text):
        indicators["fully_independent_adl"] = True
        indicators["independent_feeding"] = True
        indicators["independent_bathing"] = True
        indicators["independent_grooming"] = True
        indicators["independent_dressing"] = True
        indicators["independent_toileting"] = True
        # Only set ambulatory_independent if no more specific ambulation descriptor is present
        # (e.g., "ambulatory with some effort" should take precedence)
        if not re.search(r"ambulatory with (some |)effort|ambulatory with assistance|ambulatory with device|walks? with (some |)effort|walks? with assistance", text):
            indicators["ambulatory_independent"] = True

    if re.search(r"cognitive.{0,20}(impair|decline|deficit|slow|chang)|memory.{0,20}(impair|decline|deficit|loss|problem|difficulty)|confused|disoriented|dementia|delirium|altered mental status|\bams\b|slowed processing|delayed recall|reduced.{0,20}fluency|mild cognitive impairment|\bmci\b", text):
        indicators["cognitive_impairment"] = True

    # --- Falls ---
    # Check for negation patterns first (e.g., "no falls", "denies falls", "without falls", "no fall")
    fall_negation = re.search(r"(no |denies? |without |negative for )falls?\b", text)
    if not fall_negation and re.search(r"\bfalls?\b|fall risk|history of falls?|recurrent falls?|recent falls?|falls? in last|falls? within|falls? over|fell \b|history of falling", text):
        indicators["fall_history"] = True

    # --- Acute illness / Functional decline indicators ---
    if re.search(r"oxygen (saturation|sat)\b.{0,30}(on|via|with|requiring)|on \d+ ?l.?min.? (nasal cannula|oxygen|o2)|on (low.flow|high.flow) oxygen|supplemental oxygen|oxygen therapy|requiring oxygen|on o2|on (nc|hfnc|bipap|cpap|ventilator)|o2 via|nasal cannula|non.invasive ventilation", text):
        indicators["oxygen_support"] = True
        indicators["symptomatic"] = True

    if re.search(r"ill.appearing|appears? ill|looks? ill|acutely ill|chronically ill|ill appearance", text):
        indicators["ill_appearing"] = True
        indicators["symptomatic"] = True

    # Check for negation of ill-appearing (e.g., "not ill-appearing", "well-appearing")
    if re.search(r"not ill.appearing|well.appearing|well appearing|no ill appearance", text):
        indicators["ill_appearing"] = False

    # Weight loss (unintentional)
    weight_loss_negation = re.search(r"no (weight loss|weight change)|weight (stable|gain|gained)|denies? weight loss", text)
    if not weight_loss_negation and re.search(r"weight loss|lost \d+ ?kg|unintentional.{0,20}weight|decreased weight|wasting|cachex|cachect", text):
        indicators["weight_loss"] = True
        indicators["symptomatic"] = True

    if re.search(r"decreased appetite|poor appetite|loss of appetite|anorexia|reduced intake|decreased oral intake|poor oral intake", text):
        indicators["decreased_appetite"] = True
        indicators["symptomatic"] = True

    if re.search(r"decreased activity|reduced activity|activity (level )?(decreased|reduced|declined)|decline in activity|less active|decreased mobility|functional decline|declining function", text):
        indicators["decreased_activity"] = True
        indicators["some_signs_symptoms"] = True

    if re.search(r"functional decline|declin.{0,10}(function|status|performance)|deteriorat|progressive decline|worsening (function|status|performance)", text):
        indicators["functional_decline"] = True
        indicators["symptomatic"] = True

    return indicators


def determine_kps_score(indicators: dict, clinical_text: str) -> tuple:
    """
    Determine KPS score based on extracted functional indicators.

    KPS Scale:
    100 - Normal; no complaints; no evidence of disease
    90  - Able to carry on normal activity; minor signs or symptoms of disease
    80  - Normal activity with effort; some signs or symptoms of disease
    70  - Cares for self; unable to carry on normal activity or to do active work
    60  - Requires occasional assistance, but is able to care for most personal needs
    50  - Requires considerable assistance and frequent medical care
    40  - Disabled; requires special care and assistance
    30  - Severely disabled; hospitalization indicated though death not imminent
    20  - Very sick; hospitalization necessary; active supportive treatment necessary
    10  - Moribund; fatal processes progressing rapidly
    0   - Dead
    """
    text = clinical_text.lower() if clinical_text else ""

    # KPS 0: Dead
    if indicators["dead"]:
        return 0, "Dead"

    # KPS 10: Moribund
    if indicators["moribund"]:
        return 10, "Moribund; fatal processes progressing rapidly"

    # KPS 20: Very sick; hospitalization necessary; active supportive treatment necessary
    if indicators["very_sick"] and indicators["active_supportive_treatment"]:
        return 20, "Very sick; hospitalization necessary; active supportive treatment necessary"

    # KPS 30: Severely disabled; hospitalization indicated though death not imminent
    # Safeguard: if patient is fully independent in ADLs and ambulatory, they should
    # not be classified as severely disabled regardless of hospitalization status
    if indicators["severely_disabled"] or (indicators["hospitalization_indicated"] and not indicators["very_sick"] and not indicators["fully_independent_adl"]):
        return 30, "Severely disabled; hospitalization indicated though death not imminent"

    # KPS 40: Disabled; requires special care and assistance
    # Cannot care for self; requires special care
    if indicators["special_care"] or indicators["bed_bound"] or indicators["wheelchair_bound"]:
        return 40, "Disabled; requires special care and assistance"

    # KPS 50: Requires considerable assistance and frequent medical care
    # Can care for some needs but requires considerable assistance
    if indicators["considerable_assistance"] or indicators["frequent_medical_care"]:
        return 50, "Requires considerable assistance and frequent medical care"

    # Now distinguish between KPS 60 and 70
    # KPS 60: Requires occasional assistance, but is able to care for most personal needs
    # KPS 70: Cares for self; unable to carry on normal activity or to do active work

    # Check how many ADLs need assistance
    adl_needs_help = sum([
        indicators["needs_help_dressing"],
        indicators["needs_help_toileting"],
        indicators["needs_help_transfers"],
        indicators["needs_help_stairs"],
    ])

    adl_independent = sum([
        indicators["independent_feeding"],
        indicators["independent_bathing"],
        indicators["independent_grooming"],
    ])

    # KPS 60: Requires occasional assistance but able to care for most personal needs
    # Patient needs help with some ADLs (dressing, toileting, transfers) but is
    # largely independent with most self-care
    # Also includes patients who are independent in basic ADLs but need IADL
    # assistance (e.g., medication management) combined with fall history or
    # cognitive impairment — this constellation constitutes "occasional assistance"
    # IADL assistance or cognitive impairment can indicate need for occasional assistance
    # even when basic ADLs are independent. Fall history alone does NOT constitute
    # "requires occasional assistance" for KPS 60 — a past fall is a risk factor, not
    # current dependency. Fall history combined with IADL assistance is synergistic.
    iadl_or_cognitive = (indicators.get("iadl_assistance", False)
                         or indicators["cognitive_impairment"])
    iadl_with_fall = (indicators.get("iadl_assistance", False)
                      and indicators.get("fall_history", False))

    if (adl_needs_help > 0 or indicators["occasional_assistance"]) and (adl_independent >= 2 or indicators["occasional_assistance"] or indicators["needs_help_transfers"] or indicators["needs_help_stairs"]):
        # Has some ADL dependencies but manages most self-care independently
        # This fits "requires occasional assistance, able to care for most personal needs"
        return 60, "Requires occasional assistance, but is able to care for most personal needs"

    # KPS 70: Cares for self; unable to carry on normal activity or to do active work
    # Patient is fully independent with all ADLs but cannot do normal activity or active work
    # Note: decreased_social_activity alone does NOT qualify for KPS 70; the patient must
    # be unable to carry on normal activity (not just vigorous/strenuous activity)
    #
    # However, if patient needs IADL assistance (e.g., medication management) or has
    # cognitive impairment, they may require occasional assistance → KPS 60.
    # Fall history alone does NOT warrant KPS 60; must be combined with IADL assistance.
    if indicators["fully_independent_adl"] or (adl_needs_help == 0 and not indicators["occasional_assistance"] and adl_independent >= 2):
        # IADL assistance or cognitive impairment → patient needs occasional help → KPS 60
        if iadl_or_cognitive or iadl_with_fall:
            return 60, "Requires occasional assistance, but is able to care for most personal needs"
        # Oxygen support with functional decline indicates inability to carry on normal activity
        # → KPS 70: Cares for self; unable to carry on normal activity or to do active work
        if indicators.get("oxygen_support", False) and (indicators.get("functional_decline", False) or indicators.get("decreased_activity", False) or indicators.get("weight_loss", False)):
            return 70, "Cares for self; unable to carry on normal activity or to do active work"
        # Oxygen support alone (without documented functional decline) → still limited activity
        if indicators.get("oxygen_support", False) and not indicators.get("ill_appearing", False):
            return 70, "Cares for self; unable to carry on normal activity or to do active work"
        # Ill-appearing + oxygen support → clearly unable to carry on normal activity
        if indicators.get("ill_appearing", False) and indicators.get("oxygen_support", False):
            return 70, "Cares for self; unable to carry on normal activity or to do active work"
        if indicators["unable_normal_activity"] or indicators["unable_active_work"]:
            return 70, "Cares for self; unable to carry on normal activity or to do active work"
        # KPS 80: Normal activity with effort; some signs or symptoms of disease
        # Patient is independent in ADLs, ambulatory with effort, has symptoms that make
        # normal activity require effort. Key indicators: ambulatory with effort, symptomatic,
        # weight loss, decreased appetite, ill-appearing (without oxygen requirement)
        if indicators["normal_activity_with_effort"] and (indicators["symptomatic"] or indicators.get("weight_loss", False) or indicators.get("ill_appearing", False) or indicators.get("decreased_activity", False) or indicators.get("decreased_appetite", False)):
            return 80, "Normal activity with effort; some signs or symptoms of disease"
        # Ill-appearing (without oxygen) → symptomatic, limits to KPS 80 at best
        if indicators.get("ill_appearing", False):
            return 80, "Normal activity with effort; some signs or symptoms of disease"
        # KPS 90: Able to carry on normal activity; minor signs or symptoms of disease
        # Prioritize KPS 90 when patient has normal activity with minor symptoms
        # (e.g., "no acute distress", "managing independently" with disease symptoms)
        if indicators["minor_signs_symptoms"] or (indicators["normal_activity"] and not indicators["restricted_activity"]):
            return 90, "Able to carry on normal activity; minor signs or symptoms of disease"
        # KPS 80: Normal activity with effort; some signs or symptoms of disease
        # Patient is independent in ADLs, ambulatory, but has symptoms that limit
        # strenuous/vigorous activity (can do normal activity with effort)
        if indicators["symptomatic"] or indicators["decreased_social_activity"] or indicators["some_signs_symptoms"]:
            return 80, "Normal activity with effort; some signs or symptoms of disease"
        # KPS 100: Normal; no complaints; no evidence of disease
        return 100, "Normal; no complaints; no evidence of disease"

    # If ambulatory and independent in most ADLs but needs some help
    is_ambulatory = (indicators["ambulatory_independent"] or indicators["ambulatory_with_device"]
                     or indicators["ambulatory_distance_significant"])
    if is_ambulatory and adl_needs_help >= 1:
        if indicators["decreased_social_activity"] or indicators["unable_normal_activity"]:
            return 60, "Requires occasional assistance, but is able to care for most personal needs"
        else:
            return 70, "Cares for self; unable to carry on normal activity or to do active work"

    # KPS 80: Normal activity with effort; some signs or symptoms of disease
    if indicators["normal_activity_with_effort"] or (indicators["some_signs_symptoms"] and indicators["normal_activity"]):
        return 80, "Normal activity with effort; some signs or symptoms of disease"

    # KPS 90: Able to carry on normal activity; minor signs or symptoms of disease
    if indicators["normal_activity"] and indicators["minor_signs_symptoms"]:
        return 90, "Able to carry on normal activity; minor signs or symptoms of disease"

    # KPS 100: Normal; no complaints; no evidence of disease
    if indicators["normal_activity"] and indicators["no_complaints"]:
        return 100, "Normal; no complaints; no evidence of disease"

    # --- Fallback logic based on available information ---

    # If patient is ambulatory (with or without device), alert, mostly independent
    # but symptomatic and has restricted activity
    is_ambulatory = (indicators["ambulatory_independent"] or indicators["ambulatory_with_device"]
                     or indicators["ambulatory_distance_significant"])
    iadl_or_cognitive = (indicators.get("iadl_assistance", False)
                         or indicators["cognitive_impairment"])
    iadl_with_fall = (indicators.get("iadl_assistance", False)
                      and indicators.get("fall_history", False))
    if is_ambulatory:
        if adl_needs_help >= 2:
            # Needs help with multiple ADLs - occasional assistance
            return 60, "Requires occasional assistance, but is able to care for most personal needs"
        elif adl_needs_help >= 1 or indicators["occasional_assistance"] or iadl_or_cognitive or iadl_with_fall:
            # Needs help with at least one ADL, occasional assistance, or IADL assistance
            if indicators["unable_normal_activity"] or indicators["unable_active_work"] or iadl_or_cognitive or iadl_with_fall:
                return 60, "Requires occasional assistance, but is able to care for most personal needs"
            else:
                return 70, "Cares for self; unable to carry on normal activity or to do active work"
        else:
            # All ADLs independent
            if indicators["unable_normal_activity"] or indicators["unable_active_work"]:
                return 70, "Cares for self; unable to carry on normal activity or to do active work"
            elif indicators["minor_signs_symptoms"] or (indicators["normal_activity"] and not indicators["restricted_activity"]):
                return 90, "Able to carry on normal activity; minor signs or symptoms of disease"
            elif indicators["restricted_activity"] or indicators["symptomatic"] or indicators["decreased_social_activity"] or indicators["some_signs_symptoms"]:
                return 80, "Normal activity with effort; some signs or symptoms of disease"
            elif indicators["normal_activity"]:
                return 90, "Able to carry on normal activity; minor signs or symptoms of disease"
            else:
                return 80, "Normal activity with effort; some signs or symptoms of disease"

    # If not clearly ambulatory
    if indicators["bed_bound"] or indicators["wheelchair_bound"]:
        return 40, "Disabled; requires special care and assistance"

    # Insufficient data
    return -1, "Insufficient clinical data to determine Karnofsky Performance Status"


def _parse_mcp_records(raw_result) -> list:
    """Parse MCP result format into a flat list of record dicts."""
    records = []
    parsed = raw_result
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except json.JSONDecodeError:
            return records

    if isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, dict):
                if "result" in item:
                    inner = item["result"]
                    if isinstance(inner, str):
                        try:
                            inner = json.loads(inner)
                        except json.JSONDecodeError:
                            continue
                    if isinstance(inner, list):
                        records.extend(inner)
                else:
                    records.append(item)
    elif isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return records
            if isinstance(inner, list):
                for item in inner:
                    if isinstance(item, dict) and "result" in item:
                        inner2 = item["result"]
                        if isinstance(inner2, list):
                            records.extend(inner2)
                        elif isinstance(inner2, dict):
                            records.append(inner2)
                    elif isinstance(item, dict):
                        records.append(item)
            elif isinstance(inner, dict):
                records.append(inner)
        else:
            records.append(parsed)
    return records


def _extract_text_from_records(records: list, fields: list) -> str:
    """Extract and combine text from specified fields across all records."""
    combined_text = ""
    for record in records:
        for field in fields:
            value = record.get(field, "")
            if value:
                combined_text += " " + str(value)
    return combined_text.strip()


async def calculate_kps(patient_id: str) -> dict:
    """Main calculation function for Karnofsky Performance Status."""

    # Get patient data from multiple sources
    raw_result = await get_patient_data(patient_id)

    # Handle new multi-source format
    if isinstance(raw_result, dict) and any(k in raw_result for k in ["admission", "examination", "diagnosis"]):
        admission_records = _parse_mcp_records(raw_result.get("admission", []))
        exam_records = _parse_mcp_records(raw_result.get("examination", []))
        diag_records = _parse_mcp_records(raw_result.get("diagnosis", []))

        # Combine clinical text from all sources
        combined_text = ""

        # Admission record fields
        combined_text += " " + _extract_text_from_records(admission_records,
            ["chief_complaints", "present_illness", "document_content",
             "physical_examination", "admission_diagnosis"])

        # Examination report fields
        combined_text += " " + _extract_text_from_records(exam_records,
            ["exam_findings", "exam_conclusion", "medical_history", "intact_exam_report"])

        # Diagnostic record fields
        combined_text += " " + _extract_text_from_records(diag_records,
            ["diagnosis_name", "diagnosis_class_name"])
    else:
        # Legacy format: single data source
        records = _parse_mcp_records(raw_result)
        if not records:
            return {"error": f"No records found for patient {patient_id}", "debug_raw_type": type(raw_result).__name__}
        combined_text = _extract_text_from_records(records,
            ["chief_complaints", "present_illness", "document_content",
             "physical_examination", "admission_diagnosis"])

    if not combined_text.strip():
        return {"error": f"No clinical text found for patient {patient_id}"}

    # First, try to extract directly documented KPS score
    direct_kps = extract_direct_kps(combined_text)

    # Extract functional indicators
    indicators = extract_functional_indicators(combined_text)

    # Determine KPS score: use direct documentation if available, otherwise use indicator-based logic
    if direct_kps >= 0:
        kps_score = direct_kps
        kps_description = get_kps_description(kps_score)
    else:
        kps_score, kps_description = determine_kps_score(indicators, combined_text)

    # Build result
    result = {
        "patient_id": patient_id,
        "kps_score": kps_score,
        "kps_description": kps_description,
        "functional_indicators": indicators,
        "interpretation": interpret_kps(kps_score)
    }

    return result


def get_kps_description(score: int) -> str:
    """Return the standard KPS description for a given score."""
    descriptions = {
        100: "Normal; no complaints; no evidence of disease",
        90: "Able to carry on normal activity; minor signs or symptoms of disease",
        80: "Normal activity with effort; some signs or symptoms of disease",
        70: "Cares for self; unable to carry on normal activity or to do active work",
        60: "Requires occasional assistance, but is able to care for most personal needs",
        50: "Requires considerable assistance and frequent medical care",
        40: "Disabled; requires special care and assistance",
        30: "Severely disabled; hospitalization indicated though death not imminent",
        20: "Very sick; hospitalization necessary; active supportive treatment necessary",
        10: "Moribund; fatal processes progressing rapidly",
        0: "Dead"
    }
    return descriptions.get(score, "Unknown KPS score")


def interpret_kps(score: int) -> str:
    """Provide clinical interpretation of KPS score."""
    interpretations = {
        100: "Excellent performance status. Patient is fully active with no complaints. Standard treatment regimens appropriate.",
        90: "Good performance status. Patient can carry on normal activity with only minor symptoms. Standard treatment regimens appropriate.",
        80: "Good performance status. Patient can perform normal activity with effort despite some symptoms. Standard treatment generally appropriate.",
        70: "Intermediate performance status. Patient cares for self but cannot carry on normal activity or active work. May still receive treatment; some clinical trials may exclude.",
        60: "Intermediate-borderline performance status. Patient requires occasional assistance but can manage most personal needs. Treatment possible but with closer monitoring; many clinical trials require KPS ≥ 70.",
        50: "Poor performance status. Patient requires considerable assistance and frequent medical care. Treatment typically palliative; dose-reduced regimens or best supportive care should be considered.",
        40: "Poor performance status. Patient is disabled and requires special care. Palliative care or best supportive care is recommended.",
        30: "Very poor performance status. Patient is severely disabled; hospitalization indicated. Focus on palliative and supportive care.",
        20: "Very poor performance status. Patient is very sick; hospitalization with active supportive treatment necessary. Palliative care focus.",
        10: "Moribund. Fatal processes progressing rapidly. Comfort care only.",
        0: "Deceased.",
        -1: "Unable to determine KPS score from available clinical data. Manual assessment required."
    }
    return interpretations.get(score, "Unknown KPS score")


def main():
    parser = argparse.ArgumentParser(
        description="Calculate Karnofsky Performance Status for a patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier"
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_kps(args.patient_id))

    # Output as JSON
    print(json.dumps(result, indent=2, ensure_ascii=False))

    # Return exit code based on success
    if "error" in result:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()