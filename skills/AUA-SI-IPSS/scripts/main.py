#!/usr/bin/env python3
"""
AUA-SI/IPSS (American Urological Association Symptom Index /
International Prostate Symptom Score) Calculator

Calculates the IPSS score from patient examination data in the EHR.
"""

import argparse
import json
import os
import re
import sys

import psycopg2


# Database connection
DB_DSN = os.environ.get(
    "DB_DSN",
    "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
)


def score_frequency_descriptor(descriptor: str) -> int:
    """Map a frequency descriptor to an AUA-SI score (0-5)."""
    descriptor = descriptor.lower().strip()
    if "not at all" in descriptor or "never" in descriptor:
        return 0
    elif "less than 1 time in 5" in descriptor or "rarely" in descriptor:
        return 1
    elif "less than half the time" in descriptor or "less than half" in descriptor:
        return 2
    elif "about half the time" in descriptor or "about half" in descriptor or "half the time" in descriptor:
        return 3
    elif "more than half the time" in descriptor or "more than half" in descriptor:
        return 4
    elif "almost always" in descriptor or "always" in descriptor:
        return 5
    else:
        return -1  # Unknown


def score_nocturia(text: str) -> int:
    """Extract nocturia score from text description."""
    text = text.lower()
    # Look for patterns like "3 times", "3x", "nocturia 3"
    patterns = [
        r'nocturia\s+(\d+)\s*time',
        r'nocturia\s+(\d+)',
        r'(\d+)\s*time.*night',
        r'up\s+(\d+)\s*time.*night',
        r'night\s*:\s*(\d+)',
        r'(\d+)\s+times?\s+nightly',
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            count = int(match.group(1))
            return min(count, 5)  # Cap at 5
    return -1  # Unknown


def score_qol(descriptor: str) -> int:
    """Map Quality of Life bother description to score (0-6)."""
    descriptor = descriptor.lower().strip()
    if "delighted" in descriptor:
        return 0
    elif "pleased" in descriptor:
        return 1
    elif "mostly satisfied" in descriptor and "dissatisfied" not in descriptor:
        return 2
    elif "mixed" in descriptor or "equally" in descriptor:
        return 3
    elif "mostly dissatisfied" in descriptor:
        return 4
    elif "unhappy" in descriptor or "significant bother" in descriptor or "really bother" in descriptor:
        return 5
    elif "terrible" in descriptor:
        return 6
    elif "bother" in descriptor:
        return 4
    else:
        return -1  # Unknown


def classify_severity(total_score: int) -> str:
    """Classify symptom severity based on total IPSS score."""
    if total_score <= 7:
        return "Mild (0-7)"
    elif total_score <= 19:
        return "Moderate (8-19)"
    else:
        return "Severe (20-35)"


def extract_symptom_scores(exam_findings: str) -> dict:
    """Extract AUA-SI symptom scores from examination findings text."""
    text = exam_findings.lower()
    scores = {}

    # Frequency descriptor pattern (matches descriptors between symptom keyword and separator)
    freq_desc = r'(about half the time|less than half the time|more than half the time|almost always|not at all|less than 1 time in 5|about half|less than half|more than half)'
    # Separator: semicolon or period
    sep = r'[;.]'

    # 1. Incomplete emptying - matches patterns like:
    #    "sensation of incomplete emptying about half the time"
    #    "incomplete emptying about half the time"
    ie_match = re.search(
        r'(?:sensation of )?incomplete emptying[^;.]*(?:about half|less than half|more than half|almost always|not at all)', text
    )
    if ie_match:
        freq_match = re.search(freq_desc, ie_match.group(0))
        if freq_match:
            scores['incomplete_emptying'] = score_frequency_descriptor(freq_match.group(1))
        else:
            scores['incomplete_emptying'] = -1
    else:
        scores['incomplete_emptying'] = -1

    # 2. Frequency - matches patterns like:
    #    "frequency <2 hours about half the time"
    #    "frequency about half the time"
    freq_match_full = re.search(
        r'frequency[^;.]*(?:about half|less than half|more than half|almost always|not at all)', text
    )
    if freq_match_full:
        freq_desc_match = re.search(freq_desc, freq_match_full.group(0))
        if freq_desc_match:
            scores['frequency'] = score_frequency_descriptor(freq_desc_match.group(1))
        else:
            scores['frequency'] = -1
    else:
        scores['frequency'] = -1

    # 3. Intermittency - matches patterns like:
    #    "intermittent stream more than half the time"
    int_match = re.search(
        r'intermittent[^;.]*(?:about half|less than half|more than half|almost always|not at all)', text
    )
    if int_match:
        freq_desc_match = re.search(freq_desc, int_match.group(0))
        if freq_desc_match:
            scores['intermittency'] = score_frequency_descriptor(freq_desc_match.group(1))
        else:
            scores['intermittency'] = -1
    else:
        scores['intermittency'] = -1

    # 4. Urgency - matches patterns like:
    #    "urgency less than half the time"
    urg_match = re.search(
        r'urgency[^;.]*(?:about half|less than half|more than half|almost always|not at all)', text
    )
    if urg_match:
        freq_desc_match = re.search(freq_desc, urg_match.group(0))
        if freq_desc_match:
            scores['urgency'] = score_frequency_descriptor(freq_desc_match.group(1))
        else:
            scores['urgency'] = -1
    else:
        scores['urgency'] = -1

    # 5. Weak stream - matches patterns like:
    #    "weak stream more than half the time"
    ws_match = re.search(
        r'weak stream[^;.]*(?:about half|less than half|more than half|almost always|not at all)', text
    )
    if ws_match:
        freq_desc_match = re.search(freq_desc, ws_match.group(0))
        if freq_desc_match:
            scores['weak_stream'] = score_frequency_descriptor(freq_desc_match.group(1))
        else:
            scores['weak_stream'] = -1
    else:
        scores['weak_stream'] = -1

    # 6. Straining - matches patterns like:
    #    "straining more than half the time"
    str_match = re.search(
        r'straining[^;.]*(?:about half|less than half|more than half|almost always|not at all)', text
    )
    if str_match:
        freq_desc_match = re.search(freq_desc, str_match.group(0))
        if freq_desc_match:
            scores['straining'] = score_frequency_descriptor(freq_desc_match.group(1))
        else:
            scores['straining'] = -1
    else:
        scores['straining'] = -1

    # 7. Nocturia
    scores['nocturia'] = score_nocturia(text)

    return scores


def extract_qol(exam_findings: str) -> int:
    """Extract QoL bother score from examination findings text."""
    text = exam_findings.lower()

    # Look for bother-related descriptions in various formats
    bother_patterns = [
        r'significant bother',
        r'really bother',
        r'terrible bother',
        r'mostly dissatisfied',
        r'unhappy',
        r'terrible',
        r'mostly satisfied',
        r'mixed',
        r'pleased',
        r'delighted',
        r'symptoms?\s+cause\s+[^.]*bother',
        r'bother[^.;]*',
        r'quality of life[^.;]*',
    ]

    for pattern in bother_patterns:
        match = re.search(pattern, text)
        if match:
            score = score_qol(match.group(0))
            if score >= 0:
                return score

    return -1  # Unknown


def main():
    parser = argparse.ArgumentParser(
        description="Calculate AUA-SI/IPSS score for a patient"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID in the EHR system"
    )
    args = parser.parse_args()
    patient_id = args.patient_id

    # Connect to database and query examination findings
    conn = psycopg2.connect(DB_DSN)
    cur = conn.cursor()

    query = """
        SELECT exam_findings, exam_conclusion, clinic_diag_name
        FROM examination_report
        WHERE patient_id = %s
        AND is_valid = true
        AND (exam_findings ILIKE '%%urinary%%'
             OR exam_findings ILIKE '%%prostat%%'
             OR exam_findings ILIKE '%%nocturia%%'
             OR exam_findings ILIKE '%%emptying%%'
             OR exam_findings ILIKE '%%stream%%'
             OR clinic_diag_name ILIKE '%%prostat%%'
             OR clinic_diag_name ILIKE '%%urinary%%'
             OR clinic_diag_name ILIKE '%%hyperplasia%%')
        ORDER BY report_time DESC
        LIMIT 5
    """

    cur.execute(query, (patient_id,))
    columns = [desc[0] for desc in cur.description]
    rows = [dict(zip(columns, row)) for row in cur.fetchall()]
    cur.close()
    conn.close()

    # Find the most relevant record
    exam_findings = None
    for row in rows:
        findings = row.get('exam_findings', '') or ''
        if any(kw in findings.lower() for kw in [
            'incomplete emptying', 'nocturia', 'weak stream',
            'straining', 'frequency', 'intermittent'
        ]):
            exam_findings = findings
            break

    if exam_findings is None and rows:
        exam_findings = rows[0].get('exam_findings', '') or ''

    if not exam_findings:
        print(json.dumps({
            "error": "No relevant examination findings found for AUA-SI/IPSS calculation"
        }))
        sys.exit(1)

    # Extract symptom scores
    symptom_scores = extract_symptom_scores(exam_findings)

    # Extract QoL score
    qol = extract_qol(exam_findings)

    # Calculate total IPSS
    valid_scores = {k: v for k, v in symptom_scores.items() if v >= 0}
    total_ipss = sum(valid_scores.values())

    # Classify severity
    severity = classify_severity(total_ipss)

    # Build result
    result = {
        "patient_id": patient_id,
        "symptom_scores": {
            "1_incomplete_emptying": {
                "score": symptom_scores.get("incomplete_emptying", -1),
                "descriptor": {0: "Not at all", 1: "Less than 1 time in 5",
                               2: "Less than half the time", 3: "About half the time",
                               4: "More than half the time", 5: "Almost always"}.get(
                    symptom_scores.get("incomplete_emptying", -1), "Unknown")
            },
            "2_frequency": {
                "score": symptom_scores.get("frequency", -1),
                "descriptor": {0: "Not at all", 1: "Less than 1 time in 5",
                               2: "Less than half the time", 3: "About half the time",
                               4: "More than half the time", 5: "Almost always"}.get(
                    symptom_scores.get("frequency", -1), "Unknown")
            },
            "3_intermittency": {
                "score": symptom_scores.get("intermittency", -1),
                "descriptor": {0: "Not at all", 1: "Less than 1 time in 5",
                               2: "Less than half the time", 3: "About half the time",
                               4: "More than half the time", 5: "Almost always"}.get(
                    symptom_scores.get("intermittency", -1), "Unknown")
            },
            "4_urgency": {
                "score": symptom_scores.get("urgency", -1),
                "descriptor": {0: "Not at all", 1: "Less than 1 time in 5",
                               2: "Less than half the time", 3: "About half the time",
                               4: "More than half the time", 5: "Almost always"}.get(
                    symptom_scores.get("urgency", -1), "Unknown")
            },
            "5_weak_stream": {
                "score": symptom_scores.get("weak_stream", -1),
                "descriptor": {0: "Not at all", 1: "Less than 1 time in 5",
                               2: "Less than half the time", 3: "About half the time",
                               4: "More than half the time", 5: "Almost always"}.get(
                    symptom_scores.get("weak_stream", -1), "Unknown")
            },
            "6_straining": {
                "score": symptom_scores.get("straining", -1),
                "descriptor": {0: "Not at all", 1: "Less than 1 time in 5",
                               2: "Less than half the time", 3: "About half the time",
                               4: "More than half the time", 5: "Almost always"}.get(
                    symptom_scores.get("straining", -1), "Unknown")
            },
            "7_nocturia": {
                "score": symptom_scores.get("nocturia", -1),
                "descriptor": {0: "None", 1: "1 time", 2: "2 times",
                               3: "3 times", 4: "4 times", 5: "5 or more times"}.get(
                    symptom_scores.get("nocturia", -1), "Unknown")
            },
        },
        "total_ipss_score": total_ipss,
        "max_possible_score": 35,
        "severity": severity,
        "qol_score": qol,
        "qol_interpretation": {
            0: "Delighted", 1: "Pleased", 2: "Mostly satisfied",
            3: "Mixed", 4: "Mostly dissatisfied", 5: "Unhappy",
            6: "Terrible"
        }.get(qol, "Unknown") if qol >= 0 else "Unknown",
    }

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
