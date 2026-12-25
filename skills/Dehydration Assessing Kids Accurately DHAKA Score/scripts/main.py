#!/usr/bin/env python3
"""
DHAKA (Dehydration: Assessing Kids Accurately) Score Calculator

Classifies dehydration severity in children <5 years with acute diarrhea.
Uses clinical signs: general appearance, respirations, skin pinch, tears.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import os
import re
import sys

import psycopg2
import psycopg2.extras


# Database connection DSN
DB_DSN = os.environ.get(
    "DB_DSN",
    "postgresql://qsq:qsq123456@127.0.0.1:5432/medcalc-skills-database"
)


def query_patient_data(patient_id: str) -> dict:
    """Query the EHR database for clinical data needed for DHAKA Score."""
    conn = psycopg2.connect(DB_DSN)
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        # Query admission_record for physical examination findings
        cur.execute("""
            SELECT physical_examination, intact_physical_examination, document_content
            FROM admission_record
            WHERE patient_id = %s
            ORDER BY record_time DESC
            LIMIT 1;
        """, (patient_id,))
        admission_rows = cur.fetchall()

        # Query vital_signs for respiratory data
        cur.execute("""
            SELECT breathe, heart_rate
            FROM vital_signs
            WHERE patient_id = %s
            ORDER BY measure_time DESC
            LIMIT 1;
        """, (patient_id,))
        vital_rows = cur.fetchall()

        cur.close()

        return {
            "admission": [dict(row) for row in admission_rows],
            "vitals": [dict(row) for row in vital_rows]
        }
    finally:
        conn.close()


def parse_appearance(text: str) -> str:
    """Parse general appearance from clinical text."""
    text_lower = text.lower()
    # Check for lethargic/unconscious first (higher severity)
    if re.search(r'lethargic|unconscious|obtunded|comatose', text_lower):
        return 'Lethargic/unconscious'
    # Check for restless/irritable
    if re.search(r'restless|irritable|fussy|agitated', text_lower):
        return 'Restless/irritable'
    # Default to normal
    return 'Normal'


def parse_respirations(text: str, rr: str = None) -> str:
    """Parse respiratory pattern from clinical text and vital signs."""
    text_lower = text.lower()
    # Check for deep breathing in clinical text
    if re.search(r'deep (?:respiration|breathing|breath)|kusmaul|hyperpnea', text_lower):
        return 'Deep'
    # Also check for "deep" keyword near respiratory references
    if re.search(r'deep', text_lower) and re.search(r'respir|breath|rr\b', text_lower):
        return 'Deep'
    return 'Normal'


def parse_skin_pinch(text: str) -> str:
    """Parse skin pinch finding from clinical text."""
    text_lower = text.lower()
    # Check for very slow first (higher severity)
    if re.search(r'very slow|extremely slow|very prolonged|prolonged skin|several seconds', text_lower):
        return 'Very slow'
    # Check for slow (but not "very slow" which was already caught)
    if re.search(r'slow (?:skin|pinch|return)|decreased turgor|tenting', text_lower):
        return 'Slow'
    # Also match "slow skin pinch" more broadly
    if re.search(r'slow.*pinch|pinch.*slow', text_lower):
        return 'Slow'
    return 'Normal'


def parse_tears(text: str) -> str:
    """Parse tear production from clinical text."""
    text_lower = text.lower()
    # Check for absent tears first (higher severity)
    if re.search(r'no tears|absent tears|without tears|absence of tears', text_lower):
        return 'Absent'
    # Check for decreased tears
    if re.search(r'decreased tears|reduced tears|few tears|less tear', text_lower):
        return 'Decreased'
    # Also check for "dry" mucous membranes as a related sign (but tears specifically)
    return 'Normal'


def calculate_dhaka_score(appearance: str, respirations: str, skin_pinch: str, tears: str) -> dict:
    """Calculate the DHAKA Score based on clinical parameters."""
    # Scoring rules per DHAKA validation study
    appearance_scores = {'Normal': 0, 'Restless/irritable': 2, 'Lethargic/unconscious': 4}
    respirations_scores = {'Normal': 0, 'Deep': 2}
    skin_pinch_scores = {'Normal': 0, 'Slow': 2, 'Very slow': 4}
    tears_scores = {'Normal': 0, 'Decreased': 1, 'Absent': 2}

    app_score = appearance_scores.get(appearance, 0)
    resp_score = respirations_scores.get(respirations, 0)
    skin_score = skin_pinch_scores.get(skin_pinch, 0)
    tears_score = tears_scores.get(tears, 0)

    total = app_score + resp_score + skin_score + tears_score

    # Determine dehydration category
    if total >= 4:
        category = 'Severe dehydration'
    elif total >= 2:
        category = 'Some dehydration'
    else:
        category = 'No dehydration'

    return {
        'general_appearance': {'finding': appearance, 'points': app_score},
        'respirations': {'finding': respirations, 'points': resp_score},
        'skin_pinch': {'finding': skin_pinch, 'points': skin_score},
        'tears': {'finding': tears, 'points': tears_score},
        'dhaka_score': total,
        'dehydration_category': category
    }


def main(patient_id: str):
    """Main function to compute DHAKA Score for a given patient."""
    # Step 1: Query patient data
    data = query_patient_data(patient_id)

    # Step 2: Extract clinical text from admission records
    clinical_text = ''
    admission = data.get('admission', [])
    if admission:
        for record in admission:
            clinical_text += ' ' + (record.get('physical_examination') or '')
            clinical_text += ' ' + (record.get('intact_physical_examination') or '')
            clinical_text += ' ' + (record.get('document_content') or '')

    # Also get vital signs data
    vitals = data.get('vitals', [])
    rr = None
    if vitals:
        for record in vitals:
            rr = record.get('breathe')

    # Step 3: Parse clinical parameters
    appearance = parse_appearance(clinical_text)
    respirations = parse_respirations(clinical_text, rr)
    skin_pinch = parse_skin_pinch(clinical_text)
    tears = parse_tears(clinical_text)

    # Step 4: Calculate DHAKA Score
    result = calculate_dhaka_score(appearance, respirations, skin_pinch, tears)

    # Step 5: Output results
    print(f"Patient ID: {patient_id}")
    print(f"\nDHAKA Score Components:")
    print(f"  General Appearance: {result['general_appearance']['finding']} ({result['general_appearance']['points']} points)")
    print(f"  Respirations: {result['respirations']['finding']} ({result['respirations']['points']} points)")
    print(f"  Skin Pinch: {result['skin_pinch']['finding']} ({result['skin_pinch']['points']} points)")
    print(f"  Tears: {result['tears']['finding']} ({result['tears']['points']} points)")
    print(f"\nDHAKA Score: {result['dhaka_score']}")
    print(f"Dehydration Category: {result['dehydration_category']}")

    # Interpretation
    if result['dhaka_score'] >= 4:
        print(f"\nManagement: Initiate IV rehydration immediately. Hospitalize if resources allow. Monitor for complications (e.g., electrolyte abnormalities, worsening dehydration).")
    elif result['dhaka_score'] >= 2:
        print(f"\nManagement: Supervised oral rehydration therapy (ORT). Consider short-term observation in a healthcare setting.")
    else:
        print(f"\nManagement: Encourage fluid intake and continue a normal diet. Provide education on warning signs for deterioration.")

    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Calculate DHAKA Score for pediatric dehydration assessment')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID to query from EHR database')
    args = parser.parse_args()

    result = main(args.patient_id)