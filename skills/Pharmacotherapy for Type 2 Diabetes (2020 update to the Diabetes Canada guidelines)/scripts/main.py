#!/usr/bin/env python3
"""
Pharmacotherapy for Type 2 Diabetes (2020 update to the Diabetes Canada guidelines)

Recommends medications for type 2 diabetes management based on patient characteristics.
Follows the 2020 Diabetes Canada Pharmacologic Glycemic Management guidelines.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import json
import asyncio
import argparse
from mymcp.manager import MCPManager


def parse_sql_result(raw_result):
    """Parse the MCP SQL result and return list of row dicts."""
    if raw_result is None:
        return []
    if isinstance(raw_result, str):
        try:
            data = json.loads(raw_result)
        except json.JSONDecodeError:
            return []
    else:
        data = raw_result
    # Format 1: [{"sql_id": 0, "result": [{...}, ...]}]
    # Format 2: {"result": [{...}, ...]}
    # Format 3: [{...}, ...]
    # Format 4: {"content": [{"text": "..."}]}
    if isinstance(data, list) and len(data) > 0:
        if isinstance(data[0], dict) and 'result' in data[0]:
            return data[0]['result'] or []
        else:
            return data
    elif isinstance(data, dict):
        if 'result' in data:
            return data['result'] or []
        elif 'content' in data:
            content = data['content']
            if isinstance(content, list) and len(content) > 0:
                text = content[0].get('text', '')
                try:
                    inner = json.loads(text)
                    if isinstance(inner, list) and len(inner) > 0:
                        if isinstance(inner[0], dict) and 'result' in inner[0]:
                            return inner[0]['result'] or []
                        return inner
                    elif isinstance(inner, dict) and 'result' in inner:
                        return inner['result'] or []
                except:
                    return []
        return [data]
    return []


async def main():
    parser = argparse.ArgumentParser(
        description='Pharmacotherapy for Type 2 Diabetes - Diabetes Canada 2020 Guidelines'
    )
    parser.add_argument('--patient_id', type=str, required=True, help='Patient ID')
    args = parser.parse_args()
    patient_id = args.patient_id

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # =========================================================================
    # Step 1: Get patient age from examination_report
    # =========================================================================
    age_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT e.patient_age, e.patient_age_unit, e.medical_history
            FROM examination_report e
            WHERE e.patient_id = '{patient_id}'
            ORDER BY e.report_time DESC NULLS LAST
            LIMIT 1;
            """
        }
    )
    age_rows = parse_sql_result(age_result)
    age = None
    medical_history = ""
    if age_rows and len(age_rows) > 0:
        row = age_rows[0]
        if row.get('patient_age'):
            try:
                age = int(row['patient_age'])
            except (ValueError, TypeError):
                pass
        medical_history = str(row.get('medical_history', '') or '').lower()

    # =========================================================================
    # Step 2: Get eGFR and A1c from laboratory_result
    # =========================================================================
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, abnormal_flag
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%%eGFR%%' OR test_item_name ILIKE '%%GFR%%' OR test_item_name ILIKE '%%Hemoglobin A1c%%')
            ORDER BY report_time DESC NULLS LAST;
            """
        }
    )
    lab_rows = parse_sql_result(lab_result)
    eGFR = None
    A1c = None
    for row in lab_rows:
        test_name = str(row.get('test_item_name', '')).lower()
        test_result = row.get('test_result')
        if 'egfr' in test_name or 'gfr' in test_name:
            try:
                eGFR = float(test_result)
            except (ValueError, TypeError):
                pass
        if 'hemoglobin a1c' in test_name and 'ifcc' not in test_name:
            try:
                val = float(test_result)
                # When multiple A1c values exist (e.g., current and prior),
                # take the highest value as the most clinically relevant
                # for treatment intensification decisions.
                if A1c is None or val > A1c:
                    A1c = val
            except (ValueError, TypeError):
                pass

    # =========================================================================
    # Step 3: Get diagnoses from diagnostic_record
    # =========================================================================
    dx_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, main_flag
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}';
            """
        }
    )
    dx_rows = parse_sql_result(dx_result)
    has_ASCVD = False
    has_HF = False
    on_basal_insulin = False

    for row in dx_rows:
        dx_name = str(row.get('diagnosis_name', '')).lower()
        dx_code = str(row.get('diagnosis_code', '')).upper()
        # Check for insulin use
        if 'insulin' in dx_name or 'Z79.4' in dx_code:
            on_basal_insulin = True
        # Check for ASCVD
        if any(kw in dx_name for kw in ['atherosclerotic', 'coronary', 'myocardial',
                                          'stroke', 'peripheral arterial', 'ascvd']):
            has_ASCVD = True
        if dx_code.startswith(('I25', 'I21', 'I22', 'I63', 'I65', 'I70')):
            has_ASCVD = True
        # Check for heart failure
        if any(kw in dx_name for kw in ['heart failure', 'cardiac failure']):
            has_HF = True
        if dx_code.startswith('I50'):
            has_HF = True

    # Also check medical history from exam (with negation handling)
    has_CKD_albuminuria = False
    if medical_history:
        import re
        # Handle negation patterns like 'no X or Y', 'no X and Y', 'without X or Y'
        # Split by semicolons/periods to get clauses, then check each clause for negation
        clauses = re.split(r'[;.]', medical_history)
        for clause in clauses:
            clause_lower = clause.strip().lower()
            # Check if this clause contains a negation word
            is_negated = bool(re.search(r'\b(no|without|denies|denied|negative for|absent)\b', clause_lower))
            if is_negated:
                # If the negated clause contains these keywords, they are NEGATED (absent)
                if any(kw in clause_lower for kw in ['ascvd', 'coronary', 'myocardial', 'cardiovascular disease']):
                    has_ASCVD = False
                if any(kw in clause_lower for kw in ['heart failure', 'cardiac failure']):
                    has_HF = False
            else:
                # Non-negated clause - if it mentions these, they are PRESENT
                if any(kw in clause_lower for kw in ['ascvd', 'coronary', 'myocardial', 'cardiovascular disease']):
                    has_ASCVD = True
                if any(kw in clause_lower for kw in ['heart failure', 'cardiac failure']):
                    has_HF = True
        if 'insulin' in medical_history:
            on_basal_insulin = True

    # =========================================================================
    # Step 3b: Detect CKD with albuminuria from diagnostic records and labs
    # =========================================================================
    has_CKD = False
    for row in dx_rows:
        dx_name = str(row.get('diagnosis_name', '')).lower()
        dx_code = str(row.get('diagnosis_code', '')).upper()
        # CKD diagnoses
        if any(kw in dx_name for kw in ['chronic kidney disease', 'diabetic kidney', 'diabetic nephropathy', 'ckd']):
            has_CKD = True
        if dx_code.startswith('N18') or dx_code.startswith('E11.2'):
            has_CKD = True

    # Check for albuminuria from lab results
    albuminuria_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
              AND (test_item_name ILIKE '%%albumin%%creat%%' OR test_item_name ILIKE '%%ACR%%'
                   OR test_item_name ILIKE '%%microalbumin%%' OR test_item_name ILIKE '%%protein%%creat%%')
            ORDER BY report_time DESC NULLS LAST
            LIMIT 1;
            """
        }
    )
    albuminuria_rows = parse_sql_result(albuminuria_result)
    has_albuminuria = False
    acr_value = None
    if albuminuria_rows and len(albuminuria_rows) > 0:
        row = albuminuria_rows[0]
        # Ensure row is a dict before accessing with .get()
        if isinstance(row, dict):
            try:
                acr_value = float(row.get('test_result', 0))
            except (ValueError, TypeError):
                acr_value = None
            unit_str = str(row.get('unit', '')).lower()
            # ACR >= 30 mg/g indicates albuminuria (micro- or macro-)
            if acr_value is not None and acr_value >= 30 and ('mg' in unit_str or unit_str == ''):
                has_albuminuria = True

    # CKD with albuminuria = independent indication for SGLT2i
    # Per Diabetes Canada 2020, albuminuria (ACR >= 30 mg/g) in diabetes
    # is itself evidence of CKD with albuminuria regardless of formal CKD diagnosis
    has_CKD_albuminuria = has_albuminuria or (has_CKD and has_albuminuria)

    # =========================================================================
    # Apply Diabetes Canada 2020 Pharmacotherapy Algorithm
    # =========================================================================
    recommendations = []
    warnings = []

    # Step A: Metformin eligibility
    if eGFR is not None and eGFR >= 30:
        if eGFR < 45:
            metformin_status = "Continue metformin with caution (eGFR 30-45); dose reduce and monitor renal function."
            warnings.append("Metformin dose reduction recommended with eGFR 30-45.")
        else:
            metformin_status = "Continue or start metformin."
    elif eGFR is not None and eGFR < 30:
        metformin_status = "Avoid metformin (eGFR <30 mL/min/1.73 m²)."
    else:
        metformin_status = "eGFR not available; assess renal function before prescribing metformin."
    recommendations.append(metformin_status)

    # Step B: Assess for cardioprotective and renoprotective agents
    if has_ASCVD and has_HF:
        cv_rec = ("Add SGLT2 inhibitor (for HF benefit) AND GLP-1 receptor agonist "
                  "(for ASCVD benefit); both agents provide complementary cardiorenal protection.")
        recommendations.append(cv_rec)
    elif has_ASCVD:
        cv_rec = ("Add GLP-1 receptor agonist or SGLT2 inhibitor with proven "
                  "cardiovascular outcome benefit (recommended for ASCVD to reduce CV events).")
        recommendations.append(cv_rec)
    elif has_HF:
        hf_rec = ("Add SGLT2 inhibitor (recommended for heart failure with reduced "
                  "ejection fraction to reduce HF hospitalizations and CV mortality).")
        recommendations.append(hf_rec)
    elif has_CKD_albuminuria:
        # CKD with albuminuria is an independent indication for SGLT2i (renoprotection)
        ckd_rec = (
            "Add SGLT2 inhibitor (recommended for CKD with albuminuria to slow "
            "diabetic kidney disease progression and reduce renal events; "
            "also provides cardiovascular benefit)."
        )
        if on_basal_insulin and A1c is not None and A1c > 7.0:
            if eGFR is not None and eGFR >= 45:
                primary_rec = (
                    "Add GLP-1 receptor agonist (preferred over mealtime insulin: "
                    "addresses postprandial hyperglycemia, lower hypoglycemia risk, "
                    "weight loss benefit, and potential cardiovascular benefit)."
                )
                recommendations.append(ckd_rec)
                recommendations.append(primary_rec)
                alternatives = [
                    "Alternative: DPP-4 inhibitor (weight-neutral, low hypoglycemia risk, less efficacious).",
                    "Alternative: Mealtime insulin (most efficacious for postprandial glucose "
                    "but higher hypoglycemia risk and weight gain — avoid given over-basalization concern)."
                ]
                recommendations.extend(alternatives)
            elif eGFR is not None and 30 <= eGFR < 45:
                primary_rec = (
                    "Add GLP-1 receptor agonist (preferred; lower hypoglycemia risk, weight benefit). "
                    "Note: SGLT2 inhibitor initiation may be considered with caution at eGFR 30-45 "
                    "for renal benefit per updated data; check specific agent labeling."
                )
                recommendations.append(ckd_rec)
                recommendations.append(primary_rec)
                alternatives = [
                    "Alternative: DPP-4 inhibitor with renal dose adjustment.",
                ]
                recommendations.extend(alternatives)
            elif eGFR is not None and eGFR < 30:
                primary_rec = (
                    "SGLT2 inhibitor initiation not recommended at eGFR <30 for glycemic benefit, "
                    "but some agents (dapagliflozin) may still offer renal protection. "
                    "Consider GLP-1 RA if renal dosing permits."
                )
                recommendations.append(primary_rec)
            else:
                primary_rec = (
                    "Add GLP-1 receptor agonist (preferred over mealtime insulin for "
                    "lower hypoglycemia risk and weight benefit; confirm renal function first)."
                )
                recommendations.append(ckd_rec)
                recommendations.append(primary_rec)
        elif on_basal_insulin and (A1c is None or A1c <= 7.0):
            recommendations.append(ckd_rec)
            recommendations.append(
                "Current glycemic control at or near target; continue current regimen "
                "with monitoring. Consider GLP-1 RA for additional cardiorenal benefit."
            )
        elif not on_basal_insulin and A1c is not None and A1c > 7.0:
            recommendations.append(ckd_rec)
            if eGFR is not None and eGFR >= 45:
                recommendations.append(
                    "Also consider GLP-1 RA for glycemic efficacy and cardiorenal benefit."
                )
            else:
                recommendations.append(
                    "Also consider DPP-4 inhibitor with renal dose adjustment; or GLP-1 RA if eGFR permits."
                )
        else:
            recommendations.append(ckd_rec)
            recommendations.append(
                "Current glycemic control adequate; continue current regimen with monitoring."
            )
    else:
        # No ASCVD, HF, or CKD with albuminuria - focus on glycemic control, hypoglycemia risk, weight
        if on_basal_insulin and A1c is not None and A1c > 7.0:
            if eGFR is not None and eGFR >= 45:
                primary_rec = (
                    "Add GLP-1 receptor agonist (preferred over mealtime insulin: "
                    "addresses postprandial hyperglycemia, lower hypoglycemia risk, "
                    "weight loss benefit, and potential cardiovascular benefit)."
                )
                recommendations.append(primary_rec)
                alternatives = [
                    "Alternative: SGLT2 inhibitor (cardiorenal protection; eGFR >=45 permits use).",
                    "Alternative: DPP-4 inhibitor (weight-neutral, low hypoglycemia risk, less efficacious).",
                    "Alternative: Mealtime insulin (most efficacious for postprandial glucose "
                    "but higher hypoglycemia risk and weight gain)."
                ]
                recommendations.extend(alternatives)
            elif eGFR is not None and 30 <= eGFR < 45:
                primary_rec = (
                    "Add GLP-1 receptor agonist (preferred; lower hypoglycemia risk, weight benefit). "
                    "Use SGLT2 inhibitor with caution (initiation not recommended if eGFR <45)."
                )
                recommendations.append(primary_rec)
                alternatives = [
                    "Alternative: DPP-4 inhibitor with renal dose adjustment.",
                    "Alternative: Mealtime insulin (higher hypoglycemia risk and weight gain)."
                ]
                recommendations.extend(alternatives)
            elif eGFR is not None and eGFR < 30:
                primary_rec = (
                    "Limited non-insulin options at eGFR <30. Consider GLP-1 RA if renal "
                    "dosing permits; otherwise adjust insulin regimen."
                )
                recommendations.append(primary_rec)
            else:
                primary_rec = (
                    "Add GLP-1 receptor agonist (preferred over mealtime insulin for "
                    "lower hypoglycemia risk and weight benefit; confirm renal function first)."
                )
                recommendations.append(primary_rec)
        elif on_basal_insulin and (A1c is None or A1c <= 7.0):
            recommendations.append(
                "Current glycemic control at or near target; continue current regimen "
                "with monitoring. Consider GLP-1 RA or SGLT2i for cardiorenal benefit."
            )
        elif not on_basal_insulin and A1c is not None and A1c > 7.0:
            if eGFR is not None and eGFR >= 45:
                recommendations.append(
                    "Add GLP-1 RA or SGLT2 inhibitor (efficacious with low hypoglycemia risk "
                    "and cardiorenal benefit)."
                )
            else:
                recommendations.append(
                    "Add DPP-4 inhibitor with renal dose adjustment; or GLP-1 RA if eGFR permits."
                )
        else:
            recommendations.append(
                "Current glycemic control adequate; continue current regimen with monitoring."
            )

    # =========================================================================
    # Output Results
    # =========================================================================
    print("=" * 70)
    print("Pharmacotherapy for Type 2 Diabetes")
    print("(2020 Update to Diabetes Canada Guidelines)")
    print("=" * 70)
    print(f"Patient ID: {patient_id}")
    print(f"Age: {age} years")
    print(f"eGFR: {eGFR} mL/min/1.73 m²")
    print(f"ASCVD: {'Yes' if has_ASCVD else 'No'}")
    print(f"Heart Failure: {'Yes' if has_HF else 'No'}")
    print(f"CKD with Albuminuria: {'Yes' if has_CKD_albuminuria else 'No'}")
    print(f"Current A1c: {A1c}%")
    print(f"On Basal Insulin: {'Yes' if on_basal_insulin else 'No'}")
    print("-" * 70)
    print(f"Metformin: {metformin_status}")
    print("\nRecommendations:")
    for i, rec in enumerate(recommendations, 1):
        print(f"  {i}. {rec}")
    if warnings:
        print("\nWarnings:")
        for w in warnings:
            print(f"  ⚠ {w}")
    print("=" * 70)

    await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())