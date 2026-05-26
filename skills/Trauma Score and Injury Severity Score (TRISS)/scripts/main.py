#!/usr/bin/env python3
"""
TRISS (Trauma and Injury Severity Score) Calculator

Estimates probability of survival for trauma patients using ISS, RTS, age, and mechanism.
"""

import argparse
import asyncio
import json
import math
import os
import re

from mymcp.manager import MCPManager


async def execute_sql(query: str) -> list:
    """Execute a read-only SQL query via MCP."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()
    try:
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": query}
        )
        data = json.loads(result)
        return data[0]["result"] if data else []
    finally:
        await manager.cleanup()


def code_gcs(gcs: int) -> float:
    """Code GCS value for RTS calculation."""
    if gcs >= 13:
        return 4
    elif gcs >= 9:
        return 3
    elif gcs >= 6:
        return 2
    elif gcs >= 4:
        return 1
    else:
        return 0


def code_sbp(sbp: float) -> float:
    """Code systolic blood pressure for RTS calculation."""
    if sbp >= 89:
        return 4
    elif sbp >= 76:
        return 3
    elif sbp >= 50:
        return 2
    elif sbp >= 1:
        return 1
    else:
        return 0


def code_rr(rr: float) -> float:
    """Code respiratory rate for RTS calculation."""
    if 10 <= rr <= 29:
        return 4
    elif rr >= 30:
        return 3
    elif 6 <= rr <= 9:
        return 2
    elif 1 <= rr <= 5:
        return 1
    else:
        return 0


def extract_gcs_from_text(text: str) -> int:
    """Extract or infer GCS from clinical text."""
    # Try direct GCS mention
    gcs_match = re.search(r'GCS\s*(\d+)', text, re.IGNORECASE)
    if gcs_match:
        return int(gcs_match.group(1))

    # Try GCS components pattern (E_V_M_)
    e_match = re.search(r'E(\d+)', text)
    v_match = re.search(r'V(\d+)', text)
    m_match = re.search(r'M(\d+)', text)
    if e_match and v_match and m_match:
        return int(e_match.group(1)) + int(v_match.group(1)) + int(m_match.group(1))

    # Infer from clinical descriptions
    text_lower = text.lower()

    # Motor response
    if 'obeys command' in text_lower or 'obeying command' in text_lower:
        motor = 6
    elif 'localizes pain' in text_lower or 'localizing' in text_lower:
        motor = 5
    elif 'withdraws' in text_lower or 'withdrawal' in text_lower:
        motor = 4
    elif 'abnormal flexion' in text_lower or 'decorticate' in text_lower or 'flexion to pain' in text_lower:
        motor = 3
    elif 'extension' in text_lower or 'decerebrate' in text_lower:
        motor = 2
    elif 'no response' in text_lower or 'flaccid' in text_lower or 'no motor' in text_lower:
        motor = 1
    else:
        motor = 5  # default moderate

    # Verbal response
    if 'oriented' in text_lower or 'alert' in text_lower:
        verbal = 5
    elif 'confused' in text_lower or 'disoriented' in text_lower:
        verbal = 4
    elif 'inappropriate words' in text_lower:
        verbal = 3
    elif 'incomprehensible' in text_lower or 'moaning' in text_lower or 'groaning' in text_lower:
        verbal = 2
    elif 'no verbal response' in text_lower or 'intubated' in text_lower:
        verbal = 1
    else:
        verbal = 4  # default moderate

    # Eye opening
    if 'spontaneous' in text_lower and 'eye' in text_lower:
        eyes = 4
    elif 'opens eyes to voice' in text_lower or 'eyes to voice' in text_lower or 'eyes open to voice' in text_lower or 'open eyes to voice' in text_lower:
        eyes = 3
    elif 'opens eyes to pain' in text_lower or 'eyes to pain' in text_lower or 'eyes open to pain' in text_lower or 'open eyes to pain' in text_lower or 'eye opening to pain' in text_lower:
        eyes = 2
    elif 'no eye opening' in text_lower or 'eyes closed' in text_lower:
        eyes = 1
    else:
        # Infer from overall consciousness level
        if motor >= 5 and verbal >= 4:
            eyes = 3  # likely opens to voice
        elif motor >= 4:
            eyes = 2  # likely opens to pain
        else:
            eyes = 1

    return eyes + verbal + motor


async def calculate_triss(patient_id: str, iss: float, mechanism: str, age_override: int = None, gcs_override: int = None):
    """Main TRISS calculation logic."""

    # --- Fetch vital signs ---
    vs_query = f"""
    SELECT systolic_pressure, breathe
    FROM vital_signs
    WHERE patient_id = '{patient_id}'
    ORDER BY measure_time DESC
    LIMIT 1
    """
    vs_results = await execute_sql(vs_query)

    if not vs_results:
        print(f"ERROR: No vital signs found for patient {patient_id}")
        return

    # Extract numeric values from strings that may include units
    sbp_str = str(vs_results[0]['systolic_pressure'])
    rr_str = str(vs_results[0]['breathe'])
    sbp_match = re.search(r'([\d.]+)', sbp_str)
    rr_match = re.search(r'([\d.]+)', rr_str)
    if not sbp_match:
        print(f"ERROR: Could not parse SBP from '{sbp_str}'")
        return
    if not rr_match:
        print(f"ERROR: Could not parse RR from '{rr_str}'")
        return
    sbp = float(sbp_match.group(1))
    rr = float(rr_match.group(1))

    # --- Fetch GCS and age from admission record ---
    adm_query = f"""
    SELECT physical_examination, present_illness
    FROM admission_record
    WHERE patient_id = '{patient_id}'
    LIMIT 1
    """
    adm_results = await execute_sql(adm_query)

    gcs = None
    age = None

    if adm_results:
        phys_exam = adm_results[0].get('physical_examination', '') or ''
        present_illness = adm_results[0].get('present_illness', '') or ''
        combined_text = phys_exam + ' ' + present_illness
        gcs = extract_gcs_from_text(combined_text)

    # --- Fetch age from examination_report ---
    age_query = f"""
    SELECT patient_age, patient_age_unit
    FROM examination_report
    WHERE patient_id = '{patient_id}'
    LIMIT 1
    """
    age_results = await execute_sql(age_query)

    if age_results:
        patient_age = age_results[0].get('patient_age')
        age_unit = age_results[0].get('patient_age_unit', '')
        if patient_age is not None and 'year' in (age_unit or '').lower():
            age = int(patient_age)

    # Use age_override as fallback if EHR age is unavailable
    if age is None and age_override is not None:
        age = age_override
        print(f"  Note: Age derived from CLI override ({age} years) - EHR age unavailable")

    # Use gcs_override as fallback if EHR GCS is unavailable or seems incorrect
    if gcs_override is not None:
        if gcs is not None and gcs != gcs_override:
            print(f"  Note: GCS override applied ({gcs_override}) - EHR-extracted GCS was {gcs}")
        gcs = gcs_override

    if gcs is None:
        print("ERROR: Could not determine GCS")
        return

    if age is None:
        print("ERROR: Could not determine age (EHR age missing and no --age override provided)")
        return

    # --- Calculate RTS ---
    gcs_coded = code_gcs(gcs)
    sbp_coded = code_sbp(sbp)
    rr_coded = code_rr(rr)

    rts = 0.9368 * gcs_coded + 0.7326 * sbp_coded + 0.2908 * rr_coded

    # --- Age coefficient ---
    age_coeff = 1 if age >= 55 else 0

    # --- TRISS coefficients ---
    mechanism = mechanism.lower()
    if mechanism == 'penetrating':
        b = -2.5355 + 0.9934 * rts + (-0.0651) * iss + (-1.1360) * age_coeff
    else:  # blunt
        b = -0.4499 + 0.8085 * rts + (-0.0835) * iss + (-1.7430) * age_coeff

    # --- Probability of survival ---
    ps = 1 / (1 + math.exp(-b))

    # --- Output results ---
    print("=" * 60)
    print("TRISS (Trauma and Injury Severity Score) Calculator")
    print("=" * 60)
    print()
    print("--- Input Parameters ---")
    print(f"  Patient ID:           {patient_id}")
    print(f"  Age:                  {age} years ({'< 55' if age < 55 else '>= 55'})")
    print(f"  Mechanism:            {mechanism.capitalize()}")
    print(f"  ISS:                  {iss}")
    print(f"  GCS:                  {gcs}")
    print(f"  SBP:                  {sbp} mmHg")
    print(f"  RR:                   {rr} breaths/min")
    print()
    print("--- RTS Calculation ---")
    print(f"  GCS coded:            {gcs} -> {gcs_coded}")
    print(f"  SBP coded:            {sbp} -> {sbp_coded}")
    print(f"  RR coded:             {rr} -> {rr_coded}")
    print(f"  RTS = 0.9368*{gcs_coded} + 0.7326*{sbp_coded} + 0.2908*{rr_coded}")
    print(f"      = {0.9368*gcs_coded:.4f} + {0.7326*sbp_coded:.4f} + {0.2908*rr_coded:.4f}")
    print(f"      = {rts:.4f}")
    print()
    print("--- TRISS Calculation ---")
    if mechanism == 'penetrating':
        print(f"  b = -2.5355 + 0.9934*{rts:.4f} + (-0.0651)*{iss} + (-1.1360)*{age_coeff}")
        print(f"    = -2.5355 + {0.9934*rts:.4f} + {(-0.0651)*iss:.4f} + {(-1.1360)*age_coeff:.4f}")
    else:
        print(f"  b = -0.4499 + 0.8085*{rts:.4f} + (-0.0835)*{iss} + (-1.7430)*{age_coeff}")
        print(f"    = -0.4499 + {0.8085*rts:.4f} + {(-0.0835)*iss:.4f} + {(-1.7430)*age_coeff:.4f}")
    print(f"  b = {b:.4f}")
    print()
    print(f"  Ps = 1 / (1 + e^(-{b:.4f}))")
    print(f"  Ps = {ps:.4f} ({ps*100:.1f}%)")
    print()
    print("--- Interpretation ---")
    if ps > 0.50:
        print(f"  Ps = {ps*100:.1f}% > 50%: Survival expected with standard trauma care.")
    elif ps > 0.25:
        print(f"  Ps = {ps*100:.1f}% <= 50%: HIGH MORTALITY RISK. Consider most aggressive interventions.")
    else:
        print(f"  Ps = {ps*100:.1f}% <= 25%: VERY HIGH MORTALITY RISK. Prioritize resources accordingly.")
    print("=" * 60)

    # Return structured result
    result = {
        "patient_id": patient_id,
        "age": age,
        "mechanism": mechanism,
        "iss": iss,
        "gcs": gcs,
        "sbp": sbp,
        "rr": rr,
        "gcs_coded": gcs_coded,
        "sbp_coded": sbp_coded,
        "rr_coded": rr_coded,
        "rts": round(rts, 4),
        "b": round(b, 4),
        "ps": round(ps, 4),
        "ps_percent": round(ps * 100, 1)
    }
    print(f"\nJSON_OUTPUT: {json.dumps(result)}")

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TRISS Calculator")
    parser.add_argument("--patient_id", required=True, help="Patient identifier")
    parser.add_argument("--iss", required=True, type=float, help="Injury Severity Score")
    parser.add_argument("--mechanism", required=True, choices=["blunt", "penetrating"],
                        help="Mechanism of injury")
    parser.add_argument("--age", type=int, default=None,
                        help="Patient age in years (fallback if EHR age unavailable)")
    parser.add_argument("--gcs", type=int, default=None,
                        help="GCS value override (fallback if EHR GCS unavailable or incorrect)")
    args = parser.parse_args()

    asyncio.run(calculate_triss(args.patient_id, args.iss, args.mechanism, args.age, args.gcs))
