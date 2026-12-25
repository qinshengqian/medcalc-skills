#!/usr/bin/env python3
"""
IMPROVEDD Risk Score for Venous Thromboembolism (VTE) Calculator

Predicts risk of VTE in hospitalized medical patients by adding D-dimer
(>=2x ULN) to the IMPROVE Risk Score.

Scoring:
  Previous VTE                          +3
  Known thrombophilia                   +2
  Current lower-limb paralysis           +2
  Current cancer                         +2
  Immobilized >=7 days                   +1
  ICU/CCU stay                           +1
  Age >60 years                          +1
  D-dimer >=2x ULN                       +2
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


# ============================================================================
# Negation-aware keyword detection (clause-bounded window)
# ============================================================================

NEGATION_PATTERNS = [
    r"\bno\b", r"\bnot\b", r"\bdenies\b", r"\bdenied\b", r"\bwithout\b",
    r"\babsence\s+of\b", r"\bnegative\s+for\b", r"\bno\s+known\b",
    r"\bno\s+history\s+of\b", r"\bno\s+active\b", r"\bnever\b", r"\bfree\s+of\b",
    r"\brule\s+out\b", r"\br/o\b", r"\bunlikely\b",
]


def is_negated(text: str, keyword: str) -> bool:
    """Check if a keyword is negated in the given text.

    Uses a clause-bounded window: looks back only to the nearest clause
    boundary (period, semicolon, newline, or exclamation) to avoid crossing
    into unrelated clauses. Within that clause, checks for negation patterns.
    Falls back to a 40-char window if no boundary is found nearby.
    """
    text_lower = text.lower()
    keyword_lower = keyword.lower()
    idx = text_lower.find(keyword_lower)
    if idx == -1:
        return False
    preceding_text = text_lower[:idx]
    last_boundary = max(
        preceding_text.rfind('.'),
        preceding_text.rfind(';'),
        preceding_text.rfind('\n'),
        preceding_text.rfind('!'),
    )
    if last_boundary >= 0 and (idx - last_boundary) <= 150:
        clause_text = preceding_text[last_boundary:]
    else:
        clause_text = preceding_text[max(0, idx - 40):]
    for pattern in NEGATION_PATTERNS:
        if re.search(pattern, clause_text):
            return True
    return False


def check_factor_present(text: str, keywords: list) -> bool:
    """Check if any keyword is present in text and not negated."""
    text_lower = text.lower()
    for kw in keywords:
        if kw in text_lower and not is_negated(text, kw):
            return True
    return False


def check_factor_present_in_texts(texts: list, keywords: list) -> bool:
    """Check if any keyword is present in any of the texts and not negated.

    Each text is checked independently so that negation in one text does not
    bleed into another.
    """
    for text in texts:
        if check_factor_present(text, keywords):
            return True
    return False


# ============================================================================
# SQL result parser
# ============================================================================

def parse_sql_result(sql_result) -> dict:
    """Parse the SQL result from manager.execute into a structured dictionary.

    The result format is:
    [{"sql_id": 0, "result": [{"jsonb_build_object": "...JSON string..."}]}]
    """
    if isinstance(sql_result, str):
        data = json.loads(sql_result)
    else:
        data = sql_result

    if not data:
        return {}

    if isinstance(data, list) and len(data) > 0:
        first_item = data[0]
        if isinstance(first_item, dict) and "result" in first_item:
            result_list = first_item["result"]
            if isinstance(result_list, list) and len(result_list) > 0:
                result_item = result_list[0]
                if isinstance(result_item, dict) and "jsonb_build_object" in result_item:
                    jsonb_str = result_item["jsonb_build_object"]
                    if isinstance(jsonb_str, str):
                        return json.loads(jsonb_str)
                    else:
                        return jsonb_str
                else:
                    return result_item
            else:
                return result_list
        else:
            return first_item
    else:
        return data


# ============================================================================
# Main calculation
# ============================================================================

async def main(patient_id: str):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # ------------------------------------------------------------------
        # Step 1: Query all relevant EHR data
        # ------------------------------------------------------------------
        sql_query = f"""
        SELECT jsonb_build_object(
            'patient', (to_jsonb(p) - ARRAY['is_valid','create_time','update_time','medical_institution_code','campus_name']),
            'visits', (
                SELECT jsonb_agg(to_jsonb(vst) - ARRAY['is_valid','create_time','update_time','medical_institution_code','campus_name'] ORDER BY vst.admission_time DESC NULLS LAST)
                FROM visit_inpatient vst
                WHERE vst.patient_id = p.patient_id
            ),
            'admissions', (
                SELECT jsonb_agg(to_jsonb(ar) - ARRAY['is_valid','create_time','update_time','medical_institution_code','campus_name'] ORDER BY ar.admission_time DESC NULLS LAST)
                FROM admission_record ar
                WHERE ar.patient_id = p.patient_id
            ),
            'diagnoses', (
                SELECT jsonb_agg(to_jsonb(dr) - ARRAY['is_valid','create_time','update_time','medical_institution_code','campus_name'] ORDER BY dr.diagnosis_time DESC NULLS LAST)
                FROM diagnostic_record dr
                WHERE dr.patient_id = p.patient_id
            ),
            'labs', (
                SELECT jsonb_agg(to_jsonb(l) - ARRAY['is_valid','create_time','update_time','medical_institution_code','campus_name'] ORDER BY l.report_time DESC NULLS LAST)
                FROM laboratory_result l
                WHERE l.patient_id = p.patient_id
            ),
            'exams', (
                SELECT jsonb_agg(to_jsonb(e) - ARRAY['is_valid','create_time','update_time','medical_institution_code','campus_name'] ORDER BY e.report_time DESC NULLS LAST)
                FROM examination_report e
                WHERE e.patient_id = p.patient_id
            ),
            'vitals', (
                SELECT jsonb_agg(to_jsonb(vs) - ARRAY['is_valid','create_time','update_time','medical_institution_code','campus_name'])
                FROM vital_signs vs
                WHERE vs.patient_id = p.patient_id
            ),
            'orders', (
                SELECT jsonb_agg(to_jsonb(oi) - ARRAY['is_valid','create_time','update_time','medical_institution_code','campus_name'])
                FROM order_inpatient oi
                WHERE oi.patient_id = p.patient_id
            ),
            'anesthesia', (
                SELECT jsonb_agg(to_jsonb(an) - ARRAY['is_valid','create_time','update_time','medical_institution_code','campus_name'])
                FROM anethesia_record an
                WHERE an.patient_id = p.patient_id
            )
        )
        FROM patient_information p
        WHERE p.patient_id = '{patient_id}';
        """

        sql_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": sql_query}
        )

        row = parse_sql_result(sql_result)

        if not row:
            print(f"No data found for patient_id: {patient_id}")
            return

        patient = row.get("patient", {}) or {}
        visits = row.get("visits", []) or []
        admissions = row.get("admissions", []) or []
        diagnoses = row.get("diagnoses", []) or []
        labs = row.get("labs", []) or []
        exams = row.get("exams", []) or []
        vitals = row.get("vitals", []) or []
        orders = row.get("orders", []) or []
        anesthesia = row.get("anesthesia", []) or []

        # ------------------------------------------------------------------
        # Step 2: Extract demographics
        # ------------------------------------------------------------------

        # Age from visit_inpatient or birth_date
        age = None
        if visits and visits[0].get("patient_age"):
            age = int(visits[0]["patient_age"])
        elif exams and exams[0].get("patient_age"):
            age = int(exams[0]["patient_age"])
        elif patient.get("birth_date"):
            try:
                bd = datetime.strptime(str(patient["birth_date"])[:10], "%Y-%m-%d")
                today = datetime.now()
                age = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
            except ValueError:
                pass

        # ------------------------------------------------------------------
        # Step 3: Extract D-dimer from labs
        # ------------------------------------------------------------------
        ddimer_value = None
        ddimer_uln = None
        for lab in labs:
            test_name = (lab.get("test_item_name", "") or "").lower()
            if "d-dimer" in test_name or "d dimer" in test_name or "ddimer" in test_name:
                try:
                    ddimer_value = float(lab.get("test_result", 0))
                except (ValueError, TypeError):
                    continue
                try:
                    ddimer_uln = float(lab.get("normal_high", 0))
                except (ValueError, TypeError):
                    ddimer_uln = None
                # Use the most recent D-dimer (labs ordered by report_time DESC)
                break

        # ------------------------------------------------------------------
        # Step 4: Get ward/dept for ICU/CCU check
        # ------------------------------------------------------------------
        ward_name = ""
        dept_name = ""
        if admissions:
            ward_name = (admissions[0].get("admission_ward_name", "") or "").upper()
            dept_name = (admissions[0].get("admission_dept_name", "") or "").upper()
        if vitals:
            ward_name = ward_name or (vitals[0].get("ward_name", "") or "").upper()
            dept_name = dept_name or (vitals[0].get("dept_name", "") or "").upper()

        # ------------------------------------------------------------------
        # Step 5: Days in hospital (for immobilization check)
        # ------------------------------------------------------------------
        max_days = 0
        for v in vitals:
            d = v.get("days_in_hospital", 0) or 0
            if d > max_days:
                max_days = d

        # ------------------------------------------------------------------
        # Step 6: Combine all clinical text for keyword searching
        # ------------------------------------------------------------------
        clinical_texts = []

        for adm in admissions:
            for field in ["past_medical_history", "present_illness", "admission_diagnosis",
                          "initial_diagnosis", "modified_diagnosis", "supplementary_diagnosis",
                          "physical_examination", "accessory_examination", "chief_complaints",
                          "document_content", "personal_history"]:
                if adm.get(field):
                    clinical_texts.append(str(adm[field]))

        for diag in diagnoses:
            if diag.get("diagnosis_name"):
                clinical_texts.append(str(diag["diagnosis_name"]))

        for exam in exams:
            for field in ["medical_history", "clinic_diag_name", "exam_conclusion",
                          "exam_findings", "intact_exam_report", "summary_note"]:
                if exam.get(field):
                    clinical_texts.append(str(exam[field]))

        for order in orders:
            if order.get("order_advice"):
                clinical_texts.append(str(order["order_advice"]))

        # ------------------------------------------------------------------
        # Step 7: IMPROVEDD Score Calculation
        # ------------------------------------------------------------------
        score = 0
        details = []

        # 1. Previous VTE (+3)
        prior_vte = check_factor_present_in_texts(clinical_texts, [
            "history of dvt", "prior dvt", "previous dvt", "history of deep vein thrombosis",
            "prior deep vein thrombosis", "previous deep vein thrombosis",
            "history of pe", "prior pe", "previous pe",
            "history of pulmonary embolism", "prior pulmonary embolism", "previous pulmonary embolism",
            "prior vte", "previous vte", "history of vte",
            "history of venous thromboembolism", "prior venous thromboembolism",
            "previous venous thromboembolism", "history of blood clot",
            "recurrent dvt", "recurrent pe", "recurrent vte",
        ])
        pts = 3 if prior_vte else 0
        score += pts
        details.append(("Previous VTE", prior_vte, pts))

        # 2. Known thrombophilia (+2)
        thrombophilia = check_factor_present_in_texts(clinical_texts, [
            "thrombophilia", "hypercoagulable state", "hypercoagulable condition",
            "factor v leiden", "prothrombin mutation", "prothrombin gene mutation",
            "protein c deficiency", "protein s deficiency", "antithrombin deficiency",
            "antiphospholipid syndrome", "lupus anticoagulant", "anticardiolipin antibody",
            "anti-beta-2 glycoprotein",
        ])
        pts = 2 if thrombophilia else 0
        score += pts
        details.append(("Known thrombophilia", thrombophilia, pts))

        # 3. Current lower-limb paralysis (+2)
        paralysis = check_factor_present_in_texts(clinical_texts, [
            "lower-limb paralysis", "lower limb paralysis", "leg paralysis",
            "paraplegia", "hemiplegia", "quadriplegia", "paraplegic", "quadriplegic",
        ])
        pts = 2 if paralysis else 0
        score += pts
        details.append(("Current lower-limb paralysis", paralysis, pts))

        # 4. Current cancer (+2)
        cancer = check_factor_present_in_texts(clinical_texts, [
            "active malignancy", "active cancer", "current malignancy", "current cancer",
            "metastatic cancer", "metastatic carcinoma", "metastatic disease",
            "metastasis", "metastases", "advanced cancer", "advanced carcinoma",
            "receiving chemotherapy", "on chemotherapy", "receiving radiotherapy",
            "diagnosed with cancer", "diagnosed with carcinoma", "diagnosed with lymphoma",
            "diagnosed with leukemia", "diagnosed with melanoma", "diagnosed with sarcoma",
            "malignant neoplasm",
        ])
        pts = 2 if cancer else 0
        score += pts
        details.append(("Current cancer", cancer, pts))

        # 5. Immobilized >=7 days (+1)
        immobilized = max_days >= 7 if max_days else False
        if not immobilized:
            immobilized = check_factor_present_in_texts(clinical_texts, [
                "immobilized for 7", "immobilised for 7", "bed rest for 7",
                "immobilized >=7", "immobilised >=7",
            ])
        pts = 1 if immobilized else 0
        score += pts
        details.append(("Immobilized >=7 days", immobilized, pts))

        # 6. ICU/CCU stay (+1)
        icu_ccu = "ICU" in ward_name or "CCU" in ward_name or "ICU" in dept_name or "CCU" in dept_name
        pts = 1 if icu_ccu else 0
        score += pts
        details.append(("ICU/CCU stay", icu_ccu, pts))

        # 7. Age >60 years (+1)
        age_gt_60 = age is not None and age > 60
        pts = 1 if age_gt_60 else 0
        score += pts
        details.append(("Age >60 years", age_gt_60, pts))

        # 8. D-dimer >=2x ULN (+2)
        ddimer_ge_2x = False
        ddimer_ratio = None
        if ddimer_value is not None and ddimer_uln is not None and ddimer_uln > 0:
            ddimer_ratio = ddimer_value / ddimer_uln
            ddimer_ge_2x = ddimer_value >= (2 * ddimer_uln)
        pts = 2 if ddimer_ge_2x else 0
        score += pts
        details.append(("D-dimer >=2x ULN", ddimer_ge_2x, pts))

        # ------------------------------------------------------------------
        # Step 8: Risk categorization
        # ------------------------------------------------------------------
        if score <= 1:
            risk_category = "Low"
            risk_77d = "~0.4%"
        elif score <= 3:
            risk_category = "Moderate"
            risk_77d = "~1.3%"
        else:
            risk_category = "High"
            risk_77d = "~5.3%"

        # ------------------------------------------------------------------
        # Step 9: Output
        # ------------------------------------------------------------------
        print("=" * 60)
        print("IMPROVEDD Risk Score for VTE")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        if age is not None:
            print(f"Age: {age} years")
        if ddimer_value is not None and ddimer_uln is not None:
            print(f"D-dimer: {ddimer_value} ug/mL FEU (ULN = {ddimer_uln})")
            if ddimer_ratio is not None:
                print(f"  D-dimer / ULN = {ddimer_ratio:.1f}x")
        print(f"Ward/Dept: {ward_name} / {dept_name}")
        print(f"Days in hospital: {max_days}")
        print()
        print("Risk Factor Assessment:")
        print("-" * 50)
        for name, present, pts in details:
            status = "YES" if present else "NO"
            print(f"  {name:.<40s} {status:>3s}  (+{pts})")
        print("-" * 50)
        print(f"  {'TOTAL IMPROVEDD SCORE':.<40s}      {score}")
        print()
        print(f"Risk Category: {risk_category}")
        print(f"Estimated 77-day VTE Risk: {risk_77d}")
        print()
        if score >= 2:
            print("RECOMMENDATION: Patient is at INCREASED risk for VTE.")
            print("  Start appropriate pharmacologic (e.g., LMWH) or mechanical")
            print("  prophylaxis (e.g., compression stockings, IPC).")
            print("  Evaluate bleeding risk before initiating pharmacologic prophylaxis.")
        else:
            print("RECOMMENDATION: Patient is at LOW risk for VTE.")
            print("  Pharmacologic thromboprophylaxis is not warranted.")
            print("  Early ambulation with or without mechanical prophylaxis may be appropriate.")
        print("=" * 60)

        output = {
            "patient_id": patient_id,
            "age": age,
            "improvedd_score": score,
            "risk_category": risk_category,
            "estimated_77day_risk": risk_77d,
            "positive_factors": [name for name, present, _ in details if present],
            "d_dimer_value": ddimer_value,
            "d_dimer_uln": ddimer_uln,
            "d_dimer_ge_2x_uln": ddimer_ge_2x,
        }
        print("\nJSON_OUTPUT:")
        print(json.dumps(output, indent=2))

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="IMPROVEDD Risk Score for Venous Thromboembolism (VTE)"
    )
    parser.add_argument(
        "--patient_id", required=True, help="Patient ID"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))