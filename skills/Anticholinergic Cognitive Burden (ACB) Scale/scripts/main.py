#!/usr/bin/env python3
"""
Anticholinergic Cognitive Burden (ACB) Scale Calculator

Assesses cumulative anticholinergic and sedating burden of a patient's
medication regimen, quantifying risk of cognitive impairment, delirium,
and falls in older adults.
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager

# ACB Scale medication scoring dictionary
# Score 3: Definite clinically significant anticholinergic effect
# Score 2: Definite anticholinergic effect, less potent clinically
# Score 1: Possible anticholinergic effect based on in vitro evidence
ACB_MEDICATIONS = {
    # Score 3 medications
    "amitriptyline": 3, "clomipramine": 3, "doxepin": 3, "imipramine": 3,
    "nortriptyline": 3, "paroxetine": 3, "trimipramine": 3,
    "brompheniramine": 3, "carbinoxamine": 3, "chlorpheniramine": 3,
    "clemastine": 3, "cyproheptadine": 3, "dexbrompheniramine": 3,
    "dexchlorpheniramine": 3, "dimenhydrinate": 3, "diphenhydramine": 3,
    "hydroxyzine": 3, "meclizine": 3, "promethazine": 3,
    "trifluoperazine": 3, "chlorpromazine": 3, "clozapine": 3,
    "olanzapine": 3, "quetiapine": 3, "thioridazine": 3,
    "atropine": 3, "belladonna": 3, "clidinium": 3, "dicyclomine": 3,
    "glycopyrrolate": 3, "hyoscyamine": 3, "ipratropium": 3,
    "oxybutynin": 3, "propantheline": 3, "scopolamine": 3,
    "solifenacin": 3, "tiotropium": 3, "tolterodine": 3,
    "darifenacin": 3, "fesoterodine": 3,
    "benztropine": 3, "trihexyphenidyl": 3,
    "disopyramide": 3,
    # Score 2 medications
    "carbamazepine": 2, "cyclobenzaprine": 2, "loratadine": 2,
    "oxcarbazepine": 2, "prednisone": 2, "theophylline": 2,
    # Score 1 medications
    "trazodone": 1, "furosemide": 1, "digoxin": 1, "warfarin": 1,
    "ranitidine": 1, "isosorbide": 1, "cimetidine": 1,
    "bupropion": 1, "cevimeline": 1, "diltiazem": 1,
    "fluoxetine": 1, "mirtazapine": 1,
    "metoclopramide": 1, "nifedipine": 1,
    "codeine": 1, "colchicine": 1, "cortisone": 1,
    "diazepam": 1, "levodopa": 1, "methadone": 1,
    "prednisolone": 1, "triamterene": 1,
}


def match_medication(med_name: str) -> dict:
    """Match a medication name to its ACB score using substring matching."""
    med_lower = med_name.lower().strip()

    for acb_med, score in ACB_MEDICATIONS.items():
        if acb_med in med_lower:
            return {"medication": med_name, "matched_to": acb_med, "acb_score": score}

    return {"medication": med_name, "matched_to": None, "acb_score": 0}


def is_likely_medication(entry: str) -> bool:
    """Heuristic check if a parsed entry looks like a medication vs. a procedure or other text."""
    entry_lower = entry.lower()
    # Skip entries that look like procedures, consultations, or family history
    skip_patterns = [
        r'physical therapy', r'occupational therapy', r'pharmacist',
        r'counseling', r'consult', r'evaluation', r'assessment',
        r'family history', r'personal history', r'fracture',
        r'treatment:', r'training', r'review'
    ]
    for pattern in skip_patterns:
        if re.search(pattern, entry_lower):
            return False
    return True


def parse_medications_from_text(text: str) -> list:
    """Parse medication names from clinical text (medical_history field)."""
    medications = []

    # Look for medication section headers like "Current medications:" or "Medications:"
    med_match = re.search(r'[Mm]edications?:\s*(.+?)$', text, re.DOTALL | re.IGNORECASE)
    if med_match:
        med_text = med_match.group(1).strip()
    else:
        med_text = text

    # Split by commas (common format: "drug1 5mg daily, drug2 50mg nightly, ...")
    entries = re.split(r',\s*(?=[A-Za-z])', med_text)

    for entry in entries:
        entry = entry.strip().rstrip('.')
        if not entry:
            continue
        # Filter out non-medication entries
        if not is_likely_medication(entry):
            continue
        # Extract the medication name (first word(s) before dosage/number info)
        name_match = re.match(r'([A-Za-z][A-Za-z\-]+(?:\s[A-Za-z]+)?)', entry)
        if name_match:
            med_name = name_match.group(1).strip()
            # Filter out common non-medication words
            skip_words = {'and', 'or', 'with', 'for', 'the', 'daily', 'nightly',
                         'twice', 'once', 'bedtime', 'as', 'needed', 'prn',
                         'mg', 'mcg', 'ml', 'tablet', 'capsule', 'oral',
                         'approximately', 'about', 'each', 'every', 'per'}
            if med_name.lower() not in skip_words and len(med_name) > 2:
                medications.append(entry.strip())

    return medications


def parse_mcp_result(result) -> list:
    """Parse MCP SQL query result into a list of row dicts."""
    rows = []
    
    if result is None:
        return rows
    
    # If it's a string, try to parse as JSON
    data = result
    if isinstance(result, str):
        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            return rows
    
    # Handle the MCP format: [{"sql_id": 0, "result": [{...rows...}]}]
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and 'result' in item:
                inner = item['result']
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except json.JSONDecodeError:
                        continue
                if isinstance(inner, list):
                    rows.extend(inner)
                elif isinstance(inner, dict):
                    rows.append(inner)
            elif isinstance(item, dict):
                rows.append(item)
    elif isinstance(data, dict):
        if 'result' in data:
            inner = data['result']
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return rows
            if isinstance(inner, list):
                rows.extend(inner)
            elif isinstance(inner, dict):
                rows.append(inner)
        else:
            rows.append(data)
    
    return rows


async def main():
    parser = argparse.ArgumentParser(description='ACB Scale Calculator')
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()
    
    patient_id = args.patient_id
    
    # Initialize MCP Manager for database queries
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    
    # Query medications from order_inpatient table
    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT order_name, drug_flag, specification, once_dose, dose_unit, frequency, usage, order_state_name
                       FROM order_inpatient
                       WHERE patient_id = '{patient_id}' AND is_valid = true
                       ORDER BY order_begin_time DESC"""
        }
    )
    
    # Query medical history from examination_report for medication mentions
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""SELECT medical_history, exam_findings, exam_conclusion
                       FROM examination_report
                       WHERE patient_id = '{patient_id}' AND is_valid = true
                       LIMIT 5"""
        }
    )
    
    # Collect all medication names
    all_medications = []
    
    # Parse from order_inpatient results (only drug orders)
    order_rows = parse_mcp_result(order_result)
    for row in order_rows:
        if isinstance(row, dict) and row.get('order_name'):
            # Only include drug orders (drug_flag = '1')
            if row.get('drug_flag') == '1':
                all_medications.append(row['order_name'])
    
    # Parse from examination_report medical_history
    exam_rows = parse_mcp_result(exam_result)
    medication_entries = []
    for row in exam_rows:
        if isinstance(row, dict):
            mh = row.get('medical_history', '')
            if mh:
                parsed = parse_medications_from_text(mh)
                medication_entries.extend(parsed)
    
    all_medications.extend(medication_entries)
    
    # Remove duplicates while preserving order
    seen = set()
    unique_medications = []
    for med in all_medications:
        # Use just the drug name (first word) for dedup
        med_name_match = re.match(r'([A-Za-z\-]+)', med.lower())
        med_key = med_name_match.group(1) if med_name_match else med.lower()
        if med_key not in seen:
            seen.add(med_key)
            unique_medications.append(med)
    
    # Score each medication
    scored_medications = []
    total_acb_score = 0
    
    for med in unique_medications:
        result = match_medication(med)
        scored_medications.append(result)
        total_acb_score += result['acb_score']
    
    # Determine risk level
    if total_acb_score == 0:
        risk_level = "Low"
    elif total_acb_score <= 2:
        risk_level = "Moderate"
    else:
        risk_level = "High"
    
    # Build output
    output = {
        "patient_id": patient_id,
        "medications_scored": scored_medications,
        "total_acb_score": total_acb_score,
        "risk_level": risk_level,
        "interpretation": (
            "No significant anticholinergic burden" if total_acb_score == 0
            else "Some anticholinergic burden; consider alternatives if feasible" if total_acb_score <= 2
            else "Clinically significant burden associated with cognitive impairment and increased fall risk; deprescribing recommended"
        )
    }
    
    # Print detailed results
    print("=" * 60)
    print("ANTICHOLINERGIC COGNITIVE BURDEN (ACB) SCALE")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print("Medication Scoring:")
    print("-" * 60)
    for med in scored_medications:
        if med['matched_to']:
            print(f"  {med['medication']}")
            print(f"    -> Matched: {med['matched_to']} | ACB Score: {med['acb_score']}")
        else:
            print(f"  {med['medication']}")
            print(f"    -> No ACB match | ACB Score: 0")
    print("-" * 60)
    print(f"Total ACB Score: {total_acb_score}")
    print(f"Risk Level: {risk_level}")
    print(f"Interpretation: {output['interpretation']}")
    print("=" * 60)
    
    # Print summary of medications with ACB > 0
    acb_positive = [m for m in scored_medications if m['acb_score'] > 0]
    if acb_positive:
        print()
        print("Medications Contributing to Anticholinergic Burden:")
        for med in acb_positive:
            score_desc = (
                "Definite clinically significant anticholinergic effect" if med['acb_score'] == 3
                else "Definite anticholinergic effect (less potent)" if med['acb_score'] == 2
                else "Possible anticholinergic effect (in vitro evidence)"
            )
            print(f"  - {med['medication']}: ACB {med['acb_score']} ({score_desc})")
    
    await manager.cleanup()
    return output


if __name__ == "__main__":
    asyncio.run(main())