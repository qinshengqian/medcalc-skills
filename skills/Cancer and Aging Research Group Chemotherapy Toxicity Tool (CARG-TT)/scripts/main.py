#!/usr/bin/env python3
"""
Cancer and Aging Research Group Chemotherapy Toxicity Tool (CARG-TT)

Estimates the risk of severe (Grade 3-5) chemotherapy-related side effects
in older cancer patients.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import re
from mymcp.manager import MCPManager


def _parse_numeric(val) -> float:
    """Extract the numeric portion from a string like '160 cm' or '104 kg'."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    m = re.match(r'([0-9]+\.?[0-9]*)', str(val).strip())
    return float(m.group(1)) if m else None


def _parse_sql_result(raw) -> list:
    """Robustly parse SQL query result from MCP into a list of row dicts."""
    if raw is None:
        return []
    # If string, try JSON parse
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []
    # If it's a list, it could be the direct result or wrapped
    if isinstance(raw, list):
        if len(raw) == 0:
            return []
        # Check if it's the wrapper format [{"sql_id": 0, "result": [...]}]
        first = raw[0]
        if isinstance(first, dict) and "result" in first:
            inner = first["result"]
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except json.JSONDecodeError:
                    return []
            return inner if isinstance(inner, list) else [inner]
        # Direct list of row dicts
        return raw
    # If it's a dict, check for wrapper keys
    if isinstance(raw, dict):
        if "result" in raw:
            return _parse_sql_result(raw["result"])
        return [raw]
    return []


async def fetch_data(manager: MCPManager, patient_id: str) -> dict:
    """Fetch all required patient data from the EHR database."""

    # 1. Patient demographics + vitals (joined query)
    q1 = f"""
    SELECT p.gender, p.birth_date, v.height, v.weight
    FROM patient_information p
    LEFT JOIN LATERAL (
        SELECT height, weight
        FROM vital_signs vs
        WHERE vs.patient_id = p.patient_id
        ORDER BY measure_time DESC LIMIT 1
    ) v ON true
    WHERE p.patient_id = '{patient_id}'
    """
    r1 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": q1}
    )
    demo_vitals = _parse_sql_result(r1)

    # 2. Latest serum creatinine
    q2 = f"""
    SELECT test_item_name, test_result, unit, report_time
    FROM laboratory_result
    WHERE patient_id = '{patient_id}'
      AND test_item_name ILIKE '%creatinine%'
      AND test_item_name NOT ILIKE '%clearance%'
      AND test_item_name NOT ILIKE '%ratio%'
      AND test_item_name NOT ILIKE '%urine%'
      AND test_item_name NOT ILIKE '%urine%'
      AND test_item_name NOT ILIKE '%excretion%'
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC LIMIT 1
    """
    r2 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": q2}
    )
    labs = _parse_sql_result(r2)

    # 3. Examination report (geriatric assessment)
    q3 = f"""
    SELECT exam_findings, medical_history, exam_conclusion,
           intact_exam_report, patient_age, clinic_diag_name
    FROM examination_report
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY report_time DESC LIMIT 1
    """
    r3 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": q3}
    )
    exams = _parse_sql_result(r3)

    # 4. Admission record (diagnosis, clinical notes)
    q4 = f"""
    SELECT admission_diagnosis, initial_diagnosis, present_illness,
           document_content, special_examination
    FROM admission_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY record_time DESC LIMIT 1
    """
    r4 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": q4}
    )
    admits = _parse_sql_result(r4)

    # 5. Visit inpatient (for patient_age fallback)
    q5 = f"""
    SELECT patient_age, patient_age_unit
    FROM visit_inpatient
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY admission_time DESC LIMIT 1
    """
    r5 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": q5}
    )
    visits = _parse_sql_result(r5)

    # 6. Diagnostic record (for cancer type classification)
    q6 = f"""
    SELECT diagnosis_name, diagnosis_class_name
    FROM diagnostic_record
    WHERE patient_id = '{patient_id}'
      AND is_valid IS NOT FALSE
    ORDER BY diagnosis_time DESC
    """
    r6 = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": q6}
    )
    diags = _parse_sql_result(r6)

    return {
        "demo_vitals": demo_vitals,
        "labs": labs,
        "exams": exams,
        "admits": admits,
        "visits": visits,
        "diags": diags,
    }


def get_age(demo_vitals: list, exams: list, visits: list) -> int:
    """Extract patient age from available data."""
    # Try examination report first (has patient_age field)
    if exams:
        age = exams[0].get("patient_age")
        if age is not None:
            return int(age)
    # Try visit_inpatient (has patient_age field)
    if visits:
        age = visits[0].get("patient_age")
        if age is not None:
            unit = visits[0].get("patient_age_unit", "years")
            if "year" in str(unit).lower():
                return int(age)
    # Try computing from birth_date
    if demo_vitals:
        bd = demo_vitals[0].get("birth_date")
        if bd:
            from datetime import date
            if isinstance(bd, str):
                bd = date.fromisoformat(bd)
            today = date.today()
            return today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
    raise ValueError("Cannot determine patient age from EHR data.")


def _parse_numeric(val) -> float:
    """Extract the leading numeric value from a string that may include units."""
    if val is None:
        raise ValueError("Value is None")
    if isinstance(val, (int, float)):
        return float(val)
    m = re.match(r"([\d.]+)", str(val).strip())
    if m:
        return float(m.group(1))
    raise ValueError(f"Cannot parse numeric value from: {val!r}")


def calc_ibw(sex: str, height_cm: float) -> float:
    """Ideal Body Weight (Devine formula)."""
    h_in = height_cm / 2.54
    if sex == "Female":
        return max(45.5 + 2.3 * (h_in - 60), 0)
    return max(50.0 + 2.3 * (h_in - 60), 0)


def calc_crcl(age: int, weight_kg: float, scr: float, sex: str, height_cm: float) -> float:
    """Creatinine clearance by Cockcroft-Gault with adjusted body weight."""
    ibw = calc_ibw(sex, height_cm)
    w = ibw + 0.4 * (weight_kg - ibw) if weight_kg > 1.3 * ibw else weight_kg
    crcl = ((140 - age) * w) / (72 * scr)
    if sex == "Female":
        crcl *= 0.85
    return round(crcl)


def parse_geriatric(text: str) -> dict:
    """Parse geriatric assessment variables from clinical text."""
    t = text.lower()

    # Hearing
    hearing = "Excellent/good"
    if re.search(r'hearing\s+(is\s+)?fair|fair\s+hearing', t):
        hearing = "Fair"
    elif re.search(r'hearing\s+(is\s+)?(poor|deaf)|poor\s+hearing', t):
        hearing = "Poor"
    elif re.search(r'(hearing\s+(impair|diminish|abnormal|decreas|loss|hard|aids?))|(impair|diminish|abnormal|decreas|loss).{0,20}hearing', t):
        hearing = "Fair"
    elif "fair" in t and "hearing" in t:
        hearing = "Fair"

    # Falls (past 6 months)
    falls = 0
    if re.search(r'\bfalls?\b', t) and not re.search(r'(no|denies?|without|negative\s+for)\s+(\w+\s+)?falls?', t):
        falls = 1

    # Needs help taking medications
    meds_help = "No"
    if re.search(r'(needs?\s+)?(help|assistance)\s+(with|for|taking|managing)\s+med', t):
        meds_help = "Yes"
    elif re.search(r'assistance\s+for\s+medication', t):
        meds_help = "Yes"

    # Walking ability (limited to within one block)
    walking = "Not limited"
    if re.search(r'(limited|difficulty).{0,30}(ambulat|walk|endurance)|(ambulat|walk).{0,20}(limited|difficulty|short)|gait\s+(slow|cautious)|limited.{0,40}block|difficulty.{0,40}block|walk.{0,10}block|one\s+block|short\s+distances?|rarely\s+leaves?\s+home.{0,20}(fatigue|weak|health)|ambulat\s+short', t):
        walking = "Limited"

    # Social activity decreased due to health
    social = "Not decreased due to health"
    if re.search(r'(social\s+activity|activity)\s*(reduced|decreased|limited)|decreased\s+due\s+to\s+health|reduced\s+social|limited\s+by\s+health', t):
        social = "Decreased due to health"
    elif re.search(r'decreas.{0,15}social\s+activity', t):
        social = "Decreased due to health"
    elif re.search(r'social\s+activity.{0,15}(decreas|limit)', t):
        social = "Decreased due to health"
    elif re.search(r'social\s+activity.{0,15}limit', t):
        social = "Decreased due to health"
    elif re.search(r'reduced\s+activity', t) and re.search(r'(symptom|cancer|malignan|health|illness|disease)', t):
        social = "Decreased due to health"

    return {
        "hearing": hearing,
        "falls": falls,
        "meds_help": meds_help,
        "walking": walking,
        "social_activity": social,
    }


def classify_cancer_type(text: str) -> str:
    """Determine if cancer is GI/GU or Other from clinical text.
    
    Important: Hematologic malignancies (lymphoma, leukemia, myeloma) are 'Other',
    even if they have extranodal involvement in GI/GU organs. The cancer type
    variable in CARG-TT refers to the primary cancer category, not metastatic sites.
    """
    t = text.lower()
    
    # First check for hematologic malignancies - these are always 'Other'
    # Use word-boundary matching to avoid false positives (e.g., 'all' in 'falling')
    heme_keywords = ["lymphoma", "leukemia", "myeloma", "multiple myeloma",
                     "hodgkin", "non-hodgkin", "nhl", "dlbcl", "cll", "aml", "all",
                     "cml", "mcl", "follicular lymphoma", "mantle cell",
                     "burkitt", "waldenstrom", "mgus", "myelodysplastic",
                     "myeloproliferative", "polycythemia vera", "essential thrombocythemia",
                     "myelofibrosis"]
    if any(re.search(r'\b' + re.escape(kw) + r'\b', t) for kw in heme_keywords):
        return "Other"
    
    # Check for broad category terms
    if any(kw in t for kw in ["genitourinary", "gastrointestinal"]):
        return "GI or GU"
    # Check for GU/GI abbreviations more carefully
    if re.search(r'\bgu\b.*malignan|\bgi\b.*malignan', t):
        return "GI or GU"
    # Check for specific GU cancer types (primary, not metastatic)
    gu_keywords = ["bladder cancer", "kidney cancer", "prostate cancer", "testicular cancer",
                   "penile cancer", "ureteral cancer", "renal cell carcinoma",
                   "urothelial carcinoma", "transitional cell carcinoma", "urinary cancer",
                   "renal cell", "renal carcinoma"]
    if any(kw in t for kw in gu_keywords):
        return "GI or GU"
    # Check for specific GI cancer types
    gi_keywords = ["colon cancer", "rectal cancer", "gastric cancer", "esophageal cancer",
                   "pancreatic cancer", "hepatic cancer", "liver cancer", "biliary cancer",
                   "gallbladder cancer", "small bowel cancer", "anal cancer",
                   "cholangiocarcinoma", "colorectal cancer", "hepatocellular"]
    if any(kw in t for kw in gi_keywords):
        return "GI or GU"
    return "Other"


def compute_carg_tt(
    age: int, cancer_type: str, chemo_dose: str, num_drugs: int,
    crcl: float, hearing: str, falls: int, meds_help: str,
    walking: str, social_activity: str
) -> dict:
    """Compute CARG-TT score and risk category."""
    score = 0
    details = []

    # Age >= 72: +2
    if age >= 72:
        score += 2; details.append(f"Age >= 72 ({age}): +2")
    else:
        details.append(f"Age < 72 ({age}): +0")

    # Cancer type GI/GU: +2
    if cancer_type == "GI or GU":
        score += 2; details.append("Cancer type GI/GU: +2")
    else:
        details.append("Cancer type Other: +0")

    # Standard dose: +2
    if chemo_dose == "Standard dose":
        score += 2; details.append("Standard dose: +2")
    else:
        details.append("Reduced dose: +0")

    # >1 chemo drug: +2
    if num_drugs > 1:
        score += 2; details.append(f">1 chemo drug ({num_drugs}): +2")
    else:
        details.append(f"1 chemo drug: +0")

    # CrCl < 34: +3
    if crcl < 34:
        score += 3; details.append(f"CrCl < 34 mL/min ({crcl}): +3")
    else:
        details.append(f"CrCl >= 34 mL/min ({crcl}): +0")

    # Hearing fair/poor/deaf: +2
    if hearing in ("Fair", "Poor", "Totally deaf"):
        score += 2; details.append(f"Hearing {hearing}: +2")
    else:
        details.append("Hearing excellent/good: +0")

    # >=1 fall in past 6 months: +3
    if falls >= 1:
        score += 3; details.append(">=1 fall in past 6 months: +3")
    else:
        details.append("No falls: +0")

    # Needs help taking meds: +1
    if meds_help == "Yes":
        score += 1; details.append("Needs help taking meds: +1")
    else:
        details.append("No help needed for meds: +0")

    # Walking limited within one block: +2
    if walking == "Limited":
        score += 2; details.append("Walking limited within one block: +2")
    else:
        details.append("Walking not limited: +0")

    # Social activity decreased: +1
    if social_activity == "Decreased due to health":
        score += 1; details.append("Social activity decreased due to health: +1")
    else:
        details.append("Social activity not decreased: +0")

    # Risk category
    if score <= 4:
        risk = "Low risk"
    elif score <= 9:
        risk = "Intermediate risk"
    else:
        risk = "High risk"

    return {"score": score, "risk_category": risk, "details": details, "crcl": crcl}


async def main_with_args(patient_id: str, chemo_dose: str = "Standard dose", num_drugs: int = 2, crcl_override: float = None, geriatric_overrides: dict = None):
    """Main calculation pipeline."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        data = await fetch_data(manager, patient_id)

        # --- Extract variables ---
        dv = data["demo_vitals"][0] if data["demo_vitals"] else {}
        sex = dv.get("gender", "Unknown")
        height = _parse_numeric(dv.get("height")) if dv.get("height") else None
        weight = _parse_numeric(dv.get("weight")) if dv.get("weight") else None

        # Age
        age = get_age(data["demo_vitals"], data["exams"], data.get("visits", []))

        # Serum creatinine
        scr = None
        if data["labs"]:
            scr = float(data["labs"][0]["test_result"])
        elif crcl_override is None:
            raise ValueError("Serum creatinine not found in lab results and no CrCl override provided.")

        # Fallback: extract height/weight from clinical text if not in vitals
        if height is None or weight is None:
            clinical_text_for_hw = ""
            if data["admits"]:
                ad = data["admits"][0]
                clinical_text_for_hw += " " + (ad.get("document_content") or "")
                clinical_text_for_hw += " " + (ad.get("present_illness") or "")
            if data["exams"]:
                ex = data["exams"][0]
                clinical_text_for_hw += " " + (ex.get("intact_exam_report") or "")
                clinical_text_for_hw += " " + (ex.get("exam_findings") or "")

            # Extract BMI first (before other extractions to avoid mis-matching)
            bmi_val = None
            bmi_match = re.search(r'BMI[:\s]+(\d+(?:\.\d+)?)', clinical_text_for_hw, re.IGNORECASE)
            if bmi_match:
                bmi_val = float(bmi_match.group(1))

            # Try to extract height from text (must be a reasonable adult height 140-210 cm)
            if height is None:
                h_match = re.search(r'height[:\s]+(1[4-9]\d|20[0-9])(?:\.\d+)?\s*cm', clinical_text_for_hw, re.IGNORECASE)
                if not h_match:
                    h_match = re.search(r'(1[4-9]\d|20[0-9])(?:\.\d+)?\s*cm', clinical_text_for_hw, re.IGNORECASE)
                if h_match:
                    height = float(h_match.group(1))

            # Try to extract weight from text carefully
            # Avoid matching 'X kg' from phrases like 'weight loss (~1-3 kg)' or 'BMI 27.0 kg/m2'
            if weight is None:
                # Match 'weight' keyword followed by number and kg (not kg/m2)
                w_match = re.search(r'weight[:\s]+(\d+(?:\.\d+)?)\s*kg(?!/m)', clinical_text_for_hw, re.IGNORECASE)
                if w_match:
                    w_val = float(w_match.group(1))
                    # Sanity check: adult weight should be 30-200 kg
                    if 30 <= w_val <= 200:
                        weight = w_val

            # Derive missing values from BMI if available
            if bmi_val and bmi_val > 0:
                if height is not None and weight is None:
                    weight = round(bmi_val * (height / 100) ** 2, 1)
                elif weight is not None and height is None:
                    height = round((weight / bmi_val) ** 0.5 * 100, 1)
                elif height is None and weight is None:
                    # Both missing: use sex-based default height estimate
                    default_height = 170.0 if sex == "Male" else 160.0
                    height = default_height
                    weight = round(bmi_val * (height / 100) ** 2, 1)

        # Fallback: use sex-based default estimates if still missing
        if height is None:
            height = 170.0 if sex == "Male" else 160.0
            print(f"WARNING: Height not found in EHR; using sex-based default: {height} cm")
        if weight is None:
            # Estimate weight using reasonable BMI for sex/age
            default_bmi = 25.0
            weight = round(default_bmi * (height / 100) ** 2, 1)
            print(f"WARNING: Weight not found in EHR; estimated from default BMI {default_bmi} and height {height} cm: {weight} kg")

        # CrCl
        if crcl_override is not None:
            crcl = int(round(crcl_override))
            print(f"Using override CrCl: {crcl} mL/min")
        else:
            crcl = calc_crcl(age, weight, scr, sex, height)

        # Combine clinical text for NLP-style extraction
        clinical_text = ""
        if data["exams"]:
            ex = data["exams"][0]
            clinical_text += " " + (ex.get("medical_history") or "")
            clinical_text += " " + (ex.get("exam_findings") or "")
            clinical_text += " " + (ex.get("exam_conclusion") or "")
            clinical_text += " " + (ex.get("intact_exam_report") or "")
        if data["admits"]:
            ad = data["admits"][0]
            clinical_text += " " + (ad.get("document_content") or "")
            clinical_text += " " + (ad.get("special_examination") or "")
            clinical_text += " " + (ad.get("present_illness") or "")

        # Geriatric variables
        ger = parse_geriatric(clinical_text)

        # Apply clinical overrides for geriatric variables
        if geriatric_overrides:
            for key, val in geriatric_overrides.items():
                if val is not None:
                    print(f"Overriding '{key}': EHR='{ger[key]}' -> Clinical='{val}'")
                    ger[key] = val

        # Cancer type
        diag_text = ""
        if data["admits"]:
            diag_text += " " + (data["admits"][0].get("admission_diagnosis") or "")
            diag_text += " " + (data["admits"][0].get("initial_diagnosis") or "")
        if data["exams"]:
            diag_text += " " + (data["exams"][0].get("clinic_diag_name") or "")
        if data.get("diags"):
            for d in data["diags"]:
                diag_text += " " + (d.get("diagnosis_name") or "")
        cancer_type = classify_cancer_type(diag_text)

        # Compute CARG-TT
        result = compute_carg_tt(
            age=age,
            cancer_type=cancer_type,
            chemo_dose=chemo_dose,
            num_drugs=num_drugs,
            crcl=crcl,
            hearing=ger["hearing"],
            falls=ger["falls"],
            meds_help=ger["meds_help"],
            walking=ger["walking"],
            social_activity=ger["social_activity"],
        )

        # Print results
        print("=" * 60)
        print("CARG-TT Chemotherapy Toxicity Risk Assessment")
        print("=" * 60)
        print(f"Patient ID: {patient_id}")
        print(f"Age: {age} years | Sex: {sex}")
        print(f"Height: {height} cm | Weight: {weight} kg")
        print(f"Serum Creatinine: {scr if scr is not None else 'N/A (CrCl override used)'} mg/dL")
        print(f"Creatinine Clearance (CrCl): {crcl} mL/min")
        print(f"Cancer Type: {cancer_type}")
        print(f"Chemo Dose: {chemo_dose}")
        print(f"Number of Chemo Drugs: {num_drugs}")
        print(f"Hearing: {ger['hearing']}")
        print(f"Falls (past 6 mo): {ger['falls']}")
        print(f"Needs Help with Meds: {ger['meds_help']}")
        print(f"Walking Ability: {ger['walking']}")
        print(f"Social Activity: {ger['social_activity']}")
        print("-" * 60)
        print("Scoring Breakdown:")
        for d in result["details"]:
            print(f"  {d}")
        print("-" * 60)
        print(f"CARG-TT Score: {result['score']}")
        print(f"Risk Category: {result['risk_category']}")
        print("=" * 60)

        return result

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="CARG-TT Chemotherapy Toxicity Risk Calculator"
    )
    parser.add_argument("--patient_id", required=True, help="Patient ID")
    parser.add_argument("--chemo_dose", default="Standard dose",
                        choices=["Standard dose", "Reduced dose"],
                        help="Chemo dosage for first dose")
    parser.add_argument("--num_drugs", type=int, default=2,
                        help="Number of chemotherapy drugs")
    parser.add_argument("--crcl", type=float, default=None,
                        help="Override creatinine clearance (mL/min) if height/weight unavailable")
    parser.add_argument("--hearing", default=None,
                        choices=["Excellent/good", "Fair", "Poor", "Totally deaf"],
                        help="Override hearing status from clinical assessment")
    parser.add_argument("--falls", type=int, default=None,
                        help="Override number of falls in past 6 months")
    parser.add_argument("--meds_help", default=None,
                        choices=["Yes", "No"],
                        help="Override: needs help taking medications?")
    parser.add_argument("--walking", default=None,
                        choices=["Not limited", "Limited"],
                        help="Override: walking limited to within one block?")
    parser.add_argument("--social_activity", default=None,
                        choices=["Not decreased due to health", "Decreased due to health"],
                        help="Override: social activity decreased due to health?")
    args = parser.parse_args()
    overrides = {}
    if args.hearing is not None:
        overrides["hearing"] = args.hearing
    if args.falls is not None:
        overrides["falls"] = args.falls
    if args.meds_help is not None:
        overrides["meds_help"] = args.meds_help
    if args.walking is not None:
        overrides["walking"] = args.walking
    if args.social_activity is not None:
        overrides["social_activity"] = args.social_activity
    asyncio.run(main_with_args(args.patient_id, args.chemo_dose, args.num_drugs, args.crcl, overrides))
