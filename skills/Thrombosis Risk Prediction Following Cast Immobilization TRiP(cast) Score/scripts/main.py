#!/usr/bin/env python3
"""
TRiP(cast) Score Calculator
Thrombosis Risk Prediction Following Cast Immobilization

Predicts 3-month risk of VTE in adult patients with lower limb trauma
requiring cast immobilization.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime

from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Fetch all relevant patient data from the EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query patient demographics
    demo_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, patient_name, gender, birth_date
            FROM patient_information
            WHERE patient_id = '{patient_id}'
            LIMIT 1
            """
        }
    )

    # Query admission record for history and clinical context
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, gender, admission_time,
                   chief_complaints, present_illness, past_medical_history,
                   personal_history, family_history, physical_examination,
                   accessory_examination, admission_diagnosis, initial_diagnosis
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC
            LIMIT 1
            """
        }
    )

    # Query diagnostic records
    diagnostic_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, diagnosis_name, diagnosis_code,
                   main_flag, diagnosis_class_name, diagnosis_source
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query examination reports for age, exam findings
    exam_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, patient_age, patient_age_unit,
                   exam_findings, exam_conclusion, clinic_diag_name,
                   medical_history
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            LIMIT 5
            """
        }
    )

    # Query laboratory results
    lab_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, test_item_name, test_result,
                   unit, abnormal_flag, reference_range
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            """
        }
    )

    # Query order_inpatient for cast and surgery information
    order_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT patient_id, visit_id, order_name, order_type,
                   procedure_name, order_advice
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY create_time DESC
            """
        }
    )

    await manager.cleanup()

    # Parse results - handle various MCP response formats
    def parse_result(result):
        """Parse MCP SQL query result into a list of row dicts."""
        # If result is already a list, return it
        if isinstance(result, list):
            # Check if it's the SQL wrapper format [{"sql_id": N, "result": [...]}]
            if len(result) > 0 and isinstance(result[0], dict) and "result" in result[0]:
                rows = result[0]["result"]
                if isinstance(rows, list):
                    return rows
                return []
            return result

        # If result is a dict, check for common wrapper keys
        if isinstance(result, dict):
            if "result" in result:
                inner = result["result"]
                if isinstance(inner, list):
                    # Could be SQL wrapper format
                    if len(inner) > 0 and isinstance(inner[0], dict) and "result" in inner[0]:
                        return inner[0]["result"]
                    return inner
            # Maybe it's a single row
            return [result]

        # If result is a string, try JSON parsing
        if isinstance(result, str):
            try:
                data = json.loads(result)
                return parse_result(data)  # Recurse with parsed data
            except (json.JSONDecodeError, TypeError):
                pass

        # If result has a .result attribute (object)
        if hasattr(result, 'result'):
            return parse_result(result.result)

        return []

    demographics = parse_result(demo_result)
    admission = parse_result(admission_result)
    diagnostics = parse_result(diagnostic_result)
    exams = parse_result(exam_result)
    labs = parse_result(lab_result)
    orders = parse_result(order_result)

    return {
        "demographics": demographics[0] if demographics else {},
        "admission": admission[0] if admission else {},
        "diagnostics": diagnostics,
        "exams": exams,
        "labs": labs,
        "orders": orders,
    }


def extract_trauma_type(data: dict) -> tuple:
    """Determine trauma severity based on diagnosis and clinical data.
    Returns (trauma_category, points).
    """
    text_fields = []
    adm = data.get("admission", {})
    for field in ["chief_complaints", "present_illness", "admission_diagnosis", "initial_diagnosis"]:
        if adm.get(field):
            text_fields.append(adm[field].lower())

    diagnostics = data.get("diagnostics", [])
    for diag in diagnostics:
        if diag.get("diagnosis_name"):
            text_fields.append(diag["diagnosis_name"].lower())

    exams = data.get("exams", [])
    for exam in exams:
        for field in ["exam_conclusion", "exam_findings", "clinic_diag_name"]:
            if exam.get(field):
                text_fields.append(exam[field].lower())

    combined_text = " ".join(text_fields)

    # High-risk trauma patterns
    high_risk_patterns = [
        r"tibial?\s+(shaft|diaphyseal?)\s+fracture",
        r"fracture\s+of\s+(the\s+)?shaft\s+of\s+tibia",
        r"tibial?\s+plateau\s+fracture",
        r"achilles\s+tendon\s+rupture",
        r"fibula.*tibia.*fracture",
        r"tibia.*fibula.*fracture",
    ]
    for pattern in high_risk_patterns:
        if re.search(pattern, combined_text):
            return ("High-risk trauma", 3)

    # Intermediate-risk trauma patterns
    intermediate_risk_patterns = [
        r"bi[ -]?malleolar",
        r"tri[ -]?malleolar",
        r"patellar\s+fracture",
        r"ankle\s+dislocation",
        r"lisfranc",
        r"severe\s+(knee|ankle)\s+sprain",
        r"grade\s+3\s+sprain",
    ]
    for pattern in intermediate_risk_patterns:
        if re.search(pattern, combined_text):
            return ("Intermediate-risk trauma", 2)

    # Low-risk trauma patterns
    low_risk_patterns = [
        r"single\s+malleolar",
        r"patellar\s+dislocation",
        r"tarsal\s+fracture",
        r"forefoot\s+fracture",
        r"metatarsal",
        r"sprain\s+(grade\s+[12])",
        r"muscle\s+injury",
    ]
    for pattern in low_risk_patterns:
        if re.search(pattern, combined_text):
            return ("Low-risk trauma", 1)

    return ("Low-risk trauma (default)", 1)


def extract_immobilization_type(data: dict) -> tuple:
    """Determine immobilization type from clinical data.
    Returns (immobilization_category, points).
    """
    text_fields = []

    # Check admission record
    adm = data.get("admission", {})
    for field in ["present_illness", "physical_examination", "chief_complaints",
                  "accessory_examination", "admission_diagnosis", "initial_diagnosis"]:
        if adm.get(field):
            text_fields.append(adm[field].lower())

    # Check order_inpatient for cast information
    orders = data.get("orders", [])
    for order in orders:
        for field in ["order_name", "procedure_name", "order_advice", "order_type"]:
            val = order.get(field)
            if val and isinstance(val, str):
                text_fields.append(val.lower())

    # Check examination reports for cast/immobilization mentions
    exams = data.get("exams", [])
    for exam in exams:
        for field in ["exam_conclusion", "exam_findings", "clinic_diag_name", "medical_history"]:
            if exam.get(field):
                text_fields.append(exam[field].lower())

    # Check diagnostic records
    diagnostics = data.get("diagnostics", [])
    for diag in diagnostics:
        if diag.get("diagnosis_name"):
            text_fields.append(diag["diagnosis_name"].lower())

    combined_text = " ".join(text_fields)

    if re.search(r"(upper[ -]?leg|long[ -]?leg)\s*cast", combined_text):
        return ("Upper-leg cast", 3)
    elif re.search(r"(lower[ -]?(leg|limb)|short[ -]?leg|below[ -]?knee)\s*cast", combined_text):
        return ("Lower-leg cast", 2)
    elif re.search(r"foot\s*cast|semi[ -]?rigid|below[ -]?ankle", combined_text):
        return ("Foot cast or semi-rigid without plantar support", 1)
    else:
        return ("Other cast or bracing with plantar support", 0)


def extract_age(data: dict) -> tuple:
    """Determine age and assign points. Returns (age, points)."""
    age = None
    exams = data.get("exams", [])
    for exam in exams:
        if exam.get("patient_age") and exam.get("patient_age_unit", "").lower() in ["years", "year", "y"]:
            age = int(exam["patient_age"])
            break

    if age is None:
        demo = data.get("demographics", {})
        birth_date = demo.get("birth_date")
        if birth_date:
            try:
                bd = datetime.strptime(str(birth_date), "%Y-%m-%d")
                age = (datetime.now() - bd).days // 365
            except (ValueError, TypeError):
                pass

    if age is None:
        return ("Unknown", 0)

    if age < 35:
        return (age, 0)
    elif 35 <= age < 55:
        return (age, 1)
    elif 55 <= age < 75:
        return (age, 2)
    else:
        return (age, 3)


def extract_sex(data: dict) -> tuple:
    """Determine sex and assign points. Returns (sex, points)."""
    sex = None
    demo = data.get("demographics", {})
    if demo.get("gender"):
        sex = demo["gender"]
    else:
        adm = data.get("admission", {})
        if adm.get("gender"):
            sex = adm["gender"]
        else:
            exams = data.get("exams", [])
            for exam in exams:
                if exam.get("gender"):
                    sex = exam["gender"]
                    break

    if sex and sex.lower() == "male":
        return ("Male", 1)
    else:
        return ("Female", 0)


def extract_bmi(data: dict) -> tuple:
    """Determine BMI and assign points. Returns (bmi, points)."""
    bmi = None

    # Check diagnostic records for BMI
    diagnostics = data.get("diagnostics", [])
    for diag in diagnostics:
        diag_name = diag.get("diagnosis_name", "")
        bmi_match = re.search(r"BMI\s+([\d.]+)", diag_name)
        if bmi_match:
            bmi = float(bmi_match.group(1))
            break

    # Check admission text for BMI
    if bmi is None:
        adm = data.get("admission", {})
        for field in ["personal_history", "admission_diagnosis", "present_illness", "physical_examination"]:
            text = adm.get(field, "")
            bmi_match = re.search(r"BMI\s+([\d.]+)\s*kg/m", text, re.IGNORECASE)
            if bmi_match:
                bmi = float(bmi_match.group(1))
                break

    if bmi is None:
        return ("Unknown", 0)

    if bmi < 25:
        return (bmi, 0)
    elif 25 <= bmi < 35:
        return (bmi, 1)
    else:
        return (bmi, 2)


def extract_family_vte_history(data: dict) -> tuple:
    """Check for family history of VTE in first-degree relatives."""
    adm = data.get("admission", {})
    family_history = (adm.get("family_history") or "").lower()

    denial_patterns = [r"no\s+(known\s+)?family\s+history", r"no\s+history\s+of\s+thrombosis",
                       r"denies\s+family\s+history"]
    for pattern in denial_patterns:
        if re.search(pattern, family_history):
            return ("No", 0)

    positive_patterns = [r"family\s+history\s+of\s+(vte|thrombosis|dvt|pe|clot)",
                         r"first[ -]degree\s+relative.*thrombosis"]
    for pattern in positive_patterns:
        if re.search(pattern, family_history):
            return ("Yes", 2)

    return ("No", 0)


def extract_personal_vte_thrombophilia(data: dict) -> tuple:
    """Check for personal history of VTE or known major thrombophilia."""
    adm = data.get("admission", {})
    pmh = (adm.get("past_medical_history") or "").lower()
    doc_content = (adm.get("present_illness") or "").lower()
    combined = pmh + " " + doc_content

    denial_patterns = [r"denies\s+(prior|previous|history\s+of)\s+vte",
                       r"no\s+(prior|previous|personal)\s+(history\s+of\s+)?vte",
                       r"no\s+known\s+thrombophilia"]
    for pattern in denial_patterns:
        if re.search(pattern, combined):
            return ("No", 0)

    positive_patterns = [r"(prior|previous|history\s+of)\s+(vte|dvt|pe|thrombosis|blood\s+clot)",
                         r"thrombophilia", r"factor\s+v\s+leiden", r"protein\s+[cs]\s+deficiency"]
    for pattern in positive_patterns:
        if re.search(pattern, combined):
            return ("Yes", 4)

    return ("No", 0)


def extract_hormonal_therapy(data: dict) -> tuple:
    """Check for current use of oral contraceptives or estrogenic hormone therapy."""
    adm = data.get("admission", {})
    combined = " ".join([
        (adm.get("past_medical_history") or "").lower(),
        (adm.get("personal_history") or "").lower(),
        (adm.get("present_illness") or "").lower(),
    ])

    # Check for denial/negation patterns first
    denial_patterns = [r"not\s+on\s+(estrogen|hormone|contraceptive)",
                       r"no\s+(estrogen|hormone|contraceptive)",
                       r"denies?\s+(estrogen|hormone|contraceptive|oac|oral\s+contraceptive)",
                       r"without\s+(estrogen|hormone|contraceptive)"]
    for pattern in denial_patterns:
        if re.search(pattern, combined):
            return ("No", 0)

    # Also check if patient is male - OCP/estrogen therapy is extremely unlikely
    sex = None
    demo = data.get("demographics", {})
    if demo.get("gender"):
        sex = demo["gender"]
    else:
        adm_gender = adm.get("gender")
        if adm_gender:
            sex = adm_gender
    if sex and sex.lower() == "male":
        # For male patients, only flag if explicitly stated as on estrogen/prostate hormone therapy
        explicit_male_patterns = [r"on\s+(estrogen|hormone\s+replacement)",
                                  r"taking\s+(estrogen|hormone\s+replacement)"]
        for pattern in explicit_male_patterns:
            if re.search(pattern, combined):
                return ("Yes", 4)
        return ("No", 0)

    positive_patterns = [r"oral\s+contraceptive", r"estrogen", r"hormone\s+replacement",
                         r"\bhrt\b", r"\boac\b", r"birth\s+control\s+pill"]
    for pattern in positive_patterns:
        if re.search(pattern, combined):
            return ("Yes", 4)

    return ("No", 0)


def extract_cancer(data: dict) -> tuple:
    """Check for cancer diagnosis within the past 5 years."""
    adm = data.get("admission", {})
    pmh = (adm.get("past_medical_history") or "").lower()

    if re.search(r"denies.*malignancy|no.*cancer|no.*malignancy", pmh):
        return ("No", 0)

    positive_patterns = [r"\bcancer\b", r"\bmalignancy\b", r"\bcarcinoma\b", r"\blymphoma\b",
                         r"\bleukemia\b", r"\btumor\b", r"\bneoplasm\b", r"\boncology\b"]
    for pattern in positive_patterns:
        if re.search(pattern, pmh):
            return ("Yes", 3)

    return ("No", 0)


def extract_pregnancy(data: dict) -> tuple:
    """Check for pregnancy or puerperium."""
    adm = data.get("admission", {})
    combined = " ".join([
        (adm.get("marital_obstetrical_history") or "").lower(),
        (adm.get("present_illness") or "").lower(),
    ])

    positive_patterns = [r"pregnan", r"puerperium", r"postpartum", r"gravid", r"parity"]
    for pattern in positive_patterns:
        if re.search(pattern, combined):
            return ("Yes", 3)

    return ("No", 0)


def extract_recent_immobilization(data: dict) -> tuple:
    """Check for other immobilization within the past 3 months."""
    adm = data.get("admission", {})
    pmh = (adm.get("past_medical_history") or "").lower()
    pi = (adm.get("present_illness") or "").lower()
    combined = pmh + " " + pi

    positive_patterns = [r"bedridden", r"paralysis", r"flight\s+>\s*6\s+hours",
                         r"recent\s+hospitali[sz]ation", r"recent\s+immobili[sz]ation"]
    for pattern in positive_patterns:
        if re.search(pattern, combined):
            return ("Yes", 2)

    return ("No", 0)


def extract_recent_surgery(data: dict) -> tuple:
    """Check for surgery within the past 3 months."""
    adm = data.get("admission", {})
    pmh = (adm.get("past_medical_history") or "").lower()
    pi = (adm.get("present_illness") or "").lower()
    ph = (adm.get("personal_history") or "").lower()
    combined = pmh + " " + pi + " " + ph

    # Check for denial/negation patterns first
    denial_patterns = [r"no\s+(recent\s+)?surgery", r"denies?\s+surgery",
                       r"without\s+surgery", r"not\s+had\s+surgery"]
    for pattern in denial_patterns:
        if re.search(pattern, combined):
            return ("No", 0)

    positive_patterns = [r"recent\s+surgery", r"surgery\s+within\s+(the\s+)?past",
                         r"post[- ]operative", r"s/p\s+",
                         r"orif", r"open\s+reduction", r"internal\s+fixation",
                         r"osteosynthesis", r"fracture\s+fixation",
                         r"fracture\s+(was\s+)?fixed",
                         r"fixed\s+(the\s+)?fracture",
                         r"surgically\s+fixed",
                         r"fixation\s+of\s+fracture"]
    for pattern in positive_patterns:
        match = re.search(pattern, combined)
        if match:
            # Verify the match is not in a negation context
            if not _is_in_denial_context(combined, match.start()):
                return ("Yes", 2)

    # Also check order_inpatient for surgery orders
    orders = data.get("orders", [])
    for order in orders:
        order_type = (order.get("order_type") or "").lower()
        order_name = (order.get("order_name") or "").lower()
        proc_name = (order.get("procedure_name") or "").lower()
        combined_order = order_type + " " + order_name + " " + proc_name
        if re.search(r"surgery|orif|open\s+reduction|internal\s+fixation|osteosynthesis|fracture\s+fixation", combined_order):
            return ("Yes", 2)

    return ("No", 0)


def _is_in_denial_context(text: str, match_start: int) -> bool:
    """Check if a regex match position falls within a denial/negation context."""
    prefix = text[:match_start].lower()
    sentence_start = max(prefix.rfind("."), prefix.rfind(";"), prefix.rfind("\n")) + 1
    sentence_prefix = prefix[sentence_start:].strip()
    negation_cues = [r"denies?\b", r"\bno\b", r"without\b", r"negative\s+for\b",
                     r"absence\s+of\b", r"not\s+known\b"]
    for cue in negation_cues:
        if re.search(cue, sentence_prefix):
            return True
    return False


def extract_comorbidity(data: dict) -> tuple:
    """Check for comorbidities: heart failure, rheumatoid arthritis, CKD, COPD, and/or IBD.
    Returns (has_comorbidity, points).

    No (0), Yes (+1)
    """
    comorbidity_patterns = [
        r"heart\s+failure", r"\bchf\b", r"congestive\s+heart",
        r"rheumatoid\s+arthritis", r"\bra\b",
        r"chronic\s+kidney\s+disease", r"\bckd\b",
        r"\bcopd\b", r"chronic\s+obstructive\s+pulmonary",
        r"inflammatory\s+bowel", r"\bibd\b",
        r"\bcrohn\b", r"ulcerative\s+colitis",
    ]

    # First check diagnostic records for active comorbidity diagnoses
    diag_names = []
    for diag in data.get("diagnostics", []):
        if diag.get("diagnosis_name"):
            diag_names.append(diag["diagnosis_name"].lower())
    diag_text = " ".join(diag_names)
    for pattern in comorbidity_patterns:
        if re.search(pattern, diag_text):
            return ("Yes", 1)

    # Check PMH with negation awareness
    adm = data.get("admission", {})
    pmh = (adm.get("past_medical_history") or "").lower()
    for pattern in comorbidity_patterns:
        match = re.search(pattern, pmh)
        if match:
            if not _is_in_denial_context(pmh, match.start()):
                return ("Yes", 1)

    return ("No", 0)


def extract_chronic_venous_insufficiency(data: dict) -> tuple:
    """Check for chronic venous insufficiency (varicose veins)."""
    adm = data.get("admission", {})
    pmh = (adm.get("past_medical_history") or "").lower()

    positive_patterns = [r"varicose", r"venous\s+insufficiency", r"chronic\s+venous"]
    for pattern in positive_patterns:
        if re.search(pattern, pmh):
            return ("Yes", 1)

    return ("No", 0)


def calculate_trip_cast_score(data: dict) -> dict:
    """Calculate the full TRiP(cast) Score from patient data."""
    components = {}

    # Trauma type
    trauma_cat, trauma_pts = extract_trauma_type(data)
    components["Trauma"] = {"value": trauma_cat, "points": trauma_pts}

    # Immobilization type
    immob_cat, immob_pts = extract_immobilization_type(data)
    components["Immobilization"] = {"value": immob_cat, "points": immob_pts}

    # Age
    age_val, age_pts = extract_age(data)
    components["Age"] = {"value": f"{age_val} years", "points": age_pts}

    # Sex
    sex_val, sex_pts = extract_sex(data)
    components["Sex"] = {"value": sex_val, "points": sex_pts}

    # BMI
    bmi_val, bmi_pts = extract_bmi(data)
    components["BMI"] = {"value": f"{bmi_val} kg/m\u00b2", "points": bmi_pts}

    # Family history of VTE
    fam_val, fam_pts = extract_family_vte_history(data)
    components["Family history of VTE (1st-degree)"] = {"value": fam_val, "points": fam_pts}

    # Personal history of VTE or thrombophilia
    pers_val, pers_pts = extract_personal_vte_thrombophilia(data)
    components["Personal history of VTE/thrombophilia"] = {"value": pers_val, "points": pers_pts}

    # Hormonal therapy
    horm_val, horm_pts = extract_hormonal_therapy(data)
    components["Oral contraceptives/estrogen therapy"] = {"value": horm_val, "points": horm_pts}

    # Cancer
    canc_val, canc_pts = extract_cancer(data)
    components["Cancer (past 5 years)"] = {"value": canc_val, "points": canc_pts}

    # Pregnancy
    preg_val, preg_pts = extract_pregnancy(data)
    components["Pregnancy/puerperium"] = {"value": preg_val, "points": preg_pts}

    # Recent immobilization
    rimob_val, rimob_pts = extract_recent_immobilization(data)
    components["Other immobilization (past 3 months)"] = {"value": rimob_val, "points": rimob_pts}

    # Recent surgery
    rsurg_val, rsurg_pts = extract_recent_surgery(data)
    components["Surgery (past 3 months)"] = {"value": rsurg_val, "points": rsurg_pts}

    # Comorbidity
    comor_val, comor_pts = extract_comorbidity(data)
    components["Comorbidity (HF, RA, CKD, COPD, IBD)"] = {"value": comor_val, "points": comor_pts}

    # Chronic venous insufficiency
    cvi_val, cvi_pts = extract_chronic_venous_insufficiency(data)
    components["Chronic venous insufficiency"] = {"value": cvi_val, "points": cvi_pts}

    # Total score
    total_score = sum(c["points"] for c in components.values())

    # Risk category
    if total_score >= 7:
        risk_category = "High risk"
        risk_description = "High 3-month risk of VTE (~2.7%). Anticoagulation therapy should be considered after risk-benefit discussion."
    else:
        risk_category = "Low risk"
        risk_description = "Low 3-month risk of VTE (~0.7%). Mechanical prophylaxis may be sufficient."

    return {
        "components": components,
        "total_score": total_score,
        "risk_category": risk_category,
        "risk_description": risk_description,
    }


def format_output(result: dict) -> str:
    """Format the calculation result for display."""
    lines = []
    lines.append("=" * 70)
    lines.append("TRiP(cast) Score - Thrombosis Risk Prediction Following Cast Immobilization")
    lines.append("=" * 70)
    lines.append("")

    lines.append("COMPONENT BREAKDOWN:")
    lines.append("-" * 50)
    for name, info in result["components"].items():
        lines.append(f"  {name}: {info['value']} \u2192 +{info['points']} points")
    lines.append("-" * 50)

    lines.append(f"  TOTAL TRiP(cast) SCORE: {result['total_score']} points")
    lines.append("")
    lines.append(f"  RISK CATEGORY: {result['risk_category']}")
    lines.append(f"  INTERPRETATION: {result['risk_description']}")
    lines.append("=" * 70)

    return "\n".join(lines)


async def main_async(patient_id: str):
    """Main async function."""
    data = await get_patient_data(patient_id)
    result = calculate_trip_cast_score(data)
    output = format_output(result)
    print(output)
    return result


def main():
    parser = argparse.ArgumentParser(
        description="TRiP(cast) Score Calculator - Thrombosis Risk Prediction Following Cast Immobilization"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()

    result = asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()