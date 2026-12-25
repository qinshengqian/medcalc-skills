#!/usr/bin/env python3
"""
Hamilton Depression Rating Scale (HAM-D) - 17 Item Calculator

Clinician-rated scale for assessing severity of depressive symptoms.
Scoring is based on the first 17 items of the original 21-item scale.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import sys
import json
import asyncio
import argparse
import re


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for clinical data needed for HAM-D scoring."""
    from mymcp.manager import MCPManager

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    sql_exams = f"""
    SELECT exam_findings, intact_exam_report, medical_history, exam_conclusion, clinic_diag_name
    FROM examination_report
    WHERE patient_id = '{patient_id}' AND is_valid = true
    """

    result_exams = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql_exams}
    )

    await manager.cleanup()

    exams = []
    if isinstance(result_exams, str):
        try:
            result_exams = json.loads(result_exams)
        except json.JSONDecodeError:
            pass

    if isinstance(result_exams, list):
        for item in result_exams:
            if isinstance(item, dict) and 'result' in item:
                row = item['result']
                if isinstance(row, str):
                    try:
                        row = json.loads(row)
                    except json.JSONDecodeError:
                        pass
                if isinstance(row, dict):
                    exams.append(row)
                elif isinstance(row, list):
                    for subrow in row:
                        if isinstance(subrow, dict):
                            exams.append(subrow)

    return {'exams': exams}


def contains(text: str, keywords: list) -> bool:
    """Check if any keyword appears in text (case-insensitive)."""
    return any(re.search(kw, text, re.IGNORECASE) for kw in keywords)


def not_contains(text: str, keywords: list) -> bool:
    """Check that NONE of the keywords appear in text."""
    return not contains(text, keywords)


def extract_sentence(text: str, keyword: str, window: int = 150) -> str:
    """Extract a window of text around a keyword for context-aware scoring."""
    match = re.search(keyword, text, re.IGNORECASE)
    if match:
        start = max(0, match.start() - window)
        end = min(len(text), match.end() + window)
        return text[start:end]
    return ""


def score_hamd_17(clinical_text: str) -> dict:
    """
    Score the Hamilton Depression Rating Scale (17-item) based on
    clinical text from psychiatric examination reports.
    """
    text = clinical_text.lower()

    hamd_items = {
        '1_Depressed_mood': 0,
        '2_Feelings_of_guilt': 0,
        '3_Suicide': 0,
        '4_Initial_insomnia': 0,
        '5_Middle_insomnia': 0,
        '6_Late_insomnia': 0,
        '7_Work_and_interests': 0,
        '8_Retardation': 0,
        '9_Agitation': 0,
        '10_Psychiatric_anxiety': 0,
        '11_Somatic_anxiety': 0,
        '12_GI_somatic_symptoms': 0,
        '13_General_somatic_symptoms': 0,
        '14_Genital_symptoms': 0,
        '15_Hypochondriasis': 0,
        '16_Weight_loss': 0,
        '17_Insight': 0
    }

    # 1. Depressed mood (0-4)
    # 0=absent, 1=sadness, 2=occasional weeping, 3=frequent weeping, 4=extreme
    if contains(text, ['depressed', 'sad', 'hopeless', 'low mood', 'tearful']):
        if contains(text, ['extreme depression', 'overwhelming sadness']):
            hamd_items['1_Depressed_mood'] = 4
        elif contains(text, ['frequent weeping', 'cries frequently']):
            hamd_items['1_Depressed_mood'] = 3
        elif contains(text, ['occasional weeping', 'mildly tearful']):
            hamd_items['1_Depressed_mood'] = 2
        else:
            hamd_items['1_Depressed_mood'] = 1  # sadness only

    # 2. Feelings of guilt (0-4)
    # 0=absent, 1=self-reproach, 2=ideas of guilt, 3=punishment delusions, 4=guilt hallucinations
    if contains(text, ['self-reproach', 'let people down']):
        hamd_items['2_Feelings_of_guilt'] = 1
    elif contains(text, ['ideas of guilt', 'guilt']):
        if contains(text, ['hallucinations of guilt']):
            hamd_items['2_Feelings_of_guilt'] = 4
        elif contains(text, ['punishment', 'deserves']):
            hamd_items['2_Feelings_of_guilt'] = 3
        else:
            hamd_items['2_Feelings_of_guilt'] = 2
    elif contains(text, ['self-criticism', 'worthless', 'worthlessness']):
        hamd_items['2_Feelings_of_guilt'] = 1  # self-criticism ≈ self-reproach

    # 3. Suicide (0-4)
    # 0=absent, 1=life not worth living, 2=wishes dead, 3=suicidal ideas/gestures, 4=attempts
    # Must handle negation: "no prior suicide attempts" should NOT trigger score 4
    if contains(text, ['suicid', 'better off dead', 'wish.*dead', 'life not worth']):
        # Check for actual attempts (exclude negated forms)
        has_attempt = contains(text, ['suicide attempt', 'attempted suicide', 'attempt at suicide']) \
                      and not contains(text, ['no prior suicide attempt', 'no suicide attempt',
                                              'denies suicide attempt', 'no attempt'])
        if has_attempt:
            hamd_items['3_Suicide'] = 4
        elif contains(text, ['suicidal ideas', 'suicidal gestures']) \
                and not contains(text, ['passive']):
            hamd_items['3_Suicide'] = 3
        elif contains(text, ['better off dead', 'wishes.*dead', 'wish.*were dead',
                             'passive suicidal', 'passive thoughts']):
            hamd_items['3_Suicide'] = 2
        elif contains(text, ['suicidal ideation']):
            hamd_items['3_Suicide'] = 2
        elif contains(text, ['life not worth living']):
            hamd_items['3_Suicide'] = 1

    # 4. Initial insomnia - difficulty falling asleep (0-2)
    # 0=absent, 1=occasional, 2=frequent
    if contains(text, ['difficulty falling asleep', 'difficulty initiating sleep',
                       'trouble falling asleep', 'difficulty initiating and maintaining']):
        # Check frequency specifically for initial insomnia context
        init_context = extract_sentence(text, r'difficulty.*(falling|initiating)', 80)
        if contains(init_context, ['nearly daily', 'every day', 'daily']):
            hamd_items['4_Initial_insomnia'] = 2
        elif contains(init_context, ['occasional']):
            hamd_items['4_Initial_insomnia'] = 1
        elif contains(text, ['difficulty initiating and maintaining sleep nearly daily']):
            hamd_items['4_Initial_insomnia'] = 2
        else:
            hamd_items['4_Initial_insomnia'] = 2

    # 5. Middle insomnia - waking during night (0-2)
    # 0=absent, 1=occasional, 2=frequent
    if contains(text, ['frequent awakenings', 'maintaining sleep', 'waking at night',
                       'nighttime awakening', 'difficulty maintaining']):
        mid_context = extract_sentence(text, r'(frequent awakening|maintaining sleep|waking at night)', 80)
        if contains(mid_context, ['nearly daily', 'every day', 'daily']):
            hamd_items['5_Middle_insomnia'] = 2
        elif contains(mid_context, ['occasional']):
            hamd_items['5_Middle_insomnia'] = 1
        elif contains(text, ['difficulty initiating and maintaining sleep nearly daily']):
            hamd_items['5_Middle_insomnia'] = 2
        else:
            hamd_items['5_Middle_insomnia'] = 2

    # 6. Late insomnia - early morning awakening (0-2)
    # 0=absent, 1=occasional, 2=frequent
    if contains(text, ['early morning awakening', 'waking in early']):
        late_context = extract_sentence(text, r'early morning awakening', 80)
        if contains(late_context, ['nearly daily', 'frequent early', 'every day', 'daily']):
            hamd_items['6_Late_insomnia'] = 2
        elif contains(late_context, ['occasional']):
            hamd_items['6_Late_insomnia'] = 1
        else:
            hamd_items['6_Late_insomnia'] = 1

    # 7. Work and interests (0-4)
    # 0=no difficulty, 1=feelings of incapacity, 2=loss of interest, 3=decreased productivity, 4=unable to work
    if contains(text, ['unable to work', 'stopped working']):
        hamd_items['7_Work_and_interests'] = 4
    elif contains(text, ['very difficult', 'productivity decreased', 'decreased productivity']):
        hamd_items['7_Work_and_interests'] = 3
    elif contains(text, ['loss of interest', 'little interest', 'little pleasure',
                         'decreased social']):
        hamd_items['7_Work_and_interests'] = 2
    elif contains(text, ['incapacity', 'listlessness', 'indecision']):
        hamd_items['7_Work_and_interests'] = 1

    # 8. Retardation (0-4)
    # 0=absent, 1=slight at interview, 2=obvious at interview, 3=interview difficult, 4=complete stupor
    # Handle negation: "no psychomotor retardation"
    has_retardation = not contains(text, ['no psychomotor retardation', 'no retardation',
                                           'no notable slowing', 'no significant retardation'])
    if has_retardation and contains(text, ['retardation', 'slowing', 'psychomotor retard']):
        if contains(text, ['stupor']):
            hamd_items['8_Retardation'] = 4
        elif contains(text, ['interview difficult']):
            hamd_items['8_Retardation'] = 3
        elif contains(text, ['obvious retardation']):
            hamd_items['8_Retardation'] = 2
        elif contains(text, ['slight retardation', 'mild retardation']):
            hamd_items['8_Retardation'] = 1

    # 9. Agitation (0-2)
    # 0=absent, 1=mild, 2=severe
    if contains(text, ['agitation', 'fidgety', 'fidgeting', 'restless']):
        if contains(text, ['severe agitation', 'severe restlessness']):
            hamd_items['9_Agitation'] = 2
        else:
            hamd_items['9_Agitation'] = 1  # mild

    # 10. Psychiatric anxiety (0-4)
    # 0=absent, 1=tension/irritability, 2=worrying about minor matters,
    # 3=apprehensive attitude, 4=fears
    if contains(text, ['nervous', 'anxious', 'anxiety', 'tension', 'worry']):
        if contains(text, ['phobia', 'panic disorder', 'specific fear']):
            hamd_items['10_Psychiatric_anxiety'] = 4
        elif contains(text, ['apprehensive', 'impending doom',
                             'fear something bad might happen', 'sense of impending']):
            hamd_items['10_Psychiatric_anxiety'] = 3
        elif contains(text, ['worry about minor', 'worrying about minor',
                             'difficulty controlling worry', 'worry about different']):
            hamd_items['10_Psychiatric_anxiety'] = 2
        elif contains(text, ['tension', 'irritability', 'nervous', 'anxious']):
            hamd_items['10_Psychiatric_anxiety'] = 2
        else:
            hamd_items['10_Psychiatric_anxiety'] = 1

    # 11. Somatic anxiety (0-4)
    # 0=absent, 1=mild, 2=moderate, 3=severe, 4=incapacitating
    if contains(text, ['palpitation', 'chest tightness', 'sighing', 'dry mouth',
                       'sweating', 'somatic anxiety', 'autonomic']):
        if contains(text, ['incapacitating somatic', 'incapacitating autonomic']):
            hamd_items['11_Somatic_anxiety'] = 4
        elif contains(text, ['severe somatic', 'severe autonomic']):
            hamd_items['11_Somatic_anxiety'] = 3
        elif contains(text, ['moderate somatic', 'moderate autonomic']):
            hamd_items['11_Somatic_anxiety'] = 2
        elif contains(text, ['mild somatic', 'mild autonomic', 'somatic anxiety mild',
                             'mild autonomic symptoms', 'mild gi upset']):
            hamd_items['11_Somatic_anxiety'] = 1
        else:
            hamd_items['11_Somatic_anxiety'] = 1

    # 12. GI somatic symptoms (0-2)
    # 0=absent, 1=mild, 2=severe
    if contains(text, ['gi upset', 'indigestion', 'constipation', 'loss of appetite',
                       'decreased appetite', 'gastrointestinal']):
        if contains(text, ['severe gi', 'severe gastrointestinal']):
            hamd_items['12_GI_somatic_symptoms'] = 2
        else:
            hamd_items['12_GI_somatic_symptoms'] = 1

    # 13. General somatic symptoms (0-2)
    # 0=absent, 1=mild (heaviness, fatigue, loss of energy), 2=severe
    if contains(text, ['fatigue', 'fatigability', 'heaviness', 'loss of energy', 'low energy']):
        if contains(text, ['severe fatigue', 'severe loss of energy']):
            hamd_items['13_General_somatic_symptoms'] = 2
        else:
            hamd_items['13_General_somatic_symptoms'] = 1

    # 14. Genital symptoms (0-2)
    # 0=absent, 1=mild (loss of libido, menstrual disturbances), 2=severe
    if contains(text, ['libido', 'menstrual', 'sexual dysfunction']):
        if contains(text, ['severe libido', 'severe menstrual']):
            hamd_items['14_Genital_symptoms'] = 2
        else:
            hamd_items['14_Genital_symptoms'] = 1

    # 15. Hypochondriasis (0-4)
    # 0=absent, 1=bodily self-absorption, 2=preoccupation with health,
    # 3=querulous attitude, 4=hypochondriacal delusions
    if contains(text, ['hypochondri', 'health preoccupation', 'bodily self-absorption']):
        if contains(text, ['hypochondriacal delusion']):
            hamd_items['15_Hypochondriasis'] = 4
        elif contains(text, ['querulous']):
            hamd_items['15_Hypochondriasis'] = 3
        elif contains(text, ['preoccupation with health']):
            hamd_items['15_Hypochondriasis'] = 2
        else:
            hamd_items['15_Hypochondriasis'] = 1

    # 16. Weight loss (0-2)
    # 0=none, 1=slight, 2=obvious/severe
    if contains(text, ['weight loss', 'lost weight', 'losing weight']):
        if contains(text, ['obvious weight', 'severe weight']):
            hamd_items['16_Weight_loss'] = 2
        else:
            hamd_items['16_Weight_loss'] = 1

    # 17. Insight (0-2)
    # 0=no loss, 1=partial/doubtful, 2=loss of insight
    if contains(text, ['loss of insight', 'denies illness', 'no insight']):
        hamd_items['17_Insight'] = 2
    elif contains(text, ['partial insight', 'doubtful insight']):
        hamd_items['17_Insight'] = 1
    else:
        hamd_items['17_Insight'] = 0  # intact insight

    # Calculate total
    total = sum(hamd_items.values())

    # Determine severity
    if total <= 7:
        severity = "Remission / Normal"
    elif total <= 13:
        severity = "Mild depression"
    elif total <= 17:
        severity = "Mild to moderate depression"
    elif total <= 24:
        severity = "Moderate to severe depression"
    else:
        severity = "Severe depression"

    return {
        'items': hamd_items,
        'total_score': total,
        'severity': severity,
        'max_score': 50,
        'remission_threshold': 7,
        'response_definition': '>=50% decrease from baseline',
        'remission_definition': 'Score <= 7'
    }


def combine_clinical_text(patient_data: dict) -> str:
    """Combine all relevant clinical text fields from patient data."""
    text_parts = []
    exams = patient_data.get('exams') or []
    for exam in exams:
        for field in ['exam_findings', 'intact_exam_report', 'medical_history', 'exam_conclusion']:
            val = exam.get(field, '')
            if val:
                text_parts.append(str(val))
    return ' '.join(text_parts)


async def calculate_hamd(patient_id: str) -> dict:
    """Main calculation function for HAM-D."""
    patient_data = await query_patient_data(patient_id)

    if not patient_data or not patient_data.get('exams'):
        return {
            'error': f'No data found for patient {patient_id}',
            'patient_id': patient_id
        }

    clinical_text = combine_clinical_text(patient_data)

    if not clinical_text.strip():
        return {
            'error': f'No clinical text found for patient {patient_id}',
            'patient_id': patient_id
        }

    result = score_hamd_17(clinical_text)
    result['patient_id'] = patient_id
    result['data_source'] = 'examination_report'
    return result


def main():
    parser = argparse.ArgumentParser(
        description='Hamilton Depression Rating Scale (HAM-D) Calculator'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient identifier for EHR data retrieval'
    )
    args = parser.parse_args()

    result = asyncio.run(calculate_hamd(args.patient_id))

    print("=" * 60)
    print("Hamilton Depression Rating Scale (HAM-D) - 17 Item")
    print("=" * 60)
    print(f"Patient ID: {args.patient_id}")
    print("-" * 60)
    print("Item Scores:")

    if 'error' in result:
        print(f"Error: {result['error']}")
        sys.exit(1)

    for item_name, score in result['items'].items():
        label = item_name.replace('_', ' ')
        print(f"  {label}: {score}")

    print("-" * 60)
    print(f"Total HAM-D Score: {result['total_score']}")
    print(f"Severity: {result['severity']}")
    print(f"Remission Threshold: ≤{result['remission_threshold']}")
    print("=" * 60)


if __name__ == '__main__':
    main()