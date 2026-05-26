#!/usr/bin/env python3
"""
Howard Tumor Lysis Syndrome Risk Stratification Calculator

Stratifies patients into Low, Intermediate, or High risk for developing TLS
based on the Cairo 2010 expert consensus and Howard 2011 NEJM review.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import os
import sys
import json
import argparse
import asyncio


async def query_db(manager, sql):
    """Execute a SQL query via MCP and return the result."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql}
    )
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
            if isinstance(parsed, list) and len(parsed) > 0:
                if "result" in parsed[0]:
                    return parsed[0]["result"]
            return parsed
        except json.JSONDecodeError:
            return result
    return result


async def main_async(patient_id):
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = None
    try:
        from mymcp.manager import MCPManager
        manager = MCPManager(config_path)
        await manager.initialize()

        # ---- Step 1: Get patient demographics and diagnosis ----
        patient_sql = f"""
        SELECT pi.patient_id, pi.gender, vi.patient_age, vi.patient_age_unit,
               vi.major_diagnosis
        FROM patient_information pi
        JOIN visit_inpatient vi ON pi.patient_id = vi.patient_id
        WHERE pi.patient_id = '{patient_id}'
        LIMIT 1
        """
        patient_data = await query_db(manager, patient_sql)

        if not patient_data or len(patient_data) == 0:
            print(f"No patient data found for {patient_id}")
            return

        p = patient_data[0] if isinstance(patient_data, list) else patient_data
        patient_age = p.get("patient_age", 0)
        major_diagnosis = (p.get("major_diagnosis", "") or "").lower()
        patient_type = "Adult" if (patient_age and patient_age >= 18) else "Child"

        # ---- Step 2: Get diagnostic records ----
        diag_sql = f"""
        SELECT diagnosis_name, main_flag
        FROM diagnostic_record
        WHERE patient_id = '{patient_id}'
        ORDER BY main_flag DESC
        """
        diag_data = await query_db(manager, diag_sql)
        diagnoses = []
        cancer_type = ""
        if diag_data and isinstance(diag_data, list):
            for d in diag_data:
                dname = (d.get("diagnosis_name", "") or "").lower()
                diagnoses.append(d.get("diagnosis_name", ""))
                if d.get("main_flag") == "Y":
                    cancer_type = dname

        if not cancer_type:
            cancer_type = major_diagnosis.lower()

        # ---- Step 3: Get lab results ----
        lab_sql = f"""
        SELECT test_item_name, test_result, unit, normal_low, normal_high, abnormal_flag
        FROM laboratory_result
        WHERE patient_id = '{patient_id}'
        AND (test_item_name ILIKE '%LDH%' OR test_item_name ILIKE '%lactate dehydrogenase%'
             OR test_item_name ILIKE '%uric acid%' OR test_item_name ILIKE '%creatinine%'
             OR test_item_name ILIKE '%BUN%' OR test_item_name ILIKE '%urea nitrogen%'
             OR test_item_name ILIKE '%potassium%' OR test_item_name ILIKE '%phosph%'
             OR test_item_name ILIKE '%calcium%' OR test_item_name ILIKE '%WBC%'
             OR test_item_name ILIKE '%white blood%' OR test_item_name ILIKE '%albumin%')
        ORDER BY report_time DESC
        """
        lab_data = await query_db(manager, lab_sql)

        # Parse lab values - take the earliest (baseline) values
        # We'll collect all and take the last reported (most recent pre-treatment)
        labs = {}
        lab_counts = {}
        if lab_data and isinstance(lab_data, list):
            for lab in lab_data:
                item_name = (lab.get("test_item_name", "") or "").lower()
                test_result = lab.get("test_result", "")
                unit = lab.get("unit", "")
                normal_low = lab.get("normal_low")
                normal_high = lab.get("normal_high")

                try:
                    value = float(test_result)
                except (ValueError, TypeError):
                    continue

                # Map lab item names to standard keys
                key = None
                if "lactate dehydrogenase" in item_name or "ldh" in item_name:
                    key = "ldh"
                elif "uric acid" in item_name:
                    key = "uric_acid"
                elif "creatinine" in item_name and "urine" not in item_name:
                    key = "creatinine"
                elif "bun" in item_name or "urea nitrogen" in item_name:
                    key = "bun"
                elif "potassium" in item_name:
                    key = "potassium"
                elif "phosph" in item_name:
                    key = "phosphorus"
                elif "calcium" in item_name and "ionized" not in item_name and "corrected" not in item_name:
                    key = "calcium"
                elif "albumin" in item_name:
                    key = "albumin"
                elif "wbc" in item_name or "white blood" in item_name:
                    key = "wbc"

                if key:
                    # Store the first occurrence (most recent due to DESC order)
                    # We want baseline values, so we take the last occurrence
                    if key not in lab_counts:
                        lab_counts[key] = 0
                        labs[key] = {
                            "value": value,
                            "unit": unit,
                            "normal_low": normal_low,
                            "normal_high": normal_high
                        }
                    lab_counts[key] += 1
                    # If multiple values exist, we want the baseline (last in DESC = earliest time)
                    # So we keep updating to get the earliest value
                    if lab_counts[key] > 1:
                        labs[key + "_followup"] = {
                            "value": value,
                            "unit": unit,
                            "normal_low": normal_low,
                            "normal_high": normal_high
                        }

        # For baseline, we should take the later values (less abnormal = more likely baseline)
        # Actually, let's just use the values as-is and note if there are follow-ups
        # The first result in DESC order is the most recent - we want the earliest (baseline)
        # So we should reverse: store the LAST seen value for each key

        # Re-parse: take last occurrence for baseline (earliest in time)
        labs = {}
        lab_all = {}
        if lab_data and isinstance(lab_data, list):
            for lab in lab_data:
                item_name = (lab.get("test_item_name", "") or "").lower()
                test_result = lab.get("test_result", "")
                unit = lab.get("unit", "")
                normal_low = lab.get("normal_low")
                normal_high = lab.get("normal_high")

                try:
                    value = float(test_result)
                except (ValueError, TypeError):
                    continue

                key = None
                if "lactate dehydrogenase" in item_name or "ldh" in item_name:
                    key = "ldh"
                elif "uric acid" in item_name:
                    key = "uric_acid"
                elif "creatinine" in item_name and "urine" not in item_name:
                    key = "creatinine"
                elif "bun" in item_name or "urea nitrogen" in item_name:
                    key = "bun"
                elif "potassium" in item_name:
                    key = "potassium"
                elif "phosph" in item_name:
                    key = "phosphorus"
                elif "calcium" in item_name and "ionized" not in item_name and "corrected" not in item_name:
                    key = "calcium"
                elif "albumin" in item_name:
                    key = "albumin"
                elif "wbc" in item_name or "white blood" in item_name:
                    key = "wbc"

                if key:
                    if key not in lab_all:
                        lab_all[key] = []
                    lab_all[key].append({
                        "value": value,
                        "unit": unit,
                        "normal_low": normal_low,
                        "normal_high": normal_high
                    })

            # Take the last value for each key as baseline (earliest in time)
            for key, values in lab_all.items():
                # values[0] = most recent, values[-1] = earliest (baseline)
                # Use most recent as baseline for risk assessment
                labs[key] = values[-1]
                if len(values) > 1:
                    labs[key + "_latest"] = values[0]

        # ---- Step 4: Get admission record for clinical details ----
        admit_sql = f"""
        SELECT admission_diagnosis, present_illness, physical_examination, accessory_examination
        FROM admission_record
        WHERE patient_id = '{patient_id}'
        LIMIT 1
        """
        admit_data = await query_db(manager, admit_sql)
        present_illness = ""
        if admit_data and isinstance(admit_data, list) and len(admit_data) > 0:
            present_illness = (admit_data[0].get("present_illness", "") or "").lower()

        # ---- Step 5: Get examination reports ----
        exam_sql = f"""
        SELECT exam_type, exam_item_name, exam_findings, exam_conclusion
        FROM examination_report
        WHERE patient_id = '{patient_id}'
        LIMIT 20
        """
        exam_data = await query_db(manager, exam_sql)

        # ============================================
        # HOWARD TLS RISK STRATIFICATION CALCULATION
        # ============================================

        print("=" * 60)
        print("HOWARD TUMOR LYSIS SYNDROME RISK STRATIFICATION")
        print("=" * 60)
        print(f"\nPatient ID: {patient_id}")
        print(f"Patient Type: {patient_type}")
        print(f"Age: {patient_age} years")
        print(f"Primary Diagnosis: {cancer_type}")

        # ---- Determine Cancer Type Category ----
        cancer_category = "unknown"
        burkitt = "burkitt" in cancer_type
        all_cancer = "acute lymphoblastic" in cancer_type or "all" == cancer_type.strip()
        aml = "acute myeloid" in cancer_type or "aml" == cancer_type.strip()
        dlbcl = "diffuse large b" in cancer_type or "dlbcl" in cancer_type
        high_grade_nhl = "high-grade" in cancer_type or "high grade" in cancer_type
        cll = "chronic lymphocytic" in cancer_type or "cll" == cancer_type.strip()
        solid_tumor = "solid" in cancer_type or "carcinoma" in cancer_type or "adenocarcinoma" in cancer_type

        if burkitt:
            cancer_category = "burkitt_lymphoma"
        elif all_cancer:
            cancer_category = "all"
        elif aml:
            cancer_category = "aml"
        elif dlbcl:
            cancer_category = "dlbcl"
        elif high_grade_nhl:
            cancer_category = "high_grade_nhl"
        elif cll:
            cancer_category = "cll"
        elif solid_tumor:
            cancer_category = "solid_tumor"
        else:
            cancer_category = "other"

        # ---- Extract Lab Values ----
        ldh_value = labs.get("ldh", {}).get("value", 0)
        ldh_uln = labs.get("ldh", {}).get("normal_high", 250)
        ldh_ratio = ldh_value / ldh_uln if ldh_uln else 0

        wbc_value = labs.get("wbc", {}).get("value", 0)
        wbc_uln = labs.get("wbc", {}).get("normal_high", 11)

        uric_acid_value = labs.get("uric_acid", {}).get("value", 0)
        uric_acid_uln = labs.get("uric_acid", {}).get("normal_high", 7.0)

        creatinine_value = labs.get("creatinine", {}).get("value", 0)
        creatinine_uln = labs.get("creatinine", {}).get("normal_high", 1.2)

        bun_value = labs.get("bun", {}).get("value", 0)
        bun_uln = labs.get("bun", {}).get("normal_high", 20)

        potassium_value = labs.get("potassium", {}).get("value", 0)
        potassium_uln = labs.get("potassium", {}).get("normal_high", 5.1)

        phosphorus_value = labs.get("phosphorus", {}).get("value", 0)
        phosphorus_uln = labs.get("phosphorus", {}).get("normal_high", 4.5)

        calcium_value = labs.get("calcium", {}).get("value", 0)
        albumin_value = labs.get("albumin", {}).get("value", 4.0)

        # Corrected calcium
        corrected_calcium = calcium_value + 0.8 * (4.0 - albumin_value) if calcium_value else 0

        # ---- Assess Bulky Disease ----
        bulky_disease = False
        bulky_size = 0
        # Check present illness for mention of bulky disease or mass size
        import re
        mass_match = re.search(r'(?:mass|tumor|lesion).*?(\d+(?:\.\d+)?)\s*cm', present_illness)
        if mass_match:
            bulky_size = float(mass_match.group(1))
            bulky_disease = bulky_size > 7.5
        # Also check for explicit "bulky" mention
        if "bulky" in present_illness:
            bulky_disease = True

        # ---- Assess Stage ----
        advanced_stage = False
        if "stage iii" in present_illness or "stage iv" in present_illness or "advanced" in present_illness:
            advanced_stage = True
        # Default for Burkitt with bulky mass = likely advanced
        if burkitt and bulky_disease:
            advanced_stage = True

        # ---- Assess Renal Function ----
        renal_dysfunction = False
        if creatinine_value and creatinine_uln and creatinine_value > creatinine_uln:
            renal_dysfunction = True
        if bun_value and bun_uln and bun_value > bun_uln:
            renal_dysfunction = True

        # Also check diagnostic records
        for d in (diag_data if isinstance(diag_data, list) else []):
            dname = (d.get("diagnosis_name", "") or "").lower()
            if "kidney" in dname or "renal" in dname or "acute kidney" in dname:
                renal_dysfunction = True

        # ---- Assess Elevated Metabolites ----
        metabolites_elevated = False
        if uric_acid_value and uric_acid_uln and uric_acid_value > uric_acid_uln:
            metabolites_elevated = True
        if phosphorus_value and phosphorus_uln and phosphorus_value > phosphorus_uln:
            metabolites_elevated = True
        if potassium_value and potassium_uln and potassium_value > potassium_uln:
            metabolites_elevated = True

        # ============================================
        # HOWARD LABORATORY TLS CRITERIA
        # ============================================
        print("\n" + "-" * 60)
        print("HOWARD LABORATORY TLS CRITERIA (Baseline)")
        print("-" * 60)
        print("(Requires ≥2 of 4 criteria simultaneously)")

        lab_tls_criteria = []

        # 1. Hyperuricemia
        if uric_acid_value > 8.0:
            lab_tls_criteria.append("hyperuricemia")
            print(f"  ✓ Hyperuricemia: Uric acid {uric_acid_value} > 8.0 mg/dL")
        else:
            print(f"  ✗ Hyperuricemia: Uric acid {uric_acid_value} ≤ 8.0 mg/dL")

        # 2. Hyperkalemia
        if potassium_value > 6.0:
            lab_tls_criteria.append("hyperkalemia")
            print(f"  ✓ Hyperkalemia: Potassium {potassium_value} > 6.0 mEq/L")
        else:
            print(f"  ✗ Hyperkalemia: Potassium {potassium_value} ≤ 6.0 mEq/L")

        # 3. Hyperphosphatemia
        if phosphorus_value > 4.5:
            lab_tls_criteria.append("hyperphosphatemia")
            print(f"  ✓ Hyperphosphatemia: Phosphorus {phosphorus_value} > 4.5 mg/dL")
        else:
            print(f"  ✗ Hyperphosphatemia: Phosphorus {phosphorus_value} ≤ 4.5 mg/dL")

        # 4. Hypocalcemia
        if corrected_calcium < 7.0:
            lab_tls_criteria.append("hypocalcemia")
            print(f"  ✓ Hypocalcemia: Corrected calcium {corrected_calcium:.1f} < 7.0 mg/dL")
        else:
            print(f"  ✗ Hypocalcemia: Corrected calcium {corrected_calcium:.1f} ≥ 7.0 mg/dL")

        lab_tls = len(lab_tls_criteria) >= 2
        print(f"\n  Criteria met: {len(lab_tls_criteria)}/4")
        print(f"  Laboratory TLS: {'YES' if lab_tls else 'NO'}")

        # ============================================
        # TLS RISK STRATIFICATION
        # ============================================
        print("\n" + "-" * 60)
        print("RISK FACTOR ASSESSMENT")
        print("-" * 60)

        print(f"\n1. Cancer Type: {cancer_category}")
        ldh_elevated = ldh_ratio >= 2.0
        print(f"2. LDH: {ldh_value} U/L ({ldh_ratio:.1f}x ULN) - ≥2x ULN: {'Yes' if ldh_elevated else 'No'}")
        print(f"3. WBC: {wbc_value} x10^9/L")
        print(f"4. Bulky Disease: {'Yes (' + str(bulky_size) + ' cm)' if bulky_disease else 'No'}")
        print(f"5. Advanced Stage: {'Yes' if advanced_stage else 'No'}")
        print(f"6. Renal Dysfunction: {'Yes (Cr=' + str(creatinine_value) + ', BUN=' + str(bun_value) + ')' if renal_dysfunction else 'No'}")
        print(f"7. Elevated Metabolites: {'Yes (UA=' + str(uric_acid_value) + ')' if metabolites_elevated else 'No'}")

        # ============================================
        # RISK DETERMINATION
        # ============================================
        risk_level = "Low"
        risk_probability = "<1%"

        if cancer_category == "burkitt_lymphoma":
            # Burkitt lymphoma is at least intermediate risk
            # High risk with: LDH ≥2x ULN, bulky disease, advanced stage, renal dysfunction, or elevated metabolites
            if ldh_elevated or bulky_disease or advanced_stage or renal_dysfunction or metabolites_elevated:
                risk_level = "High"
                risk_probability = ">5%"
            else:
                risk_level = "Intermediate"
                risk_probability = "1-5%"

        elif cancer_category in ["all", "aml"]:
            # ALL/AML risk depends on WBC and LDH
            if wbc_value >= 100 or ldh_elevated:
                risk_level = "High"
                risk_probability = ">5%"
            elif wbc_value >= 25 or (ldh_value and ldh_ratio > 1.0):
                risk_level = "Intermediate"
                risk_probability = "1-5%"
            else:
                risk_level = "Low"
                risk_probability = "<1%"
            # Renal dysfunction escalates risk
            if renal_dysfunction and risk_level != "High":
                risk_level = "Intermediate" if risk_level == "Low" else "High"
                risk_probability = "1-5%" if risk_level == "Intermediate" else ">5%"

        elif cancer_category in ["dlbcl", "high_grade_nhl"]:
            if bulky_disease or ldh_elevated or advanced_stage:
                risk_level = "Intermediate"
                risk_probability = "1-5%"
                if renal_dysfunction or metabolites_elevated:
                    risk_level = "High"
                    risk_probability = ">5%"
            else:
                risk_level = "Low"
                risk_probability = "<1%"
                if renal_dysfunction:
                    risk_level = "Intermediate"
                    risk_probability = "1-5%"

        elif cancer_category == "cll":
            risk_level = "Low"
            risk_probability = "<1%"
            if renal_dysfunction or metabolites_elevated:
                risk_level = "Intermediate"
                risk_probability = "1-5%"

        else:
            # Other/unknown cancer types
            risk_level = "Low"
            risk_probability = "<1%"
            if renal_dysfunction or metabolites_elevated:
                risk_level = "Intermediate"
                risk_probability = "1-5%"
            if bulky_disease and ldh_elevated:
                risk_level = "High"
                risk_probability = ">5%"

        # If already meets Laboratory TLS, that's clinical concern
        if lab_tls:
            # Don't downgrade from high
            pass

        print("\n" + "=" * 60)
        print("RISK STRATIFICATION RESULT")
        print("=" * 60)
        print(f"\n  Overall TLS Risk: {risk_level}")
        print(f"  Estimated TLS Probability: {risk_probability}")
        print(f"  Baseline Laboratory TLS: {'Present' if lab_tls else 'Not met'}")

        # ============================================
        # MANAGEMENT RECOMMENDATIONS
        # ============================================
        print("\n" + "-" * 60)
        print("MANAGEMENT RECOMMENDATIONS")
        print("-" * 60)

        if risk_level == "High":
            print("  1. Hospital admission with INTENSIVE MONITORING")
            print("     - Continuous cardiac monitoring")
            print("     - Lab monitoring every 4-6 hours (electrolytes, Cr, UA)")
            print("     - Strict urine output monitoring (target ≥2 mL/kg/hr)")
            print("  2. RASBURICASE (first-line) - NOT allopurinol alone")
            print("     - Rasburicase rapidly converts uric acid to allantoin")
            print("     - Allopurinol only prevents new uric acid formation")
            print("  3. Aggressive IV hydration (2500-3000 mL/m²/day)")
            print("  4. Consider pre-phase (low-dose) chemotherapy")
            print("  5. Restrict dietary potassium and phosphate")
            print("  6. Avoid urinary alkalinization")
            print("  7. Have dialysis access ready")
        elif risk_level == "Intermediate":
            print("  1. Hospital admission with regular monitoring")
            print("     - Lab monitoring every 8-12 hours")
            print("  2. IV hydration + allopurinol or rasburicase")
            print("  3. Monitor urine output closely")
            print("  4. Restrict dietary potassium and phosphate")
        else:
            print("  1. Outpatient or inpatient monitoring")
            print("     - Daily lab monitoring")
            print("  2. IV hydration with or without allopurinol")
            print("  3. Monitor for signs of TLS")

        # ============================================
        # JSON OUTPUT
        # ============================================
        result = {
            "patient_id": patient_id,
            "cancer_type": cancer_category,
            "patient_type": patient_type,
            "risk_level": risk_level,
            "risk_probability": risk_probability,
            "howard_lab_tls_baseline": lab_tls,
            "risk_factors": {
                "ldh_value": ldh_value,
                "ldh_ratio_uln": round(ldh_ratio, 2),
                "ldh_elevated_2x_uln": ldh_elevated,
                "wbc": wbc_value,
                "bulky_disease": bulky_disease,
                "bulky_size_cm": bulky_size,
                "advanced_stage": advanced_stage,
                "renal_dysfunction": renal_dysfunction,
                "creatinine": creatinine_value,
                "bun": bun_value,
                "metabolites_elevated": metabolites_elevated,
                "uric_acid": uric_acid_value,
                "phosphorus": phosphorus_value,
                "potassium": potassium_value,
                "corrected_calcium": round(corrected_calcium, 1)
            },
            "howard_lab_tls_criteria_met": lab_tls_criteria
        }

        print("\n" + "=" * 60)
        print("JSON OUTPUT")
        print("=" * 60)
        print(json.dumps(result, indent=2))

    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if manager:
            await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Howard Tumor Lysis Syndrome Risk Stratification"
    )
    parser.add_argument(
        "--patient_id",
        required=True,
        help="Patient ID in the EHR database"
    )
    args = parser.parse_args()
    asyncio.run(main_async(args.patient_id))


if __name__ == "__main__":
    main()
