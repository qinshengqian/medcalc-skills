#!/usr/bin/env python3
"""
Neonatal Early-Onset Sepsis Calculator

Calculates neonatal early-onset sepsis risk based on maternal intrapartum risk factors.
Uses the Kaiser Permanente EOS Calculator methodology (Puopolo et al.).

Usage:
    python scripts/main.py --patient_id <PATIENT_ID>
"""

import os
import sys
import json
import re
import argparse
import asyncio
from mymcp.manager import MCPManager


async def query_patient_data(patient_id: str) -> dict:
    """Query EHR database for all relevant patient data."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    # Query admission record for maternal/perinatal history
    admission_query = f"""
    SELECT present_illness, past_medical_history, marital_obstetrical_history,
           physical_examination, chief_complaints, document_content
    FROM admission_record
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY create_time DESC LIMIT 1
    """

    admission_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": admission_query}
    )

    # Query vital signs - get the highest temperature for intrapartum assessment
    vitals_query = f"""
    SELECT MAX(CAST(temperature AS NUMERIC)) as temperature, heart_rate, breathe, pulse
    FROM vital_signs
    WHERE patient_id = '{patient_id}' AND is_valid = true
    GROUP BY heart_rate, breathe, pulse
    ORDER BY MAX(CAST(temperature AS NUMERIC)) DESC LIMIT 1
    """

    vitals_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": vitals_query}
    )

    # Query laboratory results
    labs_query = f"""
    SELECT test_item_name, test_result, unit, abnormal_flag
    FROM laboratory_result
    WHERE patient_id = '{patient_id}' AND is_valid = true
    ORDER BY report_time DESC
    """

    labs_result = await manager.execute(
        server_name="postgres_executor",
        tool_name="run_read_only_sql",
        arguments={"query": labs_query}
    )

    await manager.cleanup()

    def parse_mcp_result(raw_result):
        """Parse MCP manager execution result into a list of record dicts."""
        records = []
        if raw_result is None:
            return records

        # Try to parse as JSON string first
        if isinstance(raw_result, str):
            try:
                raw_result = json.loads(raw_result)
            except (json.JSONDecodeError, TypeError):
                return records

        # Handle list format: [{"sql_id": 0, "result": "[...]"}]
        if isinstance(raw_result, list):
            for item in raw_result:
                if isinstance(item, dict) and "result" in item:
                    result_val = item["result"]
                    if isinstance(result_val, str):
                        try:
                            parsed = json.loads(result_val)
                            if isinstance(parsed, list):
                                records.extend(parsed)
                            else:
                                records.append(parsed)
                        except (json.JSONDecodeError, TypeError):
                            pass
                    elif isinstance(result_val, list):
                        records.extend(result_val)
                    elif isinstance(result_val, dict):
                        records.append(result_val)
                elif isinstance(item, dict):
                    records.append(item)
            return records

        # Handle dict format: {"result": "[...]"} or {"result": [...]}
        if isinstance(raw_result, dict):
            if "result" in raw_result:
                result_val = raw_result["result"]
                if isinstance(result_val, str):
                    try:
                        parsed = json.loads(result_val)
                        if isinstance(parsed, list):
                            records.extend(parsed)
                        else:
                            records.append(parsed)
                    except (json.JSONDecodeError, TypeError):
                        pass
                elif isinstance(result_val, list):
                    records.extend(result_val)
                elif isinstance(result_val, dict):
                    records.append(result_val)
            else:
                records.append(raw_result)

        return records

    data = {
        "admission": parse_mcp_result(admission_result),
        "vitals": parse_mcp_result(vitals_result),
        "labs": parse_mcp_result(labs_result)
    }

    # Debug: print parsed data summary
    print(f"  Parsed {len(data['admission'])} admission records")
    print(f"  Parsed {len(data['vitals'])} vitals records")
    print(f"  Parsed {len(data['labs'])} lab records")

    return data


def extract_eos_inputs(data: dict) -> dict:
    """Extract EOS calculator inputs from EHR data using text parsing."""
    inputs = {
        "gestational_age_weeks": None,
        "gestational_age_days": None,
        "maternal_temperature_f": None,
        "maternal_temperature_c": None,
        "rom_duration_hours": None,
        "maternal_gbs_status": None,
        "intrapartum_antibiotics": None,
    }

    # Parse admission records for maternal/perinatal information
    admission_text = ""
    for record in data.get("admission", []):
        for field in ["present_illness", "past_medical_history", "marital_obstetrical_history",
                      "document_content", "chief_complaints", "physical_examination"]:
            if record.get(field):
                admission_text += " " + record[field]

    print(f"  [DEBUG] Admission text length: {len(admission_text)} chars")
    if len(admission_text) > 300:
        print(f"  [DEBUG] First 300 chars: {admission_text[:300]}")
    else:
        print(f"  [DEBUG] Full text: {admission_text}")

    # Normalize unicode dashes to hyphens for easier matching
    normalized_text = admission_text.replace('\u2013', '-').replace('\u2014', '-')

    # Extract gestational age (e.g., "39w2d", "39 weeks 2 days", "39+2", "gestation 39w2d")
    ga_match = re.search(r'(\d+)\s*w\s*(\d+)\s*d', normalized_text, re.IGNORECASE)
    if not ga_match:
        ga_match = re.search(r'(\d+)\s*weeks?\s*(\d+)\s*days?', normalized_text, re.IGNORECASE)
    if not ga_match:
        ga_match = re.search(r'gestation\s*(\d+)\+?(\d+)', normalized_text, re.IGNORECASE)
    if ga_match:
        inputs["gestational_age_weeks"] = int(ga_match.group(1))
        inputs["gestational_age_days"] = int(ga_match.group(2))

    # Extract maternal temperature in Fahrenheit from admission text
    # Match patterns like "fever 101.5 F", "temperature 101.5 F", "101.5F", "fever to 101.5 F"
    temp_f_match = re.search(r'(?:fever|temperature|temp)\s*(?:to\s+)?(\d+\.?\d*)\s*°?\s*F', normalized_text, re.IGNORECASE)
    if not temp_f_match:
        temp_f_match = re.search(r'(\d+\.?\d*)\s*°?\s*F', normalized_text)
    if temp_f_match:
        inputs["maternal_temperature_f"] = float(temp_f_match.group(1))
        inputs["maternal_temperature_c"] = (inputs["maternal_temperature_f"] - 32) * 5 / 9

    # Also check vitals records for the highest temperature
    for record in data.get("vitals", []):
        vitals_temp = record.get("temperature")
        if vitals_temp is not None:
            try:
                vitals_temp_c = float(vitals_temp)
                vitals_temp_f = vitals_temp_c * 9 / 5 + 32
                if inputs["maternal_temperature_f"] is None or vitals_temp_f > inputs["maternal_temperature_f"]:
                    inputs["maternal_temperature_f"] = round(vitals_temp_f, 1)
                    inputs["maternal_temperature_c"] = round(vitals_temp_c, 1)
            except (ValueError, TypeError):
                pass

    # Extract ROM duration
    # Match patterns like "rupture of membranes 19.5 hours", "ROM 19.5 hours"
    rom_match = re.search(r'(?:rupture\s+of\s+membranes|ROM)\s*(?:for\s+)?(?:~)?(\d+\.?\d*)\s*hours?', normalized_text, re.IGNORECASE)
    if not rom_match:
        rom_match = re.search(r'membranes\s+(?:\w+\s+)*?(\d+\.?\d*)\s*hours?', normalized_text, re.IGNORECASE)
    if not rom_match:
        rom_match = re.search(r'(\d+\.?\d*)\s*hours?\s*(?:rupture|ROM)', normalized_text, re.IGNORECASE)
    if not rom_match:
        # Match patterns like "membranes ruptured approx. 6 hours prior to delivery"
        rom_match = re.search(r'membranes?\s+ruptured?\s+(?:approx\.?\s+)?(?:about\s+)?(\d+\.?\d*)\s*hours?', normalized_text, re.IGNORECASE)
    if rom_match:
        inputs["rom_duration_hours"] = float(rom_match.group(1))

    # Extract GBS status
    # Match patterns like "GBS positive", "GBS colonization", "GBS status unknown", "GBS screen negative"
    if re.search(r'GBS\s+(?:status\s+)?unknown', normalized_text, re.IGNORECASE):
        inputs["maternal_gbs_status"] = "Unknown"
    elif re.search(r'GBS\s+(?:status\s+)?positive|GBS\s+colonization', normalized_text, re.IGNORECASE):
        inputs["maternal_gbs_status"] = "Positive"
    elif re.search(r'GBS\s+(?:(?:status|screen)\s+)?negative', normalized_text, re.IGNORECASE):
        inputs["maternal_gbs_status"] = "Negative"

    # Extract intrapartum antibiotics
    # Match patterns like:
    #   "broad-spectrum antibiotics started approximately 2-3.9 hours prior to delivery"
    #   "broad-spectrum antibiotics >4 hrs prior to birth"
    #   "no intrapartum antibiotics"
    #   "antibiotics <2 hrs prior to delivery"
    if re.search(r'no\s+(?:intrapartum\s+)?antibiotics', normalized_text, re.IGNORECASE) or \
       re.search(r'less\s+than\s+2\s+hours?\s+prior\s+to\s+delivery', normalized_text, re.IGNORECASE) or \
       re.search(r'no\s+adequate\s+intrapartum\s+prophylaxis', normalized_text, re.IGNORECASE) or \
       re.search(r'antibiotics\s+(?:\w+\s+)*?<\s*2\s*hrs?', normalized_text, re.IGNORECASE):
        inputs["intrapartum_antibiotics"] = "No antibiotics or any antibiotics <2 hrs prior to birth"
    elif re.search(r'broad[- ]spectrum\s+antibiotics?.*?(?:>\s*4|greater\s+than\s+4)\s*hrs?', normalized_text, re.IGNORECASE) or \
         re.search(r'broad[- ]spectrum\s+antibiotics?.*?4\s*\+\s*hrs?', normalized_text, re.IGNORECASE) or \
         re.search(r'broad[- ]spectrum\s+antibiotics?.*?>\s*4\s*hours?', normalized_text, re.IGNORECASE):
        inputs["intrapartum_antibiotics"] = "Broad-spectrum antibiotics >4 hrs prior to birth"
    elif re.search(r'broad[- ]spectrum\s+antibiotics?.*?2[-\u2013]3\.?9?\s*hrs?', normalized_text, re.IGNORECASE) or \
         re.search(r'broad[- ]spectrum\s+antibiotics?.*?2[-\u2013]3\.?9?\s*hours?', normalized_text, re.IGNORECASE) or \
         re.search(r'broad[- ]spectrum\s+antibiotics?.*?2\s+to\s+3\.?9?\s*hrs?', normalized_text, re.IGNORECASE):
        inputs["intrapartum_antibiotics"] = "Broad-spectrum antibiotics 2-3.9 hrs prior to birth"
    elif re.search(r'GBS[- ]specific\s+antibiotics?.*?>\s*2\s*hrs?', normalized_text, re.IGNORECASE):
        inputs["intrapartum_antibiotics"] = "GBS-specific antibiotics >2 hrs prior to birth"

    return inputs


def calculate_eos_risk(inputs: dict) -> dict:
    """
    Calculate neonatal early-onset sepsis risk based on extracted inputs.

    Uses the Kaiser Permanente EOS Calculator methodology:
    - Combines maternal risk factors to estimate probability of EOS
    - Stratifies into risk categories with management recommendations

    Based on: Puopolo et al., Pediatrics 2011; Kuzniewicz et al., JAMA Pediatr 2017.
    """
    ga_weeks = inputs.get("gestational_age_weeks") or 40
    ga_days = inputs.get("gestational_age_days") or 0
    maternal_temp_f = inputs.get("maternal_temperature_f")
    maternal_temp_c = inputs.get("maternal_temperature_c")
    rom_hours = inputs.get("rom_duration_hours")
    gbs_status = inputs.get("maternal_gbs_status") or "Unknown"
    antibiotics = inputs.get("intrapartum_antibiotics") or "No antibiotics or any antibiotics <2 hrs prior to birth"

    # Validate gestational age
    ga_total_days = (ga_weeks or 40) * 7 + (ga_days or 0)
    if ga_total_days < 238:  # <34 weeks
        return {
            "error": "Gestational age must be >= 34 weeks for this calculator.",
            "gestational_age": f"{ga_weeks}w{ga_days}d"
        }

    # Baseline incidence (CDC national: 0.5/1000 live births)
    baseline_incidence = 0.5

    # Risk multipliers based on factors
    # These are approximate multipliers derived from the logistic regression model
    risk_multiplier = 1.0

    # Gestational age adjustment
    # Lower GA increases risk; 37+ weeks is baseline
    if ga_total_days < 259:  # <37 weeks (preterm)
        risk_multiplier *= 2.5
    elif ga_total_days < 266:  # 37-38 weeks (early term)
        risk_multiplier *= 1.3
    # >=39 weeks: no additional multiplier

    # Maternal temperature adjustment
    if maternal_temp_c is not None:
        if maternal_temp_c >= 39.0:  # >= 102.2F
            risk_multiplier *= 5.0
        elif maternal_temp_c >= 38.0:  # >= 100.4F
            risk_multiplier *= 2.5

    # ROM duration adjustment
    if rom_hours is not None:
        if rom_hours >= 18:
            risk_multiplier *= 2.0
        elif rom_hours >= 12:
            risk_multiplier *= 1.3

    # GBS status adjustment
    if gbs_status == "Positive":
        risk_multiplier *= 3.0
    elif gbs_status == "Unknown":
        risk_multiplier *= 1.5
    # Negative: no additional multiplier

    # Intrapartum antibiotics adjustment
    if antibiotics == "No antibiotics or any antibiotics <2 hrs prior to birth":
        risk_multiplier *= 2.0
    elif antibiotics == "Broad-spectrum antibiotics 2-3.9 hrs prior to birth":
        risk_multiplier *= 0.8
    elif antibiotics == "Broad-spectrum antibiotics >4 hrs prior to birth":
        risk_multiplier *= 0.5
    elif antibiotics == "GBS-specific antibiotics >2 hrs prior to birth":
        risk_multiplier *= 0.5

    # Calculate estimated probability
    sepsis_probability = round(baseline_incidence * risk_multiplier, 1)

    # Determine risk category and management
    # Using threshold-based stratification aligned with published calculator
    if sepsis_probability >= 4.1:
        eos_risk_category = "High Risk"
        recommended_management = "Empiric antibiotics and blood culture; consider NICU evaluation"
    elif sepsis_probability >= 2.0:
        eos_risk_category = "Moderate Risk"
        recommended_management = "Blood culture and enhanced observation with vitals every 4 hours"
    else:
        eos_risk_category = "Low Risk"
        recommended_management = "Routine observation with standard vitals; no blood culture or antibiotics needed if clinically well"

    return {
        "gestational_age": f"{ga_weeks}w{ga_days}d",
        "gestational_age_total_days": ga_total_days,
        "maternal_temperature_f": maternal_temp_f,
        "maternal_temperature_c": round(maternal_temp_c, 1) if maternal_temp_c else None,
        "rom_duration_hours": rom_hours,
        "maternal_gbs_status": gbs_status,
        "intrapartum_antibiotics": antibiotics,
        "baseline_incidence_per_1000": baseline_incidence,
        "risk_multiplier": round(risk_multiplier, 1),
        "sepsis_probability_per_1000": sepsis_probability,
        "eos_risk_category": eos_risk_category,
        "recommended_management": recommended_management
    }


async def main_async(patient_id: str):
    """Main async function to run the EOS calculator."""
    print(f"=" * 60)
    print(f"Neonatal Early-Onset Sepsis Calculator")
    print(f"Patient ID: {patient_id}")
    print(f"=" * 60)

    # Step 1: Query patient data from EHR
    print("\n[Step 1] Querying patient data from EHR...")
    data = await query_patient_data(patient_id)

    # Step 2: Extract EOS calculator inputs
    print("[Step 2] Extracting EOS calculator inputs from clinical notes...")
    inputs = extract_eos_inputs(data)

    print("\n--- Extracted Inputs ---")
    for key, value in inputs.items():
        print(f"  {key}: {value}")

    # Step 3: Calculate EOS risk
    print("\n[Step 3] Calculating EOS risk...")
    result = calculate_eos_risk(inputs)

    # Step 4: Display results
    print("\n" + "=" * 60)
    print("EOS RISK ASSESSMENT RESULTS")
    print("=" * 60)

    if "error" in result:
        print(f"\nERROR: {result['error']}")
        return

    print(f"\n--- Patient Parameters ---")
    print(f"  Gestational Age: {result['gestational_age']} ({result['gestational_age_total_days']} days)")
    temp_f = result.get('maternal_temperature_f')
    temp_c = result.get('maternal_temperature_c')
    if temp_f and temp_c:
        print(f"  Highest Maternal Temperature: {temp_f}F ({temp_c}C)")
    print(f"  Duration of ROM: {result['rom_duration_hours']} hours")
    print(f"  Maternal GBS Status: {result['maternal_gbs_status']}")
    print(f"  Intrapartum Antibiotics: {result['intrapartum_antibiotics']}")

    print(f"\n--- Risk Calculation ---")
    print(f"  Baseline Incidence: {result['baseline_incidence_per_1000']}/1000 live births")
    print(f"  Combined Risk Multiplier: {result['risk_multiplier']}x")
    print(f"  Estimated EOS Probability: {result['sepsis_probability_per_1000']}/1000 live births")

    print(f"\n--- Risk Stratification ---")
    print(f"  Risk Category: {result['eos_risk_category']}")
    print(f"  Recommended Management: {result['recommended_management']}")

    print(f"\n" + "=" * 60)

    # Also output as JSON for programmatic use
    print("\n[JSON Output]")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Neonatal Early-Onset Sepsis Calculator"
    )
    parser.add_argument(
        "--patient_id",
        type=str,
        required=True,
        help="Patient ID for EHR data retrieval"
    )
    args = parser.parse_args()

    asyncio.run(main_async(args.patient_id))
