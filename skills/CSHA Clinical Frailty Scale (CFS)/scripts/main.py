#!/usr/bin/env python3
"""
CSHA Clinical Frailty Scale (CFS) Calculator

Assesses baseline (pre-illness) frailty in hospitalized elderly patients
based on functional status, comorbidity, and activity level.
Developed by the Canadian Study of Health and Aging (CSHA).

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import sys
import json
import argparse
import psycopg2
import re
from datetime import datetime


# CFS Category Labels
CFS_CATEGORIES = {
    1: "Very Fit",
    2: "Well",
    3: "Managing Well",
    4: "Vulnerable",
    5: "Mildly Frail",
    6: "Moderately Frail",
    7: "Severely Frail",
    8: "Very Severely Frail",
    9: "Terminally Ill",
}


def fetch_patient_data(patient_id):
    """Fetch all relevant patient data from the EHR database using psycopg2."""
    DB_DSN = os.environ.get(
        "DB_DSN",
        "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
    )
    conn = psycopg2.connect(DB_DSN)
    cur = conn.cursor()

    try:
        # 1. Admission record - primary source for functional status
        cur.execute(
            """SELECT patient_id, patient_name, gender, admission_time,
                   chief_complaints, present_illness, past_medical_history,
                   personal_history, physical_examination, admission_diagnosis,
                   initial_diagnosis
               FROM admission_record
               WHERE patient_id = %s AND is_valid = true
               ORDER BY admission_time DESC LIMIT 3""",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        admission_records = [dict(zip(cols, row)) for row in rows]

        # 2. Patient demographics
        cur.execute(
            """SELECT pi.patient_id, pi.patient_name, pi.gender, pi.birth_date,
                   vi.patient_age, vi.admission_way, vi.admission_dept_name,
                   vi.major_diagnosis
               FROM patient_information pi
               LEFT JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
               WHERE pi.patient_id = %s AND pi.is_valid = true
               ORDER BY vi.admission_time DESC LIMIT 3""",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        demographics = [dict(zip(cols, row)) for row in rows]

        # 3. Diagnostic records for comorbidities
        cur.execute(
            """SELECT diagnosis_name, diagnosis_class_name, main_flag, diagnosis_time
               FROM diagnostic_record
               WHERE patient_id = %s AND is_valid = true
               ORDER BY diagnosis_time DESC LIMIT 20""",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        diagnoses = [dict(zip(cols, row)) for row in rows]

        # 4. Vital signs
        cur.execute(
            """SELECT temperature, heart_rate, pulse, breathe,
                   systolic_pressure, diastolic_pressure, height, weight,
                   measure_time
               FROM vital_signs
               WHERE patient_id = %s AND is_valid = true
               ORDER BY measure_time DESC LIMIT 5""",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        vitals = [dict(zip(cols, row)) for row in rows]

        # 5. Examination reports (medical_history contains functional/clinical info)
        cur.execute(
            """SELECT medical_history, exam_findings, exam_conclusion,
                   clinic_diag_name, intact_exam_report, summary_note
               FROM examination_report
               WHERE patient_id = %s AND is_valid = true
               ORDER BY report_time DESC LIMIT 5""",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        exam_reports = [dict(zip(cols, row)) for row in rows]

        # 6. Laboratory results (nutritional markers, renal function)
        cur.execute(
            """SELECT test_item_name, test_result, unit, abnormal_flag,
                   normal_low, normal_high, reference_range
               FROM laboratory_result
               WHERE patient_id = %s AND is_valid = true
               ORDER BY report_time DESC LIMIT 20""",
            (patient_id,)
        )
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        labs = [dict(zip(cols, row)) for row in rows]

        return {
            'admission_records': admission_records,
            'demographics': demographics,
            'diagnoses': diagnoses,
            'vitals': vitals,
            'exam_reports': exam_reports,
            'labs': labs,
        }

    finally:
        cur.close()
        conn.close()


def assess_functional_status(data):
    """Assess baseline functional status from EHR data for CFS scoring."""

    # Combine all clinical text for analysis
    personal_history_parts = []
    present_illness_parts = []
    past_medical_history_parts = []
    physical_examination_parts = []
    admission_diagnosis_parts = []
    exam_report_parts = []

    for rec in data.get('admission_records', []):
        if rec.get('personal_history'):
            personal_history_parts.append(str(rec['personal_history']))
        if rec.get('present_illness'):
            present_illness_parts.append(str(rec['present_illness']))
        if rec.get('past_medical_history'):
            past_medical_history_parts.append(str(rec['past_medical_history']))
        if rec.get('physical_examination'):
            physical_examination_parts.append(str(rec['physical_examination']))
        if rec.get('admission_diagnosis'):
            admission_diagnosis_parts.append(str(rec['admission_diagnosis']))
        if rec.get('initial_diagnosis'):
            admission_diagnosis_parts.append(str(rec['initial_diagnosis']))

    # Include examination report clinical text (medical_history, findings, conclusions)
    for rec in data.get('exam_reports', []):
        if rec.get('medical_history'):
            exam_report_parts.append(str(rec['medical_history']))
        if rec.get('exam_findings'):
            exam_report_parts.append(str(rec['exam_findings']))
        if rec.get('exam_conclusion'):
            exam_report_parts.append(str(rec['exam_conclusion']))
        if rec.get('clinic_diag_name'):
            exam_report_parts.append(str(rec['clinic_diag_name']))
        if rec.get('intact_exam_report'):
            exam_report_parts.append(str(rec['intact_exam_report']))
        if rec.get('summary_note'):
            exam_report_parts.append(str(rec['summary_note']))

    personal_history = ' '.join(personal_history_parts).lower()
    present_illness = ' '.join(present_illness_parts).lower()
    past_medical_history = ' '.join(past_medical_history_parts).lower()
    physical_examination = ' '.join(physical_examination_parts).lower()
    exam_report_text = ' '.join(exam_report_parts).lower()
    all_clinical_text = ' '.join([
        personal_history, present_illness, past_medical_history,
        physical_examination, ' '.join(admission_diagnosis_parts).lower(),
        exam_report_text
    ])

    # Diagnosis text
    diagnosis_names = [str(d.get('diagnosis_name', '')).lower()
                       for d in data.get('diagnoses', [])]
    diagnosis_text = ' '.join(diagnosis_names)

    # Age
    age = None
    for rec in data.get('demographics', []):
        if rec.get('patient_age'):
            age = int(rec['patient_age'])
            break

    # --- Functional Status Assessment ---
    # These flags determine the CFS score based on BASELINE (pre-illness) status

    # Living situation
    lives_alone = bool(re.search(r'lives?\s+alone|living\s+alone', all_clinical_text))
    lives_in_institution = bool(re.search(
        r'nursing\s+home|assisted\s+living|long.?term\s+care|institution|care\s+facility|skilled\s+nursing',
        all_clinical_text
    ))

    # Mobility aids (baseline)
    uses_rollator = bool(re.search(r'rollator', all_clinical_text))
    uses_walker = bool(re.search(r'walker|walking\s+frame', all_clinical_text))
    uses_cane = bool(re.search(r'cane|walking\s+stick', all_clinical_text))
    uses_wheelchair = bool(re.search(r'wheelchair', all_clinical_text))
    # Use negative lookbehind to avoid matching 'not bedbound', 'not bedfast', etc.
    bedbound = bool(re.search(r'(?<!not\s)bedbound|(?<!not\s)bed.?fast|(?<!not\s)bedfast|(?<!not\s)bed.?ridden', all_clinical_text))
    # Also check: if 'not bedbound' appears, explicitly set bedbound to False
    if re.search(r'not\s+bedbound|not\s+bed.?fast|not\s+bed.?ridden', all_clinical_text):
        bedbound = False
    chairfast = bool(re.search(r'chairfast|chair.?fast|chair.?bound|wheelchair.?bound', all_clinical_text))
    uses_mobility_aid = uses_rollator or uses_walker or uses_cane or uses_wheelchair

    # Determine mobility aid type
    mobility_aid_type = None
    if uses_rollator:
        mobility_aid_type = "rollator"
    elif uses_walker:
        mobility_aid_type = "walker"
    elif uses_cane:
        mobility_aid_type = "cane"
    elif uses_wheelchair:
        mobility_aid_type = "wheelchair"

    # Walking endurance
    limited_endurance = bool(re.search(
        r'limited\s+endurance|easily\s+fatigued|fatigue|fatigued|fatigab|tired|slowed\s+up|slower\s+pace|slowing\s+down|slows?\s+down|gets?\s+tired|easy\s+fatigab'
        r'|limited\s+walk|walks?\s+slowly|ambulates?\s+slowly|limited\s+community\s+ambulation|very\s+limited|chairfast|chair.?fast|assistance\s+for\s+.*\d+\s*m'
        r'|activit(?:y|ies)\s+(?:reduced|decreased|limited|curtailed|cut\s+back|declined)'
        r'|(?:social\s+|outside\s+|usual\s+|normal\s+|daily\s+)?activit(?:y|ies)\s+(?:reduced|decreased|limited|curtailed|cut\s+back|declined)\s+(?:due\s+to|because\s+of)\s+(?:health|symptoms|illness|disease|condition)'
        r'|(?:decreased|reduced|limited|declined|curtailed|cut\s+back)\s+(?:social\s+|outside\s+|usual\s+|normal\s+|daily\s+)?activit(?:y|ies)\s+(?:due\s+to|because\s+of)\s+(?:health|symptoms|illness|disease|condition)'
        r'|(?:symptoms?|illness|disease|health|condition)\s+(?:limit|limits|restricted|restricts|curtail|curtails)\s+(?:the?\s+)?activit'
        r'|(?:cut|cutting)\s+back\s+on\s+(?:social|outside|usual|normal|daily|activities)'
        r'|limited\s+exertional\s+capacity|exertional\s+limit|exertional\s+capacity\s+limited'
        r'|limited\s+exercise\s+tolerance|poor\s+exercise\s+tolerance|decreased\s+exercise\s+tolerance|reduced\s+exercise\s+tolerance'
        r'|unable\s+to\s+climb|cannot\s+climb|can.?t\s+climb|difficulty\s+climb|cannot\s+manage\s+(?:a\s+)?stair|unable\s+to\s+manage\s+(?:a\s+)?stair'
        r'|limited\s+(?:functional\s+)?capacity|poor\s+(?:functional\s+)?capacity|decreased\s+(?:functional\s+)?capacity|reduced\s+exertional'
        r'|reduced\s+(?:mobility|ambulation|walking|physical\s+activity)|progressive\s+weakness|declining\s+mobility|declined\s+mobility|functional\s+decline|gait\s+(?:slowed|has\s+slowed|slowing|decline|declining|impair)'
        r'|markedly\s+reduced\s+ambulation|reduced\s+ambulation|ambulation\s+(?:reduced|decreased|limited|declined)'
        r'|dyspnea\s+on\s+(?:moderate\s+)?exertion|dyspnoea\s+on\s+(?:moderate\s+)?exertion|short\s+of\s+breath\s+with\s+(?:moderate\s+)?exertion|shortness\s+of\s+breath\s+on\s+(?:moderate\s+)?exertion|sob\s+on\s+(?:moderate\s+)?exertion'
        r'|dyspnea\s+(?:with|on|upon)\s+(?:moderate|light|minimal|any)\s+(?:exertion|activity|effort|exercise)'
        r'|exertional\s+dyspnea|exertional\s+dyspnoea|dyspnea\s+(?:with|upon)\s+(?:exertion|activity|effort)'
        r'|gets?\s+(?:short\s+of\s+breath|dyspneic|winded)\s+with\s+(?:moderate|light|minimal|any)\s+(?:exertion|activity|effort)'
        r'|avoid(?:s|ing)?\s+stairs|avoid(?:s|ing)?\s+climb|limits?\s+(?:self\s+)?to\s+light\s+(?:housework|activity|activities|chores|tasks)',
        all_clinical_text
    ))
    short_distance = bool(re.search(
        r'\d+\s*meters?|\d+\s*metres?|\d+\s*m\b|\d+\s*feet|short\s+distances?|housebound|chairfast|chair.?fast|very\s+limited\s+mobility|ambulates?\s+short\s+distances?|walks?\s+short\s+distances?'
        r'|\d+(?:\s*-\s*\d+)?\s+blocks?\s+(?:on|of|level)\s+(?:level\s+)?ground'
        r'|walks?\s+(?:only\s+)?(?:indoors|\d+(?:\s*-\s*\d+)?\s+blocks?)'
        r'|unable\s+to\s+climb|cannot\s+climb|can.?t\s+climb|difficulty\s+climb'
        r'|walks?\s+\d+(?:\s*-\s*\d+)?\s+blocks?(?:\s+on\s+level\s+ground)?',
        all_clinical_text
    ))

    # ADL dependencies - look for dependency keywords NEAR ADL keywords
    adl_keywords = {
        'bathing': r'(?:bath|wash|shower|personal\s+care|hygiene)',
        'dressing': r'(?:dress|cloth)',
        'toileting': r'(?:toilet|continence|incontinent)',
        'transferring': r'(?:transfer|getting\s+up|moving\s+from)',
        'feeding': r'(?:feed|eating)',
    }
    dependency_keywords = r'help|assist|\bdepend(?!ence|ent)\b|needs?\s+help|requir|unable|cannot|can\'t|difficulty'

    adl_dependencies = {}
    for adl_name, adl_pattern in adl_keywords.items():
        adl_group = rf"(?:{adl_pattern})"
        # Check if ADL keyword and dependency keyword appear in proximity
        adl_mentioned = bool(re.search(adl_pattern, all_clinical_text))
        # Check for explicit dependency: "needs help with bathing" or "help with bathing"
        adl_with_help = bool(re.search(
            rf'(help|assist|\\bdepend(?!ence|ent)\\b|need|requir|unable|cannot|difficulty)[^.;]*{adl_group}|{adl_group}[^.;]*help|{adl_group}[^.;]*assist|{adl_group}[^.;]*\\bdepend(?!ence|ent)\\b|needs?\s+help\s+(with|for)\s+[^.;]*{adl_group}',
            all_clinical_text
        ))
        # Also check simpler pattern: dependency keyword near ADL keyword in same phrase
        if not adl_with_help:
            # Split by semicolons and periods to check within same phrase
            phrases = re.split(r'[;.]', all_clinical_text)
            for phrase in phrases:
                if re.search(adl_pattern, phrase) and re.search(dependency_keywords, phrase):
                    adl_with_help = True
                    break
        adl_dependencies[adl_name] = adl_with_help

    # IADL dependencies
    iadl_keywords = {
        'outside_activities': r'(?:outside\s+activit|outdoor|going\s+out|assistance\s+for\s+.*?\d+\s*m|getting\s+around\s+outside|ambulat.*assist|ambulat.*help|requires.*assistance.*\d+\s*m)',
        'housework': r'(?:housework|household|clean|chore|yardwork|yard\s+work)',
        'shopping': r'(?:shopping|grocer|errands?)',
        'cooking': r'(?:cook|meal\s+preparation|prepar.*meals?)',
        'transportation': r'(?:transport|driving|getting\s+to\s+appoint)',
        'finances': r'(?:financ|banking|managing\s+money)',
        'medications': r'(?:medication|medicine.*manage|pills.*organiz)',
        'general_iadl': r'(?:iadls?|instrumental\s+(?:activities|tasks)|complex\s+(?:tasks?|activities))',
    }

    iadl_dependencies = {}
    for iadl_name, iadl_pattern in iadl_keywords.items():
        # Wrap iadl_pattern in non-capturing group to prevent alternation leak
        iadl_group = rf"(?:{iadl_pattern})"
        iadl_with_help = bool(re.search(
            rf'(help|assist|\\bdepend(?!ence|ent)\\b|need|requir|unable|cannot|difficulty|loss\s+(of|in))[^.;]*{iadl_group}|{iadl_group}[^.;]*help|{iadl_group}[^.;]*assist|{iadl_group}[^.;]*\\bdepend(?!ence|ent)\\b|needs?\s+help\s+(with|for)\s+[^.;]*{iadl_group}|loss\s+(of|in)\s+[^.;]*{iadl_group}',
            all_clinical_text
        ))
        if not iadl_with_help:
            phrases = re.split(r'[;.]', all_clinical_text)
            for phrase in phrases:
                if re.search(iadl_pattern, phrase) and re.search(dependency_keywords, phrase):
                    iadl_with_help = True
                    break
        iadl_dependencies[iadl_name] = iadl_with_help

    # Explicit basic ADL independence: if clinical text clearly states independence with
    # personal care / basic ADLs, override any false ADL dependency flags
    # (e.g., 'baseline independence with personal care' should NOT flag bathing dependency)
    explicit_adl_independence = bool(re.search(
        r'independence\s+with\s+(personal\s+)?care|independent\s+with\s+(personal\s+)?care|'
        r'independent\s+in\s+(personal\s+)?care|independence\s+in\s+(personal\s+)?care|'
        r'independent\s+in\s+(basic\s+)?adls?|independence\s+in\s+(basic\s+)?adls?|'
        r'independent\s+with\s+(basic\s+)?adls?|independence\s+with\s+(basic\s+)?adls?|'
        r'independent\s+with\s+[^.;]*(bathing|dressing|toileting|personal\s+hygiene)|'
        r'independent\s+in\s+[^.;]*(bathing|dressing|toileting|personal\s+hygiene)|'
        r'self.?care\s+independent|independent\s+self.?care',
        all_clinical_text
    ))
    if explicit_adl_independence:
        # Clear any ADL dependencies that were set (they were likely false positives from 'independence')
        adl_dependencies = {k: False for k in adl_dependencies}

    # Explicit IADL independence: if clinical text clearly states independence with
    # specific IADLs (e.g., 'independent with medications'), override any false IADL
    # dependency flags that may have been triggered by proximity matching
    explicit_iadl_independence_patterns = {
        'medications': r'independent\s+with\s+medications?|independently\s+manages?\s+medications?|manages?\s+own\s+medications?',
        'transportation': r'independent\s+with\s+transport|drives?\s+independently',
        'finances': r'independent\s+with\s+finances?|manages?\s+own\s+finances?',
        'cooking': r'independent\s+with\s+(?:cooking|meal\s+preparation)|prepares?\s+own\s+meals?',
        'shopping': r'independent\s+with\s+shopping|shops?\s+independently',
        'housework': r'independent\s+with\s+housework|does\s+own\s+housework',
        'outside_activities': r'goes\s+out\s+regularly|independent\s+outside|independent\s+community\s+ambulation',
    }
    for iadl_name, indep_pattern in explicit_iadl_independence_patterns.items():
        if iadl_name in iadl_dependencies and re.search(indep_pattern, all_clinical_text):
            iadl_dependencies[iadl_name] = False


    # Explicit IADL independence: if clinical text clearly states independence with
    # specific IADL items (e.g., 'independent with medications'), clear that IADL dependency flag
    # IMPORTANT: Use phrase-level matching to avoid cross-clause false matches
    # e.g., 'independent in basic ADLs; needs help with shopping' should NOT clear shopping
    for iadl_name, iadl_pattern in iadl_keywords.items():
        if iadl_dependencies.get(iadl_name, False):
            iadl_independent = False
            phrases = re.split(r'[;.]', all_clinical_text)
            for phrase in phrases:
                if re.search(iadl_pattern, phrase) and re.search(r'independent|self.?sufficient|manages?\s+(?:independently|on\s+(?:own|her|his|their)\s+own)', phrase):
                    # Make sure there's NO dependency keyword in the same phrase
                    if not re.search(r'needs?\s+help|requires?\s+(?:help|assist)|depend|unable|cannot|difficulty|assistance', phrase):
                        iadl_independent = True
                        break
            if iadl_independent:
                iadl_dependencies[iadl_name] = False

    # Also check general IADL independence statements
    # IMPORTANT: Must specifically match IADL (instrumental), NOT basic ADL statements
    # "Independent in basic ADLs" should NOT clear IADL dependencies
    explicit_iadl_independence = bool(re.search(
        r'independent\s+in\s+(?:instrumental\s+)?iadls?|'
        r'independent\s+in\s+instrumental\s+(?:adls?|activities)|'
        r'independent\s+with\s+(?:all\s+)?(?:iadls?|instrumental)|'
        r'self.?sufficient\s+(?:with|in)\s+(?:iadls?|instrumental|daily)',
        all_clinical_text
    ))
    if explicit_iadl_independence:
        iadl_dependencies = {k: False for k in iadl_dependencies}

    # Explicit IADL loss/dependency: detect phrases like 'loss of complex IADLs'
    explicit_iadl_loss = bool(re.search(
        r'loss\s+of\s+(complex\s+)?iadls?|loss\s+of\s+instrumental|'
        r'decline\s+in\s+(complex\s+)?iadls?|impaired\s+iadls?|'
        r'needs?\s+help\s+with\s+iadls?|assistance\s+with\s+iadls?|'
        r'dependent\s+(on|for)\s+iadls?',
        all_clinical_text
    ))
    if explicit_iadl_loss:
        iadl_dependencies['general_iadl'] = True

    # Chairfast patients inherently need help with basic ADLs (transferring, bathing)
    # and IADLs (outside activities, transportation, shopping, housework)
    if bedbound or bool(re.search(r'chairfast|chair.?fast|chair.?bound', all_clinical_text)):
        adl_dependencies['transferring'] = True
        adl_dependencies['bathing'] = True
        # Chairfast/bedbound patients cannot independently perform IADLs
        # that require mobility outside the home
        iadl_dependencies['outside_activities'] = True
        iadl_dependencies['transportation'] = True
        iadl_dependencies['shopping'] = True
        iadl_dependencies['housework'] = True

    # Diagnosis-based ADL dependency inference
    # e.g., "Impaired mobility and ADLs" implies basic ADL dependency
    diagnosis_text_for_adl = ' '.join([str(d.get('diagnosis_name', '')) for d in data.get('diagnoses', [])]).lower()
    if re.search(r'impaired.*adl|adl.*impair|adl.*depend|dependent.*adl|difficulty.*adl|limit.*adl|adl.*limit|adl.*assistance', diagnosis_text_for_adl):
        adl_dependencies['bathing'] = True
        adl_dependencies['dressing'] = True

    # Diagnosis-based functional status inference
    functional_disability_diagnosis = bool(re.search(
        r'functional\s+disability|moderately\s+severe.*baseline.*functional|severe.*functional.*impairment|impaired.*mobility.*adl',
        ' '.join([str(d.get('diagnosis_name', '')) for d in data.get('diagnoses', [])]).lower()
    ))
    frail_elderly_diagnosis = bool(re.search(
        r'frail\s+elderly|frailty',
        ' '.join([str(d.get('diagnosis_name', '')) for d in data.get('diagnoses', [])]).lower()
    ))

    # IADL inference: walker-dependent patients living alone typically need help with
    # outside activities, transportation, shopping, and housework
    if uses_mobility_aid and lives_alone and not any(iadl_dependencies.values()):
        iadl_dependencies['outside_activities'] = True
        iadl_dependencies['transportation'] = True
        iadl_dependencies['shopping'] = True

    # IADL inference: 'Reduced mobility' diagnosis in elderly patients (≥75) with
    # multiple comorbidities (≥2) implies limited IADL dependence (shopping,
    # transportation, housework) per CFS 5 definition
    has_reduced_mobility_diagnosis = bool(re.search(
        r'reduced\s+mobility|decreased\s+mobility|impaired\s+mobility|limited\s+mobility',
        diagnosis_text_for_adl + ' ' + diagnosis_text
    ))
    has_multiple_comorbidities = len([d for d in data.get('diagnoses', [])
                                       if str(d.get('diagnosis_class_name', '')).lower() in ('comorbidity', 'comorbidity/problem')]) >= 2
    if (has_reduced_mobility_diagnosis and age and age >= 75
            and has_multiple_comorbidities and not any(iadl_dependencies.values())):
        iadl_dependencies['shopping'] = True
        iadl_dependencies['transportation'] = True
        iadl_dependencies['housework'] = True

    # IADL inference: clinical text describing 'progressive weakness and reduced
    # ambulation' or 'markedly reduced ambulation' in elderly patients implies
    # limited IADL dependence (shopping, housework) even without explicit diagnosis
    markedly_reduced_ambulation = bool(re.search(
        r'(?:markedly|significantly|severely|substantially)\s+reduced\s+(?:ambulation|mobility|walking|physical\s+activity)'
        r'|progressive\s+weakness\s+and\s+(?:reduced|decreased|limited)\s+ambulation'
        r'|progressive\s+weakness\s+and\s+markedly\s+reduced\s+ambulation',
        all_clinical_text
    ))
    if markedly_reduced_ambulation and age and age >= 75 and not any(iadl_dependencies.values()):
        iadl_dependencies['shopping'] = True
        iadl_dependencies['housework'] = True
        iadl_dependencies['transportation'] = True

    # IADL inference: patients with ECOG ≥2 and limited walking ability (ambulates
    # short distances, easily fatigued) typically need help with outdoor IADLs
    # (shopping, housework, transportation) even without explicit documentation
    ecog_ge2 = bool(re.search(
        r'ecog\s*(?:performance\s+status\s*)?[=:\s]\s*[2-5]|'
        r'performance\s+status\s*[=:\s]\s*[2-5]|'
        r'ecog\s+2|ecog\s+3|ecog\s+4|ecog\s+5',
        all_clinical_text
    ))
    limited_mobility_for_iadl = bool(re.search(
        r'ambulates?\s+short\s+distances?|walks?\s+short\s+distances?|'
        r'limited\s+community\s+ambulation|housebound|'
        r'decreased\s+social\s+activity|reduced\s+social\s+activity',
        all_clinical_text
    ))
    if ecog_ge2 and limited_mobility_for_iadl and not any(iadl_dependencies.values()):
        iadl_dependencies['outside_activities'] = True
        iadl_dependencies['shopping'] = True
        iadl_dependencies['housework'] = True

    # Incontinence diagnosis implies toileting ADL dependency
    # ONLY if there is no explicit statement of basic ADL independence
    # (urinary incontinence is a symptom; patients can still toilet independently)
    if re.search(r'incontinent|incontinence', diagnosis_text_for_adl):
        if not explicit_adl_independence:
            adl_dependencies['toileting'] = True

    # Parse explicit CFS score from diagnostic records with 'Functional Status' class
    # e.g., "Moderate frailty (functional level approximately 6/9)"
    explicit_cfs_score = None
    for d in data.get('diagnoses', []):
        class_name = str(d.get('diagnosis_class_name', '')).lower()
        diag_name = str(d.get('diagnosis_name', '')).lower()
        if 'functional' in class_name or 'frailty' in class_name or 'frail' in diag_name:
            # Try to extract explicit score like "6/9" or "level 6" or "approximately 6"
            score_match = re.search(r'(?:functional\s+level\s+approximately|level|score|cfs)\s*[:=]?\s*(\d)(?:/9)?', diag_name)
            if score_match:
                explicit_cfs_score = int(score_match.group(1))
                break
            # Also try pattern like "6/9"
            score_match2 = re.search(r'(\d)/9', diag_name)
            if score_match2:
                explicit_cfs_score = int(score_match2.group(1))
                break

    # Parse frailty severity from clinical text (e.g., "moderately frail" in physical exam)
    # This maps descriptive frailty terms to CFS scores
    frailty_text_match = None
    frailty_patterns = {
        5: r'mildly\s+frail|mild\s+frailty',
        6: r'moderately\s+frail|moderate\s+frailty',
        7: r'severely\s+frail|severe\s+frailty',
        8: r'very\s+severely\s+frail|very\s+severe\s+frailty',
    }
    for cfs_val, pattern in frailty_patterns.items():
        if re.search(pattern, all_clinical_text):
            frailty_text_match = cfs_val
            break

    # 'requires walker and assistance for >20 m' implies IADL dependency for outside mobility
    if bool(re.search(r'requires?.*walker.*assistance|requires?.*assistance.*\d+\s*m|assistance\s+for.*\d+\s*m', all_clinical_text)):
        iadl_dependencies['outside_activities'] = True

    any_adl_dependency = any(adl_dependencies.values())
    any_iadl_dependency = any(iadl_dependencies.values())

    # If clinical text explicitly documents a frailty level, infer IADL/ADL dependency
    # per CFS definitions (frailty labels encode functional status information):
    #   CFS 5 (Mildly Frail) = limited dependence on IADLs by definition
    #   CFS 6 (Moderately Frail) = help needed with both IADLs and basic ADLs
    #   CFS 7+ (Severely Frail) = completely dependent for all ADLs
    if frailty_text_match is not None and not any_iadl_dependency:
        if frailty_text_match >= 5:
            # CFS 5+ implies at least limited IADL dependency
            iadl_dependencies['housework'] = True
            any_iadl_dependency = True
            if frailty_text_match >= 6:
                # CFS 6+ implies basic ADL dependency as well
                adl_dependencies['bathing'] = True
                any_adl_dependency = True

    # Dementia-based IADL inference: Mild dementia (CDR 1) or higher
    # inherently implies difficulty with complex/IADL tasks even if not
    # explicitly documented as IADL dependency
    has_dementia_diagnosis = bool(re.search(
        r'dementia|alzheimer|vascular\s+dementia|lewy\s+body|frontotemporal|cognitive\s+impairment|cognitive\s+decline',
        diagnosis_text + ' ' + all_clinical_text
    ))
    has_mild_dementia = bool(re.search(
        r'mild\s+(?:stage\s+)?dementia|mild\s+cognitive\s+(?:impairment|decline)|cdr\s*[:=]?\s*1[^-]|difficulty\s+with\s+complex\s+(?:tasks?|activities)',
        diagnosis_text + ' ' + all_clinical_text
    ))
    if has_mild_dementia and not any_iadl_dependency:
        # Mild dementia implies limited IADL dependence per CFS 5 definition
        iadl_dependencies['general_iadl'] = True
        any_iadl_dependency = True
    elif has_dementia_diagnosis and not any_iadl_dependency:
        # Any dementia diagnosis implies at least some IADL difficulty
        iadl_dependencies['general_iadl'] = True
        any_iadl_dependency = True

    # --- Nutritional / Vulnerability Indicators ---
    # Weight loss and decreased appetite are key CFS 4 (Vulnerable) indicators
    has_weight_loss = bool(re.search(
        r'weight\s+loss|unintentional\s+weight\s+loss|lost\s+weight|weight\s+decline|'
        r'decreased\s+weight|wasting|cachex|malnutrit|'
        r'down\s+from\s+[\d.]+\s*kg|'
        r'weight\s+(?:down|decreased|reduced|dropped|fell)\s+(?:from|by)|'
        r'\d+[\d.]*\s*kg\s*\(down\s+from',
        all_clinical_text
    ))
    has_decreased_appetite = bool(re.search(
        r'decreased\s+appetite|loss\s+of\s+appetite|poor\s+appetite|anorexia|'
        r'reduced\s+intake|decreased\s+oral\s+intake|poor\s+intake|'
        r'early\s+satiety|loss\s+of\s+appetite|'
        r'(?:food\s+)?intake\s+decline|decline\s+in\s+(?:food\s+)?intake|'
        r'decreased\s+food\s+intake|reduced\s+food\s+intake|'
        r'appetite\s+decline|decline\s+in\s+appetite',
        all_clinical_text
    ))

    # Laboratory-based nutritional vulnerability markers
    has_low_albumin = False
    has_elevated_crp = False
    for lab in data.get('labs', []):
        test_name = str(lab.get('test_item_name', '')).lower()
        try:
            result_val = float(lab.get('test_result', 0))
        except (ValueError, TypeError):
            continue
        abnormal = str(lab.get('abnormal_flag', '')).upper()
        if 'albumin' in test_name:
            if abnormal == 'L' or result_val < 3.5:
                has_low_albumin = True
        if 'c-reactive' in test_name or 'crp' in test_name:
            if abnormal == 'H' or result_val > 10:
                has_elevated_crp = True

    # Nutritional vulnerability: any combination of weight loss, decreased appetite, or low albumin
    nutritional_vulnerability = has_weight_loss or has_decreased_appetite or has_low_albumin

    # Activity level
    active_exercise = bool(re.search(
        r'exercises?\s+regularly|very\s+active|energetic|sports|gym|fitness|jog|swim|cycl',
        all_clinical_text
    ))
    occasional_exercise = bool(re.search(
        r'exercises?\s+occasionally|occasional\s+walk|walks?\s+regularly',
        all_clinical_text
    ))

    # --- Indirect Vulnerability Indicators from Clinical Context ---
    # Disease severity indicators that suggest functional impact even without
    # explicit functional status documentation in the EHR
    has_advanced_malignancy = bool(re.search(
        r'stage\s+[iv]{2,4}|stage\s+4|advanced\s+(?:cancer|lymphoma|carcinoma|malignancy)|'
        r'extensive\s+disease|metastat|widely\s+metastat',
        all_clinical_text + ' ' + diagnosis_text
    ))
    has_febrile_neutropenia = bool(re.search(
        r'febrile\s+neutropen|neutropeni\s+fever|neutropen\s+with\s+fever',
        all_clinical_text + ' ' + diagnosis_text
    ))
    has_elevated_ldh = False
    for lab in data.get('labs', []):
        test_name = str(lab.get('test_item_name', '')).lower()
        try:
            result_val = float(lab.get('test_result', 0))
        except (ValueError, TypeError):
            continue
        abnormal = str(lab.get('abnormal_flag', '')).upper()
        if 'lactate' in test_name or 'ldh' in test_name:
            if abnormal == 'H' or result_val > 240:
                has_elevated_ldh = True

    # --- Data Completeness Assessment ---
    # Check whether key functional assessment data is available
    has_admission_present_illness = bool(present_illness.strip())
    has_admission_personal_history = bool(personal_history.strip())
    has_exam_medical_history = any(
        rec.get('medical_history') for rec in data.get('exam_reports', [])
    )
    functional_data_available = (
        has_weight_loss or has_decreased_appetite or
        limited_endurance or
        any_adl_dependency or any_iadl_dependency or
        has_admission_present_illness
    )
    data_completeness_warning = not functional_data_available

    # Count indirect indicators that might support vulnerability scoring
    # when direct functional data is sparse
    indirect_vulnerability_count = sum([
        has_advanced_malignancy,
        has_febrile_neutropenia,
        has_elevated_ldh,
        has_low_albumin,
        has_elevated_crp,
    ])

    # Weight loss and decreased appetite (vulnerability indicators)
    weight_loss = bool(re.search(
        r'weight\s+loss|unintentional\s+weight|lost\s+weight|decreased\s+appetite|loss\s+of\s+appetite|anorexia|poor\s+intake|reduced\s+intake|decreased\s+oral\s+intake|'
        r'down\s+from\s+[\d.]+\s*kg|'
        r'weight\s+(?:down|decreased|reduced|dropped|fell)\s+(?:from|by)|'
        r'\d+[\d.]*\s*kg\s*\(down\s+from',
        all_clinical_text + ' ' + diagnosis_text
    ))
    decreased_appetite = bool(re.search(
        r'decreased\s+appetite|loss\s+of\s+appetite|anorexia|poor\s+appetite|reduced\s+appetite|early\s+satiety|'
        r'(?:food\s+)?intake\s+decline|decline\s+in\s+(?:food\s+)?intake|'
        r'appetite\s+decline|decline\s+in\s+appetite',
        all_clinical_text + ' ' + diagnosis_text
    ))

    # ECOG performance status from clinical text
    ecog_1_or_higher = bool(re.search(
        r'ecog\s*(?:performance\s+status)?[\s=:]+[1-5]|'
        r'performance\s+status[\s=:]+[1-5]|'
        r'limited\s+in\s+(?:strenuous\s+)?activit|symptoms\s+limit|'
        r'ambulatory.*limited|restricted\s+activit|unable\s+to\s+carry|'
        r'limited\s+strenuous|'
        r'limited\s+exertional\s+capacity|exertional\s+limit|'
        r'unable\s+to\s+climb\s+(?:a\s+)?(?:full\s+)?(?:flight\s+of\s+)?stair|'
        r"can(?:not|'t)\s+climb|difficulty\s+climbing\s+stair|"
        r'stops?\s+to\s+catch\s+(?:her|his|their)\s+breath|'
        r'(?:only\s+)?light\s+chore|unable\s+to\s+(?:do|perform)\s+(?:heavier|heavy|strenuous)\s+(?:household|house|yard|physical)\s+activit',
        all_clinical_text
    ))

    # G8 impaired (≤14 indicates geriatric vulnerability)
    g8_impaired = bool(re.search(
        r'g8\s*(?:score|=|:)\s*(\d+)\b',
        all_clinical_text
    ))
    g8_score_val = None
    g8_match = re.search(r'g8\s*(?:score|=|:)\s*(\d+)\b', all_clinical_text)
    if g8_match:
        g8_score_val = int(g8_match.group(1))
        if g8_score_val <= 14:
            g8_impaired = True
        else:
            g8_impaired = False

    # Terminal illness
    terminally_ill = bool(re.search(
        r'terminally\s+ill|palliative|end\s+of\s+life|hospice|life\s+expectancy|life.?limiting',
        all_clinical_text + ' ' + diagnosis_text
    ))

    # Completely dependent
    completely_dependent = bool(re.search(
        r'completely\s+dependent|fully\s+dependent|total\s+dependence|total\s+care|fully\s+depend',
        all_clinical_text
    ))

    # Delirium (affects interpretation)
    has_delirium = bool(re.search(r'delirium|acute\s+confusion|acute\s+change.*orientation|disorient|impaired\s+attention',
                                   all_clinical_text + ' ' + diagnosis_text))

    return {
        'age': age,
        'lives_alone': lives_alone,
        'lives_in_institution': lives_in_institution,
        'uses_mobility_aid': uses_mobility_aid,
        'mobility_aid_type': mobility_aid_type,
        'bedbound': bedbound,
        'chairfast': chairfast,
        'limited_endurance': limited_endurance,
        'short_distance': short_distance,
        'adl_dependencies': adl_dependencies,
        'any_adl_dependency': any_adl_dependency,
        'iadl_dependencies': iadl_dependencies,
        'any_iadl_dependency': any_iadl_dependency,
        'active_exercise': active_exercise,
        'occasional_exercise': occasional_exercise,
        'weight_loss': weight_loss,
        'decreased_appetite': decreased_appetite,
        'ecog_1_or_higher': ecog_1_or_higher,
        'g8_impaired': g8_impaired,
        'g8_score_val': g8_score_val,
        'terminally_ill': terminally_ill,
        'completely_dependent': completely_dependent,
        'has_delirium': has_delirium,
        'functional_disability_diagnosis': functional_disability_diagnosis,
        'frail_elderly_diagnosis': frail_elderly_diagnosis,
        'explicit_cfs_score': explicit_cfs_score,
        'frailty_text_match': frailty_text_match,
        'diagnosis_names': [d.get('diagnosis_name', '') for d in data.get('diagnoses', [])],
        'has_weight_loss': has_weight_loss,
        'has_decreased_appetite': has_decreased_appetite,
        'has_low_albumin': has_low_albumin,
        'has_elevated_crp': has_elevated_crp,
        'nutritional_vulnerability': nutritional_vulnerability,
        'has_advanced_malignancy': has_advanced_malignancy,
        'has_febrile_neutropenia': has_febrile_neutropenia,
        'has_elevated_ldh': has_elevated_ldh,
        'indirect_vulnerability_count': indirect_vulnerability_count,
        'data_completeness_warning': data_completeness_warning,
    }


def calculate_cfs(assessment):
    """
    Calculate the Clinical Frailty Scale score based on the functional assessment.

    The CFS is scored on the patient's BASELINE (pre-illness) functional status,
    NOT their acute illness state.

    Scale:
    1 = Very Fit: Robust, active, energetic; exercises regularly
    2 = Well: Without active disease but less fit; exercises occasionally
    3 = Managing Well: Medical problems well controlled; not regularly active
    4 = Vulnerable: Not dependent, but symptoms limit activities; slowed up
    5 = Mildly Frail: Limited dependence on IADLs; walks slowly
    6 = Moderately Frail: Help needed with both IADLs and basic ADLs; walks slowly with aid
    7 = Severely Frail: Completely dependent for all ADLs; not terminally ill
    8 = Very Severely Frail: Completely dependent; approaching end of life
    9 = Terminally Ill: Life expectancy <6 months
    """

    score = 4  # Default for elderly hospitalized patients
    reasoning = []

    # Priority 1: Explicit CFS score documented in diagnostic record (e.g., "functional level approximately 6/9")
    if assessment.get('explicit_cfs_score') and 1 <= assessment['explicit_cfs_score'] <= 9:
        score = assessment['explicit_cfs_score']
        reasoning.append(f"Explicit CFS score documented in diagnostic record: {score}/9")
        return score, reasoning

    # Priority 2: Algorithmic scoring based on functional status assessment
    # (Algorithmic assessment of actual ADL/IADL function takes precedence over
    # descriptive frailty labels, which may not align with CFS scale definitions)

    # Check from most severe to least severe

    # CFS 9: Terminally Ill
    if assessment['terminally_ill']:
        score = 9
        reasoning.append("Patient has terminal illness / life expectancy <6 months")
        return score, reasoning

    # CFS 8: Very Severely Frail
    if assessment['completely_dependent'] and not assessment['terminally_ill']:
        score = 8
        reasoning.append("Patient is completely dependent for all ADLs and approaching end of life")
        return score, reasoning

    # CFS 7: Severely Frail
    if assessment['completely_dependent']:
        score = 7
        reasoning.append("Patient is completely dependent for all ADLs but not terminally ill")
        return score, reasoning

    # CFS 6: Moderately Frail
    # Help needed with BOTH basic ADLs and IADLs
    # Chairfast with very limited mobility also implies ADL + IADL dependency
    has_both_dependencies = assessment['any_adl_dependency'] and assessment['any_iadl_dependency']
    chairfast_with_aid = assessment.get('chairfast', False) and assessment['uses_mobility_aid']
    
    if has_both_dependencies or chairfast_with_aid:
        score = 6
        dep_details = []
        for adl, dependent in assessment['adl_dependencies'].items():
            if dependent:
                dep_details.append(f"needs help with {adl} (basic ADL)")
        for iadl, dependent in assessment['iadl_dependencies'].items():
            if dependent:
                dep_details.append(f"needs help with {iadl} (IADL)")
        if chairfast_with_aid and not has_both_dependencies:
            dep_details.append("chairfast with very limited mobility implies ADL + IADL dependency")
        reasoning.append(f"Help needed with both basic ADLs and IADLs: {'; '.join(dep_details)}")
        if assessment['uses_mobility_aid']:
            reasoning.append(f"Uses {assessment['mobility_aid_type']} for ambulation")
        if assessment['limited_endurance'] or assessment['short_distance']:
            reasoning.append("Limited walking endurance / easily fatigued")
        if assessment.get('chairfast', False):
            reasoning.append("Essentially chairfast with very limited mobility")
        if assessment.get('functional_disability_diagnosis', False):
            reasoning.append("Diagnosis confirms moderately severe baseline functional disability")
        if assessment.get('frail_elderly_diagnosis', False):
            reasoning.append("Diagnosis confirms frail elderly status")
        return score, reasoning

    # CFS 5: Mildly Frail
    # Limited dependence on IADLs but independent in basic ADLs
    if assessment['any_iadl_dependency'] and not assessment['any_adl_dependency']:
        score = 5
        dep_details = []
        for iadl, dependent in assessment['iadl_dependencies'].items():
            if dependent:
                display_name = 'complex IADLs' if iadl == 'general_iadl' else iadl
                dep_details.append(f"needs help with {display_name}")
        reasoning.append(f"Limited dependence on IADLs: {'; '.join(dep_details)}")
        reasoning.append("Independent in basic ADLs (bathing, dressing, toileting)")
        if assessment['uses_mobility_aid']:
            reasoning.append(f"Uses {assessment['mobility_aid_type']} for ambulation")
        # Supplementary note: frailty label in clinical text
        if assessment.get('frailty_text_match'):
            text_cfs = assessment['frailty_text_match']
            text_category = CFS_CATEGORIES.get(text_cfs, 'Unknown')
            if text_cfs != score:
                reasoning.append(
                    f"Note: Clinical text documents '{text_category}' ({text_cfs}/9), "
                    f"but functional assessment supports {CFS_CATEGORIES.get(score, 'Unknown')} ({score}/9); "
                    f"actual ADL/IADL data takes precedence per CFS definitions"
                )
            else:
                reasoning.append(
                    f"Clinical text documentation of '{text_category}' ({text_cfs}/9) is consistent with functional assessment"
                )
        return score, reasoning

    # CFS 4: Vulnerable
    # Not dependent but symptoms limit activities; also triggered by
    # geriatric vulnerability indicators (weight loss + decreased appetite,
    # ECOG ≥1, or impaired G8 screening)
    vulnerability_indicators = []
    if assessment['limited_endurance']:
        vulnerability_indicators.append("Symptoms limit activities; easily fatigued; slowed up")
    if assessment['short_distance']:
        vulnerability_indicators.append("Limited walking distance")
    if assessment.get('weight_loss') and assessment.get('decreased_appetite'):
        vulnerability_indicators.append("Unintentional weight loss with decreased appetite (nutritional vulnerability)")
    elif assessment.get('weight_loss') or assessment.get('has_weight_loss'):
        vulnerability_indicators.append("Unintentional weight loss (nutritional vulnerability)")
    elif assessment.get('decreased_appetite') or assessment.get('has_decreased_appetite'):
        vulnerability_indicators.append("Decreased appetite (nutritional vulnerability)")
    if assessment.get('has_low_albumin'):
        vulnerability_indicators.append("Low serum albumin (<3.5 g/dL) indicating nutritional depletion")
    if assessment.get('has_elevated_crp'):
        vulnerability_indicators.append("Elevated CRP indicating systemic inflammation")
    if assessment.get('ecog_1_or_higher'):
        vulnerability_indicators.append("ECOG performance status ≥1 (symptoms limit strenuous activity)")
    if assessment.get('g8_impaired'):
        g8_info = "G8 screening impaired (≤14)"
        if assessment.get('g8_score_val') is not None:
            g8_info = f"G8 score = {assessment['g8_score_val']} (≤14 = impaired, indicates geriatric vulnerability)"
        vulnerability_indicators.append(g8_info)

    if vulnerability_indicators:
        score = 4
        for indicator in vulnerability_indicators:
            reasoning.append(indicator)
        reasoning.append("Vulnerability indicators present while not dependent on others for daily help → CFS 4 (Vulnerable)")
        if assessment['uses_mobility_aid']:
            reasoning.append(f"Uses {assessment['mobility_aid_type']} for ambulation")
        return score, reasoning

    # CFS 4 via indirect indicators: When direct functional data is sparse but
    # disease severity indicators suggest likely vulnerability (e.g., advanced
    # malignancy, febrile neutropenia, elevated LDH in elderly patient)
    indirect_count = assessment.get('indirect_vulnerability_count', 0)
    data_warning = assessment.get('data_completeness_warning', False)
    if indirect_count >= 2 and data_warning:
        score = 4
        reasoning.append(
            f"Limited direct functional status data in EHR; however, "
            f"{indirect_count} disease severity indicators suggest likely vulnerability:"
        )
        if assessment.get('has_advanced_malignancy'):
            reasoning.append("  - Advanced/late-stage malignancy (likely impacts functional baseline)")
        if assessment.get('has_febrile_neutropenia'):
            reasoning.append("  - Febrile neutropenia indicates significant immunocompromise")
        if assessment.get('has_elevated_ldh'):
            reasoning.append("  - Markedly elevated LDH suggests high tumor burden")
        reasoning.append(
            "⚠ DATA COMPLETENESS WARNING: Key functional status data (weight loss, appetite, "
            "activity level, IADL status) not documented in EHR. Clinical interview recommended. "
            "Scoring CFS 4 (Vulnerable) as minimum appropriate estimate given disease context; "
            "actual frailty may be higher."
        )
        return score, reasoning

    # CFS 3: Managing Well
    # Medical problems controlled, not regularly active beyond routine walking
    score = 3
    reasoning.append("Medical problems well controlled; not regularly active beyond routine walking")
    if data_warning:
        reasoning.append(
            "⚠ DATA COMPLETENESS WARNING: Limited functional status data in EHR. "
            "Clinical interview recommended to assess for vulnerability indicators "
            "(weight loss, appetite, activity level, IADL status) that may not be captured."
        )
    if assessment['uses_mobility_aid']:
        reasoning.append(f"Uses {assessment['mobility_aid_type']} for ambulation")
        # Using mobility aid without dependency pushes toward 4
        score = 4
        reasoning.append("Mobility aid use without explicit dependency suggests vulnerable status")

    # CFS 2: Well (override if exercises occasionally)
    if assessment['occasional_exercise'] and not assessment['uses_mobility_aid']:
        score = 2
        reasoning = ["Without active disease; exercises occasionally"]

    # CFS 1: Very Fit (override if exercises regularly)
    if assessment['active_exercise']:
        score = 1
        reasoning = ["Robust, active, energetic; exercises regularly"]

    # Supplementary note: frailty label in clinical text (for reference only,
    # does not override algorithmic scoring based on actual functional status)
    if assessment.get('frailty_text_match'):
        text_cfs = assessment['frailty_text_match']
        text_category = CFS_CATEGORIES.get(text_cfs, 'Unknown')
        if text_cfs != score:
            reasoning.append(
                f"Note: Clinical text documents '{text_category}' ({text_cfs}/9), "
                f"but algorithmic functional assessment supports {CFS_CATEGORIES.get(score, 'Unknown')} ({score}/9); "
                f"functional data takes precedence per CFS definitions"
            )
        else:
            reasoning.append(
                f"Clinical text documentation of '{text_category}' ({text_cfs}/9) is consistent with algorithmic assessment"
            )

    return score, reasoning


def get_interpretation(score, assessment):
    """Get clinical interpretation and recommendations based on CFS score."""
    interpretations = {
        1: "Very Fit: Patient is robust and active. Standard care appropriate. Low risk of adverse outcomes. Encourage continued activity.",
        2: "Well: Patient is without active disease but less fit. Standard care with attention to maintaining activity level. Low risk of adverse outcomes.",
        3: "Managing Well: Medical problems are well controlled. Monitor for changes in functional status. Encourage gradual increase in activity. Low-to-moderate risk of adverse outcomes.",
        4: "Vulnerable: Patient is at risk. While not dependent, symptoms limit activities. Close monitoring during hospitalization. Early mobilization plan recommended. Perform nutrition and skin risk screening. Moderate risk of adverse outcomes including functional decline.",
        5: "Mildly Frail: Patient has limited dependence on others for IADLs. Increased risk of adverse outcomes including falls, delirium, and functional decline. Prioritize early rehabilitation (PT/OT). Mandatory nutrition screening (MNA or MST). Fall prevention measures. Careful medication review for potentially inappropriate medications (Beers criteria). Moderate-to-high risk of adverse outcomes.",
        6: "Moderately Frail: Patient needs help with both basic ADLs and IADLs. HIGH risk of adverse outcomes including delirium, falls, pressure injuries, malnutrition, and functional decline. Aggressive delirium prevention strategies (HELP protocol). Early and intensive PT/OT consultation. MANDATORY nutrition risk screening and intervention. MANDATORY pressure injury risk assessment (Braden scale). Comprehensive medication review and deprescribing where appropriate. Anticipate need for post-acute rehabilitation or skilled nursing facility. High risk of adverse outcomes and new institutionalization.",
        7: "Severely Frail: Patient is completely dependent for all ADLs but not terminally ill. Very high risk of adverse outcomes. Goals-of-care discussion strongly recommended. Aggressive supportive care including skin, nutrition, and mobility maintenance. Consider comprehensive geriatric assessment. Very high risk of mortality and institutionalization.",
        8: "Very Severely Frail: Patient is completely dependent and approaching end of life. Focus on comfort and quality of life. Goals-of-care discussion essential. Palliative approach to symptom management. Consider hospice referral.",
        9: "Terminally Ill: Life expectancy less than 6 months. Comfort-focused care. Goals-of-care discussion essential. Hospice referral appropriate. Palliative care consultation recommended.",
    }

    base_interpretation = interpretations.get(score, "Unable to determine interpretation.")

    # Add specific recommendations based on clinical context
    additional_notes = []
    if assessment['has_delirium']:
        additional_notes.append(
            "⚠ ACUTE DELIRIUM PRESENT: This significantly increases vulnerability. "
            "Implement delirium prevention strategies (HELP protocol), avoid anticholinergics "
            "and benzodiazepines, maintain sleep-wake cycle, provide orientation cues, "
            "and ensure family/caregiver presence."
        )
    if score >= 5:
        additional_notes.append(
            "NUTRITION: Mandatory nutrition risk screening (MNA-SF or MST recommended). "
            "Early dietitian consultation. Monitor oral intake closely. "
            "Consider oral nutritional supplements if intake <75% of requirements."
        )
        additional_notes.append(
            "SKIN: Mandatory pressure injury risk assessment (Braden scale). "
            "Implement preventive measures: repositioning schedule, pressure-redistributing "
            "mattress, heel suspension, moisture management."
        )
    if score >= 6:
        additional_notes.append(
            "DISCHARGE PLANNING: Anticipate need for post-acute rehabilitation or "
            "skilled nursing facility. Early case management involvement recommended. "
            "Discuss anticipated level of care needs with family."
        )
    if assessment['lives_alone'] and score >= 5:
        additional_notes.append(
            "LIVES ALONE: Patient lives alone and has functional dependencies - "
            "discharge planning must address home support needs, safety assessment, "
            "and community services. May require interim skilled nursing facility placement "
            "before return to community."
        )

    return base_interpretation, additional_notes


def calculate(patient_id):
    """Main function to calculate CSHA Clinical Frailty Scale score."""

    # Fetch raw patient data
    raw_data = fetch_patient_data(patient_id)

    # Assess functional status
    assessment = assess_functional_status(raw_data)

    # Calculate CFS score
    score, reasoning = calculate_cfs(assessment)

    # Get category label
    category = CFS_CATEGORIES.get(score, "Unknown")

    # Get interpretation
    interpretation, additional_notes = get_interpretation(score, assessment)

    # Format output
    print("=" * 65)
    print("CSHA CLINICAL FRAILTY SCALE (CFS)")
    print("=" * 65)
    print(f"Patient ID:  {patient_id}")
    if assessment['age']:
        print(f"Age:         {assessment['age']} years")
    print()
    print("FUNCTIONAL ASSESSMENT (Baseline / Pre-Illness):")
    print(f"  Lives alone:              {assessment['lives_alone']}")
    print(f"  Uses mobility aid:        {assessment['uses_mobility_aid']}" +
          (f" ({assessment['mobility_aid_type']})" if assessment['mobility_aid_type'] else ""))
    print(f"  Chairfast:                {assessment.get('chairfast', False)}")
    print(f"  Limited endurance:        {assessment['limited_endurance']}")
    print(f"  Limited walking distance: {assessment['short_distance']}")
    print(f"  Any basic ADL dependency: {assessment['any_adl_dependency']}")
    if assessment['any_adl_dependency']:
        for adl, dep in assessment['adl_dependencies'].items():
            if dep:
                print(f"    - Needs help with {adl}")
    print(f"  Any IADL dependency:      {assessment['any_iadl_dependency']}")
    if assessment['any_iadl_dependency']:
        for iadl, dep in assessment['iadl_dependencies'].items():
            if dep:
                display_name = 'complex IADLs' if iadl == 'general_iadl' else iadl
                print(f"    - Needs help with {display_name}")
    print(f"  Has delirium (acute):     {assessment['has_delirium']}")
    print(f"  Weight loss:              {assessment.get('weight_loss', False) or assessment.get('has_weight_loss', False)}")
    print(f"  Decreased appetite:       {assessment.get('decreased_appetite', False) or assessment.get('has_decreased_appetite', False)}")
    print(f"  Low albumin (<3.5 g/dL):  {assessment.get('has_low_albumin', False)}")
    print(f"  Elevated CRP:             {assessment.get('has_elevated_crp', False)}")
    print(f"  ECOG ≥1 (from text):      {assessment.get('ecog_1_or_higher', False)}")
    g8_display = assessment.get('g8_impaired', False)
    if assessment.get('g8_score_val') is not None:
        g8_display = f"{assessment['g8_impaired']} (score={assessment['g8_score_val']})"
    print(f"  G8 impaired (≤14):        {g8_display}")
    if assessment.get('explicit_cfs_score'):
        print(f"  Explicit CFS in record:   {assessment['explicit_cfs_score']}/9")
    if assessment.get('frailty_text_match'):
        print(f"  Frailty text documented:  {CFS_CATEGORIES.get(assessment['frailty_text_match'], 'Unknown')} ({assessment['frailty_text_match']}/9)")
    if assessment.get('has_advanced_malignancy'):
        print(f"  Advanced malignancy:      True")
    if assessment.get('has_febrile_neutropenia'):
        print(f"  Febrile neutropenia:      True")
    if assessment.get('has_elevated_ldh'):
        print(f"  Elevated LDH:             True")
    if assessment.get('data_completeness_warning'):
        print(f"  ⚠ DATA COMPLETENESS:     Limited functional status data in EHR")
    print()
    print("SCORING:")
    for r in reasoning:
        print(f"  • {r}")
    print()
    print(f"  CFS SCORE:    {score}/9")
    print(f"  CATEGORY:     {category}")
    print()
    print("INTERPRETATION:")
    print(f"  {interpretation}")
    if additional_notes:
        print()
        print("ADDITIONAL RECOMMENDATIONS:")
        for note in additional_notes:
            print(f"  {note}")
    print("=" * 65)

    return {
        'patient_id': patient_id,
        'calculator': 'CSHA Clinical Frailty Scale (CFS)',
        'cfs_score': score,
        'cfs_category': category,
        'reasoning': reasoning,
        'functional_assessment': {
            'lives_alone': assessment['lives_alone'],
            'uses_mobility_aid': assessment['uses_mobility_aid'],
            'mobility_aid_type': assessment['mobility_aid_type'],
            'chairfast': assessment.get('chairfast', False),
            'limited_endurance': assessment['limited_endurance'],
            'any_adl_dependency': assessment['any_adl_dependency'],
            'any_iadl_dependency': assessment['any_iadl_dependency'],
            'has_delirium': assessment['has_delirium'],
            'weight_loss': assessment.get('weight_loss', False) or assessment.get('has_weight_loss', False),
            'decreased_appetite': assessment.get('decreased_appetite', False) or assessment.get('has_decreased_appetite', False),
            'has_low_albumin': assessment.get('has_low_albumin', False),
            'has_elevated_crp': assessment.get('has_elevated_crp', False),
            'nutritional_vulnerability': assessment.get('nutritional_vulnerability', False),
            'ecog_1_or_higher': assessment.get('ecog_1_or_higher', False),
            'g8_impaired': assessment.get('g8_impaired', False),
            'g8_score_val': assessment.get('g8_score_val'),
            'explicit_cfs_score': assessment.get('explicit_cfs_score'),
            'frailty_text_match': assessment.get('frailty_text_match'),
            'has_advanced_malignancy': assessment.get('has_advanced_malignancy', False),
            'has_febrile_neutropenia': assessment.get('has_febrile_neutropenia', False),
            'has_elevated_ldh': assessment.get('has_elevated_ldh', False),
            'data_completeness_warning': assessment.get('data_completeness_warning', False),
        },
        'interpretation': interpretation,
        'additional_recommendations': additional_notes,
    }


def main():
    parser = argparse.ArgumentParser(
        description='CSHA Clinical Frailty Scale (CFS) Calculator'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID for calculation'
    )
    args = parser.parse_args()
    result = calculate(args.patient_id)


if __name__ == '__main__':
    main()