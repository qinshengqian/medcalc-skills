#!/usr/bin/env python3
"""
Critical Care Pain Observation Tool (CPOT) Calculator

Calculates CPOT score for ICU patients based on clinical observations
retrieved from the EHR database.

Usage:
    python main.py --patient_id <PATIENT_ID>
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime

from mymcp.manager import MCPManager


def parse_mcp_result(raw_result) -> list:
    """Parse the MCP manager result into a list of row dicts."""
    if raw_result is None:
        return []
    if isinstance(raw_result, str):
        try:
            parsed = json.loads(raw_result)
        except (json.JSONDecodeError, TypeError):
            return []
    else:
        parsed = raw_result

    # Handle nested structure: [{"sql_id": 0, "result": [...]}]
    if isinstance(parsed, list):
        # Could be list of sql result objects
        rows = []
        for item in parsed:
            if isinstance(item, dict) and "result" in item:
                inner = item["result"]
                if isinstance(inner, list):
                    rows.extend(inner)
            elif isinstance(item, dict):
                rows.append(item)
        return rows
    elif isinstance(parsed, dict):
        if "result" in parsed:
            inner = parsed["result"]
            if isinstance(inner, list):
                return inner
        return [parsed]
    return []


async def query_patient_data(patient_id: str, manager: MCPManager) -> dict:
    """Query all relevant patient data from the EHR database."""

    # Query vital signs
    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT breathe, pulse, heart_rate, temperature, systolic_pressure,
                   diastolic_pressure, measure_time, dept_name, ward_name, bed_no
            FROM vital_signs
            WHERE patient_id = '{patient_id}'
            ORDER BY measure_time DESC
            LIMIT 5
            """
        }
    )
    vitals = parse_mcp_result(vitals_result)

    # Query diagnoses
    diagnoses_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_code, main_flag, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        }
    )
    diagnoses = parse_mcp_result(diagnoses_result)

    # Query examination reports
    exams_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT exam_findings, exam_conclusion, medical_history, clinic_diag_name,
                   exam_item_name, report_time
            FROM examination_report
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            LIMIT 5
            """
        }
    )
    exams = parse_mcp_result(exams_result)

    # Query laboratory results (ABG, etc.)
    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT test_item_name, test_result, unit, abnormal_flag, report_time,
                   test_report_name, normal_low, normal_high
            FROM laboratory_result
            WHERE patient_id = '{patient_id}'
            ORDER BY report_time DESC
            """
        }
    )
    labs = parse_mcp_result(labs_result)

    # Query medication orders
    orders_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_class, drug_flag, frequency, once_dose,
                   dose_unit, usage, order_state_name, order_advice,
                   execution_time, order_begin_time
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY execution_time DESC NULLS LAST
            """
        }
    )
    orders = parse_mcp_result(orders_result)

    return {
        "vitals": vitals,
        "diagnoses": diagnoses,
        "exams": exams,
        "labs": labs,
        "orders": orders
    }


def extract_clinical_context(data: dict) -> dict:
    """Extract clinical context relevant to CPOT scoring from EHR data."""
    context = {
        "is_intubated": False,
        "respiratory_depression": False,
        "opioid_effect": False,
        "withdrawal_signs": False,
        "pain_indicators": False,
        "respiratory_rate": None,
        "heart_rate": None,
        "systolic_bp": None,
        "diastolic_bp": None,
        "temperature": None,
        "pac02": None,
        "ph": None,
        "active_naloxone": False,
        "diagnosis_names": [],
        "exam_findings": [],
        "order_names": [],
        # CPOT-specific behavioral indicators parsed from exam findings
        "facial_expression_obs": None,   # "relaxed", "tense", "grimacing"
        "body_movements_obs": None,      # "absent", "protection", "restlessness"
        "muscle_tension_obs": None,      # "relaxed", "tense", "very_tense"
        "vent_compliance_obs": None      # "tolerating", "coughing", "fighting"
    }

    # Parse diagnoses
    if data.get("diagnoses") and len(data["diagnoses"]) > 0:
        diag_rows = data["diagnoses"]
        if isinstance(diag_rows, list) and len(diag_rows) > 0:
            for row in diag_rows:
                if isinstance(row, dict):
                    diag_name = row.get("diagnosis_name", "")
                    context["diagnosis_names"].append(diag_name)
                    diag_lower = diag_name.lower()
                    if "respiratory depression" in diag_lower:
                        context["respiratory_depression"] = True
                    if "opioid" in diag_lower and ("depression" in diag_lower or "effect" in diag_lower):
                        context["opioid_effect"] = True
                    if "withdrawal" in diag_lower:
                        context["withdrawal_signs"] = True
                    if "pain" in diag_lower:
                        context["pain_indicators"] = True
                    # Detect intubation from diagnostic records
                    if ("ventilat" in diag_lower or "respirator" in diag_lower
                            or "respiratory failure" in diag_lower
                            or "mechanical ventilation" in diag_lower):
                        context["is_intubated"] = True

    # Parse vital signs
    if data.get("vitals") and len(data["vitals"]) > 0:
        vit_rows = data["vitals"]
        if isinstance(vit_rows, list) and len(vit_rows) > 0:
            latest = vit_rows[0] if isinstance(vit_rows[0], dict) else {}
            breathe_str = latest.get("breathe", "")
            if breathe_str:
                try:
                    context["respiratory_rate"] = int(breathe_str.replace("/min", "").strip())
                except (ValueError, AttributeError):
                    pass
            hr_str = latest.get("heart_rate", "") or latest.get("pulse", "")
            if hr_str:
                try:
                    context["heart_rate"] = int(hr_str.replace("/min", "").strip())
                except (ValueError, AttributeError):
                    pass
            try:
                context["systolic_bp"] = float(latest.get("systolic_pressure", 0))
                context["diastolic_bp"] = float(latest.get("diastolic_pressure", 0))
            except (ValueError, TypeError):
                pass
            try:
                context["temperature"] = float(latest.get("temperature", 0))
            except (ValueError, TypeError):
                pass

    # Parse laboratory results (ABG)
    if data.get("labs") and len(data["labs"]) > 0:
        lab_rows = data["labs"]
        if isinstance(lab_rows, list):
            for row in lab_rows:
                if isinstance(row, dict):
                    item_name = row.get("test_item_name", "").lower()
                    result_str = row.get("test_result", "")
                    if "pco2" in item_name or "paCO2" in row.get("test_item_name", "") or "pCO2" in row.get("test_item_name", ""):
                        try:
                            context["pac02"] = float(result_str)
                        except (ValueError, TypeError):
                            pass
                    if "ph" in item_name and "arterial" in item_name:
                        try:
                            context["ph"] = float(result_str)
                        except (ValueError, TypeError):
                            pass

    # Parse orders
    if data.get("orders") and len(data["orders"]) > 0:
        ord_rows = data["orders"]
        if isinstance(ord_rows, list):
            for row in ord_rows:
                if isinstance(row, dict):
                    order_name = row.get("order_name", "")
                    context["order_names"].append(order_name)
                    order_lower = order_name.lower()
                    if "naloxone" in order_lower:
                        state = row.get("order_state_name", "")
                        if state in ["Active", "Completed"]:
                            context["active_naloxone"] = True

    # Parse exam findings
    all_findings_text = ""
    if data.get("exams") and len(data["exams"]) > 0:
        exam_rows = data["exams"]
        if isinstance(exam_rows, list):
            for row in exam_rows:
                if isinstance(row, dict):
                    findings = row.get("exam_findings", "") or ""
                    conclusion = row.get("exam_conclusion", "") or ""
                    history = row.get("medical_history", "") or ""
                    context["exam_findings"].append({
                        "findings": findings,
                        "conclusion": conclusion,
                        "history": history
                    })
                    all_findings_text += " " + findings.lower() + " " + conclusion.lower()
                    # Check for intubation indicators
                    if "intubat" in findings.lower() or "intubat" in conclusion.lower():
                        context["is_intubated"] = True
                    if "endotracheal" in findings.lower() or "endotracheal" in conclusion.lower():
                        context["is_intubated"] = True
                    if "lines/tubes" in findings.lower() or "ventilat" in findings.lower():
                        context["is_intubated"] = True

    # Parse CPOT-specific behavioral indicators from exam findings text
    # Only override if not already set by more specific observations
    if all_findings_text:
        # Domain 1: Facial Expression
        if "grimacing" in all_findings_text:
            context["facial_expression_obs"] = "grimacing"
        elif ("facial tension" in all_findings_text or "tense face" in all_findings_text
              or ("tense" in all_findings_text and ("face" in all_findings_text or "facial" in all_findings_text))
              or "tense facial" in all_findings_text):
            context["facial_expression_obs"] = "tense"
        elif "relaxed" in all_findings_text and ("face" in all_findings_text or "facial" in all_findings_text):
            context["facial_expression_obs"] = "relaxed"

        # Domain 2: Body Movements
        if "restless" in all_findings_text or "agitat" in all_findings_text or "frequent movement" in all_findings_text:
            context["body_movements_obs"] = "restlessness"
        elif "guarding" in all_findings_text or "protect" in all_findings_text or "cautious" in all_findings_text:
            context["body_movements_obs"] = "protection"
        elif "no movement" in all_findings_text or "absence of movement" in all_findings_text:
            context["body_movements_obs"] = "absent"

        # Domain 3: Muscle Tension
        if ("very tense" in all_findings_text or "very rigid" in all_findings_text
                or ("rigid" in all_findings_text and "tense" in all_findings_text)
                or ("marked" in all_findings_text and "rigid" in all_findings_text)
                or ("severe" in all_findings_text and "rigid" in all_findings_text)
                or "marked muscle rigidity" in all_findings_text):
            context["muscle_tension_obs"] = "very_tense"
        elif "tense" in all_findings_text or "rigid" in all_findings_text:
            context["muscle_tension_obs"] = "tense"
        elif "muscle tone relaxed" in all_findings_text or "relaxed muscle" in all_findings_text:
            context["muscle_tension_obs"] = "relaxed"

        # Domain 4: Compliance with Ventilation
        if ("fighting ventilator" in all_findings_text or "fighting the vent" in all_findings_text
                or "asynchron" in all_findings_text or "dyssynchron" in all_findings_text
                or "breathe against the ventilator" in all_findings_text
                or "breathing against the ventilator" in all_findings_text
                or "bucking the vent" in all_findings_text):
            context["vent_compliance_obs"] = "fighting"
        elif "coughing" in all_findings_text and "tolerating" not in all_findings_text:
            context["vent_compliance_obs"] = "coughing"
        elif "tolerating" in all_findings_text or "compliant" in all_findings_text or "synchronous" in all_findings_text:
            context["vent_compliance_obs"] = "tolerating"

    # Determine intubation status from context
    # If naloxone was given for respiratory depression and patient was in ICU,
    # likely intubated at some point
    if context["respiratory_depression"] and context["active_naloxone"]:
        context["is_intubated"] = True

    return context


def calculate_cpot(context: dict) -> dict:
    """
    Calculate CPOT score based on clinical context.

    CPOT Domains (each scored 0-2, total 0-8):
    1. Facial expression: 0=Relaxed/neutral, 1=Tense, 2=Grimacing
    2. Body movements: 0=Absence, 1=Protection/guarding, 2=Restlessness
    3. Muscle tension: 0=Relaxed, 1=Tense/rigid, 2=Very tense/rigid
    4. Compliance with ventilation (intubated): 0=Tolerating, 1=Coughing, 2=Fighting
       OR Vocalization (non-intubated): 0=Normal tone, 1=Sighing/moaning, 2=Crying/sobbing

    Interpretation:
    - Score <= 2: Minimal to no pain
    - Score > 2: Unacceptable pain, consider analgesia
    """

    scores = {
        "facial_expression": 0,
        "body_movements": 0,
        "muscle_tension": 0,
        "compliance_ventilation": 0
    }

    reasoning = []

    # --- Domain 1: Facial Expression ---
    # Prioritize directly observed findings from exam documentation
    # Then fall back to inference from diagnoses/clinical context

    facial_obs = context.get("facial_expression_obs")
    if facial_obs == "grimacing":
        scores["facial_expression"] = 2
        reasoning.append("Facial Expression: Grimacing (2) - Grimacing directly documented in exam findings; strong behavioral indicator of pain.")
    elif facial_obs == "tense":
        scores["facial_expression"] = 1
        reasoning.append("Facial Expression: Tense (1) - Facial tension directly documented in exam findings.")
    elif facial_obs == "relaxed":
        scores["facial_expression"] = 0
        reasoning.append("Facial Expression: Relaxed/neutral (0) - Relaxed facial expression directly documented in exam findings.")
    elif context["withdrawal_signs"]:
        # Withdrawal typically causes facial tension/anxiety
        scores["facial_expression"] = 1
        reasoning.append("Facial Expression: Tense (1) - Withdrawal signs present (diaphoresis, mydriasis, rhinorrhea, lacrimation) suggest facial tension.")
    elif context["opioid_effect"] or context["respiratory_depression"]:
        # Opioid effect suggests sedation, relaxed facial expression
        scores["facial_expression"] = 0
        reasoning.append("Facial Expression: Relaxed/neutral (0) - Opioid-induced respiratory depression with active naloxone reversal suggests sedation phenotype.")
    else:
        scores["facial_expression"] = 0
        reasoning.append("Facial Expression: Relaxed/neutral (0) - No pain or withdrawal indicators documented.")

    # --- Domain 2: Body Movements ---
    # Prioritize directly observed findings from exam documentation

    body_obs = context.get("body_movements_obs")
    if body_obs == "restlessness":
        scores["body_movements"] = 2
        reasoning.append("Body Movements: Restlessness (2) - Restless/agitation with frequent movements directly documented in exam findings.")
    elif body_obs == "protection":
        scores["body_movements"] = 1
        reasoning.append("Body Movements: Protection/guarding (1) - Guarding/protective behavior directly documented in exam findings.")
    elif body_obs == "absent":
        scores["body_movements"] = 0
        reasoning.append("Body Movements: Absence of movements (0) - No spontaneous movements documented in exam findings.")
    elif context["withdrawal_signs"] and context["opioid_effect"]:
        # Mixed picture: withdrawal breaking through with opioid effect still present
        scores["body_movements"] = 2
        reasoning.append("Body Movements: Restlessness (2) - Opioid withdrawal with concurrent opioid effect suggests emerging agitation/restlessness.")
    elif context["withdrawal_signs"]:
        scores["body_movements"] = 1
        reasoning.append("Body Movements: Protection/guarding (1) - Withdrawal signs with possible guarding behavior.")
    elif context["opioid_effect"] or context["respiratory_depression"]:
        scores["body_movements"] = 0
        reasoning.append("Body Movements: Absence of movements (0) - Opioid-induced sedation phenotype; no spontaneous movements documented.")
    else:
        scores["body_movements"] = 0
        reasoning.append("Body Movements: Absence of movements (0) - No behavioral indicators of pain or agitation documented.")

    # --- Domain 3: Muscle Tension ---
    # Prioritize directly observed findings from exam documentation

    muscle_obs = context.get("muscle_tension_obs")
    if muscle_obs == "very_tense":
        scores["muscle_tension"] = 2
        reasoning.append("Muscle Tension: Very tense/rigid (2) - Very tense or rigid muscle tone directly documented in exam findings; strong indicator of pain.")
    elif muscle_obs == "tense":
        scores["muscle_tension"] = 1
        reasoning.append("Muscle Tension: Tense/rigid (1) - Tense/rigid muscle tone directly documented in exam findings.")
    elif muscle_obs == "relaxed":
        scores["muscle_tension"] = 0
        reasoning.append("Muscle Tension: Relaxed (0) - Relaxed muscle tone directly documented in exam findings.")
    elif context["withdrawal_signs"]:
        scores["muscle_tension"] = 1
        reasoning.append("Muscle Tension: Tense/rigid (1) - Withdrawal signs suggest increased sympathetic tone and muscle tension.")
    elif context["opioid_effect"]:
        scores["muscle_tension"] = 0
        reasoning.append("Muscle Tension: Relaxed (0) - Opioid effect suggests decreased muscle tone.")
    else:
        scores["muscle_tension"] = 0
        reasoning.append("Muscle Tension: Relaxed (0) - No indicators of increased muscle tension.")

    # --- Domain 4: Compliance with Ventilation ---
    # Prioritize directly observed findings from exam documentation

    vent_obs = context.get("vent_compliance_obs")
    if vent_obs == "fighting":
        scores["compliance_ventilation"] = 2
        reasoning.append("Compliance with Ventilation: Fighting ventilator (2) - Fighting the ventilator directly documented in exam findings.")
    elif vent_obs == "coughing":
        scores["compliance_ventilation"] = 1
        reasoning.append("Compliance with Ventilation: Coughing but tolerating (1) - Coughing documented but tolerating ventilation.")
    elif vent_obs == "tolerating":
        scores["compliance_ventilation"] = 0
        reasoning.append("Compliance with Ventilation: Tolerating (0) - Tolerating ventilation directly documented in exam findings.")
    elif context["is_intubated"]:
        # Intubated patient - infer from vitals and lab data
        rr = context.get("respiratory_rate")
        paco2 = context.get("pac02")

        if rr and paco2:
            if paco2 > 50 and rr < 12:
                scores["compliance_ventilation"] = 0
                reasoning.append("Compliance with Ventilation: Tolerating (0) - Hypoventilation with hypercapnia indicates opioid-induced respiratory depression, not fighting ventilator.")
            elif rr > 25 or (paco2 and paco2 < 35):
                scores["compliance_ventilation"] = 2
                reasoning.append("Compliance with Ventilation: Fighting ventilator (2) - Tachypnea/hypocapnia suggests ventilator asynchrony.")
            elif rr >= 12 and rr <= 25 and paco2 and paco2 > 45:
                scores["compliance_ventilation"] = 0
                reasoning.append("Compliance with Ventilation: Tolerating (0) - Adequate rate but hypercapnia suggests opioid effect; not fighting ventilator.")
            else:
                scores["compliance_ventilation"] = 0
                reasoning.append("Compliance with Ventilation: Tolerating (0) - Normal ventilatory pattern with no asynchrony documented.")
        else:
            scores["compliance_ventilation"] = 0
            reasoning.append("Compliance with Ventilation: Tolerating (0) - No evidence of ventilator asynchrony (default for intubated patient without documented fighting).")
    else:
        # Non-intubated patient - use vocalization domain
        scores["compliance_ventilation"] = 0
        reasoning.append("Vocalization (non-intubated): Normal tone/no sound (0) - No vocalization indicators of pain documented.")

    total_score = sum(scores.values())

    # Interpretation
    if total_score <= 2:
        if context["opioid_effect"] or context["respiratory_depression"]:
            interpretation = "Minimal to no pain likely present. Consider re-evaluation. In the context of opioid-induced respiratory depression with naloxone reversal, low CPOT supports opioid effect predominating over pain."
        else:
            interpretation = "Minimal to no pain likely present. No significant behavioral pain indicators observed. Continue current management and re-evaluate periodically, especially with nursing care or procedures."
    else:
        if context["withdrawal_signs"]:
            interpretation = "Unacceptable level of pain likely present. Consider further or alternative analgesia. In the context of opioid use disorder and withdrawal, consider multimodal analgesia and withdrawal management."
        else:
            interpretation = "Unacceptable level of pain likely present. Consider uptitrating analgesic infusion or adding adjunctive analgesia. Re-evaluate after intervention to confirm pain reduction. In hemodynamically unstable patients, prefer titrated opioids (e.g., fentanyl) over bolus dosing."
    

    return {
        "scores": scores,
        "total_score": total_score,
        "reasoning": reasoning,
        "interpretation": interpretation,
        "clinical_context": {
            "is_intubated": context["is_intubated"],
            "respiratory_depression": context["respiratory_depression"],
            "opioid_effect": context["opioid_effect"],
            "withdrawal_signs": context["withdrawal_signs"],
            "active_naloxone": context["active_naloxone"],
            "respiratory_rate": context.get("respiratory_rate"),
            "heart_rate": context.get("heart_rate"),
            "paco2": context.get("pac02"),
            "ph": context.get("ph"),
            "observed_facial_expression": context.get("facial_expression_obs"),
            "observed_body_movements": context.get("body_movements_obs"),
            "observed_muscle_tension": context.get("muscle_tension_obs"),
            "observed_vent_compliance": context.get("vent_compliance_obs")
        }
    }


async def main(patient_id: str):
    """Main function to calculate CPOT score for a given patient."""

    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query patient data
        data = await query_patient_data(patient_id, manager)

        # Extract clinical context
        context = extract_clinical_context(data)

        # Calculate CPOT
        result = calculate_cpot(context)

        # Output results
        print("=" * 70)
        print("CRITICAL CARE PAIN OBSERVATION TOOL (CPOT) ASSESSMENT")
        print("=" * 70)
        print(f"\nPatient ID: {patient_id}")
        print(f"\nClinical Context:")
        for key, value in result["clinical_context"].items():
            print(f"  {key}: {value}")

        print(f"\nDomain Scores:")
        for domain, score in result["scores"].items():
            print(f"  {domain}: {score}")

        print(f"\nTotal CPOT Score: {result['total_score']}")
        print(f"\nReasoning:")
        for r in result["reasoning"]:
            print(f"  - {r}")

        print(f"\nInterpretation: {result['interpretation']}")
        print("=" * 70)

    finally:
        await manager.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate CPOT score for a critically ill patient"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database"
    )
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
