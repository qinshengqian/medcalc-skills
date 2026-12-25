#!/usr/bin/env python3
"""
Hestia Criteria for Outpatient Pulmonary Embolism Treatment

Evaluates 11 clinical criteria to determine if a PE patient can be safely
managed as an outpatient. A score of 0 (all criteria negative) means
the patient is eligible for outpatient treatment.

References:
- Zondag W, et al. J Thromb Haemost. 2013.
- Zondag W, et al. J Thromb Haemost. 2011.
"""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime

from mymcp.manager import MCPManager


async def query_sql(manager: MCPManager, sql: str) -> list:
    """Execute a read-only SQL query via MCP."""
    result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": sql},
    )
    raw = result.get("result", result) if isinstance(result, dict) else result
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list) and len(parsed) > 0:
                row = parsed[0]
                if isinstance(row, dict) and "result" in row:
                    return row["result"]
            return parsed
        except json.JSONDecodeError:
            return raw
    return raw


def safe_float(val, default=None):
    """Convert a value to float safely."""
    if val is None:
        return default
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return default


def safe_int(val, default=None):
    """Convert a value to int safely."""
    f = safe_float(val, default)
    if f is None:
        return default
    return int(f)


async def evaluate_hestia(patient_id: str):
    manager = MCPManager(os.environ.get("MCP_CONFIG_PATH"))
    await manager.initialize()

    try:
        # ------------------------------------------------------------------
        # 1. Fetch vital signs (most recent)
        # ------------------------------------------------------------------
        vs_rows = await query_sql(
            manager,
            f"""SELECT systolic_pressure, diastolic_pressure, heart_rate, pulse,
                       temperature, breathe, height, weight
                FROM vital_signs
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY measure_time DESC LIMIT 5""",
        )

        sbp = None
        dbp = None
        hr = None
        rr = None
        weight_kg = None
        height_cm = None
        if vs_rows and isinstance(vs_rows, list):
            latest = vs_rows[0] if isinstance(vs_rows[0], dict) else {}
            sbp = safe_int(latest.get("systolic_pressure"))
            dbp = safe_int(latest.get("diastolic_pressure"))
            hr = safe_int(latest.get("heart_rate")) or safe_int(latest.get("pulse"))
            rr = safe_int(latest.get("breathe"))
            weight_kg = safe_float(latest.get("weight"))
            height_cm = safe_float(latest.get("height"))

        # ------------------------------------------------------------------
        # 2. Fetch laboratory results
        # ------------------------------------------------------------------
        lab_rows = await query_sql(
            manager,
            f"""SELECT test_item_name, test_result, unit, abnormal_flag
                FROM laboratory_result
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY report_time DESC""",
        )

        labs = {}
        if lab_rows and isinstance(lab_rows, list):
            for row in lab_rows:
                if isinstance(row, dict):
                    name = (row.get("test_item_name") or "").strip().lower()
                    labs[name] = {
                        "result": row.get("test_result"),
                        "unit": row.get("unit"),
                        "abnormal_flag": row.get("abnormal_flag"),
                    }

        # Extract key values
        eGFR = safe_float(
            labs.get("egfr (estimated)", {}).get("result")
            or labs.get("egfr", {}).get("result")
            or labs.get("estimated creatinine clearance", {}).get("result")
            or labs.get("creatinine clearance", {}).get("result")
            or labs.get("creatinine clearance (estimated)", {}).get("result")
            or labs.get("crcl", {}).get("result")
        )
        creatinine = safe_float(
            labs.get("creatinine", {}).get("result")
            or labs.get("cr", {}).get("result")
            or labs.get("scr", {}).get("result")
        )
        hemoglobin = safe_float(
            labs.get("hemoglobin", {}).get("result")
        )
        platelet = safe_float(
            labs.get("platelet count", {}).get("result")
            or labs.get("platelet", {}).get("result")
            or labs.get("plt", {}).get("result")
        )

        # CrCl will be calculated after patient info is fetched (section 6)

        # ------------------------------------------------------------------
        # 3. Fetch admission record
        # ------------------------------------------------------------------
        adm_rows = await query_sql(
            manager,
            f"""SELECT chief_complaints, present_illness, past_medical_history,
                       personal_history, marital_obstetrical_history,
                       physical_examination, admission_diagnosis
                FROM admission_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY admission_time DESC LIMIT 1""",
        )

        adm = {}
        if adm_rows and isinstance(adm_rows, list) and len(adm_rows) > 0:
            adm = adm_rows[0] if isinstance(adm_rows[0], dict) else {}

        past_history = (adm.get("past_medical_history") or "").lower()
        present_illness = (adm.get("present_illness") or "").lower()
        physical_exam = (adm.get("physical_examination") or "").lower()
        marital_history = (adm.get("marital_obstetrical_history") or "").lower()
        personal_history = (adm.get("personal_history") or "").lower()
        admission_dx = (adm.get("admission_diagnosis") or "").lower()

        # ------------------------------------------------------------------
        # 4. Fetch orders (anticoagulation, analgesics)
        # ------------------------------------------------------------------
        order_rows = await query_sql(
            manager,
            f"""SELECT order_name, order_type, drug_flag, frequency, usage,
                       order_begin_time
                FROM order_inpatient
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY order_begin_time DESC""",
        )

        anticoagulant_orders = []
        iv_analgesic_orders = []
        oxygen_orders = []
        thrombolysis_orders = []
        if order_rows and isinstance(order_rows, list):
            for row in order_rows:
                if isinstance(row, dict):
                    name = (row.get("order_name") or "").lower()
                    otype = (row.get("order_type") or "").lower()
                    usage_val = (row.get("usage") or "").lower()
                    freq = (row.get("frequency") or "").lower()

                    # Anticoagulants
                    if otype == "anticoagulant" or any(
                        kw in name
                        for kw in ["heparin", "enoxaparin", "warfarin", "apixaban",
                                   "rivaroxaban", "dabigatran", "edoxaban", "lmwh",
                                   "fondaparinux"]
                    ):
                        anticoagulant_orders.append(row)

                    # IV analgesics
                    if any(
                        kw in name
                        for kw in ["morphine", "fentanyl", "hydromorphone", "ketorolac",
                                   "analgesic", "pain", "opioid"]
                    ) and ("iv" in usage_val or "intravenous" in usage_val):
                        iv_analgesic_orders.append(row)

                    # Oxygen
                    if "oxygen" in name or "o2" in name:
                        oxygen_orders.append(row)

                    # Thrombolysis / embolectomy
                    if any(
                        kw in name
                        for kw in ["alteplase", "tPA", "tenecteplase", "thrombolysis",
                                   "embolectomy", "catheter-directed"]
                    ):
                        thrombolysis_orders.append(row)

        # ------------------------------------------------------------------
        # 5. Fetch diagnostic records
        # ------------------------------------------------------------------
        dx_rows = await query_sql(
            manager,
            f"""SELECT diagnosis_name, main_flag, diagnosis_class_name
                FROM diagnostic_record
                WHERE patient_id = '{patient_id}' AND is_valid = true
                ORDER BY diagnosis_time DESC""",
        )

        has_malignancy = False
        has_infection = False
        has_hit = False
        if dx_rows and isinstance(dx_rows, list):
            for row in dx_rows:
                if isinstance(row, dict):
                    dx_name = (row.get("diagnosis_name") or "").lower()
                    if any(
                        kw in dx_name
                        for kw in ["cancer", "malignancy", "carcinoma", "tumor", "neoplasm", "lymphoma", "leukemia"]
                    ):
                        has_malignancy = True
                    if any(
                        kw in dx_name
                        for kw in ["infection", "pneumonia", "sepsis", "abscess", "cellulitis"]
                    ):
                        has_infection = True
                    if "heparin-induced" in dx_name or "hit" == dx_name.strip():
                        has_hit = True

        # ------------------------------------------------------------------
        # 6. Fetch patient information (gender, pregnancy)
        # ------------------------------------------------------------------
        pt_rows = await query_sql(
            manager,
            f"""SELECT gender, birth_date, marriage_status
                FROM patient_information
                WHERE patient_id = '{patient_id}' AND is_valid = true
                LIMIT 1""",
        )

        gender = None
        is_pregnant = False
        if pt_rows and isinstance(pt_rows, list) and len(pt_rows) > 0:
            pt = pt_rows[0] if isinstance(pt_rows[0], dict) else {}
            gender = (pt.get("gender") or "").lower()

        # Check pregnancy in marital_obstetrical_history or diagnoses
        # Helper: check if a keyword appears in text WITHOUT being negated
        def is_affirmed(text, keywords):
            """Check if any keyword is affirmed (not negated) in the text."""
            for kw in keywords:
                idx = 0
                while True:
                    pos = text.find(kw, idx)
                    if pos == -1:
                        break
                    prefix = text[max(0, pos - 200):pos].lower()
                    negation_words = ["no ", "not ", "without ", "denies ", "denied ", "negative ", "no h/o ", "no history of "]
                    is_negated = any(neg in prefix for neg in negation_words)
                    if not is_negated:
                        return True
                    idx = pos + len(kw)
            return False

        # Check pregnancy in marital_obstetrical_history or diagnoses
        # Use is_affirmed to avoid false positives from negated mentions like "not pregnant"
        if is_affirmed(marital_history, ["pregnan"]) or is_affirmed(present_illness, ["pregnan"]):
            is_pregnant = True

        # Calculate CrCl using Cockcroft-Gault if creatinine, weight, age, and gender available
        crcl = None
        pt_age = None
        if pt_rows and isinstance(pt_rows, list) and len(pt_rows) > 0:
            pt_info = pt_rows[0] if isinstance(pt_rows[0], dict) else {}
            birth_date_str = pt_info.get("birth_date")
            if birth_date_str:
                try:
                    bd = datetime.strptime(str(birth_date_str)[:10], "%Y-%m-%d")
                    pt_age = (datetime.now() - bd).days // 365
                except (ValueError, TypeError):
                    pt_age = None
        if creatinine and weight_kg and pt_age and gender:
            crcl = ((140 - pt_age) * weight_kg) / (72 * creatinine)
            if gender.lower().startswith("f"):
                crcl *= 0.85

        # ------------------------------------------------------------------
        # 7. Evaluate each Hestia criterion
        # ------------------------------------------------------------------
        positive_criteria = []
        criteria_details = {}

        # --- Criterion 1: Hemodynamic instability ---
        # SBP <100 mmHg AND HR >100; OR needs ICU care; OR clinician judgment
        hemodynamically_unstable = False
        reason_1 = ""
        if sbp is not None and hr is not None:
            if sbp < 100 and hr > 100:
                hemodynamically_unstable = True
                reason_1 = f"SBP={sbp} (<100) AND HR={hr} (>100)"
            elif sbp < 90:
                hemodynamically_unstable = True
                reason_1 = f"SBP={sbp} (<90, shock)"
        # Also check if ICU admission indicated in physical exam / present illness
        if not hemodynamically_unstable:
            if "shock" in physical_exam or "shock" in present_illness:
                hemodynamically_unstable = True
                reason_1 = "Clinical shock documented"
        criteria_details["1_hemodynamic_instability"] = {
            "result": hemodynamically_unstable,
            "reason": reason_1 if hemodynamically_unstable else f"SBP={sbp}, HR={hr} - stable",
        }
        if hemodynamically_unstable:
            positive_criteria.append("Hemodynamic instability")

        # --- Criterion 2: Thrombolysis or embolectomy needed ---
        needs_thrombolysis = len(thrombolysis_orders) > 0
        reason_2 = ""
        if needs_thrombolysis:
            reason_2 = f"Thrombolysis/embolectomy ordered: {[r.get('order_name') for r in thrombolysis_orders]}"
        criteria_details["2_thrombolysis_embolectomy"] = {
            "result": needs_thrombolysis,
            "reason": reason_2 if needs_thrombolysis else "No thrombolysis or embolectomy ordered",
        }
        if needs_thrombolysis:
            positive_criteria.append("Thrombolysis or embolectomy needed")

        # --- Criterion 3: Active bleeding or high bleeding risk ---
        bleeding_risk = False
        reason_3_parts = []

        # Check for active bleeding in history
        # Note: hemoptysis is a PE symptom and does NOT count as active bleeding
        # for the Hestia criterion, which refers to GI bleeding, hematuria, etc.
        has_hemoptysis = is_affirmed(past_history, ["hemoptysis"]) or is_affirmed(present_illness, ["hemoptysis"])
        if is_affirmed(past_history, ["bleed", "hemorrhag"]):
            # Exclude hemoptysis (PE symptom) – only count non-PE bleeding
            if not has_hemoptysis or is_affirmed(past_history, ["gi bleed", "gastrointestinal bleed", "melena", "hematemesis", "hematuria"]):
                bleeding_risk = True
                reason_3_parts.append("Bleeding in history")
        if is_affirmed(present_illness, ["bleed", "hemorrhag"]):
            if not has_hemoptysis or is_affirmed(present_illness, ["gi bleed", "gastrointestinal bleed", "melena", "hematemesis", "hematuria"]):
                bleeding_risk = True
                reason_3_parts.append("Active bleeding in presentation")

        # Check for recent surgery/stroke
        if is_affirmed(past_history, ["surgery", "operation"]):
            bleeding_risk = True
            reason_3_parts.append("Recent surgery history")
        if is_affirmed(past_history, ["stroke", "cerebrovascular"]):
            bleeding_risk = True
            reason_3_parts.append("Stroke/CVA history")

        # Platelet count < 75 x 10^9/L
        if platelet is not None and platelet < 75:
            bleeding_risk = True
            reason_3_parts.append(f"Platelet count {platelet} < 75 x10^9/L")

        # Uncontrolled hypertension (SBP >180 or DBP >110)
        if sbp is not None and sbp > 180:
            bleeding_risk = True
            reason_3_parts.append(f"Uncontrolled HTN: SBP={sbp} >180")
        if dbp is not None and dbp > 110:
            bleeding_risk = True
            reason_3_parts.append(f"Uncontrolled HTN: DBP={dbp} >110")

        criteria_details["3_bleeding_risk"] = {
            "result": bleeding_risk,
            "reason": "; ".join(reason_3_parts) if bleeding_risk else "No active bleeding or high bleeding risk identified",
        }
        if bleeding_risk:
            positive_criteria.append("Active bleeding or high bleeding risk")

        # --- Criterion 4: Supplemental oxygen >24 hrs ---
        needs_oxygen_24h = False
        reason_4 = ""
        # Check if SpO2 mentioned as low in physical exam or if oxygen orders
        # are non-PRN (i.e., continuous or scheduled >24h)
        if oxygen_orders:
            for o in oxygen_orders:
                freq = (o.get("frequency") or "").lower()
                name = (o.get("order_name") or "").lower()
                # Continuous or scheduled O2 suggests >24h need
                if freq in ["continuous", "q1h", "q2h", "q4h", "q6h", "q8h", "q12h", "tid", "bid"]:
                    needs_oxygen_24h = True
                    reason_4 = f"Oxygen order with frequency '{freq}' suggests >24h need"
                    break
            if not needs_oxygen_24h:
                # PRN oxygen typically doesn't require >24h
                reason_4 = "Oxygen ordered PRN only - does not indicate >24h requirement"
        else:
            reason_4 = "No supplemental oxygen ordered"

        # Also check physical exam for SpO2 < 90%
        spo2_match = re.search(r"spo2\s*(\d+)", physical_exam)
        if spo2_match:
            spo2_val = int(spo2_match.group(1))
            if spo2_val < 90:
                needs_oxygen_24h = True
                reason_4 = f"SpO2={spo2_val}% (<90%) suggests supplemental O2 >24h need"

        criteria_details["4_supplemental_oxygen"] = {
            "result": needs_oxygen_24h,
            "reason": reason_4,
        }
        if needs_oxygen_24h:
            positive_criteria.append("Supplemental oxygen required >24 hours")

        # --- Criterion 5: PE diagnosed while on anticoagulation ---
        pe_on_anticoag = False
        reason_5 = ""
        # If anticoagulant orders exist that started before the PE diagnosis time,
        # the patient was already on anticoagulation
        # Check admission_time vs first anticoagulant order
        adm_time_str = adm.get("admission_time", "")
        if anticoagulant_orders:
            # If past medical history mentions anticoagulation, they were on it before
            if any(
                kw in past_history
                for kw in ["anticoagul", "warfarin", "apixaban", "rivaroxaban",
                           "dabigatran", "edoxaban", "heparin", "enoxaparin", "lmwh"]
            ):
                pe_on_anticoag = True
                reason_5 = "Patient was on anticoagulation per past medical history"
            else:
                reason_5 = "Anticoagulation started after PE diagnosis (admission orders)"
        else:
            reason_5 = "No prior anticoagulation"

        criteria_details["5_pe_on_anticoagulation"] = {
            "result": pe_on_anticoag,
            "reason": reason_5,
        }
        if pe_on_anticoag:
            positive_criteria.append("PE diagnosed while on anticoagulation")

        # --- Criterion 6: Severe pain needing IV analgesia >24 hr ---
        needs_iv_analgesia = False
        reason_6 = ""
        if iv_analgesic_orders:
            needs_iv_analgesia = True
            reason_6 = f"IV analgesic ordered: {[r.get('order_name') for r in iv_analgesic_orders]}"
        else:
            reason_6 = "No IV analgesics ordered"

        criteria_details["6_iv_analgesia"] = {
            "result": needs_iv_analgesia,
            "reason": reason_6,
        }
        if needs_iv_analgesia:
            positive_criteria.append("Severe pain requiring IV analgesia >24 hours")

        # --- Criterion 7: Medical or social reason for admission >24 hr ---
        medical_social_admit = False
        reason_7_parts = []
        if has_malignancy:
            medical_social_admit = True
            reason_7_parts.append("Active malignancy")
        if has_infection:
            medical_social_admit = True
            reason_7_parts.append("Active infection")
        # Check for insufficient home support (in present_illness or personal_history)
        if any(
            kw in present_illness or kw in personal_history
            for kw in ["lives alone", "no support", "homeless", "no family", "limited support"]
        ):
            medical_social_admit = True
            reason_7_parts.append("Insufficient home support")

        criteria_details["7_medical_social_reason"] = {
            "result": medical_social_admit,
            "reason": "; ".join(reason_7_parts) if medical_social_admit else "No medical or social reason for >24hr admission identified",
        }
        if medical_social_admit:
            positive_criteria.append("Medical or social reason for admission >24 hours")

        # --- Criterion 8: Creatinine clearance <30 mL/min ---
        low_creatinine_clearance = False
        reason_8 = ""
        # Use CrCl calculated from Cockcroft-Gault if available, otherwise fall back to eGFR
        if crcl is not None:
            if crcl < 30:
                low_creatinine_clearance = True
                reason_8 = f"CrCl={crcl:.1f} mL/min (<30, indicating severely reduced renal function)"
            else:
                reason_8 = f"CrCl={crcl:.1f} mL/min (≥30, renal function adequate)"
        elif eGFR is not None:
            if eGFR < 30:
                low_creatinine_clearance = True
                reason_8 = f"eGFR={eGFR} mL/min/1.73m² (<30, indicating severely reduced renal function)"
            else:
                reason_8 = f"eGFR={eGFR} mL/min/1.73m² (≥30, renal function adequate)"
        else:
            reason_8 = "eGFR/CrCl not available - unable to assess; defaulting to NOT positive (clinician should verify)"

        criteria_details["8_low_creatinine_clearance"] = {
            "result": low_creatinine_clearance,
            "reason": reason_8,
        }
        if low_creatinine_clearance:
            positive_criteria.append("Creatinine clearance <30 mL/min")

        # --- Criterion 9: Severe liver impairment ---
        severe_liver = False
        reason_9 = ""
        if is_affirmed(past_history, ["cirrhosis", "liver failure", "hepatic failure", "severe liver", "end-stage liver"]):
            severe_liver = True
            reason_9 = "Severe liver impairment documented in past medical history"
        else:
            reason_9 = "No severe liver impairment documented"

        criteria_details["9_severe_liver_impairment"] = {
            "result": severe_liver,
            "reason": reason_9,
        }
        if severe_liver:
            positive_criteria.append("Severe liver impairment")

        # --- Criterion 10: Pregnant ---
        reason_10 = ""
        if gender and gender.lower() == "male":
            reason_10 = "Male patient - pregnancy not applicable"
        elif is_pregnant:
            reason_10 = "Patient is pregnant"
        else:
            reason_10 = "Not pregnant"

        criteria_details["10_pregnant"] = {
            "result": is_pregnant,
            "reason": reason_10,
        }
        if is_pregnant:
            positive_criteria.append("Pregnant")

        # --- Criterion 11: Documented HIT history ---
        reason_11 = ""
        if has_hit:
            reason_11 = "Heparin-induced thrombocytopenia (HIT) documented in diagnoses"
        elif is_affirmed(past_history, ["heparin-induced", "hit", "heparin induced thrombocytopenia"]):
            has_hit = True
            reason_11 = "HIT documented in past medical history"
        else:
            reason_11 = "No documented HIT history"

        criteria_details["11_hit_history"] = {
            "result": has_hit,
            "reason": reason_11,
        }
        if has_hit:
            positive_criteria.append("Documented HIT history")

        # ------------------------------------------------------------------
        # 8. Compute final score and eligibility
        # ------------------------------------------------------------------
        hestia_score = len(positive_criteria)
        eligibility = (
            "Eligible for outpatient treatment (Low risk)"
            if hestia_score == 0
            else f"Not eligible for outpatient treatment ({hestia_score} criterion/criteria positive)"
        )

        result = {
            "patient_id": patient_id,
            "hestia_score": hestia_score,
            "eligibility": eligibility,
            "positive_criteria": positive_criteria,
            "criteria_details": criteria_details,
        }

        print(json.dumps(result, indent=2, ensure_ascii=False))
        return result

    finally:
        await manager.cleanup()


def main():
    parser = argparse.ArgumentParser(
        description="Hestia Criteria for Outpatient Pulmonary Embolism Treatment"
    )
    parser.add_argument(
        "--patient_id", required=True, help="The unique patient identifier"
    )
    args = parser.parse_args()
    asyncio.run(evaluate_hestia(args.patient_id))


if __name__ == "__main__":
    main()
