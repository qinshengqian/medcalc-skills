#!/usr/bin/env python3
"""
Geneva Risk Score for Venous Thromboembolism (VTE) Prophylaxis Calculator

Predicts need for VTE prophylaxis in admitted patients by assessing inpatient VTE risk.

Scoring System:
  2-point factors: Cardiac failure, Respiratory failure, Recent stroke (<3mo),
    Recent MI (<4wk), Acute infectious disease (incl. sepsis), Acute rheumatic disease,
    Active malignancy, Myeloproliferative syndrome, Nephrotic syndrome,
    Any prior VTE, Known hypercoagulable state
  1-point factors: Immobilization >=3 days (<30 min walking/day), Recent travel >6hr,
    Age >60, BMI >30, Chronic venous insufficiency, Pregnancy, Hormonal therapy,
    Dehydration

Risk Categories:
  Low risk: score < 3 (pharmacologic prophylaxis generally NOT indicated)
  High risk: score >= 3 (pharmacologic prophylaxis recommended after bleeding-risk assessment)
"""

import argparse
import asyncio
import json
import math
import os
import re
from datetime import datetime, date

from mymcp.manager import MCPManager


# ============================================================================
# Keyword lists for detecting Geneva Risk Score factors from clinical text
# Use specific multi-word phrases to reduce false positives.
# Short keywords that are common substrings are avoided.
# ============================================================================

TWO_POINT_KEYWORDS = {
    "cardiac_failure": [
        "heart failure", "cardiac failure", "congestive heart failure",
        "left ventricular failure", "right ventricular failure",
        "reduced ejection fraction", "diastolic heart failure",
        "systolic heart failure", "cardiomyopathy",
    ],
    "respiratory_failure": [
        "respiratory failure", "type 1 respiratory failure", "type 2 respiratory failure",
        "ventilator dependent", "respiratory insufficiency",
        "acute respiratory distress",
    ],
    "recent_stroke": [
        "cerebrovascular accident", "cerebral infarction",
        "ischemic stroke", "hemorrhagic stroke", "brain infarct",
        "recent stroke", "acute stroke",
    ],
    "recent_mi": [
        "myocardial infarction", "acute coronary syndrome",
        "heart attack", "coronary thrombosis",
        "recent mi", "acute mi",
    ],
    "acute_infection": [
        "sepsis", "septic", "bacteremia", "pneumonia",
        "urinary tract infection", "cellulitis", "abscess", "osteomyelitis",
        "endocarditis", "meningitis", "encephalitis", "cholangitis",
        "pyelonephritis", "acute infection", "fever of unknown origin",
        "infectious disease", "febrile illness", "febrile",
    ],
    "acute_rheumatic": [
        "rheumatic flare", "lupus flare", "systemic lupus flare",
        "vasculitis flare", "rheumatoid arthritis flare",
        "gout flare", "acute gout", "polymyalgia rheumatica",
        "inflammatory bowel disease flare", "ibd flare",
        "acute rheumatic",
    ],
    "active_malignancy": [
        "active malignancy", "active cancer", "current malignancy", "current cancer",
        "metastatic cancer", "metastatic carcinoma", "metastatic disease",
        "metastasis", "metastases", "advanced cancer", "advanced carcinoma",
        "receiving chemotherapy", "on chemotherapy", "receiving radiotherapy",
        "on radiotherapy", "receiving immunotherapy", "on immunotherapy",
        "diagnosed with cancer", "diagnosed with carcinoma", "diagnosed with lymphoma",
        "diagnosed with leukemia", "diagnosed with melanoma", "diagnosed with sarcoma",
        "malignant neoplasm",
    ],
    "myeloproliferative": [
        "myeloproliferative", "polycythemia vera", "essential thrombocythemia",
        "myelofibrosis", "chronic myeloid leukemia",
    ],
    "nephrotic": [
        "nephrotic syndrome", "nephrotic range proteinuria", "heavy proteinuria",
    ],
    "prior_vte": [
        "history of dvt", "history of deep vein thrombosis", "prior dvt",
        "previous dvt", "history of pe", "prior pe", "previous pe",
        "history of pulmonary embolism", "prior pulmonary embolism",
        "previous pulmonary embolism", "prior vte", "previous vte",
        "history of vte", "history of venous thromboembolism",
        "prior venous thromboembolism", "previous venous thromboembolism",
        "history of blood clot", "prior blood clot", "previous blood clot",
        "history of thrombosis", "recurrent dvt", "recurrent pe", "recurrent vte",
    ],
    "hypercoagulable": [
        "thrombophilia", "hypercoagulable state", "hypercoagulable condition",
        "factor v leiden", "prothrombin mutation", "prothrombin gene mutation",
        "protein c deficiency", "protein s deficiency", "antithrombin deficiency",
        "antiphospholipid syndrome", "lupus anticoagulant", "anticardiolipin antibody",
        "anti-beta-2 glycoprotein",
    ],
}

ONE_POINT_KEYWORDS = {
    "immobilization": [
        "immobilized", "immobilisation", "bed rest", "bedridden", "bed-bound",
        "non-ambulatory", "unable to ambulate", "lower-leg cast", "leg cast",
        "full leg cast", "plaster cast", "cast applied", "in a cast",
        "traction", "restricted mobility", "limited mobility", "reduced mobility",
        "reduced ambulation", "limited ambulation", "markedly reduced ambulation",
        "decreased mobility", "decreased ambulation", "impaired mobility",
        "chairfast", "chair-bound", "chair bound",
        "wheelchair-bound", "wheelchair bound",
        "paraplegia", "paraplegic", "quadriplegia", "quadriplegic",
        "paralysis", "paralyzed",
    ],
    "recent_travel": [
        "long travel", "long-haul flight", "prolonged travel",
        "extended travel", "recent flight", "recent travel",
    ],
    "chronic_venous_insufficiency": [
        "chronic venous insufficiency", "venous stasis", "venous ulcer",
        "varicose ulcer", "stasis dermatitis", "post-thrombotic syndrome",
        "chronic venous stasis",
    ],
    "pregnancy": [
        "currently pregnant", "pregnancy", "gravid", "gestation",
        "prenatal care", "antepartum", "postpartum",
    ],
    "hormonal_therapy": [
        "hormone replacement therapy", "oral contraceptive", "birth control pill",
        "estrogen therapy", "estrogen replacement", "on hormonal therapy",
        "on hormone therapy", "taking hormonal therapy", "taking hormone therapy",
        "taking contraceptives", "on contraceptives", "tamoxifen", "raloxifene",
    ],
    "dehydration": [
        "dehydration", "clinical dehydration", "mild dehydration", "moderate dehydration",
        "severe dehydration", "volume depletion", "hypovolemia",
        "clinically dehydrated", "dehydrated", "dry mucous membranes",
        "mucous membranes dry", "mucous membranes mildly dry",
    ],
}

NEGATION_PATTERNS = [
    r"\bno\b", r"\bnot\b", r"\bdenies\b", r"\bdenied\b", r"\bwithout\b",
    r"\babsence\s+of\b", r"\bnegative\s+for\b", r"\bno\s+known\b",
    r"\bno\s+history\s+of\b", r"\bnever\b", r"\bfree\s+of\b",
    r"\brule\s+out\b", r"\br/o\b", r"\bunlikely\b",
    r"\bnot\s+on\b", r"\bnot\s+currently\s+on\b",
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
    # Look back to the nearest clause boundary
    preceding_text = text_lower[:idx]
    last_boundary = max(
        preceding_text.rfind('.'),
        preceding_text.rfind(';'),
        preceding_text.rfind('\n'),
        preceding_text.rfind('!'),
    )
    # Only use text after the last clause boundary; fall back to 40-char window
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
    """Check if any keyword is present in any of the texts and not negated within that text.

    Each text is checked independently so that negation in one text does not
    bleed into another text (e.g., 'Not documented' in past_medical_history
    should not negate 'pneumonia' in present_illness).
    """
    for text in texts:
        text_lower = text.lower()
        for kw in keywords:
            if kw in text_lower and not is_negated(text, kw):
                return True
    return False



def parse_numeric(value: str) -> float:
    """Parse a numeric value from a string that may contain units (e.g., '72 kg', '170 cm')."""
    if not value:
        return 0.0
    # Extract the first numeric value from the string
    match = re.match(r"([\d.]+)", str(value).strip())
    if match:
        return float(match.group(1))
    return 0.0

def compute_bmi(weight_kg: float, height_cm: float) -> float:
    """Compute BMI from weight in kg and height in cm."""
    if height_cm <= 0 or weight_kg <= 0:
        return 0.0
    height_m = height_cm / 100.0
    return weight_kg / (height_m ** 2)


def calculate_geneva_score(
    age: int,
    bmi: float,
    cardiac_failure: bool = False,
    respiratory_failure: bool = False,
    recent_stroke: bool = False,
    recent_mi: bool = False,
    acute_infection: bool = False,
    acute_rheumatic: bool = False,
    active_malignancy: bool = False,
    myeloproliferative: bool = False,
    nephrotic: bool = False,
    prior_vte: bool = False,
    hypercoagulable: bool = False,
    immobilization: bool = False,
    recent_travel: bool = False,
    chronic_venous_insufficiency: bool = False,
    pregnancy: bool = False,
    hormonal_therapy: bool = False,
    dehydration: bool = False,
) -> dict:
    """
    Calculate the Geneva Risk Score for VTE Prophylaxis.

    Returns a dictionary with the total score, risk category, and individual factor scores.
    """
    factors = {
        "cardiac_failure": (2, cardiac_failure),
        "respiratory_failure": (2, respiratory_failure),
        "recent_stroke": (2, recent_stroke),
        "recent_mi": (2, recent_mi),
        "acute_infection": (2, acute_infection),
        "acute_rheumatic": (2, acute_rheumatic),
        "active_malignancy": (2, active_malignancy),
        "myeloproliferative": (2, myeloproliferative),
        "nephrotic": (2, nephrotic),
        "prior_vte": (2, prior_vte),
        "hypercoagulable": (2, hypercoagulable),
        "immobilization": (1, immobilization),
        "recent_travel": (1, recent_travel),
        "age_gt_60": (1, age > 60),
        "bmi_gt_30": (1, bmi > 30),
        "chronic_venous_insufficiency": (1, chronic_venous_insufficiency),
        "pregnancy": (1, pregnancy),
        "hormonal_therapy": (1, hormonal_therapy),
        "dehydration": (1, dehydration),
    }

    score = 0
    factor_details = []
    for factor_name, (points, present) in factors.items():
        if present:
            score += points
        factor_details.append({
            "factor": factor_name,
            "points": points if present else 0,
            "present": present,
        })

    risk_category = "High risk" if score >= 3 else "Low risk"
    vte_risk = "~3.5%" if score >= 3 else "~0.6%"
    recommendation = (
        "Initiate pharmacologic prophylaxis per local protocol (e.g., LMWH/UFH) after bleeding-risk assessment. "
        "Emphasize early mobilization and use mechanical methods when pharmacologic agents are contraindicated or insufficient."
        if score >= 3
        else "Routine pharmacologic thromboprophylaxis is generally not indicated. "
        "Prioritize early mobilization and reassess if clinical status changes."
    )

    return {
        "score": score,
        "risk_category": risk_category,
        "vte_risk": vte_risk,
        "recommendation": recommendation,
        "factors": factor_details,
    }


def parse_sql_result(sql_result) -> dict:
    """
    Parse the SQL result from manager.execute into a structured dictionary.
    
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


async def main(patient_id: str):
    """
    Main function to query EHR data and calculate Geneva Risk Score.
    """
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # ------------------------------------------------------------------
    # Step 1: Query all relevant EHR data for this patient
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

    # Parse the SQL result using the dedicated parser
    row = parse_sql_result(sql_result)

    if not row:
        print(f"No data found for patient_id: {patient_id}")
        await manager.cleanup()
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
    # Step 2: Extract demographic and vitals data
    # ------------------------------------------------------------------

    # Age
    age = 0
    if visits and visits[0].get("patient_age"):
        age = int(visits[0]["patient_age"])
    elif exams and exams[0].get("patient_age"):
        age = int(exams[0]["patient_age"])

    # Height and weight (from vitals or anesthesia record)
    weight_kg = 0.0
    height_cm = 0.0

    for v in (vitals or []):
        try:
            w = parse_numeric(v.get("weight", ""))
            if w and w > 0:
                weight_kg = w
        except (ValueError, TypeError):
            pass
        try:
            h = parse_numeric(v.get("height", ""))
            if h and h > 0:
                height_cm = h
        except (ValueError, TypeError):
            pass

    for a in (anesthesia or []):
        try:
            w = parse_numeric(a.get("weight", ""))
            if w and w > 0:
                weight_kg = w
        except (ValueError, TypeError):
            pass
        try:
            h = parse_numeric(a.get("height", ""))
            if h and h > 0:
                height_cm = h
        except (ValueError, TypeError):
            pass

    # Compute BMI
    bmi = compute_bmi(weight_kg, height_cm)

    # Gender
    gender = patient.get("gender", "").lower()
    if not gender and visits:
        gender = visits[0].get("gender", "").lower()

    # ------------------------------------------------------------------
    # Step 3: Combine all clinical text for keyword searching
    # ------------------------------------------------------------------

    clinical_texts = []

    for adm in (admissions or []):
        for field in ["past_medical_history", "present_illness", "admission_diagnosis",
                      "initial_diagnosis", "modified_diagnosis", "supplementary_diagnosis",
                      "physical_examination", "accessory_examination", "chief_complaints",
                      "document_content", "personal_history"]:
            if adm.get(field):
                clinical_texts.append(str(adm[field]))

    for diag in (diagnoses or []):
        if diag.get("diagnosis_name"):
            clinical_texts.append(str(diag["diagnosis_name"]))

    for exam in (exams or []):
        for field in ["medical_history", "clinic_diag_name", "exam_conclusion",
                      "exam_findings", "intact_exam_report", "summary_note"]:
            if exam.get(field):
                clinical_texts.append(str(exam[field]))

    for order in (orders or []):
        if order.get("order_advice"):
            clinical_texts.append(str(order["order_advice"]))

    combined_text = " ".join(clinical_texts)

    # ------------------------------------------------------------------
    # Step 4: Evaluate each Geneva Risk Score factor
    # ------------------------------------------------------------------

    two_point_results = {}
    for factor_name, keywords in TWO_POINT_KEYWORDS.items():
        two_point_results[factor_name] = check_factor_present_in_texts(clinical_texts, keywords)

    one_point_results = {}
    for factor_name, keywords in ONE_POINT_KEYWORDS.items():
        one_point_results[factor_name] = check_factor_present_in_texts(clinical_texts, keywords)

    # ------------------------------------------------------------------
    # Step 5: Override with explicit data when available
    # ------------------------------------------------------------------

    # Immobilization: if patient has a cast, fracture with cast, or explicitly immobilized
    has_cast_or_fracture_immobilization = False

    for order in (orders or []):
        order_name = (order.get("order_name") or "").lower()
        if "cast" in order_name or "immobiliz" in order_name or "brace" in order_name:
            has_cast_or_fracture_immobilization = True

    if any(any(kw in t.lower() for kw in ["cast", "immobilized", "immobilisation"]) for t in clinical_texts):
        has_cast_or_fracture_immobilization = True

    if has_cast_or_fracture_immobilization:
        one_point_results["immobilization"] = True

    # Pregnancy: male patients cannot be pregnant
    if gender == "male":
        one_point_results["pregnancy"] = False

    # ------------------------------------------------------------------
    # Step 6: Calculate the Geneva Risk Score
    # ------------------------------------------------------------------

    result = calculate_geneva_score(
        age=age,
        bmi=bmi,
        cardiac_failure=two_point_results.get("cardiac_failure", False),
        respiratory_failure=two_point_results.get("respiratory_failure", False),
        recent_stroke=two_point_results.get("recent_stroke", False),
        recent_mi=two_point_results.get("recent_mi", False),
        acute_infection=two_point_results.get("acute_infection", False),
        acute_rheumatic=two_point_results.get("acute_rheumatic", False),
        active_malignancy=two_point_results.get("active_malignancy", False),
        myeloproliferative=two_point_results.get("myeloproliferative", False),
        nephrotic=two_point_results.get("nephrotic", False),
        prior_vte=two_point_results.get("prior_vte", False),
        hypercoagulable=two_point_results.get("hypercoagulable", False),
        immobilization=one_point_results.get("immobilization", False),
        recent_travel=one_point_results.get("recent_travel", False),
        chronic_venous_insufficiency=one_point_results.get("chronic_venous_insufficiency", False),
        pregnancy=one_point_results.get("pregnancy", False),
        hormonal_therapy=one_point_results.get("hormonal_therapy", False),
        dehydration=one_point_results.get("dehydration", False),
    )

    # ------------------------------------------------------------------
    # Step 7: Output results
    # ------------------------------------------------------------------

    print("=" * 70)
    print("GENEVA RISK SCORE FOR VTE PROPHYLAXIS")
    print("=" * 70)
    print(f"Patient ID: {patient_id}")
    print(f"Age: {age} years")
    print(f"BMI: {bmi:.1f} kg/m2 (Weight: {weight_kg} kg, Height: {height_cm} cm)")
    print(f"Gender: {gender.capitalize()}")
    print("-" * 70)
    print("RISK FACTORS:")
    for f in result["factors"]:
        if f["present"]:
            print(f"  [+] {f['factor']}: +{f['points']} point(s)")
        else:
            print(f"  [-] {f['factor']}: +0 points")
    print("-" * 70)
    print(f"TOTAL SCORE: {result['score']}")
    print(f"RISK CATEGORY: {result['risk_category']}")
    print(f"ESTIMATED VTE RISK: {result['vte_risk']}")
    print(f"RECOMMENDATION: {result['recommendation']}")
    print("=" * 70)

    output = {
        "patient_id": patient_id,
        "age": age,
        "bmi": round(bmi, 1),
        "gender": gender,
        "geneva_score": result["score"],
        "risk_category": result["risk_category"],
        "vte_risk": result["vte_risk"],
        "recommendation": result["recommendation"],
        "positive_factors": [f["factor"] for f in result["factors"] if f["present"]],
    }
    print("\nJSON_OUTPUT:")
    print(json.dumps(output, indent=2))

    await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Geneva Risk Score for VTE Prophylaxis"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The patient ID to calculate the score for"
    )
    args = parser.parse_args()
    asyncio.run(main(args.patient_id))
