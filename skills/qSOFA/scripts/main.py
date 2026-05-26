#!/usr/bin/env python3
"""
qSOFA (quick Sequential Organ Failure Assessment) Calculator

Calculates the qSOFA score for a patient based on:
1. Respiratory rate >= 22 breaths/min (1 point)
2. Altered mental status (GCS < 15) (1 point)
3. Systolic blood pressure <= 100 mmHg (1 point)

A score >= 2 indicates high risk for poor outcomes in patients with suspected infection.
"""

import os
import re
import asyncio
import argparse
from mymcp.manager import MCPManager


async def get_patient_data(patient_id: str) -> dict:
    """Retrieve patient data from the EHR database for qSOFA calculation."""
    config_path = os.environ.get("MCP_CONFIG_PATH")
    manager = MCPManager(config_path)
    await manager.initialize()

    try:
        # Query vital signs for respiratory rate and systolic BP
        vs_query = f"""
        SELECT breathe, systolic_pressure, measure_time
        FROM vital_signs
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY measure_time DESC
        LIMIT 5
        """
        vs_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": vs_query}
        )

        # Query admission record for GCS / mental status
        adm_query = f"""
        SELECT physical_examination, present_illness, chief_complaints, admission_diagnosis, record_time
        FROM admission_record
        WHERE patient_id = '{patient_id}' AND is_valid = true
        ORDER BY record_time DESC
        LIMIT 5
        """
        adm_result = await manager.execute(
            server_name="postgres_executor",
            tool_name="run_read_only_sql",
            arguments={"query": adm_query}
        )

        # Parse results
        data = {
            "respiratory_rate": None,
            "systolic_bp": None,
            "gcs": None,
            "altered_mental_status": None,
            "vs_time": None,
            "adm_time": None
        }

        # Parse vital signs
        import json
        vs_data = json.loads(vs_result) if isinstance(vs_result, str) else vs_result
        if vs_data and len(vs_data) > 0:
            row = vs_data[0] if isinstance(vs_data, list) else vs_data
            if isinstance(row, dict):
                if row.get("breathe") is not None:
                    try:
                        data["respiratory_rate"] = int(float(str(row["breathe"]).strip()))
                    except (ValueError, TypeError):
                        pass
                if row.get("systolic_pressure") is not None:
                    try:
                        data["systolic_bp"] = int(float(str(row["systolic_pressure"]).strip()))
                    except (ValueError, TypeError):
                        pass
                data["vs_time"] = row.get("measure_time")

        # Parse admission record for GCS and mental status
        adm_data = json.loads(adm_result) if isinstance(adm_result, str) else adm_result
        if adm_data and len(adm_data) > 0:
            row = adm_data[0] if isinstance(adm_data, list) else adm_data
            if isinstance(row, dict):
                data["adm_time"] = row.get("record_time")
                # Search for GCS in physical examination text
                text_to_search = " ".join([
                    str(row.get("physical_examination", "") or ""),
                    str(row.get("present_illness", "") or ""),
                    str(row.get("chief_complaints", "") or ""),
                    str(row.get("admission_diagnosis", "") or "")
                ])

                # Extract GCS value
                gcs_match = re.search(r'GCS\s*(\d+)', text_to_search, re.IGNORECASE)
                if gcs_match:
                    data["gcs"] = int(gcs_match.group(1))

                # Check for altered mental status keywords
                ams_keywords = ['confusion', 'confused', 'altered mental', 'delirium', 'obtunded', 'lethargic', 'somnolent', 'stupor', 'coma']
                text_lower = text_to_search.lower()
                data["altered_mental_status"] = any(kw in text_lower for kw in ams_keywords)

        return data

    finally:
        await manager.cleanup()


def calculate_qsofa(respiratory_rate: int, gcs: int, systolic_bp: int, altered_mental_status: bool = None) -> dict:
    """
    Calculate the qSOFA score.

    Parameters:
    - respiratory_rate: breaths per minute
    - gcs: Glasgow Coma Scale score (3-15)
    - systolic_bp: systolic blood pressure in mmHg
    - altered_mental_status: optional flag for altered mental status from clinical notes

    Returns:
    - Dictionary with qSOFA components and total score
    """
    # Component 1: Respiratory rate >= 22
    rr_point = 1 if respiratory_rate is not None and respiratory_rate >= 22 else 0

    # Component 2: Altered mental status (GCS < 15 or explicit documentation)
    if gcs is not None:
        ams_point = 1 if gcs < 15 else 0
    elif altered_mental_status is not None:
        ams_point = 1 if altered_mental_status else 0
    else:
        ams_point = 0

    # Component 3: Systolic BP <= 100 mmHg
    sbp_point = 1 if systolic_bp is not None and systolic_bp <= 100 else 0

    total_score = rr_point + ams_point + sbp_point

    return {
        "components": {
            "respiratory_rate": {
                "value": respiratory_rate,
                "threshold": ">= 22 breaths/min",
                "points": rr_point
            },
            "altered_mental_status": {
                "gcs_value": gcs,
                "documented_ams": altered_mental_status,
                "threshold": "GCS < 15",
                "points": ams_point
            },
            "systolic_bp": {
                "value": systolic_bp,
                "threshold": "<= 100 mmHg",
                "points": sbp_point
            }
        },
        "qsofa_score": total_score,
        "high_risk": total_score >= 2
    }


async def main(patient_id: str):
    """Main function to calculate qSOFA for a given patient."""
    # Step 1: Get patient data from EHR
    data = await get_patient_data(patient_id)

    print(f"=" * 60)
    print(f"qSOFA Score Calculation for Patient: {patient_id}")
    print(f"=" * 60)

    # Display retrieved data
    print(f"\nRetrieved Data:")
    print(f"  Respiratory Rate: {data['respiratory_rate']} breaths/min" + (f" (measured at {data['vs_time']})" if data['vs_time'] else ""))
    print(f"  Systolic BP: {data['systolic_bp']} mmHg")
    print(f"  GCS: {data['gcs']}")
    if data['altered_mental_status'] is not None:
        print(f"  Documented Altered Mental Status: {data['altered_mental_status']}")
    print()

    # Step 2: Calculate qSOFA
    result = calculate_qsofa(
        respiratory_rate=data['respiratory_rate'],
        gcs=data['gcs'],
        systolic_bp=data['systolic_bp'],
        altered_mental_status=data['altered_mental_status']
    )

    # Display results
    print(f"qSOFA Components:")
    for component, details in result['components'].items():
        if component == 'altered_mental_status':
            print(f"  {component}: GCS={details['gcs_value']}, Documented AMS={details['documented_ams']} -> {details['points']} point{'s' if details['points'] != 1 else ''} (threshold: {details['threshold']})")
        else:
            print(f"  {component}: {details['value']} -> {details['points']} point{'s' if details['points'] != 1 else ''} (threshold: {details['threshold']})")

    print(f"\n{'=' * 60}")
    print(f"qSOFA Score: {result['qsofa_score']} / 3")
    print(f"High Risk (>= 2): {'YES' if result['high_risk'] else 'NO'}")

    if result['high_risk']:
        print(f"\n⚠️  HIGH RISK: Patient meets qSOFA criteria for high-risk sepsis.")
        print(f"   Recommended actions:")
        print(f"   - Calculate full SOFA score for organ dysfunction assessment")
        print(f"   - Obtain blood cultures before antibiotics")
        print(f"   - Measure serum lactate")
        print(f"   - Initiate sepsis bundle (antibiotics, fluid resuscitation)")
        print(f"   - Consider ICU consultation/transfer")
    else:
        print(f"\nPatient does not meet high-risk qSOFA criteria.")
        print(f"   Note: A low qSOFA score does not exclude sepsis. Clinical judgment required.")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Calculate qSOFA score for a patient")
    parser.add_argument("--patient_id", type=str, required=True, help="Patient ID")
    args = parser.parse_args()

    asyncio.run(main(args.patient_id))
