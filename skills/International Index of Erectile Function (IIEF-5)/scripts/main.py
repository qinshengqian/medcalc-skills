#!/usr/bin/env python3
"""
International Index of Erectile Function (IIEF-5) Calculator

Computes the IIEF-5 score for a patient based on sexual function assessment
data retrieved from the EHR examination_report table.

Reference: Rosen RC et al. Int J Impot Res 1999;11(6):319-26.
"""

import argparse
import json
import os
import re
import sys

import psycopg2
import psycopg2.extras


# Database connection
DB_DSN = os.environ.get(
    "DB_DSN",
    "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
)


# IIEF-5 response scoring rules (Rosen et al. 1999)
# Q1: Confidence (1=Very low, 2=Low, 3=Moderate, 4=High, 5=Very high)
# Q2, Q3, Q5: Frequency (0=No activity/attempt, 1=Almost never/Never,
#              2=A few times (much less than half the time),
#              3=Sometimes (about half the time),
#              4=Most times (much more than half the time),
#              5=Almost always/Always)
# Q4: Difficulty (0=Did not attempt, 1=Extremely difficult, 2=Very difficult,
#              3=Difficult, 4=Slightly difficult, 5=Not difficult)


def score_confidence(response_text):
    """Score Q1: Confidence in getting and keeping an erection."""
    text = response_text.lower()
    if 'very high' in text:
        return 5
    elif 'high' in text:
        return 4
    elif 'moderate' in text:
        return 3
    elif 'very low' in text:
        return 1
    elif 'low' in text:
        return 2
    else:
        if 'confident' in text and 'not' not in text:
            return 4
        return 1


def score_frequency(response_text):
    """Score Q2, Q3, Q5: Frequency items."""
    text = response_text.lower()
    if 'almost always' in text or 'always' in text or 'nearly always' in text:
        return 5
    elif 'most times' in text or 'much more than half' in text:
        return 4
    elif 'sometimes' in text or 'about half the time' in text:
        return 3
    elif 'a few times' in text or 'much less than half' in text:
        return 2
    elif 'almost never' in text or 'never' in text:
        return 1
    elif 'no sexual' in text or 'did not attempt' in text:
        return 0
    else:
        return 1


def score_difficulty(response_text):
    """Score Q4: Difficulty maintaining erection to completion."""
    text = response_text.lower()
    if 'not difficult' in text or 'no difficulty' in text:
        return 5
    elif 'slightly difficult' in text:
        return 4
    elif text.count('difficult') == 1 and 'very' not in text and 'extremely' not in text:
        return 3
    elif 'very difficult' in text:
        return 2
    elif 'extremely difficult' in text:
        return 1
    elif 'did not attempt' in text or 'no attempt' in text:
        return 0
    else:
        return 1


def classify_severity(score):
    """Classify ED severity based on total IIEF-5 score."""
    if score >= 22:
        return 'No erectile dysfunction'
    elif score >= 17:
        return 'Mild erectile dysfunction'
    elif score >= 12:
        return 'Mild to Moderate erectile dysfunction'
    elif score >= 8:
        return 'Moderate erectile dysfunction'
    else:
        return 'Severe erectile dysfunction'


def parse_exam_findings(findings_text):
    """
    Parse the exam_findings text from the Sexual Function Assessment
    to extract the five IIEF-5 item responses.

    Returns a dict with keys: confidence, penetration_freq,
    maintain_freq, difficulty, satisfactory_freq
    """
    text = findings_text.lower()

    result = {}

    # Q1: Confidence
    conf_match = re.search(
        r'confidence[^:]*:\s*([^.;;\n]+)',
        text
    )
    result['confidence'] = conf_match.group(1).strip() if conf_match else 'very low'

    # Q2: Erections hard enough for penetration frequency
    pen_match = re.search(
        r'(?:erections?\s+hard\s+enough\s+for\s+penetration)[^:]*:\s*([^.;;\n]+)',
        text
    )
    result['penetration_freq'] = pen_match.group(1).strip() if pen_match else 'never'

    # Q3: Maintaining erection after penetration frequency
    maint_match = re.search(
        r'(?:maintaining\s+erection\s+(?:after|following)\s+penetration)[^:]*:\s*([^.;;\n]+)',
        text
    )
    result['maintain_freq'] = maint_match.group(1).strip() if maint_match else 'never'

    # Q4: Difficulty maintaining to completion
    diff_match = re.search(
        r'(?:difficulty[^:]*completion|maintaining[^:]*completion)[^:]*:\s*([^.;;\n]+)',
        text
    )
    result['difficulty'] = diff_match.group(1).strip() if diff_match else 'extremely difficult'

    # Q5: Satisfactory intercourse frequency
    sat_match = re.search(
        r'(?:satisfactory\s+intercourse)[^:]*:\s*([^.;;\n]+)',
        text
    )
    result['satisfactory_freq'] = sat_match.group(1).strip() if sat_match else 'never'

    return result


def calculate_iief5(parsed_responses):
    """
    Calculate the IIEF-5 total score and severity from parsed responses.

    Args:
        parsed_responses: dict with keys confidence, penetration_freq,
                          maintain_freq, difficulty, satisfactory_freq

    Returns:
        dict with individual scores, total score, and severity
    """
    q1_score = score_confidence(parsed_responses['confidence'])
    q2_score = score_frequency(parsed_responses['penetration_freq'])
    q3_score = score_frequency(parsed_responses['maintain_freq'])
    q4_score = score_difficulty(parsed_responses['difficulty'])
    q5_score = score_frequency(parsed_responses['satisfactory_freq'])

    total = q1_score + q2_score + q3_score + q4_score + q5_score
    severity = classify_severity(total)

    return {
        'Q1_confidence_score': q1_score,
        'Q2_penetration_freq_score': q2_score,
        'Q3_maintain_freq_score': q3_score,
        'Q4_difficulty_score': q4_score,
        'Q5_satisfactory_freq_score': q5_score,
        'IIEF5_total_score': total,
        'severity': severity
    }


def query_patient_data(patient_id):
    """Query the EHR database for sexual function assessment data."""
    conn = psycopg2.connect(DB_DSN)
    try:
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        sql_query = """
        SELECT exam_findings, exam_conclusion, clinic_diag_name
        FROM examination_report
        WHERE patient_id = %s
          AND exam_item_name ILIKE '%%sexual function%%'
          AND is_valid IS NOT FALSE
        ORDER BY report_time DESC NULLS LAST
        LIMIT 1;
        """
        cursor.execute(sql_query, (patient_id,))
        rows = cursor.fetchall()
        cursor.close()
        return rows
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(
        description='Calculate IIEF-5 score for a patient'
    )
    parser.add_argument(
        '--patient_id',
        type=str,
        required=True,
        help='Patient ID in the EHR system'
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    # Query database for sexual function assessment
    rows = query_patient_data(patient_id)

    if not rows:
        print(f"No Sexual Function Assessment found for patient {patient_id}")
        sys.exit(1)

    row = rows[0]
    findings_text = row.get('exam_findings', '')

    if not findings_text:
        print(f"No exam findings text found for patient {patient_id}")
        sys.exit(1)

    # Parse and calculate
    parsed = parse_exam_findings(findings_text)
    results = calculate_iief5(parsed)

    # Output
    print(f"Patient ID: {patient_id}")
    print(f"\nParsed Responses:")
    for key, value in parsed.items():
        print(f"  {key}: {value}")
    print(f"\nIIEF-5 Scoring:")
    print(f"  Q1 (Confidence): {results['Q1_confidence_score']}/5")
    print(f"  Q2 (Penetration frequency): {results['Q2_penetration_freq_score']}/5")
    print(f"  Q3 (Maintenance frequency): {results['Q3_maintain_freq_score']}/5")
    print(f"  Q4 (Difficulty): {results['Q4_difficulty_score']}/5")
    print(f"  Q5 (Satisfactory intercourse): {results['Q5_satisfactory_freq_score']}/5")
    print(f"\nTotal IIEF-5 Score: {results['IIEF5_total_score']}/25")
    print(f"Severity: {results['severity']}")

    return results


if __name__ == '__main__':
    main()