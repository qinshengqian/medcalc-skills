#!/usr/bin/env python3
"""
Chronic Kidney Disease Management: BC Guidelines

Primary care management of CKD based on BC Guidelines.
Provides monitoring frequency, BP targets, renoprotective therapy recommendations,
and referral indications based on patient-specific factors.
"""

import argparse
import asyncio
import json
import os
import sys
from mymcp.manager import MCPManager


async def execute_sql(manager, query):
    """Execute SQL query and return parsed results."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": query}
    )
    if isinstance(result, str):
        parsed = json.loads(result)
    else:
        parsed = result
    # Result format: [{"sql_id": 0, "result": [...rows...]}]
    if isinstance(parsed, list) and len(parsed) > 0:
        row_data = parsed[0]
        if isinstance(row_data, dict) and "result" in row_data:
            return row_data["result"]
    return parsed


async def get_patient_data(patient_id: str) -> dict:
    """Fetch patient data from EHR database."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Get patient demographics
        demo_rows = await execute_sql(manager, f"""
            SELECT p.gender, v.patient_age
            FROM patient_information p
            LEFT JOIN visit_inpatient v ON p.patient_id = v.patient_id
            WHERE p.patient_id = '{patient_id}'
            LIMIT 1
        """)

        # Get eGFR and UACR from labs
        lab_rows = await execute_sql(manager, f"""
            SELECT test_item_name, test_result, unit
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            AND (test_item_name ILIKE '%eGFR%' OR test_item_name ILIKE '%Albumin/Creatinine Ratio%' OR test_item_name ILIKE '%ACR%' OR test_item_name ILIKE '%UACR%')
            ORDER BY report_time DESC
        """)

        # Get diabetes diagnosis
        dx_rows = await execute_sql(manager, f"""
            SELECT diagnosis_name, diagnosis_code
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            AND (diagnosis_code LIKE 'E11%' OR diagnosis_code LIKE 'E10%'
                 OR diagnosis_name ILIKE '%diabetes%')
            LIMIT 1
        """)

        # Get vital signs (BP)
        vs_rows = await execute_sql(manager, f"""
            SELECT systolic_pressure, diastolic_pressure
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            LIMIT 1
        """)

    finally:
        await manager.cleanup()

    return {
        "demographics": demo_rows,
        "labs": lab_rows,
        "diagnoses": dx_rows,
        "vitals": vs_rows
    }


def parse_patient_data(raw_data: dict) -> dict:
    """Parse raw database results into structured patient data."""
    # Parse demographics
    sex = "Unknown"
    age = 0
    demo = raw_data.get("demographics", [])
    if isinstance(demo, list) and len(demo) > 0:
        row = demo[0]
        if isinstance(row, dict):
            sex = row.get("gender", "Unknown") or "Unknown"
            age_val = row.get("patient_age", 0)
            try:
                age = int(age_val) if age_val else 0
            except (ValueError, TypeError):
                age = 0

    # Parse labs
    eGFR = None
    uacr_mg_g = None
    uacr_mg_mmol = None
    labs = raw_data.get("labs", [])
    if isinstance(labs, list):
        for lab in labs:
            if not isinstance(lab, dict):
                continue
            item_name = lab.get("test_item_name", "")
            result_val = lab.get("test_result", "")
            unit = lab.get("unit", "")
            try:
                val = float(result_val)
            except (ValueError, TypeError):
                continue
            if "eGFR" in item_name:
                eGFR = val
            elif "Albumin/Creatinine" in item_name:
                if unit and "mg/g" in unit:
                    uacr_mg_g = val
                elif unit and "mg/mmol" in unit:
                    uacr_mg_mmol = val

    # Convert UACR to mg/g if only mg/mmol available
    if uacr_mg_g is None and uacr_mg_mmol is not None:
        uacr_mg_g = uacr_mg_mmol * 8.84
    if uacr_mg_g is None:
        uacr_mg_g = 0
    if eGFR is None:
        eGFR = 60

    # Parse diabetes status
    has_diabetes = False
    dx = raw_data.get("diagnoses", [])
    if isinstance(dx, list) and len(dx) > 0:
        has_diabetes = True

    # Parse vitals
    systolic_bp = None
    vs = raw_data.get("vitals", [])
    if isinstance(vs, list) and len(vs) > 0:
        vs_row = vs[0]
        if isinstance(vs_row, dict):
            try:
                sp = vs_row.get("systolic_pressure")
                systolic_bp = int(sp) if sp else None
            except (ValueError, TypeError):
                systolic_bp = None

    return {
        "sex": sex,
        "age": age,
        "eGFR": eGFR,
        "UACR": uacr_mg_g,
        "UACR_mg_mmol": uacr_mg_mmol,
        "has_diabetes": has_diabetes,
        "systolic_bp": systolic_bp
    }


def classify_ckd_stage(eGFR: float) -> tuple:
    """Classify CKD stage based on eGFR (KDIGO classification)."""
    if eGFR >= 90:
        return "G1", "Stage 1"
    elif eGFR >= 60:
        return "G2", "Stage 2"
    elif eGFR >= 45:
        return "G3a", "Stage 3a"
    elif eGFR >= 30:
        return "G3b", "Stage 3b"
    elif eGFR >= 15:
        return "G4", "Stage 4"
    else:
        return "G5", "Stage 5"


def classify_albuminuria(uacr_mg_g: float) -> tuple:
    """Classify albuminuria category (KDIGO classification)."""
    if uacr_mg_g < 30:
        return "A1", "Normal to mildly increased"
    elif uacr_mg_g < 300:
        return "A2", "Moderately increased"
    else:
        return "A3", "Severely increased"


def determine_risk_category(gfr_category: str, alb_category: str) -> str:
    """Determine CKD risk category using KDIGO heat map."""
    risk_map = {
        ("G1", "A1"): "Low", ("G1", "A2"): "Moderate", ("G1", "A3"): "High",
        ("G2", "A1"): "Low", ("G2", "A2"): "Moderate", ("G2", "A3"): "High",
        ("G3a", "A1"): "Moderate", ("G3a", "A2"): "High", ("G3a", "A3"): "Very High",
        ("G3b", "A1"): "High", ("G3b", "A2"): "Very High", ("G3b", "A3"): "Very High",
        ("G4", "A1"): "Very High", ("G4", "A2"): "Very High", ("G4", "A3"): "Very High",
        ("G5", "A1"): "Very High", ("G5", "A2"): "Very High", ("G5", "A3"): "Very High",
    }
    return risk_map.get((gfr_category, alb_category), "Unknown")


def determine_monitoring_frequency(eGFR: float, uacr_mg_g: float) -> str:
    """Determine monitoring frequency based on BC Guidelines."""
    if eGFR < 30 or uacr_mg_g > 300:
        return "Every 3 months (or more frequently if indicated)"
    elif eGFR < 45 or uacr_mg_g > 30:
        return "Every 3-6 months"
    elif eGFR < 60:
        return "Every 6 months"
    else:
        return "Annually"


def determine_bp_target(has_diabetes: bool, uacr_mg_g: float) -> dict:
    """Determine blood pressure targets based on BC Guidelines and KDIGO."""
    if has_diabetes or uacr_mg_g >= 30:
        return {
            "target": "<130/80 mmHg",
            "guideline_source": "BC Guidelines / KDIGO (diabetes or albuminuria)",
            "rationale": "Patients with diabetes or albuminuria have a lower BP target to slow CKD progression"
        }
    else:
        return {
            "target": "<140/90 mmHg",
            "guideline_source": "BC Guidelines / KDIGO (no diabetes, no albuminuria)",
            "rationale": "Standard BP target for CKD without diabetes or significant albuminuria"
        }


def determine_raas_blockade(has_diabetes: bool, uacr_mg_g: float, eGFR: float) -> dict:
    """Determine if RAAS blockade (ACEi/ARB) is indicated."""
    indicated = False
    reasons = []
    if has_diabetes and uacr_mg_g >= 30:
        indicated = True
        reasons.append("Diabetes with albuminuria (UACR >= 30 mg/g)")
    elif uacr_mg_g >= 30:
        indicated = True
        reasons.append("Albuminuria (UACR >= 30 mg/g) without diabetes")

    cautions = []
    if eGFR < 30:
        cautions.append("Start at low dose; monitor creatinine and potassium closely")
    if eGFR < 20:
        cautions.append("Nephrology consultation recommended before initiating")

    return {
        "indicated": indicated,
        "first_line": "ACE inhibitor or ARB",
        "reasons": reasons,
        "cautions": cautions
    }


def determine_sglt2i(has_diabetes: bool, uacr_mg_g: float, eGFR: float) -> dict:
    """Determine if SGLT2 inhibitor is indicated."""
    indicated = False
    reasons = []
    medication = None

    if has_diabetes and eGFR >= 20:
        indicated = True
        reasons.append("Type 2 diabetes with CKD (eGFR >= 20)")
        medication = "Dapagliflozin 10mg daily or empagliflozin 10mg daily"

    if uacr_mg_g >= 200 and eGFR >= 20 and not has_diabetes:
        indicated = True
        reasons.append("CKD with albuminuria (UACR >= 200 mg/g) without diabetes (eGFR >= 20)")
        medication = "Dapagliflozin 10mg daily (DAPA-CKD indication)"

    cautions = []
    if eGFR < 30:
        cautions.append("Monitor for volume depletion and AKI risk")
    if eGFR < 20:
        cautions.append("Not recommended for initiation below eGFR 20")
    if not has_diabetes:
        cautions.append("Do not use for glycemic control in non-diabetic patients")

    return {
        "indicated": indicated,
        "medication": medication,
        "reasons": reasons,
        "cautions": cautions
    }


def determine_statin(age: int, has_diabetes: bool, eGFR: float) -> dict:
    """Determine if statin therapy is indicated (KDIGO Lipid Guidelines)."""
    indicated = False
    reasons = []

    if age >= 50 and eGFR < 60:
        indicated = True
        reasons.append("Age >= 50 with non-dialysis CKD (KDIGO recommendation)")
    elif has_diabetes and age >= 40:
        indicated = True
        reasons.append("Diabetes in patient >= 40 years")
    elif has_diabetes:
        indicated = True
        reasons.append("Diabetes with CKD (high cardiovascular risk)")

    return {
        "indicated": indicated,
        "recommendation": "Low-to-moderate intensity statin" if indicated else "Not indicated",
        "reasons": reasons,
        "note": "KDIGO: Treat with statin or statin/ezetimibe; no LDL target, aim for reduction from baseline"
    }


def determine_referral(eGFR: float, uacr_mg_g: float, has_diabetes: bool) -> dict:
    """Determine nephrology referral indications based on BC Guidelines."""
    referral_indicated = False
    referral_reasons = []
    urgency = "Routine"

    # BC Guidelines referral criteria
    if eGFR < 30:
        referral_indicated = True
        referral_reasons.append("eGFR < 30 mL/min/1.73 m2")
        urgency = "Urgent"

    uacr_mg_mmol = uacr_mg_g / 8.84
    if uacr_mg_mmol > 30:  # >30 mg/mmol persistent
        referral_indicated = True
        referral_reasons.append(f"Persistent ACR >30 mg/mmol ({uacr_mg_g:.0f} mg/g)")

    if uacr_mg_g > 300:
        referral_indicated = True
        referral_reasons.append(f"Severely increased albuminuria (UACR >300 mg/g, category A3)")

    # Additional BC Guidelines criteria (clinical judgment)
    additional_criteria = [
        "Active urine sediment (RBC casts, cellular casts)",
        "AKI or abrupt sustained fall in eGFR",
        "Rapid and sustained deterioration (eGFR decline >10-15% within 12 months)",
        "CKD with hypertension refractory to treatment",
        "Persistent elevation of potassium",
        "Hereditary kidney disease",
        "No obvious etiology for kidney disease"
    ]

    return {
        "referral_indicated": referral_indicated,
        "referral_reasons": referral_reasons,
        "urgency": urgency,
        "additional_criteria_to_consider": additional_criteria
    }


def calculate_bc_ckd_management(patient_data: dict) -> dict:
    """Calculate BC CKD Management recommendations."""
    sex = patient_data.get("sex", "Unknown")
    age = patient_data.get("age", 0)
    eGFR = patient_data.get("eGFR", 60)
    uacr_mg_g = patient_data.get("UACR", 0)
    uacr_mg_mmol = patient_data.get("UACR_mg_mmol")
    has_diabetes = patient_data.get("has_diabetes", False)
    systolic_bp = patient_data.get("systolic_bp")

    # CKD Classification
    gfr_cat, stage_name = classify_ckd_stage(eGFR)
    alb_cat, alb_name = classify_albuminuria(uacr_mg_g)
    risk = determine_risk_category(gfr_cat, alb_cat)

    # Management Recommendations
    monitoring = determine_monitoring_frequency(eGFR, uacr_mg_g)
    bp_target = determine_bp_target(has_diabetes, uacr_mg_g)
    raas = determine_raas_blockade(has_diabetes, uacr_mg_g, eGFR)
    sglt2i = determine_sglt2i(has_diabetes, uacr_mg_g, eGFR)
    statin = determine_statin(age, has_diabetes, eGFR)
    referral = determine_referral(eGFR, uacr_mg_g, has_diabetes)

    # BP assessment
    bp_assessment = None
    if systolic_bp is not None and systolic_bp > 0:
        target_num = 130 if (has_diabetes or uacr_mg_g >= 30) else 140
        bp_assessment = {
            "current_systolic": systolic_bp,
            "target_systolic": target_num,
            "at_target": systolic_bp < target_num,
            "action_needed": systolic_bp >= target_num
        }

    # UACR display
    uacr_display = f"{uacr_mg_g:.0f} mg/g"
    if uacr_mg_mmol is not None:
        uacr_display += f" ({uacr_mg_mmol:.0f} mg/mmol)"

    return {
        "patient_profile": {
            "sex": sex,
            "age": age,
            "eGFR": eGFR,
            "UACR": uacr_display,
            "diabetes": has_diabetes
        },
        "ckd_classification": {
            "gfr_category": gfr_cat,
            "stage_name": stage_name,
            "albuminuria_category": alb_cat,
            "albuminuria_name": alb_name,
            "risk_category": risk
        },
        "monitoring": {
            "frequency": monitoring
        },
        "blood_pressure": {
            **bp_target,
            "assessment": bp_assessment
        },
        "renoprotective_therapies": {
            "raas_blockade": raas,
            "sglt2_inhibitor": sglt2i,
            "statin_therapy": statin
        },
        "referral": referral
    }


async def main_async(patient_id: str):
    """Main async function."""
    raw_data = await get_patient_data(patient_id)
    patient_data = parse_patient_data(raw_data)
    results = calculate_bc_ckd_management(patient_data)

    print("=" * 70)
    print("CHRONIC KIDNEY DISEASE MANAGEMENT: BC GUIDELINES")
    print("=" * 70)

    # Patient Profile
    pp = results["patient_profile"]
    print(f"\nPatient Profile:")
    print(f"  Sex: {pp['sex']}")
    print(f"  Age: {pp['age']} years")
    print(f"  eGFR: {pp['eGFR']:.1f} mL/min/1.73 m2")
    print(f"  UACR: {pp['UACR']}")
    print(f"  Diabetes: {'Yes' if pp['diabetes'] else 'No'}")

    # CKD Classification
    cc = results["ckd_classification"]
    print(f"\nCKD Classification:")
    print(f"  GFR Category: {cc['gfr_category']} ({cc['stage_name']})")
    print(f"  Albuminuria Category: {cc['albuminuria_category']} ({cc['albuminuria_name']})")
    print(f"  Risk Category: {cc['risk_category']}")

    # Monitoring
    print(f"\nMonitoring:")
    print(f"  Frequency: {results['monitoring']['frequency']}")

    # Blood Pressure
    bp = results["blood_pressure"]
    print(f"\nBlood Pressure:")
    print(f"  Target: {bp['target']}")
    print(f"  Source: {bp['guideline_source']}")
    print(f"  Rationale: {bp['rationale']}")
    if bp.get("assessment"):
        bpa = bp["assessment"]
        print(f"  Current Systolic: {bpa['current_systolic']} mmHg")
        print(f"  At Target: {'Yes' if bpa['at_target'] else 'No — intensify antihypertensive therapy'}")

    # Renoprotective Therapies
    rt = results["renoprotective_therapies"]
    print(f"\nRenoprotective Therapies:")

    # RAAS Blockade
    raas = rt["raas_blockade"]
    print(f"  RAAS Blockade (ACEi/ARB): {'Indicated' if raas['indicated'] else 'Not specifically indicated'}")
    if raas["reasons"]:
        print(f"    Reasons: {'; '.join(raas['reasons'])}")
    if raas["cautions"]:
        for c in raas["cautions"]:
            print(f"    CAUTION: {c}")

    # SGLT2 Inhibitor
    sglt2i = rt["sglt2_inhibitor"]
    print(f"  SGLT2 Inhibitor: {'Indicated' if sglt2i['indicated'] else 'Not indicated'}")
    if sglt2i["medication"]:
        print(f"    Medication: {sglt2i['medication']}")
    if sglt2i["reasons"]:
        print(f"    Reasons: {'; '.join(sglt2i['reasons'])}")
    if sglt2i["cautions"]:
        for c in sglt2i["cautions"]:
            print(f"    CAUTION: {c}")

    # Statin
    statin = rt["statin_therapy"]
    print(f"  Statin Therapy: {'Indicated' if statin['indicated'] else 'Not indicated'}")
    print(f"    Recommendation: {statin['recommendation']}")
    if statin["reasons"]:
        print(f"    Reasons: {'; '.join(statin['reasons'])}")
    print(f"    Note: {statin['note']}")

    # Referral
    ref = results["referral"]
    print(f"\nNephrology Referral:")
    print(f"  Indicated: {'Yes' if ref['referral_indicated'] else 'No'}")
    if ref["referral_reasons"]:
        print(f"  Urgency: {ref['urgency']}")
        print(f"  Reasons:")
        for r in ref["referral_reasons"]:
            print(f"    - {r}")
    print(f"  Additional Criteria to Consider:")
    for c in ref["additional_criteria_to_consider"]:
        print(f"    - {c}")

    print(f"\n{'=' * 70}")

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CKD Management: BC Guidelines")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))
