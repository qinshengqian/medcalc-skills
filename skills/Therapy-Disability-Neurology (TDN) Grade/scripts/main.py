#!/usr/bin/env python3
"""
Therapy-Disability-Neurology (TDN) Grade Calculator

Classifies severity of adverse events after neurosurgery based on:
- Therapy required (T)
- Disability level (D)
- Neurological deficits (N)

TDN Grade = min(T + D + N, 5)
"""

import argparse
import asyncio
import json
import os
import re
import sys

from mymcp.manager import MCPManager


async def fetch_patient_data(patient_id: str) -> dict:
    """Fetch relevant patient data from EHR database using MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission records for clinical context
    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT present_illness, physical_examination, accessory_examination,
                   supplementary_diagnosis, document_content, chief_complaints
            FROM admission_record
            WHERE patient_id = '{patient_id}'
            ORDER BY record_time DESC
            LIMIT 1
            """
        }
    )

    # Query diagnostic records for adverse event diagnoses
    diagnostic_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT diagnosis_name, diagnosis_class_name, diagnosis_time
            FROM diagnostic_record
            WHERE patient_id = '{patient_id}'
            ORDER BY diagnosis_time DESC
            """
        }
    )

    # Query inpatient orders for therapies administered
    orders_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT order_name, order_class, frequency, order_advice, order_type
            FROM order_inpatient
            WHERE patient_id = '{patient_id}'
            ORDER BY submit_time DESC
            """
        }
    )

    # Query anesthesia records for surgical context
    anesthesia_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={
            "query": f"""
            SELECT propose_surgery_name, intraoperative_surgical_name,
                   anesthesia_type, go_after_operation, blood_lossed
            FROM anethesia_record
            WHERE patient_id = '{patient_id}'
            ORDER BY anesthesia_start_time DESC
            LIMIT 1
            """
        }
    )

    await manager.cleanup()

    # Parse results - handle various MCP response formats
    def parse_result(result):
        # Debug: print type and a snippet
        print(f"[DEBUG] parse_result input type: {type(result)}")
        if isinstance(result, str):
            snippet = result[:500] if len(result) > 500 else result
            print(f"[DEBUG] parse_result string snippet: {snippet}")
            try:
                parsed = json.loads(result)
                return parse_result(parsed)  # Recurse with parsed object
            except (json.JSONDecodeError, TypeError):
                return []
        elif isinstance(result, dict):
            # Check for nested result structures
            if "result" in result:
                inner = result["result"]
                if isinstance(inner, str):
                    try:
                        inner = json.loads(inner)
                    except (json.JSONDecodeError, TypeError):
                        return []
                if isinstance(inner, list):
                    return inner
                if isinstance(inner, dict):
                    # Could be a single record or another wrapper
                    return [inner]
                return parse_result(inner)
            # If it looks like a database row, wrap in list
            return [result]
        elif isinstance(result, list):
            if len(result) > 0 and isinstance(result[0], dict):
                # Check if it's a SQL result wrapper
                first = result[0]
                if "result" in first:
                    inner = first["result"]
                    if isinstance(inner, str):
                        try:
                            inner = json.loads(inner)
                        except (json.JSONDecodeError, TypeError):
                            return []
                    if isinstance(inner, list):
                        return inner
                    if isinstance(inner, dict):
                        return [inner]
                    return parse_result(inner)
                # Looks like actual data rows
                return result
            return result
        return []

    admission_data = parse_result(admission_result)
    diagnostic_data = parse_result(diagnostic_result)
    orders_data = parse_result(orders_result)
    anesthesia_data = parse_result(anesthesia_result)

    print(f"[DEBUG] admission_data count: {len(admission_data)}")
    print(f"[DEBUG] diagnostic_data count: {len(diagnostic_data)}")
    print(f"[DEBUG] orders_data count: {len(orders_data)}")
    print(f"[DEBUG] anesthesia_data count: {len(anesthesia_data)}")
    if admission_data:
        print(f"[DEBUG] admission_data keys: {list(admission_data[0].keys()) if admission_data else 'N/A'}")

    return {
        "admission": admission_data,
        "diagnostics": diagnostic_data,
        "orders": orders_data,
        "anesthesia": anesthesia_data,
    }


def assess_therapy_level(data: dict) -> tuple:
    """
    Assess Therapy Level (T) based on treatments administered for the adverse event.

    Levels:
    0 - No treatment beyond allowed modalities (antiemetics, antipyretics, analgesics,
        diuretics, electrolytes, bedside wound care)
    1 - Requiring pharmacological treatment, blood transfusion, or TPN
    2 - Requiring surgical, endoscopic, or radiologic intervention
    3 - Life-threatening, requiring ICU management
    4 - Resulting in death
    """
    allowed_therapies = {
        "acetaminophen", "paracetamol", "ibuprofen", "naproxen",  # analgesics
        "ondansetron", "metoclopramide",  # antiemetics
        "acetaminophen/codeine", "tramadol",  # mild analgesics
        "dexamethasone",  # corticosteroid for edema (diuretic-like in neuro)
        "mannitol", "furosemide",  # diuretics
    }

    icu_keywords = ["icu", "intensive care", "critical care", "life-threatening"]
    surgical_keywords = ["surgical", "endoscopic", "radiologic intervention",
                        "reoperation", "re-exploration", "evacuation", "craniotomy"]
    death_keywords = ["death", "expired", "mortality"]
    transfusion_keywords = ["transfusion", "blood product", "packed red blood cell",
                           "fresh frozen plasma", "platelet transfusion"]
    tpn_keywords = ["total parenteral nutrition", "tpn"]

    orders = data.get("orders", [])
    admission_text = ""
    for rec in data.get("admission", []):
        for key in ["document_content", "present_illness", "supplementary_diagnosis"]:
            if rec.get(key):
                admission_text += " " + str(rec[key]).lower()

    # Check for death
    for kw in death_keywords:
        if kw in admission_text:
            return 4, "Adverse event resulting in death"

    # Check for ICU / life-threatening
    for kw in icu_keywords:
        if kw in admission_text:
            return 3, "Life-threatening adverse event requiring ICU management"

    # Check for surgical/endoscopic/radiologic intervention
    for kw in surgical_keywords:
        if kw in admission_text:
            return 2, "Adverse event requiring surgical/endoscopic/radiologic intervention"

    # Check for blood transfusion or TPN
    for kw in transfusion_keywords + tpn_keywords:
        if kw in admission_text:
            return 1, "Adverse event requiring blood transfusion or TPN"

    # Check medication orders
    non_allowed_meds = []
    for order in orders:
        order_name = str(order.get("order_name", "")).lower()
        order_class = str(order.get("order_class", "")).lower()

        if order_class == "medication":
            is_allowed = any(
                allowed in order_name for allowed in allowed_therapies
            )
            if not is_allowed:
                non_allowed_meds.append(order.get("order_name", ""))

    if non_allowed_meds:
        return 1, f"Adverse event requiring pharmacological treatment beyond allowed modalities: {', '.join(non_allowed_meds)}"

    # Check if only allowed therapies were used
    has_allowed_med = False
    for order in orders:
        order_name = str(order.get("order_name", "")).lower()
        order_class = str(order.get("order_class", "")).lower()
        if order_class == "medication":
            if any(allowed in order_name for allowed in allowed_therapies):
                has_allowed_med = True

    if has_allowed_med or any(
        kw in admission_text
        for kw in ["analgesic", "headache controlled", "oral analgesic", "improving"]
    ):
        return 0, "Adverse event managed with allowed modalities only (analgesics/antipyretics/diuretics/electrolytes)"

    return 0, "No treatment required beyond observation"


def assess_disability_level(data: dict) -> tuple:
    """
    Assess Disability Level (D) based on functional impact of the adverse event.
    IMPORTANT: This assesses disability CAUSED BY the adverse event, not baseline/pre-existing disability.

    Levels:
    0 - No disability
    1 - Minor disability (e.g., requires minor assistance with ADLs)
    2 - Moderate disability (e.g., requires significant assistance with ADLs)
    3 - Severe disability (e.g., fully dependent for ADLs)
    4 - Death
    """
    admission_text = ""
    for rec in data.get("admission", []):
        for key in ["document_content", "present_illness", "physical_examination"]:
            if rec.get(key):
                admission_text += " " + str(rec[key]).lower()

    # Check for death
    death_keywords = ["death", "expired", "mortality"]
    for kw in death_keywords:
        if kw in admission_text:
            return 4, "Death"

    # Check for explicit statements of no disability from the adverse event
    no_ae_disability_keywords = [
        "no new neurologic deficits",
        "no new deficits",
        "no new disability",
        "no deficit from",
        "complication" in admission_text and "improving" in admission_text,
        "no functional decline",
    ]
    # If the AE is documented as improving with no new deficits, D=0
    if ("no new neurologic deficits" in admission_text or
        "no new deficits" in admission_text or
        "no functional decline" in admission_text):
        return 0, "No disability attributable to the adverse event"

    # Check for adverse-event-specific disability indicators
    # Look for disability explicitly linked to the procedure/complication
    ae_disability_patterns = [
        ("post-procedural" in admission_text and "dependent" in admission_text),
        ("complication" in admission_text and "unable" in admission_text),
        ("post-operative" in admission_text and "assistance" in admission_text),
    ]
    if any(ae_disability_patterns):
        return 1, "Minor disability attributable to the adverse event"

    # Check for severe disability from AE
    severe_keywords = ["fully dependent", "bedbound", "vegetative", "comatose"]
    for kw in severe_keywords:
        if kw in admission_text:
            return 3, "Severe disability - fully dependent for ADLs"

    # Check for moderate disability from AE
    moderate_keywords = ["significant assistance", "requires substantial help",
                        "mostly dependent", "wheelchair"]
    for kw in moderate_keywords:
        if kw in admission_text:
            return 2, "Moderate disability - requires significant assistance with ADLs"

    # Check for minor disability from AE
    minor_keywords = ["minor assistance", "requires minor help", "some assistance",
                      "uses handrail", "assistance with transfers", "assistance with stairs",
                      "occasional urinary"]
    for kw in minor_keywords:
        if kw in admission_text:
            return 1, "Minor disability - requires minor assistance with some ADLs"

    # Check for independence
    independent_keywords = ["fully independent", "independent in adls",
                           "no assistance", "independent in basic self-care"]
    for kw in independent_keywords:
        if kw in admission_text:
            return 0, "No disability"

    return 0, "No significant disability identified from the adverse event"


def assess_neurology_level(data: dict) -> tuple:
    """
    Assess Neurology Level (N) based on neurological deficits from the adverse event.

    Levels:
    0 - No new neurological deficit
    1 - Minor neurological deficit (e.g., mild sensory change, slight weakness)
    2 - Moderate neurological deficit (e.g., cranial nerve palsy, hemiparesis)
    3 - Severe neurological deficit (e.g., coma, paraplegia)
    4 - Death due to neurological cause
    """
    admission_text = ""
    for rec in data.get("admission", []):
        for key in ["document_content", "physical_examination", "special_examination",
                    "present_illness", "accessory_examination"]:
            if rec.get(key):
                admission_text += " " + str(rec[key]).lower()

    # Check for death from neurological cause
    death_neuro_keywords = ["death due to", "neurological death", "brain death"]
    for kw in death_neuro_keywords:
        if kw in admission_text:
            return 4, "Death due to neurological cause"

    # Check for severe deficit
    severe_keywords = ["coma", "paraplegia", "quadriplegia", "locked-in",
                       "severe deficit", "dense hemiplegia"]
    for kw in severe_keywords:
        if kw in admission_text:
            return 3, "Severe neurological deficit"

    # Check for moderate deficit
    moderate_keywords = ["hemiparesis", "cranial nerve palsy", "aphasia",
                         "moderate weakness", "new focal deficit"]
    for kw in moderate_keywords:
        if kw in admission_text:
            return 2, "Moderate neurological deficit"

    # Check for minor deficit
    # Only count deficits related to the adverse event, not pre-existing conditions
    minor_deficit_keywords = ["new mild weakness", "mild sensory change",
                              "slight weakness", "new sensory deficit"]
    no_new_deficit_keywords = ["no new neurologic deficits", "no new deficits",
                               "no focal deficits", "cn ii\u2013xii intact",
                               "cranial nerves ii-xii intact", "strength 5/5",
                               "no deficit"]

    # First check if there are explicit statements of no new deficit
    for kw in no_new_deficit_keywords:
        if kw in admission_text:
            return 0, "No new neurological deficit attributable to the adverse event"

    # Then check for minor deficits
    for kw in minor_deficit_keywords:
        if kw in admission_text:
            return 1, "Minor neurological deficit"

    # Default: if neuro exam is documented as intact/normal, assume no new deficit
    if "strength 5/5" in admission_text or "intact" in admission_text:
        return 0, "No new neurological deficit - neuro exam intact"

    return 0, "No new neurological deficit identified"


def calculate_tdn(data: dict) -> dict:
    """Calculate the TDN Grade from patient data."""
    therapy_level, therapy_reason = assess_therapy_level(data)
    disability_level, disability_reason = assess_disability_level(data)
    neurology_level, neurology_reason = assess_neurology_level(data)

    tdn_score = min(therapy_level + disability_level + neurology_level, 5)

    # Interpret severity
    severity_map = {
        0: "None",
        1: "Mild",
        2: "Moderate",
        3: "Significant",
        4: "Severe",
        5: "Critical",
    }

    return {
        "therapy_level": therapy_level,
        "therapy_reason": therapy_reason,
        "disability_level": disability_level,
        "disability_reason": disability_reason,
        "neurology_level": neurology_level,
        "neurology_reason": neurology_reason,
        "tdn_score": tdn_score,
        "tdn_grade": tdn_score,
        "severity": severity_map.get(tdn_score, "Unknown"),
    }


async def main(patient_id: str):
    """Main function to compute TDN Grade for a given patient."""
    data = await fetch_patient_data(patient_id)
    result = calculate_tdn(data)

    print("=" * 60)
    print("Therapy-Disability-Neurology (TDN) Grade Assessment")
    print("=" * 60)
    print(f"Patient ID: {patient_id}")
    print()
    print(f"Therapy Level (T): {result['therapy_level']}")
    print(f"  Reason: {result['therapy_reason']}")
    print()
    print(f"Disability Level (D): {result['disability_level']}")
    print(f"  Reason: {result['disability_reason']}")
    print()
    print(f"Neurology Level (N): {result['neurology_level']}")
    print(f"  Reason: {result['neurology_reason']}")
    print()
    print(f"TDN Score: {result['therapy_level']} + {result['disability_level']} + {result['neurology_level']} = {result['tdn_score']}")
    print(f"TDN Grade: {result['tdn_grade']}")
    print(f"Severity: {result['severity']}")
    print("=" * 60)

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Calculate Therapy-Disability-Neurology (TDN) Grade"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="The unique patient identifier in the EHR database",
    )
    args = parser.parse_args()

    result = asyncio.run(main(args.patient_id))
    json.dump(result, sys.stdout, indent=2)
    print()